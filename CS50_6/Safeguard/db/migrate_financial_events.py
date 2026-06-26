"""
db/migrate_financial_events.py
==============================
Creates tables for dynamic financial events (earnings + economic).

Safe to run multiple times — uses CREATE TABLE IF NOT EXISTS and guarded indexes.

Usage (from Safeguard/ directory):
    python -m db.migrate_financial_events
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from db.connection import get_connection  # noqa: E402


def run() -> None:
    conn = get_connection()
    cur = conn.cursor()

    # ── Earnings events ────────────────────────────────────────────
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS earnings_events (
          id            BIGSERIAL PRIMARY KEY,
          symbol        VARCHAR(16) NOT NULL,
          company_name  TEXT NOT NULL,
          report_date   DATE NOT NULL,
          eps_estimate  DOUBLE PRECISION,
          eps_actual    DOUBLE PRECISION,
          currency      VARCHAR(8),
          source        VARCHAR(64),
          created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_earnings_symbol_report_date
        ON earnings_events (symbol, report_date);
        """
    )

    # ── Economic events ────────────────────────────────────────────
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS economic_events (
          id             BIGSERIAL PRIMARY KEY,
          title          TEXT NOT NULL,
          country        TEXT NOT NULL,
          event_date     DATE NOT NULL,
          importance     VARCHAR(16) NOT NULL,
          previous_value DOUBLE PRECISION,
          forecast_value DOUBLE PRECISION,
          actual_value   DOUBLE PRECISION,
          source         VARCHAR(64),
          created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_economic_event_date
        ON economic_events (event_date);
        """
    )

    conn.commit()
    cur.close()
    conn.close()
    print("[OK] Financial events tables are ready.")


if __name__ == "__main__":
    run()

