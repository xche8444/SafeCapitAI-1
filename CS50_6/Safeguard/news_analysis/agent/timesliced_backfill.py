"""Time-sliced agent backfill for retraining.

The base `backfill.py` lumps all recent data into ONE agent_scores row
per ticker (window_end = now). That's fine for live inference but
useless for training: every historical sample sees the same "today" row.

This module produces MANY rows per ticker, one per weekly window,
each tagged with `window_end = end-of-that-week`. When the training
loop queries with `as_of=ref_time`, it gets the correct historical
view (no lookahead).

Supports both news and social sources:
  - news:   reads news_store (permanent archive, ~5 years history)
  - social: reads x_stock_posts + stocktwits_posts + reddit_stock_posts

Usage:
    # both news + social, last 90 days, weekly buckets
    python -m news_analysis.agent.timesliced_backfill

    # only news
    python -m news_analysis.agent.timesliced_backfill --sources news

    # only social
    python -m news_analysis.agent.timesliced_backfill --sources social
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import psycopg2

from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from news_analysis.agent.scorer import (  # noqa: E402
    AgentScorer,
    MODEL_NAME_NEWS,
    MODEL_NAME_SOCIAL,
)
from news_analysis.agent.backfill import (  # noqa: E402
    _upsert_agent_score,
    _has_existing_score,
    _connect_news_db,
)
from news_analysis.tickers import get_active_tickers  # noqa: E402

logger = logging.getLogger(__name__)

# Token-budget knobs — keep these conservative so we fit in Groq's 8b-instant
# daily quota (500k TPD). With max_articles=8 and content truncated to 200
# chars, one news call is ~1000 tokens, social is ~700. 21 tickers × 13 weeks
# × 2 sources × ~850 tokens average ≈ 465k tokens — fits with 7% margin.
DEFAULT_MAX_NEWS_ARTICLES = 8
DEFAULT_MAX_SOCIAL_POSTS = 10
DEFAULT_CONTENT_CHARS = 200


# ── loaders ───────────────────────────────────────────────────────────────────

def _load_news_in_window(
    ticker: str,
    start: datetime,
    end: datetime,
    max_articles: int = DEFAULT_MAX_NEWS_ARTICLES,
) -> list[dict]:
    """Load news for ticker with published_at in [start, end) from news_store.

    news_store is the permanent archive (not news_cache, which gets cleaned
    every 60 days by news_scheduler).
    """
    sql = """
        SELECT title, content, source, published_at
        FROM news_store
        WHERE ticker = %s
          AND COALESCE(published_at, fetched_at) >= %s
          AND COALESCE(published_at, fetched_at) <  %s
        ORDER BY COALESCE(published_at, fetched_at) DESC
        LIMIT %s
    """
    rows: list[dict] = []
    conn = _connect_news_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, (ticker, start, end, max_articles))
        for r in cur.fetchall():
            content = r[1] or ""
            # Strip Alpha Vantage metadata sidecar (first line if present)
            if content.startswith("[av_meta]"):
                nl = content.find("\n")
                content = content[nl + 1:].lstrip() if nl > 0 else ""
            if len(content) > DEFAULT_CONTENT_CHARS:
                content = content[:DEFAULT_CONTENT_CHARS]
            rows.append({
                "title": r[0] or "",
                "content": content,
                "source": r[2] or "",
                "published_at": r[3].isoformat() if r[3] else "",
            })
        cur.close()
    finally:
        conn.close()
    return rows


def _load_social_in_window(
    ticker: str,
    start: datetime,
    end: datetime,
    max_posts: int = DEFAULT_MAX_SOCIAL_POSTS,
) -> list[dict]:
    """Load social posts for ticker in [start, end) from x_stock_posts +
    stocktwits_posts + reddit_stock_posts. Output schema matches the
    `build_social_user_prompt` signature: {source, body, label, score, comments}.

    x_stock_posts.created_at is TEXT (legacy), so we cast it to timestamptz.
    """
    posts: list[dict] = []
    conn = _connect_news_db()
    try:
        cur = conn.cursor()

        # x_stock_posts: largest source in recent windows
        try:
            cur.execute("""
                SELECT clean_text, retweet_count, reply_count, like_count
                FROM x_stock_posts
                WHERE ticker = %s
                  AND created_at::timestamptz >= %s
                  AND created_at::timestamptz <  %s
                ORDER BY created_at::timestamptz DESC
                LIMIT %s
            """, (ticker, start, end, max_posts))
            for r in cur.fetchall():
                body = (r[0] or "").strip()
                if not body:
                    continue
                posts.append({
                    "source": "x",
                    "body": body[:DEFAULT_CONTENT_CHARS],
                    "label": None,
                    "score": int(r[3] or 0),     # likes ≈ Reddit "score"
                    "comments": int(r[2] or 0),  # replies ≈ comments
                })
        except Exception as exc:
            logger.debug("x_stock_posts query failed for %s: %s", ticker, exc)

        # stocktwits_posts: has user-self-labeled sentiment, valuable signal
        try:
            cur.execute("""
                SELECT body, sentiment_label, like_count, reply_count
                FROM stocktwits_posts
                WHERE ticker = %s
                  AND COALESCE(created_at, collected_at) >= %s
                  AND COALESCE(created_at, collected_at) <  %s
                ORDER BY COALESCE(created_at, collected_at) DESC
                LIMIT %s
            """, (ticker, start, end, max_posts))
            for r in cur.fetchall():
                body = (r[0] or "").strip()
                if not body:
                    continue
                posts.append({
                    "source": "stocktwits",
                    "body": body[:DEFAULT_CONTENT_CHARS],
                    "label": r[1],
                    "score": int(r[2] or 0),
                    "comments": int(r[3] or 0),
                })
        except Exception as exc:
            logger.debug("stocktwits_posts query failed for %s: %s", ticker, exc)

        # reddit_stock_posts: longer-form discussion
        try:
            cur.execute("""
                SELECT title, selftext, score, num_comments
                FROM reddit_stock_posts
                WHERE ticker = %s
                  AND COALESCE(created_at, collected_at) >= %s
                  AND COALESCE(created_at, collected_at) <  %s
                ORDER BY COALESCE(created_at, collected_at) DESC
                LIMIT %s
            """, (ticker, start, end, max_posts))
            for r in cur.fetchall():
                title = (r[0] or "").strip()
                body = title + ". " + (r[1] or "").strip()
                body = body.strip(". ")
                if not body:
                    continue
                posts.append({
                    "source": "reddit",
                    "body": body[:DEFAULT_CONTENT_CHARS],
                    "label": None,
                    "score": int(r[2] or 0),
                    "comments": int(r[3] or 0),
                })
        except Exception as exc:
            logger.debug("reddit_stock_posts query failed for %s: %s", ticker, exc)

        cur.close()
    finally:
        conn.close()

    # Cap total to keep prompt small
    return posts[: max_posts * 2]


# ── scoring orchestration ────────────────────────────────────────────────────

def _score_bucket(
    scorer: AgentScorer,
    ticker: str,
    source_type: str,
    model_name: str,
    bucket_start: datetime,
    bucket_end: datetime,
    items: list[dict],
    force: bool,
) -> str:
    """Score one bucket and upsert. Returns status: scored|no_data|failed|cached."""
    if not force and _has_existing_score(ticker, source_type, model_name, bucket_end):
        return "cached"
    if not items:
        return "no_data"

    if source_type == "news":
        score = scorer.score_news(ticker, items)
    else:  # social
        score = scorer.score_social(ticker, items)

    if not score.ok:
        logger.warning("  [%s/%s] %s..%s scoring failed: %s",
                       ticker, source_type, bucket_start.date(), bucket_end.date(),
                       score.reasoning[:80])
        return "failed"

    written = _upsert_agent_score(
        ticker, source_type, model_name,
        bucket_start, bucket_end, len(items), score, force,
    )
    if written > 0:
        logger.info("  [%s/%s] %s..%s  n=%d  score=%+.2f conf=%.2f",
                    ticker, source_type, bucket_start.date(), bucket_end.date(),
                    len(items), score.score, score.confidence)
        return "scored"
    return "cached"


def backfill_ticker_timesliced(
    scorer: AgentScorer,
    ticker: str,
    start: datetime,
    end: datetime,
    bucket_days: int = 7,
    force: bool = False,
    sources: tuple[str, ...] = ("news", "social"),
) -> dict:
    """Score `ticker` in weekly buckets across [start, end] for each source.

    Each bucket × source → one agent_scores row.
    """
    cursor_dt = start
    summary = {"scored": 0, "cached": 0, "no_data": 0, "failed": 0}

    while cursor_dt < end:
        bucket_start = cursor_dt
        bucket_end = min(cursor_dt + timedelta(days=bucket_days), end)

        if "news" in sources:
            articles = _load_news_in_window(ticker, bucket_start, bucket_end)
            status = _score_bucket(
                scorer, ticker, "news", MODEL_NAME_NEWS,
                bucket_start, bucket_end, articles, force,
            )
            summary[status] += 1
            if status == "scored":
                time.sleep(1.5)

        if "social" in sources:
            posts = _load_social_in_window(ticker, bucket_start, bucket_end)
            status = _score_bucket(
                scorer, ticker, "social", MODEL_NAME_SOCIAL,
                bucket_start, bucket_end, posts, force,
            )
            summary[status] += 1
            if status == "scored":
                time.sleep(1.5)

        cursor_dt = bucket_end

    return summary


def run(
    tickers: Optional[list[str]] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    bucket_days: int = 7,
    force: bool = False,
    model: Optional[str] = None,
    sources: tuple[str, ...] = ("news", "social"),
) -> list[dict]:
    if tickers is None:
        tickers = get_active_tickers()
    end = end or datetime.now(timezone.utc)
    start = start or (end - timedelta(days=90))

    scorer = AgentScorer(model=model)
    results = []
    for i, t in enumerate(tickers, 1):
        logger.info("[%d/%d] %s  %s → %s  (%d-day buckets, sources=%s)",
                    i, len(tickers), t, start.date(), end.date(),
                    bucket_days, ",".join(sources))
        try:
            summary = backfill_ticker_timesliced(
                scorer, t, start, end,
                bucket_days=bucket_days, force=force, sources=sources,
            )
            summary["ticker"] = t
            results.append(summary)
            logger.info("  %s → %s", t, summary)
        except Exception as exc:
            logger.error("  %s FAILED: %s", t, exc)
            results.append({"ticker": t, "error": str(exc)})
    return results


def main():
    parser = argparse.ArgumentParser(description="Time-sliced agent backfill (news + social).")
    parser.add_argument("--tickers", default="", help="comma-separated, default=all watchlist")
    parser.add_argument("--start", default="", help="YYYY-MM-DD (default: 90 days ago)")
    parser.add_argument("--end", default="", help="YYYY-MM-DD (default: today)")
    parser.add_argument("--bucket-days", type=int, default=7)
    parser.add_argument("--force", action="store_true",
                        help="re-score existing buckets (overwrites)")
    parser.add_argument("--model", default="llama-3.1-8b-instant",
                        help="Groq model (default: 8b-instant for higher TPD)")
    parser.add_argument("--sources", default="news,social",
                        help="comma-separated subset of {news,social}")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    start_dt = (datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                if args.start else None)
    end_dt = (datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
              if args.end else None)
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] or None
    sources = tuple(s.strip() for s in args.sources.split(",") if s.strip())

    results = run(
        tickers=tickers, start=start_dt, end=end_dt,
        bucket_days=args.bucket_days, force=args.force,
        model=args.model, sources=sources,
    )

    total = {"scored": 0, "cached": 0, "no_data": 0, "failed": 0, "errors": 0}
    for r in results:
        if "error" in r:
            total["errors"] += 1
            continue
        for k in ("scored", "cached", "no_data", "failed"):
            total[k] += r.get(k, 0)
    print(f"\n=== Time-sliced backfill summary (sources={','.join(sources)}) ===")
    for k, v in total.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
