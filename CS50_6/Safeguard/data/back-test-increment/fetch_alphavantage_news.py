"""
fetch_alphavantage_news.py
--------------------------
Fetch 3 months of news via Alpha Vantage NEWS_SENTIMENT API and import to news_store.

Free tier: 25 requests/day.
- Paginates per ticker using sliding time_from (1000 articles per page).
- Saves progress to av_progress.json so you can resume the next day.
- Appends new rows to alphavantage_news_3m.csv on each run.
- Imports directly to news_store (ON CONFLICT url DO NOTHING).

Dependencies:  pip install requests sqlalchemy psycopg2-binary python-dotenv pandas
Usage:         python fetch_alphavantage_news.py
"""

import os
import sys
import json
import time
import hashlib
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# ── Config ──────────────────────────────────────────────────────────────────
SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
ENV_PATH      = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", ".env"))
PROGRESS_PATH = os.path.join(SCRIPT_DIR, "av_progress.json")
CSV_PATH      = os.path.join(SCRIPT_DIR, "alphavantage_news_3m.csv")

load_dotenv(dotenv_path=ENV_PATH)
AV_KEY       = os.getenv("ALPHA_VANTAGE_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL_NEWS")

if not AV_KEY:
    sys.exit("ERROR: ALPHA_VANTAGE_API_KEY not found in .env")
if not DATABASE_URL:
    sys.exit("ERROR: DATABASE_URL_NEWS not found in .env")

TICKERS = [
    "JPM", "BAC", "GS", "MS", "V", "MA",
    "AAPL", "MSFT", "NVDA", "GOOGL", "META",
    "JNJ", "UNH",
    "XOM", "CVX",
    "WMT", "PG", "CAT", "BA",
    "BRK.B",   # AV uses BRK.B (dot, not dash)
]

TIME_FROM_INIT = "20260225T000000"
TIME_END       = "20260526T235959"   # use yesterday — AV rejects same-day timestamps
MAX_REQUESTS   = 23    # leave 2 in reserve for safety (free tier: 25/day)
SLEEP_BETWEEN  = 2     # seconds between requests

AV_BASE = "https://www.alphavantage.co/query"

INSERT_SQL = text("""
    INSERT INTO news_store
        (ticker, source, url, title, content, published_at, fetched_at, content_hash)
    VALUES
        (:ticker, :source, :url, :title, :content, :published_at, :fetched_at, :content_hash)
    ON CONFLICT (url) DO NOTHING
""")

TABLE_COLS = [
    "ticker", "source", "url", "title",
    "content", "published_at", "fetched_at", "content_hash",
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def av_to_iso(ts: str) -> str:
    """Convert AV YYYYMMDDTHHMMSS to 'YYYY-MM-DD HH:MM:SS'."""
    try:
        return datetime.strptime(ts, "%Y%m%dT%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ts


def iso_to_av(iso: str) -> str:
    """Convert 'YYYY-MM-DD HH:MM:SS' to YYYYMMDDTHHMMSS."""
    try:
        return datetime.strptime(iso, "%Y-%m-%d %H:%M:%S").strftime("%Y%m%dT%H%M%S")
    except Exception:
        return iso


def md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8", "replace")).hexdigest()


def fetch_page(ticker: str, time_from: str) -> dict | None:
    params = {
        "function": "NEWS_SENTIMENT",
        "tickers":  ticker,
        "time_from": time_from,
        "time_to":   TIME_END,
        "sort":      "EARLIEST",
        "limit":     1000,
        "apikey":    AV_KEY,
    }
    try:
        r = requests.get(AV_BASE, params=params, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        print(f"  [HTTP ERR] {exc}")
        return None


def extract_articles(data: dict, ticker: str, seen_urls: set) -> list[dict]:
    """Parse AV feed, filter to this ticker, skip seen URLs."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    results = []
    for item in data.get("feed", []):
        url   = (item.get("url") or "").strip()
        title = (item.get("title") or "").strip()
        if not url or not title or url in seen_urls:
            continue

        # Only include article if it mentions this ticker in ticker_sentiment
        sentiments = item.get("ticker_sentiment", [])
        if sentiments and not any(ts.get("ticker") == ticker for ts in sentiments):
            continue

        content = (item.get("summary") or "").strip() or None
        source  = (item.get("source") or "").strip()
        pub_raw = (item.get("time_published") or "")

        results.append({
            "ticker":       ticker,
            "source":       source,
            "url":          url,
            "title":        title,
            "content":      content,
            "published_at": av_to_iso(pub_raw),
            "fetched_at":   now_str,
            "content_hash": md5(title + "|" + (content or "")),
        })
        seen_urls.add(url)
    return results


def load_progress() -> dict:
    if os.path.exists(PROGRESS_PATH):
        with open(PROGRESS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_progress(progress: dict):
    with open(PROGRESS_PATH, "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2)


def import_to_db(records: list[dict]) -> tuple[int, int]:
    engine = create_engine(DATABASE_URL)
    inserted = skipped = 0
    BATCH = 200
    with engine.connect() as conn:
        for i in range(0, len(records), BATCH):
            batch = records[i:i + BATCH]
            try:
                with conn.begin():
                    result = conn.execute(INSERT_SQL, batch)
                inserted += result.rowcount
                skipped  += len(batch) - result.rowcount
            except Exception:
                for row in batch:
                    try:
                        with conn.begin():
                            r2 = conn.execute(INSERT_SQL, row)
                        inserted += r2.rowcount
                        skipped  += 1 - r2.rowcount
                    except Exception as exc2:
                        msg = str(exc2)[:80].encode("ascii", "replace").decode()
                        print(f"  [DB ERR] {row.get('url','')[:50]}: {msg}")
    return inserted, skipped


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    progress  = load_progress()
    seen_urls: set[str] = set()

    # Pre-load URLs already in CSV to avoid re-inserting on resume
    if os.path.exists(CSV_PATH):
        existing = pd.read_csv(CSV_PATH, dtype=str, usecols=["url"])
        seen_urls.update(existing["url"].dropna().str.strip().tolist())
        print(f"Pre-loaded {len(seen_urls)} URLs from existing CSV")

    req_count  = 0
    all_new: list[dict] = []

    for ticker in TICKERS:
        if req_count >= MAX_REQUESTS:
            print(f"\nRequest limit ({MAX_REQUESTS}) reached — rerun tomorrow to continue.")
            break

        state = progress.get(ticker, {})
        if state.get("done"):
            print(f"{ticker:8s}: complete (skipping)")
            continue

        time_from = state.get("next_time_from", TIME_FROM_INIT)
        print(f"\n{ticker}: fetching from {time_from} ...")

        ticker_new = []

        while True:
            if req_count >= MAX_REQUESTS:
                print(f"  Limit reached — saving resume point for {ticker}")
                progress[ticker] = {"next_time_from": time_from, "done": False}
                save_progress(progress)
                break

            data = fetch_page(ticker, time_from)
            req_count += 1

            if data is None:
                print(f"  [req {req_count}] ERROR — skipping {ticker}")
                break

            # Detect API-level errors / rate limit messages
            if "Information" in data or "Note" in data:
                msg = data.get("Information") or data.get("Note") or ""
                print(f"  [req {req_count}] API MSG: {msg[:80]}")
                progress[ticker] = {"next_time_from": time_from, "done": False}
                save_progress(progress)
                sys.exit("Hit API rate limit — rerun tomorrow.")

            articles = extract_articles(data, ticker, seen_urls)
            total_in_page = int(data.get("items", 0))
            print(f"  [req {req_count}] {ticker} from={time_from} => {len(articles)} new / {total_in_page} total")

            ticker_new.extend(articles)

            # Determine if more pages exist
            if total_in_page < 1000:
                progress[ticker] = {"done": True}
                break

            # Slide time_from: last article's published_at + 1 second
            feed = data.get("feed", [])
            if not feed:
                progress[ticker] = {"done": True}
                break

            last_pub_raw = feed[-1].get("time_published", "")
            if not last_pub_raw:
                progress[ticker] = {"done": True}
                break

            try:
                last_dt  = datetime.strptime(last_pub_raw, "%Y%m%dT%H%M%S")
                next_dt  = last_dt + timedelta(seconds=1)
                time_from = next_dt.strftime("%Y%m%dT%H%M%S")
            except Exception:
                progress[ticker] = {"done": True}
                break

            if time_from > TIME_END:
                progress[ticker] = {"done": True}
                break

            progress[ticker] = {"next_time_from": time_from, "done": False}
            save_progress(progress)
            time.sleep(SLEEP_BETWEEN)

        if ticker_new:
            all_new.extend(ticker_new)
            print(f"  {ticker}: {len(ticker_new)} new articles queued")

        save_progress(progress)
        time.sleep(SLEEP_BETWEEN)

    # ── Write CSV ─────────────────────────────────────────────────────────────
    if all_new:
        df = pd.DataFrame(all_new, columns=TABLE_COLS)
        write_header = not os.path.exists(CSV_PATH)
        df.to_csv(CSV_PATH, mode="a", header=write_header, index=False, encoding="utf-8")
        print(f"\nAppended {len(all_new)} rows -> {CSV_PATH}")

        # ── Import to DB ──────────────────────────────────────────────────────
        print("Importing to news_store ...")
        ins, skp = import_to_db(all_new)
        print(f"Inserted: {ins}")
        print(f"Skipped : {skp}  (url already in DB)")
    else:
        print("\nNo new articles this run.")

    # ── DB summary ────────────────────────────────────────────────────────────
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        db_rows = conn.execute(text("""
            SELECT ticker, COUNT(*) AS cnt
            FROM news_store
            GROUP BY ticker
            ORDER BY cnt DESC
        """)).fetchall()
    print("\nCurrent news_store counts per ticker:")
    for r in db_rows:
        print(f"  {str(r[0]):8s}: {r[1]}")

    completed = [t for t, s in progress.items() if s.get("done")]
    pending   = [t for t in TICKERS if not progress.get(t, {}).get("done")]
    print(f"\nCompleted: {completed}")
    print(f"Pending  : {pending}")
    print(f"Requests used this run: {req_count}")


if __name__ == "__main__":
    main()
