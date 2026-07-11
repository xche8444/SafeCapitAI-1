"""Schema migration for multi-timeframe trend dependencies.

Safe to run multiple times.

Usage:
    cd CS50_6/Safeguard
    python -m db.migrate_multitimeframe_trend_dependencies
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from db.connection import get_connection


def run() -> None:
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS assets (
                ticker TEXT PRIMARY KEY,
                company_name TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS market_data (
                id BIGSERIAL PRIMARY KEY,
                ticker TEXT NOT NULL REFERENCES assets(ticker) ON DELETE CASCADE,
                timestamp TIMESTAMPTZ NOT NULL,
                open_price DOUBLE PRECISION,
                high_price DOUBLE PRECISION,
                low_price DOUBLE PRECISION,
                close_price DOUBLE PRECISION,
                volume BIGINT,
                time_interval VARCHAR(8) NOT NULL DEFAULT '1h',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (ticker, timestamp, time_interval)
            )
            """
        )

        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_market_data_ticker_interval_time
            ON market_data (ticker, time_interval, timestamp DESC)
            """
        )

        cur.execute(
            """
            ALTER TABLE detected_patterns
              ADD COLUMN IF NOT EXISTS base_score FLOAT,
              ADD COLUMN IF NOT EXISTS model_confidence FLOAT,
              ADD COLUMN IF NOT EXISTS boost_model VARCHAR(50)
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS pattern_context_last5 (
                id BIGSERIAL PRIMARY KEY,
                ticker TEXT NOT NULL,
                context_window_end_time TIMESTAMPTZ,
                window_start_time TIMESTAMPTZ,
                window_end_time TIMESTAMPTZ,
                pattern_1 TEXT,
                pattern_2 TEXT,
                pattern_3 TEXT,
                pattern_4 TEXT,
                pattern_5 TEXT,
                direction_1 TEXT,
                direction_2 TEXT,
                direction_3 TEXT,
                direction_4 TEXT,
                direction_5 TEXT,
                context_1 TEXT,
                context_2 TEXT,
                context_3 TEXT,
                context_4 TEXT,
                context_5 TEXT,
                overall_technical_context TEXT,
                explanation_text TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )

        cur.execute(
            """
            ALTER TABLE pattern_context_last5
              ADD COLUMN IF NOT EXISTS context_window_end_time TIMESTAMPTZ,
              ADD COLUMN IF NOT EXISTS window_start_time TIMESTAMPTZ,
              ADD COLUMN IF NOT EXISTS window_end_time TIMESTAMPTZ,
              ADD COLUMN IF NOT EXISTS pattern_1 TEXT,
              ADD COLUMN IF NOT EXISTS pattern_2 TEXT,
              ADD COLUMN IF NOT EXISTS pattern_3 TEXT,
              ADD COLUMN IF NOT EXISTS pattern_4 TEXT,
              ADD COLUMN IF NOT EXISTS pattern_5 TEXT,
              ADD COLUMN IF NOT EXISTS direction_1 TEXT,
              ADD COLUMN IF NOT EXISTS direction_2 TEXT,
              ADD COLUMN IF NOT EXISTS direction_3 TEXT,
              ADD COLUMN IF NOT EXISTS direction_4 TEXT,
              ADD COLUMN IF NOT EXISTS direction_5 TEXT,
              ADD COLUMN IF NOT EXISTS context_1 TEXT,
              ADD COLUMN IF NOT EXISTS context_2 TEXT,
              ADD COLUMN IF NOT EXISTS context_3 TEXT,
              ADD COLUMN IF NOT EXISTS context_4 TEXT,
              ADD COLUMN IF NOT EXISTS context_5 TEXT,
              ADD COLUMN IF NOT EXISTS overall_technical_context TEXT,
              ADD COLUMN IF NOT EXISTS explanation_text TEXT
            """
        )

        cur.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS pattern_context_last5_unique_window
            ON pattern_context_last5 (
                ticker,
                context_window_end_time,
                window_start_time,
                window_end_time
            )
            """
        )

        conn.commit()
        print("Multi-timeframe trend dependency migration complete.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    run()