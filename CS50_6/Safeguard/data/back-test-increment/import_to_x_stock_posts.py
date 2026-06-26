"""
import_to_x_stock_posts.py
--------------------------
Read arctic_shift_reddit_3m.csv and insert rows into x_stock_posts.

Table is in DATABASE_URL_NEWS (confirmed via inspection).
- Drops extra CSV columns (subreddit, title, url).
- Computes normalized_text (required by table schema).
- Uses ON CONFLICT (post_id) DO NOTHING — safe to re-run.

Dependencies:  pip install sqlalchemy psycopg2-binary pandas python-dotenv
Usage:         python import_to_x_stock_posts.py
"""

import os
import re
import sys
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# ── Resolve paths ──────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH   = os.path.join(SCRIPT_DIR, "arctic_shift_reddit_3m.csv")
ENV_PATH   = os.path.join(SCRIPT_DIR, "..", "..", ".env")   # Safeguard/.env

# ── Load env ───────────────────────────────────────────────────────────────
load_dotenv(dotenv_path=os.path.abspath(ENV_PATH))
DATABASE_URL = os.getenv("DATABASE_URL_NEWS")   # x_stock_posts lives here
if not DATABASE_URL:
    sys.exit("ERROR: DATABASE_URL_NEWS not found in .env")

# Actual columns in x_stock_posts (verified from information_schema)
TABLE_COLS = [
    "post_id", "ticker", "author_id", "created_at",
    "raw_text", "clean_text",
    "retweet_count", "reply_count", "like_count", "quote_count",
    "collected_at", "normalized_text",
]

INSERT_SQL = text("""
    INSERT INTO x_stock_posts
        (post_id, ticker, author_id, created_at, raw_text, clean_text,
         retweet_count, reply_count, like_count, quote_count,
         collected_at, normalized_text)
    VALUES
        (:post_id, :ticker, :author_id, :created_at, :raw_text, :clean_text,
         :retweet_count, :reply_count, :like_count, :quote_count,
         :collected_at, :normalized_text)
    ON CONFLICT DO NOTHING
""")


def normalize_for_dedup(text_val: str) -> str:
    """Mirrors x_pipeline.py normalize_for_dedup logic."""
    t = re.sub(r"http\S+|www\S+", "", str(text_val or ""))
    t = re.sub(r"@\w+", "", t)
    t = re.sub(r"\$(\w+)", r"\1", t)
    t = t.encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9\s]", " ", t)
    t = re.sub(r"\b(rt|via)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def main():
    # ── Load CSV ───────────────────────────────────────────────────────────
    if not os.path.exists(CSV_PATH):
        sys.exit(f"ERROR: CSV not found at {CSV_PATH}")

    df = pd.read_csv(CSV_PATH, dtype=str)
    print(f"CSV loaded   : {len(df)} rows, {len(df.columns)} columns")

    # ── Validate core CSV columns exist (normalized_text is computed) ──────
    core_required = [c for c in TABLE_COLS if c != "normalized_text"]
    missing = [c for c in core_required if c not in df.columns]
    if missing:
        sys.exit(f"ERROR: CSV is missing required columns: {missing}")

    # ── Keep only the table columns, drop subreddit / title / url ─────────
    core_cols = [c for c in TABLE_COLS if c != "normalized_text"]
    df = df[core_cols].copy()

    # ── Type coercions ─────────────────────────────────────────────────────
    for int_col in ("retweet_count", "reply_count", "like_count", "quote_count"):
        df[int_col] = pd.to_numeric(df[int_col], errors="coerce").fillna(0).astype(int)

    # Strip whitespace from text fields
    for str_col in ("post_id", "ticker", "author_id", "raw_text", "clean_text"):
        df[str_col] = df[str_col].fillna("").str.strip()

    # Compute normalized_text (for dedup detection, mirrors x_pipeline.py)
    df["normalized_text"] = df["clean_text"].apply(normalize_for_dedup)

    # Drop rows with no post_id or ticker (shouldn't happen, safety check)
    before = len(df)
    df = df[df["post_id"].str.len() > 0]
    df = df[df["ticker"].str.len() > 0]
    if len(df) < before:
        print(f"  Dropped {before - len(df)} rows with empty post_id/ticker")

    print(f"Rows to insert: {len(df)}")
    print(f"Tickers       : {sorted(df['ticker'].unique())}")

    # ── Connect and insert ─────────────────────────────────────────────────
    engine = create_engine(DATABASE_URL)
    records = df.to_dict(orient="records")

    inserted = 0
    skipped  = 0
    errors   = 0

    print("Inserting ...")
    # Use a fresh connection per row so one failure never aborts the batch
    with engine.connect() as conn:
        for row in records:
            try:
                with conn.begin():
                    result = conn.execute(INSERT_SQL, row)
                if result.rowcount == 1:
                    inserted += 1
                else:
                    skipped += 1          # ON CONFLICT DO NOTHING
            except Exception as exc:
                errors += 1
                msg = str(exc)[:120].encode("ascii", "replace").decode()
                print(f"  [ERROR] {row.get('post_id')}: {msg}")

    # ── Summary ────────────────────────────────────────────────────────────
    print("-" * 50)
    print(f"Inserted : {inserted}")
    print(f"Skipped  : {skipped}  (post_id already exists)")
    print(f"Errors   : {errors}")
    print(f"Total    : {len(records)}")

    # ── Verify: count per ticker in DB ────────────────────────────────────
    if inserted > 0:
        print("\nDB count per ticker (all rows in x_stock_posts):")
        tickers = tuple(df["ticker"].unique())
        with engine.connect() as conn:
            rows = conn.execute(
                text(f"SELECT ticker, COUNT(*) FROM x_stock_posts WHERE ticker = ANY(:t) GROUP BY ticker ORDER BY COUNT(*) DESC"),
                {"t": list(tickers)}
            ).fetchall()
        for r in rows:
            print(f"  {r[0]:8s}: {r[1]}")


if __name__ == "__main__":
    main()
