"""
pipeline/fetch_multiperiod.py — 1D / 1W Historical Data Backfill Tool
=========================================================
Purpose:
    Fetch 1D / 1W historical OHLCV data from yfinance and write it into
    the market_data table.
    This should be executed before running historical_scan.py --interval 1d/1wk,
    to ensure that market_data contains data for the corresponding interval.

    1D: Fetch the longest available history, usually 10-20 years, interval='1d'
    1W: Fetch the longest available history, interval='1wk'

How to run, under the Safeguard/ directory:
    # Backfill daily data for all tickers
    python -m pipeline.fetch_multiperiod --interval 1d

    # Backfill weekly data for all tickers
    python -m pipeline.fetch_multiperiod --interval 1wk

    # Process only one stock, for debugging
    python -m pipeline.fetch_multiperiod --interval 1d --ticker AAPL

    # Preview only, without writing
    python -m pipeline.fetch_multiperiod --interval 1d --dry-run
=========================================================
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from pipeline.fetcher import fetch_ohlcv
from news_analysis.tickers import get_active_tickers
from db.writer import upsert_market_data

# The pull window used in each cycle (try to obtain the longest history).
_PERIOD_MAP: dict[str, str] = {
    "1d":  "max",
    "1wk": "max",
}


def fetch_and_store(
    ticker: str,
    interval: str,
    dry_run: bool = False,
) -> dict:
    """Fetch historical data for a single stock and insert into market_data."""
    period = _PERIOD_MAP.get(interval, "max")
    stats = {
        "ticker":   ticker,
        "interval": interval,
        "fetched":  0,
        "inserted": 0,
        "status":   "ok",
    }

    df = fetch_ohlcv(ticker, period=period, interval=interval)
    if df.empty:
        print(f"  [{ticker}] {interval}: No data, skipping")
        stats["status"] = "no_data"
        return stats

    stats["fetched"] = len(df)
    date_start = df["timestamp"].iloc[0].date()
    date_end   = df["timestamp"].iloc[-1].date()
    print(f"  [{ticker}] {interval}: {len(df)} bars  ({date_start} ~ {date_end})", end="")

    if dry_run:
        print("  [DRY RUN, not writing]")
        return stats

    inserted = upsert_market_data(ticker, df, interval=interval)
    stats["inserted"] = inserted
    print(f"  -> New entries: {inserted}")
    return stats


def run_fetch(
    tickers: list[str],
    interval: str,
    dry_run: bool = False,
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"\n{'='*60}")
    print(f"  Fetch Multiperiod — {now}")
    print(f"  interval={interval}  tickers={len(tickers)}  dry_run={dry_run}")
    print(f"{'='*60}\n")

    summary = {"ok": 0, "no_data": 0, "error": 0, "total_fetched": 0, "total_inserted": 0}

    for ticker in tickers:
        try:
            result = fetch_and_store(ticker, interval=interval, dry_run=dry_run)
            summary["total_fetched"]   += result["fetched"]
            summary["total_inserted"]  += result["inserted"]
            if result["status"] == "no_data":
                summary["no_data"] += 1
            else:
                summary["ok"] += 1
        except Exception as e:
            summary["error"] += 1
            print(f"  [{ticker}] ERROR: {e}")

    print(f"\n{'='*60}")
    print(f"  Completion")
    print(f"  Stocks: ok={summary['ok']}, no_data={summary['no_data']}, error={summary['error']}")
    print(f"  Total fetched:  {summary['total_fetched']:,}")
    print(f"  Total inserted:  {summary['total_inserted']:,}" + ("  (dry run)" if dry_run else ""))
    print(f"{'='*60}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Fetch 1D/1W market data from yfinance into market_data table.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--interval", type=str, required=True,
        choices=["1d", "1wk"],
        help="K-line period (1d or 1wk)",
    )
    parser.add_argument(
        "--ticker", type=str, default=None,
        help="Only process specified stock (default: all)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Only count, do not write",
    )
    args = parser.parse_args()

    target_tickers = [args.ticker.upper()] if args.ticker else get_active_tickers()

    run_fetch(
        tickers=target_tickers,
        interval=args.interval,
        dry_run=args.dry_run,
    )
