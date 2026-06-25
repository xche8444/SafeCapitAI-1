"""
import_to_news_store.py
-----------------------
Read finnhub_news_3m.csv and insert rows into news_store.

- Only unique constraint is uq_news_store_url (url).
- Uses ON CONFLICT (url) DO NOTHING — safe to re-run.
- Reads DATABASE_URL_NEWS from Safeguard/.env.

Dependencies:  pip install sqlalchemy psycopg2-binary pandas python-dotenv
Usage:         python import_to_news_store.py
"""

import os
import sys
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# ── Paths ──────────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH   = os.path.join(SCRIPT_DIR, "finnhub_news_3m.csv")
ENV_PATH   = os.path.join(SCRIPT_DIR, "..", "..", ".env")

load_dotenv(dotenv_path=os.path.abspath(ENV_PATH))
DATABASE_URL = os.getenv("DATABASE_URL_NEWS")
if not DATABASE_URL:
    sys.exit("ERROR: DATABASE_URL_NEWS not found in .env")

# Columns to insert (id is BIGSERIAL, excluded)
TABLE_COLS = [
    "ticker", "source", "url", "title",
    "content", "published_at", "fetched_at", "content_hash",
]

INSERT_SQL = text("""
    INSERT INTO news_store
        (ticker, source, url, title, content, published_at, fetched_at, content_hash)
    VALUES
        (:ticker, :source, :url, :title, :content, :published_at, :fetched_at, :content_hash)
    ON CONFLICT (url) DO NOTHING
""")


def main():
    # ── Load CSV ───────────────────────────────────────────────────────────
    if not os.path.exists(CSV_PATH):
        sys.exit(f"ERROR: CSV not found at {CSV_PATH}")

    df = pd.read_csv(CSV_PATH, dtype=str)
    print(f"CSV loaded    : {len(df)} rows")

    missing = [c for c in TABLE_COLS if c not in df.columns]
    if missing:
        sys.exit(f"ERROR: CSV missing columns: {missing}")

    df = df[TABLE_COLS].copy()

    # ── Clean ──────────────────────────────────────────────────────────────
    for col in ("ticker", "source", "url", "title"):
        df[col] = df[col].fillna("").str.strip()

    # content may be null — keep as None so DB stores NULL
    df["content"] = df["content"].where(df["content"].notna(), other=None)

    # Drop rows missing required NOT NULL fields
    before = len(df)
    df = df[(df["url"].str.len() > 0) & (df["title"].str.len() > 0) & (df["ticker"].str.len() > 0)]
    if len(df) < before:
        print(f"  Dropped {before - len(df)} rows with empty url/title/ticker")

    print(f"Rows to insert: {len(df)}")
    print(f"Tickers       : {sorted(df['ticker'].unique())}")

    # ── Insert (batch per ticker for speed) ───────────────────────────────
    engine  = create_engine(DATABASE_URL)
    records = df.to_dict(orient="records")

    inserted = 0
    skipped  = 0
    errors   = 0

    BATCH = 200
    print(f"Inserting {len(records)} rows in batches of {BATCH} ...")

    with engine.connect() as conn:
        for i in range(0, len(records), BATCH):
            batch = records[i : i + BATCH]
            try:
                with conn.begin():
                    result = conn.execute(INSERT_SQL, batch)
                inserted += result.rowcount
                skipped  += len(batch) - result.rowcount
            except Exception as exc:
                # Batch hit a conflict/error — fall back to row-by-row for this batch
                for row in batch:
                    try:
                        with conn.begin():
                            r2 = conn.execute(INSERT_SQL, row)
                        if r2.rowcount == 1:
                            inserted += 1
                        else:
                            skipped += 1
                    except Exception as exc2:
                        errors += 1
                        msg = str(exc2)[:100].encode("ascii", "replace").decode()
                        print(f"  [ERROR] {row.get('url','')[:50]}: {msg}")

    # ── Summary ────────────────────────────────────────────────────────────
    print("-" * 55)
    print(f"Inserted : {inserted}")
    print(f"Skipped  : {skipped}  (url already exists)")
    print(f"Errors   : {errors}")
    print(f"Total    : {len(records)}")

    # ── DB verification ────────────────────────────────────────────────────
    if inserted > 0:
        print("\nDB count per ticker (Finnhub rows in news_store):")
        tickers = list(df["ticker"].unique())
        with engine.connect() as conn:
            rows = conn.execute(
                text("""
                    SELECT ticker, COUNT(*) as cnt
                    FROM news_store
                    WHERE ticker = ANY(:t) AND source IN ('Yahoo','Benzinga','CNBC','SeekingAlpha','Finnhub','ChartMill','Fintel')
                    GROUP BY ticker ORDER BY cnt DESC
                """),
                {"t": tickers}
            ).fetchall()
        for r in rows:
            print(f"  {str(r[0]):8s}: {r[1]}")


if __name__ == "__main__":
    main()
