"""
fetch_finnhub_news.py
---------------------
Fetch last 3 months of financial news for 20 stock tickers
via Finnhub company-news API (free tier, key already in .env).

Finnhub endpoint:
  GET /api/v1/company-news?symbol={ticker}&from={from}&to={to}&token={key}
  Returns all articles in the date range in one call (no pagination needed).
  Free tier: 60 calls/min — 20 tickers is well within limits.

Finnhub field → CSV column mapping:
  headline  → title
  summary   → content
  source    → source
  url       → url
  datetime  → published_at  (Unix ts → ISO 8601)
  (query)   → ticker
  md5(title+content) → content_hash

Output: finnhub_news_3m.csv  (same directory as this script)

CSV columns match news_cache / news_store table schema:
  ticker, source, url, title, content, published_at, fetched_at, content_hash

Dependencies:  pip install requests pandas python-dotenv
Usage:         python fetch_finnhub_news.py
"""

import os
import sys
import hashlib
import time
import requests
import pandas as pd
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

# ── Config ─────────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH   = os.path.join(SCRIPT_DIR, "..", "..", ".env")
load_dotenv(dotenv_path=os.path.abspath(ENV_PATH))

FINNHUB_KEY = os.getenv("FINNHUB_API_KEY")
if not FINNHUB_KEY:
    sys.exit("ERROR: FINNHUB_API_KEY not found in .env")

BASE_URL   = "https://finnhub.io/api/v1/company-news"
DAYS_BACK  = 90
NOW_UTC    = datetime.now(timezone.utc)
DATE_FROM  = (NOW_UTC - timedelta(days=DAYS_BACK)).strftime("%Y-%m-%d")
DATE_TO    = NOW_UTC.strftime("%Y-%m-%d")
SLEEP_SECS = 1.0   # polite — free tier is 60/min, 20 calls is fine

# ── 20 Tickers ─────────────────────────────────────────────────────────────
TICKERS = [
    "JPM", "BAC", "GS", "MS", "V", "MA", "BRK-B",
    "AAPL", "MSFT", "NVDA", "GOOGL", "META",
    "JNJ", "UNH",
    "XOM", "CVX",
    "WMT", "PG", "CAT", "BA",
]


# ── Helpers ─────────────────────────────────────────────────────────────────
def content_hash(title: str, content: str) -> str:
    raw = (title or "") + "|" + (content or "")
    return hashlib.md5(raw.encode("utf-8", errors="replace")).hexdigest()


def fetch_ticker(ticker: str) -> list[dict]:
    params = {
        "symbol": ticker,
        "from":   DATE_FROM,
        "to":     DATE_TO,
        "token":  FINNHUB_KEY,
    }
    try:
        resp = requests.get(BASE_URL, params=params, timeout=20)
        resp.raise_for_status()
        articles = resp.json()
        if not isinstance(articles, list):
            print(f"  [{ticker}] Unexpected response: {articles}")
            return []
        return articles
    except Exception as exc:
        print(f"  [{ticker}] ERROR: {exc}")
        return []


# ── Main ────────────────────────────────────────────────────────────────────
def main():
    out_path    = os.path.join(SCRIPT_DIR, "finnhub_news_3m.csv")
    fetched_at  = NOW_UTC.isoformat()

    print("=" * 65)
    print("Finnhub News Fetcher")
    print(f"  Period     : {DATE_FROM} to {DATE_TO}  ({DAYS_BACK} days)")
    print(f"  Tickers    : {len(TICKERS)}")
    print(f"  Output     : {out_path}")
    print("=" * 65)

    all_rows: list[dict] = []
    seen_urls: set[str] = set()

    for ticker in TICKERS:
        articles = fetch_ticker(ticker)
        new_rows = []

        for a in articles:
            url   = (a.get("url") or "").strip()
            title = (a.get("headline") or "").strip()

            if not url or not title:
                continue
            if url in seen_urls:        # cross-ticker dedup (same article filed under multiple tickers)
                continue
            seen_urls.add(url)

            dt_unix  = a.get("datetime") or 0
            pub_at   = datetime.fromtimestamp(int(dt_unix), tz=timezone.utc).isoformat()
            content  = (a.get("summary") or "").strip()
            source   = (a.get("source") or "").strip()
            chash    = content_hash(title, content)

            new_rows.append({
                "ticker":       ticker,
                "source":       source,
                "url":          url,
                "title":        title,
                "content":      content,
                "published_at": pub_at,
                "fetched_at":   fetched_at,
                "content_hash": chash,
            })

        all_rows.extend(new_rows)
        print(f"  [{ticker:6s}] {len(articles):4d} raw  ->  {len(new_rows):4d} kept")
        time.sleep(SLEEP_SECS)

    print("=" * 65)

    if not all_rows:
        print("No articles fetched.")
        return

    df = pd.DataFrame(all_rows)
    df = df.sort_values("published_at", ascending=False).reset_index(drop=True)

    # Drop rows with empty title or url (shouldn't occur, safety net)
    df = df[(df["url"].str.len() > 0) & (df["title"].str.len() > 0)]

    df.to_csv(out_path, index=False, encoding="utf-8-sig")

    print(f"Total articles saved : {len(df)}")
    print(f"File                 : {out_path}")
    print(f"\nPer-ticker article count:")
    summary = df.groupby("ticker")["url"].count().sort_values(ascending=False)
    print(summary.to_string())

    print(f"\nTop sources:")
    print(df["source"].value_counts().head(10).to_string())

    print(f"\nDate range in data:")
    print(f"  earliest: {df['published_at'].min()[:10]}")
    print(f"  latest  : {df['published_at'].max()[:10]}")


if __name__ == "__main__":
    main()
