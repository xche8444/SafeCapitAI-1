"""
db/writer.py — Database write layer
Responsibility: write-only, no business logic
"""
from psycopg2.extras import execute_values
from db.connection import get_connection


_TICKER_NAMES = {
    "JPM": "JPMorgan Chase", "BAC": "Bank of America", "GS": "Goldman Sachs",
    "MS": "Morgan Stanley", "V": "Visa Inc.", "MA": "Mastercard Inc.",
    "BRK-B": "Berkshire Hathaway B", "AAPL": "Apple Inc.", "MSFT": "Microsoft Corp.",
    "GOOGL": "Alphabet Inc.", "NVDA": "NVIDIA Corp.", "META": "Meta Platforms",
    "JNJ": "Johnson & Johnson", "UNH": "UnitedHealth Group",
    "XOM": "Exxon Mobil", "CVX": "Chevron Corp.",
    "WMT": "Walmart Inc.", "PG": "Procter & Gamble", "CAT": "Caterpillar Inc.", "BA": "Boeing Co.",
}


def upsert_market_data(ticker: str, df, interval: str = "1h") -> int:
    """
    Bulk-write an OHLCV DataFrame fetched from yfinance into the market_data table.
    Uses execute_values (single SQL call) instead of row-by-row INSERTs for much higher write throughput.
    Duplicate (ticker, timestamp, time_interval) rows are silently skipped.
    """
    if df.empty:
        return 0

    rows = [
        (
            ticker,
            row["timestamp"],
            float(row["Open"]),
            float(row["High"]),
            float(row["Low"]),
            float(row["Close"]),
            int(row["Volume"]) if row["Volume"] and row["Volume"] == row["Volume"] else None,
            interval,
        )
        for _, row in df.iterrows()
    ]

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO assets (ticker, company_name) VALUES (%s, %s) ON CONFLICT (ticker) DO NOTHING",
            (ticker, _TICKER_NAMES.get(ticker, ticker)),
        )

        execute_values(
            cur,
            """
            INSERT INTO market_data
                (ticker, timestamp, open_price, high_price, low_price,
                 close_price, volume, time_interval)
            VALUES %s
            ON CONFLICT (ticker, timestamp, time_interval) DO UPDATE SET
                open_price  = EXCLUDED.open_price,
                high_price  = EXCLUDED.high_price,
                low_price   = EXCLUDED.low_price,
                close_price = EXCLUDED.close_price,
                volume      = EXCLUDED.volume
            """,
            rows,
            page_size=500,
        )

        # execute_values does not provide an exact inserted count (rowcount=0 for the whole batch on DO NOTHING)
        # Use affected row count as an approximation: actual inserts = total rows minus already-existing rows
        inserted = cur.rowcount if cur.rowcount >= 0 else len(rows)

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return inserted


def insert_detected_pattern(pattern: dict, conn=None, cur=None, auto_commit: bool = True) -> bool:
    """
    Write a single pattern detection result.
    On duplicate five-tuple, use DO UPDATE to refresh mutable fields (score, trend, etc.).

    Required fields in pattern:
        ticker, pattern_name, pattern_family, direction,
        pattern_start_time, pattern_end_time,
        duration_bars, duration_hours,
        reference_time, context_label
    Optional: score, quality_note, trend_before, trend_after,
              base_score, model_confidence, boost_model
    """
    own_connection = conn is None
    connection = conn or get_connection()
    cursor = cur or connection.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO detected_patterns
                (ticker, pattern_name, pattern_family, direction,
                 pattern_start_time, pattern_end_time,
                 duration_bars, duration_hours,
                 reference_time, context_label,
                 score, quality_note,
                 trend_before, trend_after,
                 base_score, model_confidence, boost_model,
                 time_interval)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (ticker, pattern_name, pattern_start_time,
                         pattern_end_time, reference_time, time_interval)
            DO UPDATE SET
                trend_before      = EXCLUDED.trend_before,
                trend_after       = EXCLUDED.trend_after,
                score             = EXCLUDED.score,
                quality_note      = EXCLUDED.quality_note,
                context_label     = EXCLUDED.context_label,
                duration_bars     = EXCLUDED.duration_bars,
                duration_hours    = EXCLUDED.duration_hours,
                base_score        = EXCLUDED.base_score,
                model_confidence  = EXCLUDED.model_confidence,
                boost_model       = EXCLUDED.boost_model
            """,
            (
                pattern["ticker"],
                pattern["pattern_name"],
                pattern["pattern_family"],
                pattern["direction"],
                pattern["pattern_start_time"],
                pattern["pattern_end_time"],
                pattern["duration_bars"],
                pattern["duration_hours"],
                pattern["reference_time"],
                pattern["context_label"],
                pattern.get("score"),
                pattern.get("quality_note"),
                pattern.get("trend_before"),
                pattern.get("trend_after"),
                pattern.get("base_score"),
                pattern.get("model_confidence"),
                pattern.get("boost_model"),
                pattern.get("time_interval", "1h"),
            ),
        )

        success = cursor.rowcount > 0

        if own_connection and auto_commit:
            connection.commit()

        return success

    except Exception:
        if own_connection:
            connection.rollback()
        raise
    finally:
        if cur is None:
            cursor.close()
        if own_connection:
            connection.close()


def insert_detected_patterns(patterns: list[dict]) -> int:
    """Bulk-write multiple pattern detection results in a single connection."""
    if not patterns:
        return 0

    query = """
        INSERT INTO detected_patterns
            (ticker, pattern_name, pattern_family, direction,
             pattern_start_time, pattern_end_time,
             duration_bars, duration_hours,
             reference_time, context_label,
             score, quality_note,
             trend_before, trend_after,
             base_score, model_confidence, boost_model,
             time_interval)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (ticker, pattern_name, pattern_start_time,
                     pattern_end_time, reference_time, time_interval)
        DO UPDATE SET
            trend_before      = COALESCE(detected_patterns.trend_before,     EXCLUDED.trend_before),
            trend_after       = COALESCE(detected_patterns.trend_after,      EXCLUDED.trend_after),
            score             = COALESCE(detected_patterns.score,            EXCLUDED.score),
            quality_note      = COALESCE(detected_patterns.quality_note,     EXCLUDED.quality_note),
            context_label     = COALESCE(detected_patterns.context_label,    EXCLUDED.context_label),
            duration_bars     = COALESCE(detected_patterns.duration_bars,    EXCLUDED.duration_bars),
            duration_hours    = COALESCE(detected_patterns.duration_hours,   EXCLUDED.duration_hours),
            base_score        = COALESCE(detected_patterns.base_score,       EXCLUDED.base_score),
            model_confidence  = COALESCE(detected_patterns.model_confidence, EXCLUDED.model_confidence),
            boost_model       = COALESCE(detected_patterns.boost_model,      EXCLUDED.boost_model)
        """

    params = [
        (
            p["ticker"],
            p["pattern_name"],
            p["pattern_family"],
            p["direction"],
            p["pattern_start_time"],
            p["pattern_end_time"],
            p["duration_bars"],
            p["duration_hours"],
            p["reference_time"],
            p["context_label"],
            p.get("score"),
            p.get("quality_note"),
            p.get("trend_before"),
            p.get("trend_after"),
            p.get("base_score"),
            p.get("model_confidence"),
            p.get("boost_model"),
            p.get("time_interval", "1h"),
        )
        for p in patterns
    ]

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.executemany(query, params)
        conn.commit()
        return len(patterns)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
