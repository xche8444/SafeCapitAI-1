"""Reddit search fetcher for ticker-specific discussion posts.

Adapted from TradingAgents/dataflows/reddit.py — uses Reddit's public
JSON search endpoint (no API key required). Public throughput is
~10 req/min per IP, so we sleep ~0.4s between sub-queries.

Differs from the upstream version:
  - Persists results to `reddit_stock_posts` (DB) instead of returning text
  - Filters by `created_utc` to keep only the last N days
  - Idempotent via ON CONFLICT DO NOTHING on post_id
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

try:
    from .text_utils import clean_text, normalize_for_dedup
except ImportError:
    from text_utils import clean_text, normalize_for_dedup

logger = logging.getLogger(__name__)

# old.reddit.com is the legacy frontend and is far less aggressive about
# blocking scripted JSON requests than www.reddit.com.
_API = "https://old.reddit.com/r/{sub}/search.json?{qs}"
# Reddit aggressively 403s non-browser UAs. A realistic UA gets through;
# rotate if blocked.
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

DEFAULT_SUBREDDITS = ("wallstreetbets", "stocks", "investing")
DEFAULT_LIMIT_PER_SUB = 25
INTER_REQUEST_DELAY = 0.4
REQUEST_TIMEOUT = 10.0


def _connect_news_db():
    """Return a psycopg2 connection to the news DB."""
    import psycopg2
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        raise RuntimeError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(url)


def _fetch_subreddit(
    ticker: str,
    sub: str,
    limit: int,
    timeout: float,
) -> list[dict]:
    """Fetch raw post dicts from one subreddit for one ticker."""
    qs = urlencode({
        "q": ticker,
        "restrict_sr": "on",
        "sort": "new",
        "t": "week",       # Reddit caps public search at past week
        "limit": limit,
    })
    url = _API.format(sub=sub, qs=qs)
    req = Request(url, headers={
        "User-Agent": _UA,
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "identity",
    })
    try:
        with urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
    except (HTTPError, URLError, json.JSONDecodeError, TimeoutError) as exc:
        logger.warning("Reddit fetch failed for r/%s · %s: %s", sub, ticker, exc)
        return []
    children = (payload.get("data") or {}).get("children") or []
    return [c.get("data", {}) for c in children if isinstance(c, dict)]


def _post_to_row(post: dict, ticker: str, subreddit: str) -> Optional[dict]:
    """Convert a Reddit post dict into a DB row dict, or None if it fails validation."""
    post_id = post.get("id")
    if not post_id:
        return None

    title = (post.get("title") or "").strip()
    selftext = (post.get("selftext") or "").strip()
    combined = f"{title}. {selftext}".strip(". ")
    if not combined:
        return None

    created_utc = post.get("created_utc")
    created_at = (
        datetime.fromtimestamp(created_utc, tz=timezone.utc).isoformat()
        if created_utc else None
    )

    return {
        "post_id": str(post_id),
        "ticker": ticker,
        "subreddit": subreddit,
        "author": post.get("author"),
        "title": title,
        "selftext": selftext,
        "score": int(post.get("score") or 0),
        "num_comments": int(post.get("num_comments") or 0),
        "url": post.get("url"),
        "created_at": created_at,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "clean_text": clean_text(combined),
        "normalized_text": normalize_for_dedup(combined),
    }


def _insert_posts_batch(rows: list[dict]) -> int:
    """Insert rows into reddit_stock_posts with ON CONFLICT DO NOTHING.

    Returns the number of rows actually inserted (others were duplicates).
    """
    if not rows:
        return 0

    sql = """
        INSERT INTO reddit_stock_posts (
            post_id, ticker, subreddit, author, title, selftext,
            score, num_comments, url, created_at, collected_at,
            clean_text, normalized_text
        )
        VALUES (
            %(post_id)s, %(ticker)s, %(subreddit)s, %(author)s, %(title)s, %(selftext)s,
            %(score)s, %(num_comments)s, %(url)s, %(created_at)s, %(collected_at)s,
            %(clean_text)s, %(normalized_text)s
        )
        ON CONFLICT (post_id) DO NOTHING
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


def fetch_for_ticker(
    ticker: str,
    days_back: int = 3,
    subreddits: Iterable[str] = DEFAULT_SUBREDDITS,
    limit_per_sub: int = DEFAULT_LIMIT_PER_SUB,
) -> int:
    """Fetch + insert recent Reddit posts for one ticker. Returns insert count."""
    cutoff_ts = time.time() - days_back * 86400
    rows: list[dict] = []
    seen_ids: set[str] = set()

    for i, sub in enumerate(subreddits):
        if i > 0:
            time.sleep(INTER_REQUEST_DELAY)
        posts = _fetch_subreddit(ticker, sub, limit_per_sub, REQUEST_TIMEOUT)
        for p in posts:
            # Time filter — keep only last days_back days
            if p.get("created_utc") and p["created_utc"] < cutoff_ts:
                continue
            row = _post_to_row(p, ticker, sub)
            if row is None:
                continue
            if row["post_id"] in seen_ids:
                continue
            seen_ids.add(row["post_id"])
            rows.append(row)

    inserted = _insert_posts_batch(rows)
    logger.info("[reddit] %s: candidates=%d inserted=%d", ticker, len(rows), inserted)
    return inserted


def fetch_all_tickers(
    tickers: Optional[Iterable[str]] = None,
    days_back: int = 3,
) -> dict[str, int]:
    """Fetch for all watchlist tickers. Returns {ticker: insert_count}."""
    if tickers is None:
        try:
            from ..tickers import get_active_tickers
        except ImportError:
            from news_analysis.tickers import get_active_tickers
        tickers = get_active_tickers()

    results: dict[str, int] = {}
    for ticker in tickers:
        try:
            results[ticker] = fetch_for_ticker(ticker, days_back=days_back)
        except Exception as exc:
            logger.error("[reddit] %s failed: %s", ticker, exc)
            results[ticker] = -1
        # Extra inter-ticker delay (3 sub queries already done per ticker)
        time.sleep(INTER_REQUEST_DELAY)
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    results = fetch_all_tickers(days_back=3)
    total = sum(v for v in results.values() if v >= 0)
    failed = [t for t, v in results.items() if v < 0]
    print(f"\n[reddit] Done. Total inserted: {total}")
    if failed:
        print(f"[reddit] Failed tickers: {failed}")
