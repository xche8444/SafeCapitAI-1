"""Alpha Vantage NEWS_SENTIMENT historical news backfill.

Pulls articles via Alpha Vantage's NEWS_SENTIMENT endpoint (returns up to
1000 articles per request, with publication dates back to ~2022) and
writes them into the existing `news_cache` table. ON CONFLICT on `url`
makes the pipeline idempotent.

Free tier limits (as of 2026-05):
  - 25 requests / day per API key
  - 5 requests / minute
  - Up to 1000 articles per request

Designed to be runnable as:
    python -m news_analysis.fetcher.alpha_vantage_news_pipeline
        [--tickers AAPL,NVDA,...]
        [--start 2026-02-25]
        [--end 2026-05-25]
        [--limit 1000]

The Alpha Vantage payload also carries pre-computed `ticker_sentiment_score`
which we store inline in `news_cache.content` prefix — useful for future
evaluation comparisons, but the LLM agent re-scores in any case.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import requests
from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

logger = logging.getLogger(__name__)

API_BASE_URL = "https://www.alphavantage.co/query"
FREE_TIER_SLEEP_SECONDS = 12      # 5 req/min ceiling → 12s between calls is safe
DEFAULT_LIMIT = 1000              # Alpha Vantage allows up to 1000


def _connect_news_db():
    import psycopg2
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        raise RuntimeError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(url)


def _format_dt(dt: datetime) -> str:
    """Format datetime as YYYYMMDDTHHMM (Alpha Vantage required format)."""
    return dt.strftime("%Y%m%dT%H%M")


def _make_content_hash(url: str, title: str) -> str:
    """Stable hash for content-based dedup (in addition to URL uniqueness)."""
    s = f"{(url or '').strip()}|{(title or '').strip()}".encode("utf-8")
    return hashlib.sha1(s).hexdigest()


def _av_published_to_dt(s: str) -> Optional[datetime]:
    """Parse Alpha Vantage 'time_published' (e.g. '20260315T143000')."""
    if not s or len(s) < 13:
        return None
    try:
        return datetime.strptime(s[:13], "%Y%m%dT%H%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fetch_news_for_ticker(
    ticker: str,
    start: datetime,
    end: datetime,
    limit: int = DEFAULT_LIMIT,
) -> list[dict]:
    """Call Alpha Vantage NEWS_SENTIMENT for one ticker over [start, end].

    Returns the raw `feed` list (each item is an article dict). Returns
    an empty list on rate-limit or no-data responses (logs a warning).
    """
    api_key = os.getenv("ALPHA_VANTAGE_API_KEY")
    if not api_key:
        raise RuntimeError("ALPHA_VANTAGE_API_KEY is not set in .env")

    params = {
        "function": "NEWS_SENTIMENT",
        "tickers": ticker,
        "time_from": _format_dt(start),
        "time_to": _format_dt(end),
        "limit": str(limit),
        "sort": "EARLIEST",
        "apikey": api_key,
    }

    try:
        resp = requests.get(API_BASE_URL, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.warning("[av] %s fetch failed: %s", ticker, exc)
        return []

    # Rate-limit / quota errors come back as JSON with "Information" or "Note"
    if isinstance(data, dict):
        info = data.get("Information") or data.get("Note")
        if info:
            logger.warning("[av] %s: API message: %s", ticker, info[:200])
            if "rate limit" in info.lower() or "25 requests" in info.lower():
                return []  # Caller should stop or wait

    feed = data.get("feed") if isinstance(data, dict) else None
    if not feed:
        logger.info("[av] %s: 0 articles returned", ticker)
        return []

    logger.info("[av] %s: %d articles fetched", ticker, len(feed))
    return feed


def _article_to_db_row(article: dict, ticker: str) -> Optional[dict]:
    """Convert Alpha Vantage article to a news_cache row dict, or None if invalid."""
    title = (article.get("title") or "").strip()
    url = (article.get("url") or "").strip()
    if not title or not url:
        return None

    summary = (article.get("summary") or "").strip()
    # Find the ticker-specific sentiment for our ticker (AV returns per-ticker breakdown)
    av_sentiment_pct = None
    av_relevance = None
    for ts in (article.get("ticker_sentiment") or []):
        if isinstance(ts, dict) and ts.get("ticker", "").upper() == ticker.upper():
            try:
                av_sentiment_pct = float(ts.get("ticker_sentiment_score", "0"))
                av_relevance = float(ts.get("relevance_score", "0"))
            except (TypeError, ValueError):
                pass
            break

    # Prefix the content with AV's own scoring so it's preserved for evaluation
    # without polluting the body — kept as a JSON sidecar in the first line.
    sidecar = json.dumps({
        "av_sentiment": av_sentiment_pct,
        "av_relevance": av_relevance,
        "av_overall_sentiment": article.get("overall_sentiment_score"),
        "av_overall_label": article.get("overall_sentiment_label"),
    })
    content = f"[av_meta]{sidecar}\n\n{summary}"

    published_at = _av_published_to_dt(article.get("time_published", ""))

    return {
        "ticker": ticker.upper(),
        "source": (article.get("source") or "AlphaVantage").strip(),
        "url": url,
        "title": title,
        "content": content,
        "published_at": published_at,
        "fetched_at": datetime.now(timezone.utc),
        "content_hash": _make_content_hash(url, title),
    }


def _insert_batch(rows: list[dict]) -> int:
    """Bulk insert into news_store ONLY.

    Alpha Vantage pulls historical news (up to ~3 years back). These rows
    don't belong in news_cache because:
      - news_cache is the rolling-60-day frontend view; news_scheduler
        would just delete anything older anyway
      - news_store is the permanent archive used for training + backfill

    Returns count actually inserted (URL conflicts skipped).
    """
    if not rows:
        return 0
    sql = """
        INSERT INTO news_store (
            ticker, source, url, title, content, published_at, fetched_at, content_hash
        )
        VALUES (
            %(ticker)s, %(source)s, %(url)s, %(title)s, %(content)s,
            %(published_at)s, %(fetched_at)s, %(content_hash)s
        )
        ON CONFLICT (url) DO NOTHING
    """
    inserted = 0
    conn = _connect_news_db()
    try:
        cur = conn.cursor()
        for row in rows:
            cur.execute(sql, row)
            inserted += cur.rowcount
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return inserted


def backfill_ticker(
    ticker: str,
    start: datetime,
    end: datetime,
    limit: int = DEFAULT_LIMIT,
) -> dict:
    """Fetch + insert news for one ticker, return {fetched, inserted}."""
    feed = fetch_news_for_ticker(ticker, start, end, limit=limit)
    rows = []
    for art in feed:
        row = _article_to_db_row(art, ticker)
        if row is not None:
            rows.append(row)
    inserted = _insert_batch(rows)
    return {"ticker": ticker, "fetched": len(feed), "inserted": inserted}


def backfill_all_tickers(
    tickers: Optional[Iterable[str]] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = DEFAULT_LIMIT,
    sleep_between: float = FREE_TIER_SLEEP_SECONDS,
) -> list[dict]:
    """Backfill news for all watchlist tickers.

    Defaults: last 90 days, all 21 watchlist tickers, free-tier-safe pacing.
    """
    if tickers is None:
        try:
            from ..tickers import get_active_tickers
        except ImportError:
            from news_analysis.tickers import get_active_tickers
        tickers = get_active_tickers()
    tickers = list(tickers)

    end = end or datetime.now(timezone.utc)
    start = start or (end - timedelta(days=90))

    results = []
    for i, t in enumerate(tickers, 1):
        logger.info("[av] [%d/%d] %s  %s → %s", i, len(tickers), t,
                    start.date(), end.date())
        try:
            res = backfill_ticker(t, start, end, limit=limit)
        except Exception as exc:
            logger.error("[av] %s failed: %s", t, exc)
            res = {"ticker": t, "error": str(exc)}
        results.append(res)
        if i < len(tickers):
            time.sleep(sleep_between)
    return results


def main():
    parser = argparse.ArgumentParser(description="Backfill 3-month news from Alpha Vantage.")
    parser.add_argument("--tickers", default="", help="comma-separated, default=all watchlist")
    parser.add_argument("--start", default="", help="YYYY-MM-DD (default: 90 days ago)")
    parser.add_argument("--end", default="", help="YYYY-MM-DD (default: today)")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--sleep", type=float, default=FREE_TIER_SLEEP_SECONDS,
                        help="seconds between requests (free tier needs >=12s)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    start_dt = (datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                if args.start else None)
    end_dt = (datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
              if args.end else None)
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] or None

    results = backfill_all_tickers(
        tickers=tickers, start=start_dt, end=end_dt,
        limit=args.limit, sleep_between=args.sleep,
    )
    total_fetched = sum(r.get("fetched", 0) for r in results)
    total_inserted = sum(r.get("inserted", 0) for r in results)
    failed = [r["ticker"] for r in results if "error" in r]
    print(f"\n=== Alpha Vantage backfill summary ===")
    print(f"  total fetched: {total_fetched}")
    print(f"  total inserted (new): {total_inserted}")
    if failed:
        print(f"  failed: {failed}")


if __name__ == "__main__":
    main()
