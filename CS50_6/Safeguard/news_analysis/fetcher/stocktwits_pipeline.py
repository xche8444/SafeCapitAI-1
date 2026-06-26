"""StockTwits public symbol-stream fetcher.

Adapted from TradingAgents/dataflows/stocktwits.py — uses the public
`api.stocktwits.com/api/2/streams/symbol/{ticker}.json` endpoint
(no API key, no OAuth, no registration).

Why StockTwits matters: each message has a user-labeled sentiment
("Bullish" / "Bearish" / null). That gives us a human-labeled gold
dataset to evaluate VADER/agent classifiers against — without having
to wait for price movements.

Differs from the upstream version:
  - Persists results to `stocktwits_posts` (DB) instead of returning text
  - Stores `sentiment_label` for downstream evaluation
  - Idempotent via ON CONFLICT DO NOTHING on message_id
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

try:
    from .text_utils import clean_text, normalize_for_dedup
except ImportError:
    from text_utils import clean_text, normalize_for_dedup

logger = logging.getLogger(__name__)

_API = "https://api.stocktwits.com/api/2/streams/symbol/{ticker}.json"
_UA = "safeguard-research/0.1 (research project)"

DEFAULT_LIMIT = 30
INTER_TICKER_DELAY = 1.0     # be polite, rate limit undocumented (~200/hr observed)
REQUEST_TIMEOUT = 10.0


def _connect_news_db():
    import psycopg2
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        raise RuntimeError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(url)


def _fetch_stream(ticker: str, timeout: float) -> list[dict]:
    """Fetch raw messages for one ticker from StockTwits public stream."""
    url = _API.format(ticker=ticker.upper())
    req = Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
    except (HTTPError, URLError, json.JSONDecodeError, TimeoutError) as exc:
        logger.warning("[stocktwits] %s failed: %s", ticker, exc)
        return []
    messages = data.get("messages", []) if isinstance(data, dict) else []
    return messages if isinstance(messages, list) else []


def _message_to_row(msg: dict, ticker: str) -> Optional[dict]:
    """Convert a StockTwits message dict into a DB row, or None if invalid."""
    message_id = msg.get("id")
    if not message_id:
        return None

    body = (msg.get("body") or "").strip()
    if not body:
        return None

    # User-self-labeled sentiment (the gold field)
    entities = msg.get("entities") or {}
    sentiment_obj = entities.get("sentiment") or {}
    sentiment_label = (
        sentiment_obj.get("basic") if isinstance(sentiment_obj, dict) else None
    )
    # Only keep recognized values; everything else (None, weird strings) -> NULL
    if sentiment_label not in ("Bullish", "Bearish"):
        sentiment_label = None

    user = msg.get("user") or {}
    author = user.get("username") if isinstance(user, dict) else None

    created_at_raw = msg.get("created_at")  # ISO string per StockTwits docs
    created_at = created_at_raw if created_at_raw else None

    likes = msg.get("likes") or {}
    like_count = int(likes.get("total") or 0) if isinstance(likes, dict) else 0
    reply_count = int(msg.get("conversation", {}).get("replies") or 0) if isinstance(msg.get("conversation"), dict) else 0

    return {
        "message_id": str(message_id),
        "ticker": ticker.upper(),
        "author": author,
        "body": body,
        "clean_text": clean_text(body),
        "sentiment_label": sentiment_label,
        "like_count": like_count,
        "reply_count": reply_count,
        "created_at": created_at,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "normalized_text": normalize_for_dedup(body),
    }


def _insert_messages_batch(rows: list[dict]) -> int:
    if not rows:
        return 0
    sql = """
        INSERT INTO stocktwits_posts (
            message_id, ticker, author, body, clean_text, sentiment_label,
            like_count, reply_count, created_at, collected_at, normalized_text
        )
        VALUES (
            %(message_id)s, %(ticker)s, %(author)s, %(body)s, %(clean_text)s, %(sentiment_label)s,
            %(like_count)s, %(reply_count)s, %(created_at)s, %(collected_at)s, %(normalized_text)s
        )
        ON CONFLICT (message_id) DO NOTHING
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


def fetch_for_ticker(ticker: str, limit: int = DEFAULT_LIMIT) -> int:
    """Fetch + insert latest StockTwits messages for one ticker. Returns insert count."""
    raw = _fetch_stream(ticker, REQUEST_TIMEOUT)
    rows = []
    seen_ids: set[str] = set()
    for m in raw[:limit]:
        row = _message_to_row(m, ticker)
        if row is None:
            continue
        if row["message_id"] in seen_ids:
            continue
        seen_ids.add(row["message_id"])
        rows.append(row)

    inserted = _insert_messages_batch(rows)
    labeled = sum(1 for r in rows if r["sentiment_label"])
    logger.info(
        "[stocktwits] %s: candidates=%d inserted=%d labeled=%d",
        ticker, len(rows), inserted, labeled,
    )
    return inserted


def fetch_all_tickers(
    tickers: Optional[Iterable[str]] = None,
    limit: int = DEFAULT_LIMIT,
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
            results[ticker] = fetch_for_ticker(ticker, limit=limit)
        except Exception as exc:
            logger.error("[stocktwits] %s failed: %s", ticker, exc)
            results[ticker] = -1
        time.sleep(INTER_TICKER_DELAY)
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    results = fetch_all_tickers()
    total = sum(v for v in results.values() if v >= 0)
    failed = [t for t, v in results.items() if v < 0]
    print(f"\n[stocktwits] Done. Total inserted: {total}")
    if failed:
        print(f"[stocktwits] Failed tickers: {failed}")
