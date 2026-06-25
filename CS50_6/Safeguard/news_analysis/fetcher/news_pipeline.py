from dotenv import load_dotenv
import os

# Load .env from Safeguard/ root (two levels up from this file).
_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=True)

from datetime import datetime, timezone

try:
    from .news_fetcher import fetch_news_from_newsapi
    from .news_utils import normalize_articles, clean_and_dedup, make_content_hash
    from .news_cache import insert_news_cache_batch
except ImportError:
    from news_fetcher import fetch_news_from_newsapi
    from news_utils import normalize_articles, clean_and_dedup, make_content_hash
    from news_cache import insert_news_cache_batch


# =========================================================
# Company configuration
# Notes:
# 1. query is used to fetch news; avoid using the ticker alone to reduce false matches.
# 2. positive_keywords determine whether a news item is relevant to the company.
# 3. finance_keywords determine whether the news is finance-oriented (stocks, earnings, investing, markets).
# 4. exclude_keywords filter out content prone to false positives.
# =========================================================
COMPANIES = [
    {
        "ticker": "JPM",
        "company_name": "JPMorgan Chase & Co.",
        "query": '"JPMorgan Chase stock" OR "JPMorgan Chase earnings" OR "JPM stock" OR "JPM earnings"',
        "positive_keywords": ["jpmorgan chase stock", "jpmorgan chase earnings", "jpm stock", "jpm earnings", "jpmorgan chase"],
        "exclude_keywords": ["conference", "healthcare conference", "sponsored", "hosted", "comic", "download", "torrent"]
    },
    {
        "ticker": "BAC",
        "company_name": "Bank of America Corporation",
        "query": '"Bank of America stock" OR "Bank of America earnings" OR "BAC stock" OR "BAC earnings"',
        "positive_keywords": ["bank of america stock", "bank of america earnings", "bac stock", "bac earnings", "bank of america"],
        "exclude_keywords": ["stadium", "center", "event", "conference"]
    },
    {
        "ticker": "GS",
        "company_name": "The Goldman Sachs Group, Inc.",
        "query": '"Goldman Sachs stock" OR "Goldman Sachs earnings" OR "GS stock" OR "GS earnings"',
        "positive_keywords": ["goldman sachs stock", "goldman sachs earnings", "gs stock", "gs earnings", "goldman sachs"],
        "exclude_keywords": ["conference", "sponsored", "hosted"]
    },
    {
        "ticker": "MS",
        "company_name": "Morgan Stanley",
        "query": '"Morgan Stanley stock" OR "Morgan Stanley earnings" OR "MS stock" OR "MS earnings"',
        "positive_keywords": ["morgan stanley stock", "morgan stanley earnings", "ms stock", "ms earnings", "morgan stanley"],
        "exclude_keywords": ["multiple sclerosis", "ms disease", "microsoft", "ms word"]
    },
    {
        "ticker": "V",
        "company_name": "Visa Inc.",
        "query": '"Visa stock" OR "Visa earnings" OR "Visa shares" OR "Visa Inc stock"',
        "positive_keywords": ["visa stock", "visa earnings", "visa shares", "visa inc stock"],
        "exclude_keywords": ["travel visa", "student visa", "work visa", "immigration visa", "visa application", "visa requirements"]
    },
    {
        "ticker": "MA",
        "company_name": "Mastercard Incorporated",
        "query": '"Mastercard stock" OR "Mastercard earnings" OR "Mastercard shares"',
        "positive_keywords": ["mastercard stock", "mastercard earnings", "mastercard shares", "mastercard incorporated"],
        "exclude_keywords": ["gift card", "prepaid card", "master card game"]
    },
    {
        "ticker": "BRK-B",
        "company_name": "Berkshire Hathaway Inc.",
        "query": '"Berkshire Hathaway stock" OR "Berkshire Hathaway earnings" OR "BRK.B stock" OR "BRK-B stock"',
        "positive_keywords": ["berkshire hathaway stock", "berkshire hathaway earnings", "brk.b stock", "brk-b stock", "berkshire hathaway"],
        "exclude_keywords": ["berkshire county", "hathaway movie"]
    },
    {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "query": '"Apple stock" OR "Apple earnings" OR "AAPL stock" OR "AAPL earnings"',
        "positive_keywords": ["apple stock", "apple earnings", "aapl stock", "aapl earnings", "apple inc"],
        "exclude_keywords": ["apple fruit", "apple pie", "apple recipe", "apple cider"]
    },
    {
        "ticker": "MSFT",
        "company_name": "Microsoft Corporation",
        "query": '"Microsoft stock" OR "Microsoft earnings" OR "MSFT stock" OR "MSFT earnings"',
        "positive_keywords": ["microsoft stock", "microsoft earnings", "msft stock", "msft earnings", "microsoft corporation"],
        "exclude_keywords": ["support", "tutorial", "windows error"]
    },
    {
        "ticker": "GOOGL",
        "company_name": "Alphabet Inc.",
        "query": '"Alphabet stock" OR "Alphabet earnings" OR "Google stock" OR "GOOGL stock" OR "GOOGL earnings"',
        "positive_keywords": ["alphabet stock", "alphabet earnings", "google stock", "googl stock", "googl earnings", "alphabet inc"],
        "exclude_keywords": ["alphabet letters", "google search tips", "google maps directions"]
    },
    {
        "ticker": "NVDA",
        "company_name": "NVIDIA Corporation",
        "query": '"Nvidia stock" OR "Nvidia earnings" OR "NVDA stock" OR "NVDA earnings"',
        "positive_keywords": ["nvidia stock", "nvidia earnings", "nvda stock", "nvda earnings", "nvidia corporation"],
        "exclude_keywords": ["driver download", "graphics driver", "gaming settings"]
    },
    {
        "ticker": "META",
        "company_name": "Meta Platforms, Inc.",
        "query": '"Meta stock" OR "Meta earnings" OR "META stock" OR "META earnings" OR "Meta Platforms stock"',
        "positive_keywords": ["meta stock", "meta earnings", "meta platforms stock", "meta platforms earnings"],
        "exclude_keywords": ["metadata", "meta analysis"]
    },
    {
        "ticker": "JNJ",
        "company_name": "Johnson & Johnson",
        "query": '"Johnson & Johnson stock" OR "Johnson & Johnson earnings" OR "JNJ stock" OR "JNJ earnings"',
        "positive_keywords": ["johnson & johnson stock", "johnson & johnson earnings", "jnj stock", "jnj earnings"],
        "exclude_keywords": ["baby product", "baby powder"]
    },
    {
        "ticker": "UNH",
        "company_name": "UnitedHealth Group Incorporated",
        "query": '"UnitedHealth stock" OR "UnitedHealth earnings" OR "UNH stock" OR "UNH earnings"',
        "positive_keywords": ["unitedhealth stock", "unitedhealth earnings", "unh stock", "unh earnings", "unitedhealth group"],
        "exclude_keywords": ["charity", "health insurance tips"]
    },
    {
        "ticker": "XOM",
        "company_name": "Exxon Mobil Corporation",
        "query": '"Exxon Mobil stock" OR "ExxonMobil stock" OR "XOM stock" OR "XOM earnings"',
        "positive_keywords": ["exxon mobil stock", "exxonmobil stock", "xom stock", "xom earnings", "exxon mobil"],
        "exclude_keywords": ["gas station near me", "fuel prices near me"]
    },
    {
        "ticker": "CVX",
        "company_name": "Chevron Corporation",
        "query": '"Chevron stock" OR "Chevron earnings" OR "CVX stock" OR "CVX earnings"',
        "positive_keywords": ["chevron stock", "chevron earnings", "cvx stock", "cvx earnings", "chevron corporation"],
        "exclude_keywords": ["chevron pattern", "chevron design", "chevron print"]
    },
    {
        "ticker": "WMT",
        "company_name": "Walmart Inc.",
        "query": '"Walmart stock" OR "Walmart earnings" OR "WMT stock" OR "WMT earnings"',
        "positive_keywords": ["walmart stock", "walmart earnings", "wmt stock", "wmt earnings", "walmart inc"],
        "exclude_keywords": ["store hours", "coupon", "near me"]
    },
    {
        "ticker": "PG",
        "company_name": "The Procter & Gamble Company",
        "query": '"Procter & Gamble stock" OR "Procter & Gamble earnings" OR "P&G stock" OR "PG stock" OR "PG earnings"',
        "positive_keywords": ["procter & gamble stock", "procter & gamble earnings", "p&g stock", "pg stock", "pg earnings"],
        "exclude_keywords": ["parental guidance", "pg rating", "movie rating"]
    },
    {
        "ticker": "CAT",
        "company_name": "Caterpillar Inc.",
        "query": '"Caterpillar stock" OR "Caterpillar earnings" OR "CAT stock" OR "CAT earnings"',
        "positive_keywords": ["caterpillar stock", "caterpillar earnings", "cat stock", "cat earnings", "caterpillar inc"],
        "exclude_keywords": ["cat animal", "cat food", "cat rescue", "cat video", "caterpillar insect"]
    },
    {
        "ticker": "BA",
        "company_name": "The Boeing Company",
        "query": '"Boeing stock" OR "Boeing earnings" OR "BA stock" OR "BA earnings"',
        "positive_keywords": ["boeing stock", "boeing earnings", "ba stock", "ba earnings", "the boeing company"],
        "exclude_keywords": ["bachelor of arts", "buenos aires", "ba degree"]
    },
]

# Finance-related keywords
# A news item is more likely to be stock/market/financial-performance-related only when
# these terms appear in the text.
# Split into strong and weak finance keywords to improve filter precision.
STRONG_FINANCE_KEYWORDS = [
    "earnings", "revenue", "profit", "profits", "quarterly results",
    "stock", "stocks", "share", "shares", "analyst", "analysts",
    "price target", "upgrade", "downgrade", "rating", "dividend",
    "buyback", "guidance", "forecast", "outlook", "valuation",
    "quarterly earnings", "financial results", "fiscal quarter"
]

WEAK_FINANCE_KEYWORDS = [
    "market", "markets", "investor", "investors", "investment",
    "trading", "trades", "sales", "quarter", "nasdaq", "nyse",
    "s&p", "wall street", "portfolio", "institutional investor"
]

FINANCE_KEYWORDS = STRONG_FINANCE_KEYWORDS + WEAK_FINANCE_KEYWORDS


# Financial news source whitelist
# Only allow well-known financial, business, and market sources to pass.
TRUSTED_SOURCE_KEYWORDS = [
    "reuters",
    "bloomberg",
    "cnbc",
    "marketwatch",
    "finance.yahoo",
    "yahoo finance",
    "seekingalpha",
    "seeking alpha",
    "barrons",
    "barron",
    "wsj",
    "wall street journal",
    "financial times",
    "ft.com",
    "investing.com",
    "zacks",
    "morningstar",
    "benzinga",
    "fool.com",
    "motley fool",
    "apnews",
    "associated press",
    "businesswire",
    "business wire",
    "prnewswire",
    "pr newswire",
    "globenewswire",
    "nasdaq.com",
    "marketbeat",
    "stocktitan",
    "gurufocus",
    "tipranks"
]


def is_relevant_financial_news(article, company):
    """
    Stricter whitelist-based scoring filter.
    Interface is unchanged.
    """
    title = article.get("title") or ""
    description = article.get("description") or ""
    content = article.get("content") or ""
    source = article.get("source") or article.get("provider") or ""
    url = article.get("url") or ""

    title_text = title.lower()
    full_text = f"{title} {description} {content} {source} {url}".lower()

    # Source check looks at source and url only, to avoid false positives from body text
    source_url_text = f"{source} {url}".lower()

    # First filter obviously invalid URLs, e.g. consent, login, tracking
    invalid_url_keywords = [
        "consent.",
        "collectconsent",
        "login",
        "signup",
        "redirect",
        "tracking"
    ]

    if any(keyword in url.lower() for keyword in invalid_url_keywords):
        return False

    # Then check whether the URL looks like an article URL.
    # Not all sites must have /news, since some financial source URLs may not contain it.
    article_url_keywords = [
        "/news",
        "/article",
        "/story",
        "/markets",
        "/finance",
        "/press-release",
        "/releases",
        "/earnings"
    ]

    url_looks_like_article = any(
        keyword in url.lower()
        for keyword in article_url_keywords
    )

    positive_keywords = company.get("positive_keywords", [])
    exclude_keywords = company.get("exclude_keywords", [])

    # 1. Company-specific exclusion keywords
    for keyword in exclude_keywords:
        if keyword.lower() in full_text:
            return False

    # 2. Source whitelist: GitHub, sports sites, comic sites, etc. will be rejected
    source_allowed = any(
        keyword.lower() in source_url_text
        for keyword in TRUSTED_SOURCE_KEYWORDS
    )

    if not source_allowed:
        return False

    company_score = 0
    finance_score = 0

    # 3. Company relevance scoring
    for keyword in positive_keywords:
        kw = keyword.lower()

        if kw in title_text:
            company_score += 5
        elif kw in full_text:
            company_score += 1

    # 4. Strong finance keyword scoring
    for keyword in STRONG_FINANCE_KEYWORDS:
        kw = keyword.lower()

        if kw in title_text:
            finance_score += 3
        elif kw in full_text:
            finance_score += 2

    # 5. Weak finance keyword scoring
    for keyword in WEAK_FINANCE_KEYWORDS:
        kw = keyword.lower()

        if kw in title_text:
            finance_score += 1
        elif kw in full_text:
            finance_score += 0.5

    # 6. Title must match a company keyword
    title_has_company = any(
        keyword.lower() in title_text
        for keyword in positive_keywords
    )

    # 7. Title should also have a strong finance context
    title_has_strong_finance = any(
        keyword.lower() in title_text
        for keyword in STRONG_FINANCE_KEYWORDS
    )

    # 8. Strict retention criteria
    return (
        title_has_company
        and company_score >= 5
        and finance_score >= 4
        and (
            title_has_strong_finance
            or finance_score >= 5
        )
    )

def build_company_query(company):
    """
    Build a company news search query.
    Prefers the high-quality query manually configured in COMPANIES.
    If no query is configured, the ticker alone is also not used, to avoid false matches
    on short tickers such as JPM, V, MS, BA.
    """
    if "query" in company and company["query"]:
        return company["query"]

    ticker = company["ticker"]
    company_name = company["company_name"]

    if ticker == "BRK-B":
        return (
            f'"Berkshire Hathaway" OR '
            f'"Berkshire Hathaway stock" OR '
            f'"Berkshire Hathaway earnings" OR '
            f'"BRK.B stock" OR '
            f'"BRK-B stock"'
        )

    return (
        f'"{company_name}" OR '
        f'"{company_name} stock" OR '
        f'"{company_name} earnings" OR '
        f'"{ticker} stock" OR '
        f'"{ticker} earnings"'
    )


def to_db_row(article, ticker):
    """
    Convert a normalized news article to the database row format.
    Preserves the original field structure to avoid breaking insert_news_cache_batch.
    """
    title = (article.get("title") or "").strip()
    url = (article.get("url") or "").strip()
    content = (article.get("content") or "").strip()

    return {
        "ticker": ticker,
        "source": article.get("source") or article.get("provider"),
        "url": url,
        "title": title,
        "content": content,
        "published_at": article.get("published_at"),
        "fetched_at": datetime.now(timezone.utc),
        "content_hash": make_content_hash(url, title)
    }


def fetch_company_content(company):
    """
    Fetch news and Reddit content for a single company.
    Main flow is unchanged:
    NewsAPI fetch
    Reddit fetch
    Relevance filter
    Cleanup and deduplication
    """
    ticker = company["ticker"]
    query = build_company_query(company)

    print(f"\n[Pipeline] Fetching for {ticker} | query={query}")

    merged = []

    # ==============================
    # 1. NewsAPI
    # ==============================
    try:
        news_raw = fetch_news_from_newsapi(query, page_size=20)
        news_norm = normalize_articles(news_raw or [], query=query, provider="newsapi")

        # Apply company relevance and finance relevance filter first
        news_filtered = [
            item for item in news_norm
            if is_relevant_financial_news(item, company)
        ]

        for item in news_filtered:
            merged.append(to_db_row(item, ticker))

        print(f"[NewsAPI] {ticker} raw={len(news_norm)} filtered={len(news_filtered)}")

    except Exception as e:
        print(f"[ERROR] {ticker} NewsAPI failed: {e}")



    # ==============================
    # 3. Cleanup + deduplication
    # ==============================
    cleaned = clean_and_dedup(merged)
    print(f"[Pipeline] {ticker} final count: {len(cleaned)}")

    return cleaned


def run_news_job():
    """
    Execute the news fetch task for all companies.
    Original logic is preserved:
    Iterate over companies
    Accumulate results
    Global deduplication
    Batch write to database
    """
    all_rows = []

    for company in COMPANIES:
        try:
            rows = fetch_company_content(company)
            all_rows.extend(rows)
            print(f"[OK] {company['ticker']} rows={len(rows)}")
        except Exception as e:
            print(f"[ERROR] {company['ticker']} failed: {e}")

    # Global dedup pass to eliminate duplicates across different sources
    all_rows = clean_and_dedup(all_rows)

    inserted = insert_news_cache_batch(all_rows)
    print(f"\n[DB] inserted rows: {inserted}")
    print("[Pipeline] Done")

    return all_rows


if __name__ == "__main__":
    results = run_news_job()

    print("\nFinal Results:")
    for r in results[:10]:
        print("Ticker:", r["ticker"])
        print("Title:", r["title"])
        print("Source:", r["source"])
        print("URL:", r["url"])
        print("-" * 40)