"""bulk_refresh — single entrypoint for refreshing all data sources.

Designed for two callers:
  1. App startup hook (app.py): triggered async on Flask boot
  2. CLI: `python -m news_analysis.bulk_refresh` for manual/CI runs

Sources covered (in order):
  - NewsAPI (news_pipeline) — last ~24h fresh articles
  - Reddit (reddit_pipeline) — last `days_back` days (default 3)
  - StockTwits (stocktwits_pipeline) — latest stream snapshot

All sources use ON CONFLICT DO NOTHING for dedup, so this is safe
to re-run as often as desired.

NOTE: X (Twitter) is intentionally excluded — that source requires a
paid API and has been dropped from the project plan.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Iterable, Optional

from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

logger = logging.getLogger(__name__)


def _refresh_news(tickers: Iterable[str]) -> dict:
    """Run NewsAPI pipeline for all tickers. Returns {ticker: inserted_count} estimate.

    The existing news_pipeline.run_news_job() runs all companies in one batch
    and reports total inserts only — we just call it and return a summary.
    """
    try:
        from .fetcher.news_pipeline import run_news_job
    except ImportError:
        from news_analysis.fetcher.news_pipeline import run_news_job

    try:
        rows = run_news_job()
        return {"_total_rows": len(rows) if rows else 0}
    except Exception as exc:
        logger.error("[bulk_refresh] news pipeline failed: %s", exc)
        return {"_error": str(exc)}


def _refresh_reddit(tickers: Iterable[str], days_back: int) -> dict[str, int]:
    try:
        from .fetcher.reddit_pipeline import fetch_all_tickers
    except ImportError:
        from news_analysis.fetcher.reddit_pipeline import fetch_all_tickers
    return fetch_all_tickers(tickers=tickers, days_back=days_back)


def _refresh_stocktwits(tickers: Iterable[str]) -> dict[str, int]:
    try:
        from .fetcher.stocktwits_pipeline import fetch_all_tickers
    except ImportError:
        from news_analysis.fetcher.stocktwits_pipeline import fetch_all_tickers
    return fetch_all_tickers(tickers=tickers)


def _score_with_agent(tickers: list[str], days_back: int) -> dict:
    """Run agent scoring for any ticker that has new (unscored) data.

    Skips tickers that already have a fresh agent_scores row (idempotent
    via the backfill module's existence check).
    """
    try:
        from .agent.backfill import backfill as agent_backfill
    except ImportError:
        from news_analysis.agent.backfill import backfill as agent_backfill

    try:
        results = agent_backfill(
            tickers=tickers,
            days_back=days_back,
            force=False,                                   # skip already-scored
            sources=("news", "social", "fundamentals"),
            rate_limit_sleep=1.5,
        )
        summary = {"scored": 0, "cached": 0, "no_data": 0, "errors": 0}
        for r in results:
            if "error" in r:
                summary["errors"] += 1
                continue
            for v in r.values():
                if not isinstance(v, dict):
                    continue
                st = v.get("status")
                if st in summary:
                    summary[st] += 1
        return summary
    except Exception as exc:
        logger.error("[bulk_refresh] agent scoring failed: %s", exc)
        return {"error": str(exc)}


def bulk_refresh(
    tickers: Optional[Iterable[str]] = None,
    days_back: int = 3,
    sources: Iterable[str] = ("news", "reddit", "stocktwits", "agent"),
) -> dict:
    """Refresh all data sources for the given tickers.

    Returns a summary dict:
      {
        "news":       {"_total_rows": N},
        "reddit":     {"AAPL": 5, "NVDA": 12, ...},
        "stocktwits": {"AAPL": 30, ...},
        "elapsed_seconds": float,
      }
    """
    if tickers is None:
        try:
            from .tickers import get_active_tickers
        except ImportError:
            from news_analysis.tickers import get_active_tickers
        tickers = get_active_tickers()
    tickers = list(tickers)

    summary: dict = {"tickers": tickers}
    started = time.time()

    if "news" in sources:
        logger.info("[bulk_refresh] news start (%d tickers)", len(tickers))
        summary["news"] = _refresh_news(tickers)
        logger.info("[bulk_refresh] news done: %s", summary["news"])

    if "reddit" in sources:
        logger.info("[bulk_refresh] reddit start (days_back=%d)", days_back)
        summary["reddit"] = _refresh_reddit(tickers, days_back=days_back)
        inserted = sum(v for v in summary["reddit"].values() if isinstance(v, int) and v >= 0)
        logger.info("[bulk_refresh] reddit done: total_inserted=%d", inserted)

    if "stocktwits" in sources:
        logger.info("[bulk_refresh] stocktwits start")
        summary["stocktwits"] = _refresh_stocktwits(tickers)
        inserted = sum(v for v in summary["stocktwits"].values() if isinstance(v, int) and v >= 0)
        logger.info("[bulk_refresh] stocktwits done: total_inserted=%d", inserted)

    if "agent" in sources:
        logger.info("[bulk_refresh] agent scoring start (days_back=%d)", days_back)
        summary["agent"] = _score_with_agent(tickers, days_back=days_back)
        logger.info("[bulk_refresh] agent done: %s", summary["agent"])

    summary["elapsed_seconds"] = round(time.time() - started, 1)
    logger.info("[bulk_refresh] all sources done in %.1fs", summary["elapsed_seconds"])
    return summary


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    result = bulk_refresh(days_back=3)
    print("\n=== bulk_refresh summary ===")
    for k, v in result.items():
        print(f"  {k}: {v}")
