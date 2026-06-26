"""
fetch_arctic_shift.py
---------------------
Fetch last 3 months of Reddit posts for 20 stock tickers
via the Arctic Shift public API (free, no key required).

Strategy:
  For each ticker × subreddit combination, search by title using the
  primary keyword (cashtag or unambiguous ticker name).
  Subreddits: wallstreetbets, stocks, investing  (queried one by one)
  Pagination: advance `after` timestamp cursor until no more results.

Output: arctic_shift_reddit_3m.csv  (same directory as this script)

CSV columns match x_stock_posts table:
  post_id, ticker, author_id, created_at, raw_text, clean_text,
  retweet_count, reply_count, like_count, quote_count, collected_at
  + extra Reddit context: subreddit, title, url

Dependencies:  pip install requests pandas
Usage:         python fetch_arctic_shift.py
"""

import os
import re
import time
import requests
import pandas as pd
from datetime import datetime, timezone, timedelta

# ── Time window ────────────────────────────────────────────────────────────
DAYS_BACK  = 90
NOW_UTC    = datetime.now(timezone.utc)
DATE_FROM  = NOW_UTC - timedelta(days=DAYS_BACK)
TS_AFTER   = int(DATE_FROM.timestamp())
TS_BEFORE  = int(NOW_UTC.timestamp())

# ── Arctic Shift config ────────────────────────────────────────────────────
BASE_URL          = "https://arctic-shift.photon-reddit.com/api/posts/search"
SUBREDDITS        = ["wallstreetbets", "stocks", "investing"]
LIMIT_PER_REQUEST = 100   # API maximum
MAX_PAGES         = 10    # safety cap → max 1 000 posts per (ticker, subreddit)
SLEEP_SECS        = 1.0   # polite delay between requests (free public API)

# ── 20 Tickers ─────────────────────────────────────────────────────────────
# "title_kw": substring searched in post titles.
# Use the cashtag for short / ambiguous tickers (V, BA, MS, MA, PG).
# Unambiguous tickers like AAPL/NVDA are searched by name directly.
TICKERS = [
    # Financials
    {"ticker": "JPM",   "title_kw": "JPM"},
    {"ticker": "BAC",   "title_kw": "BAC"},
    {"ticker": "GS",    "title_kw": "GS"},
    {"ticker": "MS",    "title_kw": "$MS"},
    {"ticker": "V",     "title_kw": "$V"},
    {"ticker": "MA",    "title_kw": "$MA"},
    {"ticker": "BRK-B", "title_kw": "BRK"},
    # Technology
    {"ticker": "AAPL",  "title_kw": "AAPL"},
    {"ticker": "MSFT",  "title_kw": "MSFT"},
    {"ticker": "NVDA",  "title_kw": "NVDA"},
    {"ticker": "GOOGL", "title_kw": "GOOGL"},
    {"ticker": "META",  "title_kw": "META"},
    # Healthcare
    {"ticker": "JNJ",   "title_kw": "JNJ"},
    {"ticker": "UNH",   "title_kw": "UNH"},
    # Energy
    {"ticker": "XOM",   "title_kw": "XOM"},
    {"ticker": "CVX",   "title_kw": "CVX"},
    # Consumer / Industrials
    {"ticker": "WMT",   "title_kw": "WMT"},
    {"ticker": "PG",    "title_kw": "$PG"},
    {"ticker": "CAT",   "title_kw": "CAT"},
    {"ticker": "BA",    "title_kw": "$BA"},
]


# ── Text cleaning (mirrors x_pipeline.py) ─────────────────────────────────
def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"http\S+|www\S+", "", str(text))
    text = re.sub(r"@\w+", "", text)
    text = re.sub(r"#", "", text)
    text = re.sub(r"\$(\w+)", r"\1", text)         # $AAPL → AAPL
    text = text.encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# ── Fetch one (ticker, subreddit) combination ──────────────────────────────
def fetch_combination(ticker: str, title_kw: str, subreddit: str) -> list[dict]:
    collected_at = NOW_UTC.isoformat()
    rows: list[dict] = []
    after_cursor = TS_AFTER

    for page in range(MAX_PAGES):
        params = {
            "subreddit": subreddit,
            "title":     title_kw,
            "after":     after_cursor,
            "before":    TS_BEFORE,
            "limit":     LIMIT_PER_REQUEST,
            "sort":      "asc",
        }

        try:
            resp = requests.get(BASE_URL, params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            print(f"      [WARN] {ticker}/{subreddit} page {page + 1}: {exc}")
            break

        posts = payload.get("data") or []
        if not posts:
            break

        for p in posts:
            created_utc = int(p.get("created_utc") or 0)
            title       = (p.get("title") or "").strip()
            selftext    = (p.get("selftext") or "").strip()
            raw         = (title + " " + selftext).strip()

            rows.append({
                "post_id":       f"reddit_{p.get('id', '')}",
                "ticker":        ticker,
                "author_id":     p.get("author") or "",
                "created_at":    datetime.fromtimestamp(
                                     created_utc, tz=timezone.utc
                                 ).isoformat(),
                "raw_text":      raw,
                "clean_text":    clean_text(raw),
                "retweet_count": 0,
                "reply_count":   int(p.get("num_comments") or 0),
                "like_count":    int(p.get("score") or 0),
                "quote_count":   0,
                "collected_at":  collected_at,
                # Extra Reddit context (not in x_stock_posts but useful)
                "subreddit":     p.get("subreddit") or subreddit,
                "title":         title,
                "url":           p.get("url") or "",
            })

        # Pagination: advance cursor past last post's timestamp
        last_ts = int(posts[-1].get("created_utc") or TS_BEFORE)
        if len(posts) < LIMIT_PER_REQUEST or last_ts >= TS_BEFORE:
            break
        after_cursor = last_ts + 1
        time.sleep(SLEEP_SECS)

    return rows


# ── Main ───────────────────────────────────────────────────────────────────
def main():
    out_dir  = os.path.dirname(os.path.abspath(__file__))
    out_path = os.path.join(out_dir, "arctic_shift_reddit_3m.csv")

    print("=" * 65)
    print("Arctic Shift Reddit Fetcher")
    print(f"  Period     : {DATE_FROM.date()} to {NOW_UTC.date()}  ({DAYS_BACK} days)")
    print(f"  Subreddits : {', '.join(SUBREDDITS)}")
    print(f"  Tickers    : {len(TICKERS)}")
    print(f"  Output     : {out_path}")
    print("=" * 65)

    all_rows: list[dict] = []
    seen_post_ids: set[str] = set()

    for info in TICKERS:
        ticker   = info["ticker"]
        title_kw = info["title_kw"]
        ticker_total = 0

        for sub in SUBREDDITS:
            rows = fetch_combination(ticker, title_kw, sub)

            # Deduplicate across subreddits
            new_rows = [r for r in rows if r["post_id"] not in seen_post_ids]
            for r in new_rows:
                seen_post_ids.add(r["post_id"])

            all_rows.extend(new_rows)
            ticker_total += len(new_rows)
            print(f"  [{ticker:6s}] r/{sub:<16s} : {len(new_rows):3d} posts")
            time.sleep(SLEEP_SECS)

        print(f"  [{ticker:6s}] subtotal: {ticker_total} posts")

    print("=" * 65)

    if not all_rows:
        print("No data fetched – check network or API availability.")
        return

    df = pd.DataFrame(all_rows)
    df = df.sort_values("created_at", ascending=False).reset_index(drop=True)
    df.to_csv(out_path, index=False, encoding="utf-8-sig")

    print(f"Total rows saved : {len(df)}")
    print(f"File             : {out_path}")
    print("\nPer-ticker post count:")
    summary = df.groupby("ticker")["post_id"].count().sort_values(ascending=False)
    print(summary.to_string())


if __name__ == "__main__":
    main()
