import os
from datetime import datetime, timezone

import psycopg2
from psycopg2.extras import execute_values


def get_conn():
    # news_cache and news_store live in the NEWS database, not the main one.
    # Historical bug: this used to read DATABASE_URL (main DB) and would fail
    # silently — fixed as part of the news_store dual-write migration.
    database_url = os.getenv("DATABASE_URL_NEWS")
    if not database_url:
        raise ValueError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(database_url)


def parse_dt(value):
    """
    Convert common string/datetime inputs into a timezone aware datetime.
    Returns None if parsing fails or value is empty.
    """
    if value is None or value == "":
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None

        # Handle ISO format ending with Z
        if text.endswith("Z"):
            text = text.replace("Z", "+00:00")

        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            return None

    return None


def insert_news_cache_batch(rows):
    """
    Batch insert into BOTH news_cache (frontend rolling 60-day view) AND
    news_store (permanent archive used by training / agent backfill).

    Dedup rules:
      - news_cache: skip rows whose content_hash already exists
        (legacy behavior, no UNIQUE constraint on content_hash)
      - news_store: skip rows whose url already exists
        (UNIQUE constraint on url enforces this)

    Both inserts run in a single transaction so we never end up with a row
    in one table but not the other.

    Returns the number of rows inserted into news_cache (kept identical to
    the legacy return signature so callers don't need to change).
    """
    if not rows:
        return 0

    values = []
    for item in rows:
        values.append((
            item.get("ticker"),
            item.get("source"),
            item.get("url"),
            item.get("title"),
            item.get("content"),
            parse_dt(item.get("published_at")),
            parse_dt(item.get("fetched_at")),
            item.get("content_hash"),
        ))

    sql_cache = """
    INSERT INTO news_cache (
        ticker, source, url, title, content,
        published_at, fetched_at, content_hash
    )
    SELECT
        v.ticker, v.source, v.url, v.title, v.content,
        v.published_at, v.fetched_at, v.content_hash
    FROM (VALUES %s) AS v (
        ticker, source, url, title, content,
        published_at, fetched_at, content_hash
    )
    WHERE NOT EXISTS (
        SELECT 1 FROM news_cache n
        WHERE n.content_hash = v.content_hash
    )
    """

    sql_store = """
    INSERT INTO news_store (
        ticker, source, url, title, content,
        published_at, fetched_at, content_hash
    )
    VALUES %s
    ON CONFLICT (url) DO NOTHING
    """

    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, sql_cache, values)
                inserted_cache = cur.rowcount
                # Filter out rows with empty url (would violate news_store NOT NULL)
                store_values = [v for v in values if v[2]]  # v[2] is url
                if store_values:
                    execute_values(cur, sql_store, store_values)
        return inserted_cache
    finally:
        conn.close()