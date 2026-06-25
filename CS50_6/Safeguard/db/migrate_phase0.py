"""
db/migrate_phase0.py — Phase 0 schema migration
================================================
Changes applied to detected_patterns:
  1. Add time_interval VARCHAR(5) NOT NULL DEFAULT '1h'
  2. Drop old 5-column unique constraint
  3. Add new 6-column unique constraint (includes time_interval)
  4. Add index on (ticker, time_interval)

Safe to run multiple times — uses IF NOT EXISTS / IF EXISTS guards.

Usage (from Safeguard/ directory):
    python -m db.migrate_phase0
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

    # ── 1. Add column (idempotent) ────────────────────────────────
    cur.execute("""
        ALTER TABLE detected_patterns
        ADD COLUMN IF NOT EXISTS time_interval VARCHAR(5) NOT NULL DEFAULT '1h'
    """)
    print("[OK] Column time_interval present (DEFAULT '1h')")

    # ── 2. Find and drop old unique constraint (5-column, no time_interval) ──
    cur.execute("""
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        WHERE t.relname = 'detected_patterns'
          AND c.contype = 'u'
    """)
    constraints = [r[0] for r in cur.fetchall()]

    for cname in constraints:
        if cname == "detected_patterns_unique_interval":
            print(f"  New constraint already exists: {cname} — skip drop")
            continue

        # Check columns in this constraint
        cur.execute("""
            SELECT a.attname
            FROM pg_constraint c
            JOIN pg_class t     ON t.oid = c.conrelid
            JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
            WHERE c.conname = %s
        """, (cname,))
        cols = {r[0] for r in cur.fetchall()}

        if "time_interval" not in cols:
            cur.execute(f'ALTER TABLE detected_patterns DROP CONSTRAINT IF EXISTS "{cname}"')
            print(f"[OK] Dropped old constraint: {cname}  (cols: {sorted(cols)})")

    # ── 3. Create new 6-column unique constraint ──────────────────
    cur.execute("""
        SELECT 1 FROM pg_constraint
        WHERE conname = 'detected_patterns_unique_interval'
    """)
    if cur.fetchone():
        print("[OK] New constraint detected_patterns_unique_interval already exists")
    else:
        cur.execute("""
            ALTER TABLE detected_patterns
            ADD CONSTRAINT detected_patterns_unique_interval
            UNIQUE (ticker, pattern_name, pattern_start_time,
                    pattern_end_time, reference_time, time_interval)
        """)
        print("[OK] Created constraint detected_patterns_unique_interval (6 columns)")

    # ── 4. Add index on (ticker, time_interval) ───────────────────
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_dp_ticker_interval
        ON detected_patterns (ticker, time_interval)
    """)
    print("[OK] Index idx_dp_ticker_interval present")

    conn.commit()
    cur.close()
    conn.close()
    print("\nPhase 0 migration complete.")


if __name__ == "__main__":
    run()
