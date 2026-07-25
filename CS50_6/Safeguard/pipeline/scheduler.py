"""
pipeline/scheduler.py — Scheduled Task Layer
Responsibility: Iterate through all tickers and execute the complete pipeline, fetch → detect → write.
Called periodically by the background thread in app.py.

Three independent jobs that do not affect each other:
  run_1h()  — called once every hour, short term signals
  run_1d()  — called once every day, after market close, daily signals
  run_1wk() — called once every week, after Friday market close, weekly signals

Can also be executed once separately:
    cd Safeguard/
    python -m pipeline.scheduler            # Run 1h by default
    python -m pipeline.scheduler --interval 1d
    python -m pipeline.scheduler --interval 1wk
"""
import sys
import os
import argparse
from typing import Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pipeline.fetcher import fetch_ohlcv
from pipeline.observability import elapsed_ms, log_event, new_run_id, now_ms
from pipeline.runner import run_all_patterns
from pipeline.scorer import score_and_filter
from pipeline.boost_runner import boost_all
from pipeline.context_builder import build_context_for_ticker
from db.writer import upsert_market_data, insert_detected_pattern
from news_analysis.tickers import get_active_tickers


# Watchlist comes from the single source of truth (assets table, via
# news_analysis.tickers.get_active_tickers). Do NOT hardcode a list here —
# a stale copy is exactly what let USO drift out of the detection pipeline
# while staying in the watchlist.

# Data window for each interval (sufficient to detect recent patterns)
_FETCH_PERIOD: dict[str, str] = {
    "30m": "7d",
    "1h":  "7d",
    "1d":  "60d",
    "1wk": "2y",
}


def run_pipeline_for_ticker(
    ticker: str,
    run_id: str,
    interval: str = "1h",
) -> dict[str, Any]:
    """Single stock complete pipeline: fetch data → detect → write to database"""
    ticker_start_ms = now_ms()
    stats: dict[str, Any] = {
        "ticker":          ticker,
        "interval":        interval,
        "market_inserted": 0,
        "raw_detected":    0,
        "filtered_kept":   0,
        "saved_detected":  0,
        "context_updated": False,
        "status":          "ok",
        "duration_ms":     0,
    }
    log_event(event="ticker_started", run_id=run_id, ticker=ticker, interval=interval)

    period = _FETCH_PERIOD.get(interval, "7d")
    df = fetch_ohlcv(ticker, period=period, interval=interval, run_id=run_id)
    if df.empty:
        stats["status"] = "no_data"
        stats["duration_ms"] = elapsed_ms(ticker_start_ms)
        log_event(
            event="ticker_skipped",
            run_id=run_id,
            ticker=ticker,
            interval=interval,
            reason="no_data",
            duration_ms=stats["duration_ms"],
        )
        return stats

    # Write to market_data (existing rows are updated with the latest values)
    inserted = upsert_market_data(ticker, df, interval=interval)
    stats["market_inserted"] = int(inserted)

    # Run all pattern detection
    raw_patterns = run_all_patterns(ticker, df)
    stats["raw_detected"] = int(len(raw_patterns))

    # Score and filter by family (pass interval to use corresponding window)
    patterns = score_and_filter(raw_patterns, df, interval=interval)
    patterns = boost_all(patterns, df, interval=interval)
    stats["filtered_kept"] = int(len(patterns))

    # Add time_interval label and write to detected_patterns
    saved = 0
    for p in patterns:
        p["time_interval"] = interval
        if insert_detected_pattern(p):
            saved += 1
    stats["saved_detected"] = saved

    # Update context for all intervals (load corresponding context_predictor_{interval}.pkl)
    stats["context_updated"] = bool(
        build_context_for_ticker(ticker, ohlcv_df=df, interval=interval)
    )

    stats["duration_ms"] = elapsed_ms(ticker_start_ms)
    log_event(event="ticker_completed", run_id=run_id, **stats)
    return stats


def _run_all_for_interval(interval: str) -> None:
    """Run the complete pipeline for all tickers with the specified interval."""
    tickers = get_active_tickers()
    run_id = new_run_id(f"sched_{interval}")
    run_start_ms = now_ms()
    log_event(
        event="scheduler_run_started",
        run_id=run_id,
        interval=interval,
        total_tickers=len(tickers),
    )

    summary = {
        "tickers_total":        len(tickers),
        "tickers_ok":           0,
        "tickers_no_data":      0,
        "tickers_error":        0,
        "market_inserted_total": 0,
        "raw_detected_total":   0,
        "filtered_kept_total":  0,
        "saved_detected_total": 0,
    }
    for ticker in tickers:
        try:
            result = run_pipeline_for_ticker(ticker, run_id=run_id, interval=interval)
            summary["market_inserted_total"] += result["market_inserted"]
            summary["raw_detected_total"]    += result["raw_detected"]
            summary["filtered_kept_total"]   += result["filtered_kept"]
            summary["saved_detected_total"]  += result["saved_detected"]
            if result["status"] == "no_data":
                summary["tickers_no_data"] += 1
            else:
                summary["tickers_ok"] += 1
        except Exception as e:
            summary["tickers_error"] += 1
            log_event(
                event="ticker_failed",
                run_id=run_id,
                ticker=ticker,
                interval=interval,
                level="error",
                error=str(e),
            )

    log_event(
        event="scheduler_run_completed",
        run_id=run_id,
        interval=interval,
        duration_ms=elapsed_ms(run_start_ms),
        **summary,
    )


def run_30m() -> None:
    """30M micro term scheduling, triggered every 30 minutes."""
    _run_all_for_interval("30m")


def run_1h() -> None:
    """1H short term scheduling, triggered every hour."""
    _run_all_for_interval("1h")


def run_1d() -> None:
    """1D daily scheduling, triggered after market close every day."""
    _run_all_for_interval("1d")


def run_1wk() -> None:
    """1W weekly scheduling, triggered after Friday market close every week."""
    _run_all_for_interval("1wk")


def run_all() -> None:
    """Backward compatible entry point, equivalent to run_1h()."""
    run_1h()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run scheduler for a specific interval.")
    parser.add_argument(
        "--interval", type=str, default="1h",
        choices=["30m", "1h", "1d", "1wk"],
        help="K-line interval (default 1h)",
    )
    args = parser.parse_args()

    _run_all_for_interval(args.interval)
