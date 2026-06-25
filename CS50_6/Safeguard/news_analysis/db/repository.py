from .connection import get_news_connection


# =========================
# 1. Insert news (dual-write: news_cache for frontend + news_store for training)
# =========================
def insert_news_cache(ticker, source, url, title, content, published_at, content_hash):
    """Insert one article into BOTH news_cache and news_store.

    news_cache is the rolling-60-day view used by the frontend
    (auto-cleaned by news_scheduler). news_store is the permanent archive
    used by training and agent backfill. Both share the same row content;
    only the retention policy differs.

    Returns the news_cache row id (or None on conflict) — caller signature
    unchanged from the original cache-only version.
    """
    conn = get_news_connection()
    cur = conn.cursor()

    # 1) news_cache (frontend, rolling 60-day)
    cur.execute(
        """
        INSERT INTO news_cache (ticker, source, url, title, content, published_at, content_hash)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (url) DO NOTHING
        RETURNING id;
        """,
        (ticker, source, url, title, content, published_at, content_hash),
    )
    result = cur.fetchone()

    # 2) news_store (permanent archive)
    cur.execute(
        """
        INSERT INTO news_store (ticker, source, url, title, content, published_at, content_hash)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (url) DO NOTHING;
        """,
        (ticker, source, url, title, content, published_at, content_hash),
    )

    conn.commit()
    cur.close()
    conn.close()

    return result[0] if result else None


# =========================
# 2. Get news for a ticker
# =========================
def get_news_by_ticker(ticker, limit=10):
    conn = get_news_connection()
    cur = conn.cursor()

    query = """
    SELECT id, title, content, published_at
    FROM news_cache
    WHERE ticker = %s
    ORDER BY published_at DESC
    LIMIT %s;
    """

    cur.execute(query, (ticker, limit))
    rows = cur.fetchall()

    cur.close()
    conn.close()

    return rows


# =========================
# 3. Insert sentiment analysis results
# =========================
def insert_news_score(cache_id, model_name, label, pos, neg, neu):
    conn = get_news_connection()
    cur = conn.cursor()

    query = """
    INSERT INTO news_scores (cache_id, model_name, label, score_pos, score_neg, score_neu)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT (cache_id, model_name)
    DO UPDATE SET
        label = EXCLUDED.label,
        score_pos = EXCLUDED.score_pos,
        score_neg = EXCLUDED.score_neg,
        score_neu = EXCLUDED.score_neu;
    """

    cur.execute(query, (cache_id, model_name, label, pos, neg, neu))

    conn.commit()
    cur.close()
    conn.close()


# =========================
# 4. Insert aggregated result
# =========================
def insert_news_aggregate(ticker, total_score, verdict, article_count, summary):
    conn = get_news_connection()
    cur = conn.cursor()

    query = """
    INSERT INTO news_aggregate (ticker, total_score, verdict, article_count, summary_text)
    VALUES (%s, %s, %s, %s, %s);
    """

    cur.execute(query, (ticker, total_score, verdict, article_count, summary))

    conn.commit()
    cur.close()
    conn.close()


# =========================
# 5. Get the latest aggregated result
# =========================
def get_latest_aggregate(ticker):
    conn = get_news_connection()
    cur = conn.cursor()

    query = """
    SELECT total_score, verdict, article_count, summary_text
    FROM news_aggregate
    WHERE ticker = %s
    ORDER BY snapshot_time DESC
    LIMIT 1;
    """

    cur.execute(query, (ticker,))
    result = cur.fetchone()

    cur.close()
    conn.close()

    return result