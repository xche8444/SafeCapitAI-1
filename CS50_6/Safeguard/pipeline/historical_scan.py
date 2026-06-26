"""
pipeline/historical_scan.py — Full Historical Data Scan, One-time Tool
================================================================
Purpose:
    Read 2 years of 1h data from market_data, use the current version of
    runner + scorer to re-detect all patterns, and write them into detected_patterns.

    Usually used in the following cases:
      - Build historical detected_patterns for the first time, together with --truncate to clear old data
      - Re-score historical data after major changes to the Scorer logic
      - Re-run and insert results for a single pattern after fixing it, using --pattern

How to run, under the Safeguard/ directory:
    # Preview mode, without writing
    python -m pipeline.historical_scan --dry-run

    # Formal run, clear old data and fully rebuild
    python -m pipeline.historical_scan --truncate

    # Process only one stock, for debugging
    python -m pipeline.historical_scan --ticker AAPL

    # Re-run only one pattern, after fixing it, and insert results into the database. This is fast
    python -m pipeline.historical_scan --pattern "Doji"
    python -m pipeline.historical_scan --pattern "Doji" --ticker AAPL
================================================================
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone

import pandas as pd

# ── sys.path: Ensure Safeguard/ is in the path ──────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_BACKEND = os.path.join(_ROOT, "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from db.connection import get_connection
from db.writer import insert_detected_patterns, upsert_market_data
from pipeline.fetcher import fetch_ohlcv
from pipeline.runner import run_all_patterns, PATTERN_REGISTRY
from pipeline.scorer import score_and_filter
from pipeline.boost_runner import boost_all
from news_analysis.tickers import get_active_tickers

# Long-term window for backfilling (only used once, does not affect periodically scheduled _FETCH_PERIOD)
# yfinance 1h has a maximum limit of 730d; 1d/1wk can run for a very long time.
_BACKFILL_PERIOD: dict[str, str] = {
    "1h":  "730d",
    "1d":  "10y",
    "1wk": "max",
}


def backfill_ohlcv(tickers: list[str], interval: str) -> None:
    """
    Backfill historical OHLCV data to the `market_data` table in one go.
    Use the long window defined in `_BACKFILL_PERIOD` (1d=10y, 1wk=max),
    upsert writes do not produce duplicates, allowing for safe repeated execution.
    """
    
    period = _BACKFILL_PERIOD.get(interval, "2y")
    print(f"\n[backfill] interval={interval}  period={period}  tickers={len(tickers)}")
    print(f"{'─'*50}")

    total_inserted = 0
    for ticker in tickers:
        df = fetch_ohlcv(ticker, period=period, interval=interval)
        if df.empty:
            print(f"  [{ticker}] no data, skip.")
            continue
        inserted = upsert_market_data(ticker, df, interval=interval)
        total_inserted += inserted
        date_start = df["timestamp"].iloc[0].date()
        date_end   = df["timestamp"].iloc[-1].date()
        print(f"  [{ticker}] {len(df)} bars ({date_start} ~ {date_end})  upserted={inserted}")

    print(f"{'─'*50}")
    print(f"[backfill] Complete, total upserted {total_inserted} rows in market_data\n")


# Column name mapping: market_data DB column → runner.py expected column name ─────────────
_COL_RENAME = {
    "open_price":  "Open",
    "high_price":  "High",
    "low_price":   "Low",
    "close_price": "Close",
    "volume":      "Volume",
}


def _fetch_market_data(ticker: str, interval: str = "1h") -> pd.DataFrame:
    """
    Read the historical data for this ticker from the market_data table,
    and return a DataFrame in the format required by runner.py.
    """
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT timestamp, open_price, high_price, low_price, close_price, volume
        FROM market_data
        WHERE ticker = %s
          AND time_interval = %s
        ORDER BY timestamp ASC
        """,
        (ticker, interval),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows, columns=[
        "timestamp", "open_price", "high_price", "low_price", "close_price", "volume"
    ])
    df.rename(columns=_COL_RENAME, inplace=True)

    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df


def _truncate_detected_patterns(
    ticker: str | None = None,
    interval: str | None = None,
) -> int:
    """
    Clear the detected_patterns table.
    - ticker=None, interval=None : TRUNCATE the entire table (use with caution)
    - ticker=X,    interval=None : Delete all periods for this ticker
    - ticker=None, interval=X   : Delete all tickers for this period
    - ticker=X,    interval=X   : Only delete for this ticker + period
    Return the number of deleted rows (TRUNCATE returns -1).
    """
    conn = get_connection()
    cur  = conn.cursor()

    if ticker and interval:
        cur.execute(
            "DELETE FROM detected_patterns WHERE ticker = %s AND time_interval = %s",
            (ticker, interval),
        )
        deleted = cur.rowcount
    elif ticker:
        cur.execute("DELETE FROM detected_patterns WHERE ticker = %s", (ticker,))
        deleted = cur.rowcount
    elif interval:
        cur.execute("DELETE FROM detected_patterns WHERE time_interval = %s", (interval,))
        deleted = cur.rowcount
    else:
        cur.execute("TRUNCATE TABLE detected_patterns")
        deleted = -1

    conn.commit()
    cur.close()
    conn.close()
    return deleted


def scan_ticker(
    ticker: str,
    dry_run: bool = False,
    pattern_name: str | None = None,
    interval: str = "1h",
) -> dict:
    """
    Perform a historical scan on a single stock: Read DB → Detect → Score → Write.
    pattern_name: Only the results for this pattern are retained (other patterns are skipped during writing).
    interval: The candlestick period to read ('1h' / '1d' / '1wk').

    Returns:
        dict: { ticker, bars, raw_detected, filtered_kept, saved, status }
    """
    stats = {
        "ticker":          ticker,
        "bars":            0,
        "raw_detected":    0,
        "filtered_kept":   0,
        "saved":           0,
        "status":          "ok",
    }

    df = _fetch_market_data(ticker, interval=interval)
    if df.empty:
        print(f"  [{ticker}] market_data no data, skip.")
        stats["status"] = "no_data"
        return stats

    stats["bars"] = len(df)
    date_start = df["timestamp"].iloc[0].date()
    date_end   = df["timestamp"].iloc[-1].date()
    print(f"  [{ticker}] {len(df)} bars  ({date_start} ~ {date_end})")

    # Run all morphological detection
    raw_results = run_all_patterns(ticker, df)
    stats["raw_detected"] = len(raw_results)

    # Score and filter (current version scorer, pass interval for correct trend window)
    scored = score_and_filter(raw_results, df, interval=interval)
    scored = boost_all(scored, df, interval=interval)

    # If a pattern_name is specified, only keep that pattern
    if pattern_name:
        scored = [r for r in scored if r.get("pattern_name") == pattern_name]

    # Add time interval labels (needed when writing to DB)
    for p in scored:
        p["time_interval"] = interval

    stats["filtered_kept"] = len(scored)

    if dry_run:
        print(f"  [{ticker}] DRY RUN — raw={len(raw_results)}, "
              f"kept={len(scored)}（not written）")
        return stats

    # Batch write (ON CONFLICT DO UPDATE, ensure it's the current scorer's score)
    saved = insert_detected_patterns(scored)
    stats["saved"] = saved
    print(f"  [{ticker}] Written {saved} patterns")
    return stats


def run_historical_scan(
    tickers:      list[str],
    truncate:     bool = False,
    dry_run:      bool = False,
    pattern_name: str | None = None,
    interval:     str = "1h",
) -> None:
    """
    Main Entry Point: Performs a historical scan of the tickers list.
    pattern_name: When specified, only this pattern will be run (it will not affect other existing data).
    interval: K-line period ('1h' / '1d' / '1wk').
    """
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"\n{'═'*60}")
    print(f"  Historical Scan — {now}")
    print(f"  tickers={len(tickers)}  truncate={truncate}  "
          f"dry_run={dry_run}  interval={interval}"
          + (f"  pattern={pattern_name}" if pattern_name else ""))
    print(f"{'═'*60}\n")

    # ─Clear old data ──────────────────────────────────────────────
    if truncate and not dry_run and not pattern_name:
        single_ticker = tickers[0] if len(tickers) == 1 else None
        if single_ticker:
            deleted = _truncate_detected_patterns(ticker=single_ticker, interval=interval)
            print(f"[truncate] Deleted {deleted} old records for {single_ticker}/{interval}\n")
        else:
            deleted = _truncate_detected_patterns(interval=interval)
            print(f"[truncate] Deleted {deleted} old records for {interval}\n")

    # ── ticker scan ───────────────────────────────────────────
    summary = {
        "ok": 0, "no_data": 0, "error": 0,
        "total_bars": 0, "total_raw": 0,
        "total_kept": 0, "total_saved": 0,
    }

    for ticker in tickers:
        try:
            result = scan_ticker(ticker, dry_run=dry_run, pattern_name=pattern_name, interval=interval)
            summary["total_bars"]  += result["bars"]
            summary["total_raw"]   += result["raw_detected"]
            summary["total_kept"]  += result["filtered_kept"]
            summary["total_saved"] += result["saved"]
            if result["status"] == "no_data":
                summary["no_data"] += 1
            else:
                summary["ok"] += 1
        except Exception as e:
            summary["error"] += 1
            print(f"  [{ticker}] ERROR: {e}")

    # ──conclusion ─────────────────────────────────────────────────────
    print(f"\n{'═'*60}")
    print(f"  Scan Complete")
    print(f"  Stocks: ok={summary['ok']}, no_data={summary['no_data']}, "
          f"error={summary['error']}")
    print(f"  Total K-lines:     {summary['total_bars']:,}")
    print(f"  Raw detections:    {summary['total_raw']:,}")
    print(f"  Filtered kept:  {summary['total_kept']:,}")
    print(f"  Written to DB:      {summary['total_saved']:,}"
          + ("  (dry run, not actually written)" if dry_run else ""))
    print(f"{'═'*60}\n")


# ════════════════════════════════════════════════════════════════
#  CLI
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Historical pattern scan — reads market_data, writes detected_patterns.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--ticker", type=str, default=None,
        help="Only process the specified stock (default: process all 20 stocks)"
    )
    parser.add_argument(
        "--truncate", action="store_true",
        help="Clear detected_patterns before scanning (full table or specified ticker)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Only count without writing, for preview purposes"
    )
    parser.add_argument(
        "--pattern", type=str, default=None,
        help="Only re-scan the specified pattern (e.g., \"Doji\"), without affecting other existing data"
    )
    parser.add_argument(
        "--interval", type=str, default="1h",
        choices=["1h", "1d", "1wk"],
        help="K-line interval (default 1h)"
    )
    parser.add_argument(
        "--backfill-ohlcv", action="store_true",
        help="Fill in historical OHLCV data (1d=10y / 1wk=max) before scanning patterns"
    )
    args = parser.parse_args()

    target_tickers = [args.ticker.upper()] if args.ticker else get_active_tickers()

    if args.backfill_ohlcv:
        backfill_ohlcv(target_tickers, interval=args.interval)

    run_historical_scan(
        tickers=target_tickers,
        truncate=args.truncate,
        dry_run=args.dry_run,
        pattern_name=args.pattern,
        interval=args.interval,
    )
