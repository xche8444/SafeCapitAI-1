import os
import re
from datetime import datetime, timezone

import tweepy
from dotenv import load_dotenv
from sqlalchemy import create_engine, text


# =========================
# 1. Load config
# =========================
load_dotenv()

X_BEARER_TOKEN = os.getenv("X_BEARER_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")

if not X_BEARER_TOKEN:
    raise ValueError("X_BEARER_TOKEN is missing in inv file")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing in inv file")


# =========================
# 2. Database config
# =========================
TABLE_NAME = "x_stock_posts"

engine = create_engine(DATABASE_URL)


# =========================
# 3. X API client
# =========================
client = tweepy.Client(
    bearer_token=X_BEARER_TOKEN,
    wait_on_rate_limit=True
)


# =========================
# 4. Company list
# Replace or edit these 20 companies
# =========================
COMPANIES = [
    {
        "ticker": "JPM",
        "company": "JPMorgan Chase & Co.",
        "cashtag": "$JPM",
        "keywords": ["jpmorgan chase stock", "jpmorgan chase earnings", "jpm stock", "jpm earnings", "jpmorgan chase"],
        "exclude": ["conference", "healthcare conference", "sponsored", "hosted", "comic", "download", "torrent"]
    },
    {
        "ticker": "BAC",
        "company": "Bank of America Corporation",
        "cashtag": "$BAC",
        "keywords": ["bank of america stock", "bank of america earnings", "bac stock", "bac earnings", "bank of america"],
        "exclude": ["stadium", "center", "event", "conference"]
    },
    {
        "ticker": "GS",
        "company": "The Goldman Sachs Group, Inc.",
        "cashtag": "$GS",
        "keywords": ["goldman sachs stock", "goldman sachs earnings", "gs stock", "gs earnings", "goldman sachs"],
        "exclude": ["conference", "sponsored", "hosted"]
    },
    {
        "ticker": "MS",
        "company": "Morgan Stanley",
        "cashtag": "$MS",
        "keywords": ["morgan stanley stock", "morgan stanley earnings", "ms stock", "ms earnings", "morgan stanley"],
        "exclude": ["multiple sclerosis", "ms disease", "microsoft", "ms word"]
    },
    {
        "ticker": "V",
        "company": "Visa Inc.",
        "cashtag": "$V",
        "keywords": ["visa stock", "visa earnings", "visa shares", "visa inc stock"],
        "exclude": ["travel visa", "student visa", "work visa", "immigration visa", "visa application", "visa requirements"]
    },
    {
        "ticker": "MA",
        "company": "Mastercard Incorporated",
        "cashtag": "$MA",
        "keywords": ["mastercard stock", "mastercard earnings", "mastercard shares", "mastercard incorporated"],
        "exclude": ["gift card", "prepaid card", "master card game"]
    },
    {
        "ticker": "BRK-B",
        "company": "Berkshire Hathaway Inc.",
        "cashtag": "$BRK-B",
        "keywords": ["berkshire hathaway stock", "berkshire hathaway earnings", "brk.b stock", "brk-b stock", "berkshire hathaway"],
        "exclude": ["berkshire county", "hathaway movie"]
    },
    {
        "ticker": "AAPL",
        "company": "Apple Inc.",
        "cashtag": "$AAPL",
        "keywords": ["apple stock", "apple earnings", "aapl stock", "aapl earnings", "apple inc"],
        "exclude": ["apple fruit", "apple pie", "apple recipe", "apple cider"]
    },
    {
        "ticker": "MSFT",
        "company": "Microsoft Corporation",
        "cashtag": "$MSFT",
        "keywords": ["microsoft stock", "microsoft earnings", "msft stock", "msft earnings", "microsoft corporation"],
        "exclude": ["support", "tutorial", "windows error"]
    },
    {
        "ticker": "GOOGL",
        "company": "Alphabet Inc.",
        "cashtag": "$GOOGL",
        "keywords": ["alphabet stock", "alphabet earnings", "google stock", "googl stock", "googl earnings", "alphabet inc"],
        "exclude": ["alphabet letters", "google search tips", "google maps directions"]
    },
    {
        "ticker": "NVDA",
        "company": "NVIDIA Corporation",
        "cashtag": "$NVDA",
        "keywords": ["nvidia stock", "nvidia earnings", "nvda stock", "nvda earnings", "nvidia corporation"],
        "exclude": ["driver download", "graphics driver", "gaming settings"]
    },
    {
        "ticker": "META",
        "company": "Meta Platforms, Inc.",
        "cashtag": "$META",
        "keywords": ["meta stock", "meta earnings", "meta platforms stock", "meta platforms earnings"],
        "exclude": ["metadata", "meta analysis"]
    },
    {
        "ticker": "JNJ",
        "company": "Johnson & Johnson",
        "cashtag": "$JNJ",
        "keywords": ["johnson & johnson stock", "johnson & johnson earnings", "jnj stock", "jnj earnings"],
        "exclude": ["baby product", "baby powder"]
    },
    {
        "ticker": "UNH",
        "company": "UnitedHealth Group Incorporated",
        "cashtag": "$UNH",
        "keywords": ["unitedhealth stock", "unitedhealth earnings", "unh stock", "unh earnings", "unitedhealth group"],
        "exclude": ["charity", "health insurance tips"]
    },
    {
        "ticker": "XOM",
        "company": "Exxon Mobil Corporation",
        "cashtag": "$XOM",
        "keywords": ["exxon mobil stock", "exxonmobil stock", "xom stock", "xom earnings", "exxon mobil"],
        "exclude": ["gas station near me", "fuel prices near me"]
    },
    {
        "ticker": "CVX",
        "company": "Chevron Corporation",
        "cashtag": "$CVX",
        "keywords": ["chevron stock", "chevron earnings", "cvx stock", "cvx earnings", "chevron corporation"],
        "exclude": ["chevron pattern", "chevron design", "chevron print"]
    },
    {
        "ticker": "WMT",
        "company": "Walmart Inc.",
        "cashtag": "$WMT",
        "keywords": ["walmart stock", "walmart earnings", "wmt stock", "wmt earnings", "walmart inc"],
        "exclude": ["store hours", "coupon", "near me"]
    },
    {
        "ticker": "PG",
        "company": "The Procter & Gamble Company",
        "cashtag": "$PG",
        "keywords": ["procter & gamble stock", "procter & gamble earnings", "p&g stock", "pg stock", "pg earnings"],
        "exclude": ["parental guidance", "pg rating", "movie rating"]
    },
    {
        "ticker": "CAT",
        "company": "Caterpillar Inc.",
        "cashtag": "$CAT",
        "keywords": ["caterpillar stock", "caterpillar earnings", "cat stock", "cat earnings", "caterpillar inc"],
        "exclude": ["cat animal", "cat food", "cat rescue", "cat video", "caterpillar insect"]
    },
    {
        "ticker": "BA",
        "company": "The Boeing Company",
        "cashtag": "$BA",
        "keywords": ["boeing stock", "boeing earnings", "ba stock", "ba earnings", "the boeing company"],
        "exclude": ["bachelor of arts", "buenos aires", "ba degree"]
    },
]


# =========================
# 5. Text cleaning
# =========================
def clean_text(text: str) -> str:
    """
    Clean text for sentiment analysis.
    Keep meaningful financial words.
    Remove URLs, mentions, emojis, and noisy symbols.
    """
    if text is None:
        return ""

    text = str(text)

    text = re.sub(r"http\S+|www\S+", "", text)
    text = re.sub(r"@\w+", "", text)
    text = re.sub(r"#", "", text)

    # Convert cashtag $AAPL to AAPL
    text = re.sub(r"\$(\w+)", r"\1", text)

    # Remove emojis and non ASCII characters
    text = text.encode("ascii", "ignore").decode()

    # Remove special symbols but keep letters, numbers, and spaces
    text = re.sub(r"[^A-Za-z0-9\s]", " ", text)

    # Normalize spaces
    text = re.sub(r"\s+", " ", text).strip()

    return text


def normalize_for_dedup(text: str) -> str:
    """
    Normalize text for duplicate detection.
    This version is stricter than clean_text.
    """
    cleaned = clean_text(text).lower()

    # Remove very common spam words that create small variations
    cleaned = re.sub(r"\b(rt|via)\b", " ", cleaned)

    # Normalize spaces again
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    return cleaned

# =========================
# 6. Strict relevance filtering
# =========================
FINANCE_TERMS = [
    "stock", "stocks", "share", "shares", "market", "price",
    "buy", "sell", "hold", "bullish", "bearish",
    "earnings", "revenue", "profit", "loss",
    "invest", "investing", "investor", "trading",
    "nasdaq", "nyse", "option", "options",
    "forecast", "guidance", "quarter", "q1", "q2", "q3", "q4",
    "analyst", "upgrade", "downgrade", "target", "dividend"
]


SPAM_TERMS = [
    "free", "giveaway", "click here", "follow me", "join discord",
    "telegram", "whatsapp", "pump", "signals", "crypto giveaway",
    "win", "prize", "download", "torrent"
]


def contains_exact_cashtag(text_value: str, ticker: str) -> bool:
    pattern = rf"\${re.escape(ticker)}\b"
    return re.search(pattern, text_value, flags=re.IGNORECASE) is not None


def is_relevant_post(raw_text: str, company_info: dict) -> bool:
    if not raw_text:
        return False

    text_lower = raw_text.lower()
    cleaned_lower = clean_text(raw_text).lower()
    ticker = company_info["ticker"]

    has_cashtag = contains_exact_cashtag(raw_text, ticker)

    has_keyword = any(
        keyword.lower() in text_lower
        for keyword in company_info.get("keywords", [])
    )

    has_finance_term = any(
        term in cleaned_lower.split() or term in text_lower
        for term in FINANCE_TERMS
    )

    has_excluded = any(
        bad.lower() in text_lower
        for bad in company_info.get("exclude", [])
    )

    has_spam = any(
        spam.lower() in text_lower
        for spam in SPAM_TERMS
    )

    if has_excluded or has_spam:
        return False

    # Too short text is usually useless for sentiment analysis
    if len(cleaned_lower.split()) < 5:
        return False

    # Rule 1: exact cashtag plus finance context
    if has_cashtag and has_finance_term:
        return True

    # Rule 2: company keyword plus finance context
    if has_keyword and has_finance_term:
        return True

    return False


# =========================
# 7. Build strict X query
# =========================
def build_query(company_info: dict) -> str:
    ticker = company_info["ticker"]
    cashtag = company_info["cashtag"]
    company = company_info["company"]

    query = f'''
    ({cashtag} OR ("{company}" (stock OR stocks OR shares OR earnings OR investor OR investors OR market OR price OR NASDAQ OR NYSE)))
    lang:en
    -is:retweet
    -is:reply
    '''

    return " ".join(query.split())


# =========================
# 8. Check existing post ids and texts
# =========================
def get_existing_post_ids() -> set:
    sql = text(f"SELECT post_id FROM {TABLE_NAME}")

    try:
        with engine.connect() as conn:
            rows = conn.execute(sql).fetchall()
        return {str(row[0]) for row in rows}
    except Exception:
        return set()


def get_existing_normalized_texts() -> set:
    sql = text(f"SELECT clean_text FROM {TABLE_NAME} WHERE clean_text IS NOT NULL")

    try:
        with engine.connect() as conn:
            rows = conn.execute(sql).fetchall()

        return {
            normalize_for_dedup(row[0])
            for row in rows
            if row[0]
        }
    except Exception:
        return set()


# =========================
# 9. Insert row
# Adjust column names if your table is different
# =========================
def insert_post(row):
    sql = text(f"""
        INSERT INTO x_stock_posts (
            post_id,
            ticker,
            author_id,
            created_at,
            raw_text,
            clean_text,
            retweet_count,
            reply_count,
            like_count,
            quote_count,
            collected_at
        )
        VALUES (
            :post_id,
            :ticker,
            :author_id,
            :created_at,
            :raw_text,
            :clean_text,
            :retweet_count,
            :reply_count,
            :like_count,
            :quote_count,
            :collected_at
        )
        ON CONFLICT (post_id) DO NOTHING
    """)

    with engine.begin() as conn:
        conn.execute(sql, row)

# =========================
# 10. Collect recent posts
# =========================
def collect_for_company(company_info: dict, target_count: int = 10):
    ticker = company_info["ticker"]
    company_name = company_info["company"]
    query = build_query(company_info)

    print(f"\nCollecting {ticker} | {company_name}")
    print(f"Query: {query}")

    existing_ids = get_existing_post_ids()
    existing_texts = get_existing_normalized_texts()

    collected_rows = []
    seen_ids_in_this_run = set()
    seen_texts_in_this_run = set()

    paginator = tweepy.Paginator(
        client.search_recent_tweets,
        query=query,
        tweet_fields=[
            "created_at",
            "author_id",
            "public_metrics",
            "lang"
        ],
        max_results=100,
        limit=5
    )

    for response in paginator:
        if response.data is None:
            continue

        for post in response.data:
            post_id = str(post.id)
            raw_text = post.text
            cleaned_text = clean_text(raw_text)
            normalized_text = normalize_for_dedup(raw_text)

            if post_id in existing_ids:
                continue

            if post_id in seen_ids_in_this_run:
                continue

            if not normalized_text:
                continue

            if normalized_text in existing_texts:
                continue

            if normalized_text in seen_texts_in_this_run:
                continue

            if not is_relevant_post(raw_text, company_info):
                continue

            metrics = post.public_metrics or {}

            row = {
                "post_id": post_id,
                "ticker": ticker,
                "author_id": str(post.author_id),
                "created_at": post.created_at.isoformat() if post.created_at else None,
                "raw_text": raw_text,
                "clean_text": cleaned_text,
                "retweet_count": metrics.get("retweet_count", 0),
                "reply_count": metrics.get("reply_count", 0),
                "like_count": metrics.get("like_count", 0),
                "quote_count": metrics.get("quote_count", 0),
                "collected_at": datetime.now(timezone.utc).isoformat()
            }

            collected_rows.append(row)
            seen_ids_in_this_run.add(post_id)
            seen_texts_in_this_run.add(normalized_text)

            if len(collected_rows) >= target_count:
                break

        if len(collected_rows) >= target_count:
            break

    inserted = 0

    for row in collected_rows:
        try:
            insert_post(row)
            inserted += 1
        except Exception as e:
            print(f"Insert skipped for post {row['post_id']}: {e}")

    print(f"{ticker}: inserted {inserted} new posts")


# =========================
# 11. Main
# =========================
def main():
    for company in COMPANIES:
        collect_for_company(company, target_count=10)

    print("\nAll companies finished.")


if __name__ == "__main__":
    main()