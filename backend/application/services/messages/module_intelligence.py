from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import html
import json
import logging
import math
import os
from pathlib import Path
import re
from typing import Any, Optional
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

try:
    import requests
except Exception:  # pragma: no cover
    requests = None  # type: ignore

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    RealDictCursor = None  # type: ignore

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    def get_cursor(cursor_factory=None):  # type: ignore
        raise RuntimeError("Database dependencies are unavailable")

from application.services.messages.assets import CanonicalAsset
from application.services.messages.cache import normalize_canonical_url, title_hash
from application.services.messages.scoring import compute_relevance
from application.services.messages.sources import DiscoveredArticle, ProviderRunResult


logger = logging.getLogger(__name__)

MESSAGE_MODULES = ("news", "government", "social")
MESSAGE_MODULE_SOURCE_TYPES = {
    "news": ("news", "messages", "message intelligence news"),
    "government": ("government", "official", "policy", "government news"),
    "social": ("social", "reddit", "youtube", "facebook", "google trends", "social media"),
}

_HTTP_HEADERS = {
    "User-Agent": "SafeCapitAIMessageIntelligence/1.0 (+official-source-fetcher)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5",
}
_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_GOVERNMENT_MOCK_PATH = _BACKEND_ROOT / "_lib" / "mock_government_data.json"
_GOVERNMENT_MOCK_CACHE: Optional[dict[str, Any]] = None
_YOUTUBE_SEARCH_DISABLED = False

_SOCIAL_STOPWORDS = {
    "a", "about", "after", "all", "also", "an", "and", "any", "are", "as", "at", "be", "been", "being",
    "but", "by", "can", "could", "day", "do", "dont", "for", "from", "get", "got", "had", "has", "have",
    "how", "if", "im", "in", "into", "is", "it", "its", "just", "like", "lot", "market", "markets", "my",
    "new", "news", "not", "now", "of", "on", "or", "our", "out", "please", "post", "posts", "price", "prices",
    "really", "so", "some", "still", "than", "that", "the", "their", "them", "there", "these", "they", "this",
    "those", "to", "today", "too", "up", "us", "video", "videos", "was", "we", "what", "when", "with", "would",
    "year", "you", "your", "analysis", "daily", "live", "trade", "trading", "update", "updates", "channel",
    "official", "free", "more", "only", "real", "signals", "signal", "prediction", "predictions", "watch",
    "watching", "stream", "streams", "comment", "comments", "crypto", "time", "thing", "things", "why", "will", "april",
    "ago", "hour", "hours", "minute", "minutes", "week", "weeks", "month", "months", "term", "terms", "best",
    "good", "great", "much", "many", "using", "used", "make", "made", "take", "well", "need", "needs", "ltv",
    "advice", "advisor", "buy", "sell", "hold", "holding", "holdings", "portfolio", "portfolios", "position",
    "positions", "stocks", "stock", "shorted", "trending", "watchlist", "entry", "entries", "target", "targets",
    "gram", "grams", "coin", "coins", "should", "know", "one", "money", "reddit", "yesterday",
}
_SOCIAL_PROMOTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bjoin my\b",
        r"\btelegram\b",
        r"\bwhatsapp\b",
        r"\bdiscount\b",
        r"\bpromo\b",
        r"\bsign up\b",
        r"\bbroker\b",
        r"\blink in bio\b",
        r"\breferral\b",
        r"\bsubscribe\b",
    )
]
_SOCIAL_GENERIC_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bmy wins?\b",
        r"\bmy loss(?:es)?\b",
        r"\bwhat do you think\b",
        r"\bwhat should i do\b",
        r"\brate my\b",
        r"\bany advice\b",
        r"\bhow did i do\b",
        r"\bmost trending stocks\b",
        r"\bmost shorted stocks\b",
        r"\btop \d+ stocks\b",
    )
]
_SOCIAL_BOILERPLATE_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bnot financial advice\b",
        r"\beducational purposes? only\b",
        r"\brisk warning\b",
        r"\bdo your own research\b",
        r"\bjoin (?:our|my)\b",
        r"\bfree telegram\b",
        r"\bvip\b",
        r"\bpatreon\b",
        r"\bsubscribe\b",
        r"\bregister on\b",
        r"\bdeposit funds\b",
        r"\bcontact support\b",
        r"\bdiscord\b",
        r"\bwhatsapp\b",
        r"\blink(?:s)?\b",
        r"\bthis stream is for educational\b",
        r"\bwe never\b",
        r"\bdisclaimer\b",
        r"\bpromo\b",
        r"\breferral\b",
    )
]

_SOCIAL_PLATFORM_BASE_CREDIBILITY = {
    "reddit": 0.56,
    "youtube": 0.66,
    "facebook": 0.64,
    "google_trends": 0.62,
}
_SOCIAL_DEFAULT_FINANCE_TERMS = (
    "stock",
    "stocks",
    "share",
    "shares",
    "earnings",
    "guidance",
    "revenue",
    "margin",
    "valuation",
    "multiple",
    "analyst",
    "estimate",
    "estimates",
    "position",
    "positions",
    "portfolio",
    "long",
    "short",
    "bullish",
    "bearish",
    "support",
    "resistance",
    "breakout",
    "pullback",
    "options",
    "calls",
    "puts",
    "forecast",
    "outlook",
    "buy",
    "sell",
)
_GOVERNMENT_COUNTRY_NAME_OVERRIDES = {
    "EZ": "Eurozone",
    "EU": "European Union",
    "GB": "United Kingdom",
}
_GOVERNMENT_COUNTRY_LENS_HINTS = {
    "BTC": ["US", "GB", "SG", "EU"],
    "NVDA": ["US", "CN", "JP", "KR"],
    "GOLD": ["US", "GB", "CH", "AU", "EU"],
}
_GOVERNMENT_COUNTRY_SCALE_ORDER = [
    "US",
    "CN",
    "EZ",
    "EU",
    "JP",
    "IN",
    "GB",
    "DE",
    "FR",
    "IT",
    "CA",
    "KR",
    "AU",
    "BR",
    "CH",
    "SG",
    "MX",
    "ES",
    "NL",
    "SA",
    "TR",
    "ZA",
    "NZ",
]
_GOVERNMENT_DIRECTNESS_PRIORITY = {
    "official-policy": 0,
    "official-regulation": 1,
    "base-currency-lens": 2,
    "quote-currency-lens": 3,
    "valuation-lens": 4,
    "real-rate-lens": 5,
    "liquidity-lens": 6,
    "commodity-regulation-lens": 7,
    "commodity-lens": 8,
    "policy-lens": 9,
    "growth-lens": 10,
    "macro-lens": 11,
}
_GOVERNMENT_METRIC_LABELS = {
    "inflation": "Inflation",
    "interest_rate": "Interest Rate",
    "employment": "Employment",
    "gdp": "GDP Growth",
    "pmi": "PMI",
    "bond_yield_10y": "10Y Bond Yield",
}
_GOVERNMENT_METRIC_PRIORITY = {
    "forex": {
        "interest_rate": 0.62,
        "bond_yield_10y": 0.58,
        "inflation": 0.48,
        "employment": 0.34,
        "pmi": 0.32,
        "gdp": 0.3,
    },
    "futures": {
        "interest_rate": 0.56,
        "bond_yield_10y": 0.56,
        "inflation": 0.52,
        "employment": 0.24,
        "pmi": 0.2,
        "gdp": 0.2,
    },
    "crypto": {
        "interest_rate": 0.42,
        "bond_yield_10y": 0.36,
        "inflation": 0.34,
        "pmi": 0.22,
        "gdp": 0.2,
        "employment": 0.18,
    },
    "stock": {
        "bond_yield_10y": 0.44,
        "interest_rate": 0.42,
        "pmi": 0.36,
        "gdp": 0.34,
        "employment": 0.28,
        "inflation": 0.2,
    },
}

_GOVERNMENT_POLICY_KEYWORDS = (
    "policy rate",
    "interest rate",
    "monetary policy",
    "inflation",
    "foreign exchange",
    "exchange rate",
    "reserves",
    "reserve",
    "treasury",
    "liquidity",
    "bond",
    "securities",
    "capital market",
    "payments",
    "financial stability",
    "digital asset",
    "crypto",
    "stablecoin",
    "etf",
    "approval",
    "regulation",
    "sanction",
    "export restriction",
    "tariff",
    "anti-money laundering",
)

_FOREX_COUNTRY_CODES = {
    "USD": ("US",),
    "EUR": ("EU",),
    "GBP": ("UK",),
    "JPY": ("JP",),
    "CAD": ("CA",),
    "AUD": ("AU",),
    "NZD": ("NZ",),
    "CHF": ("CH",),
    "SGD": ("SG",),
    "INR": ("IN",),
}

_GOVERNMENT_RSS_SOURCES = [
    {
        "country_code": "AU",
        "country_name": "Australia",
        "institution_name": "RBA",
        "institution_type": "central_bank",
        "rss_url": "https://www.rba.gov.au/rss/rss-cb-media-releases.xml",
        "homepage": "https://www.rba.gov.au/media-releases/",
    },
    {
        "country_code": "US",
        "country_name": "United States",
        "institution_name": "FED",
        "institution_type": "central_bank",
        "rss_url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "homepage": "https://www.federalreserve.gov/newsevents/pressreleases.htm",
    },
    {
        "country_code": "UK",
        "country_name": "United Kingdom",
        "institution_name": "BOE",
        "institution_type": "central_bank",
        "rss_url": "https://www.bankofengland.co.uk/rss/news",
        "homepage": "https://www.bankofengland.co.uk/news",
    },
    {
        "country_code": "EU",
        "country_name": "European Union",
        "institution_name": "ECB",
        "institution_type": "central_bank",
        "rss_url": "https://www.ecb.europa.eu/rss/press.html",
        "homepage": "https://www.ecb.europa.eu/press/html/index.en.html",
    },
    {
        "country_code": "CA",
        "country_name": "Canada",
        "institution_name": "BOC",
        "institution_type": "central_bank",
        "rss_url": "https://www.bankofcanada.ca/utility/news/feed/",
        "homepage": "https://www.bankofcanada.ca/press/",
    },
    {
        "country_code": "JP",
        "country_name": "Japan",
        "institution_name": "BOJ",
        "institution_type": "central_bank",
        "rss_url": "https://www.boj.or.jp/en/rss/whatsnew.xml",
        "homepage": "https://www.boj.or.jp/en/announcements/release_2026/index.htm/",
    },
    {
        "country_code": "SG",
        "country_name": "Singapore",
        "institution_name": "MAS",
        "institution_type": "central_bank",
        "rss_url": "https://www.mas.gov.sg/rss",
        "homepage": "https://www.mas.gov.sg/news/media-releases",
        "direct_items": [
            {
                "url": "https://www.sgpc.gov.sg/api/file/getfile/Media%20release_MAS%20Announces%20Expansion%20of%20Equity%20Market%20Development%20Programme.pdf?path=%2Fsgpcmedia%2Fmedia_releases%2Fmas%2Fpress_release%2FP-20260212-2%2Fattachment%2FMedia+release_MAS+Announces+Expansion+of+Equity+Market+Development+Programme.pdf",
                "title": "MAS Announces Expansion of Equity Market Development Programme",
                "summary": "MAS expands the Equity Market Development Programme to support Singapore equities and capital markets.",
                "published_at": "2026-02-12",
            },
        ],
    },
    {
        "country_code": "IN",
        "country_name": "India",
        "institution_name": "RBI",
        "institution_type": "central_bank",
        "rss_url": "https://www.rbi.org.in/Scripts/RSS.aspx",
        "homepage": "https://www.rbi.org.in/Scripts/NotificationUser.aspx",
    },
    {
        "country_code": "CH",
        "country_name": "Switzerland",
        "institution_name": "SNB",
        "institution_type": "central_bank",
        "rss_url": "https://www.snb.ch/public/en/rss/pressrel",
        "homepage": "https://www.snb.ch/en/media",
    },
    {
        "country_code": "NZ",
        "country_name": "New Zealand",
        "institution_name": "RBNZ",
        "institution_type": "central_bank",
        "rss_url": "https://www.rbnz.govt.nz/rss",
        "homepage": "https://www.rbnz.govt.nz/news-and-events/news",
        "direct_items": [
            {
                "url": "https://www.rbnz.govt.nz/news-and-events/news/2026/02/ocr-on-hold-at-2-25-with-inflation-expected-to-fall",
                "title": "OCR on hold at 2.25% with inflation expected to fall",
                "summary": "The RBNZ holds the OCR and discusses inflation, economic recovery, and monetary policy conditions.",
                "published_at": "2026-02-18",
            },
        ],
    },
]

_GOVERNMENT_HTML_FALLBACK_ITEMS = [
    {
        "country_code": "PT",
        "country_name": "Portugal",
        "institution_name": "Banco de Portugal",
        "institution_type": "central_bank",
        "homepage": "https://www.bportugal.pt/en/comunicados/media/banco-de-portugal",
        "direct_items": [
            {
                "url": "https://www.bportugal.pt/en/comunicado/communique-banco-de-portugal-operation-carried-out-context-central-bank-gold-agreement-3",
                "title": "Communique of the Banco de Portugal on operation carried out in the context of the Central Bank Gold Agreement",
                "summary": "Banco de Portugal provides an official gold-reserve related update under the Central Bank Gold Agreement.",
                "published_at": "2026-03-20",
            },
        ],
    },
    {
        "country_code": "IL",
        "country_name": "Israel",
        "institution_name": "Bank of Israel",
        "institution_type": "central_bank",
        "homepage": "https://www.boi.org.il/en/communication-and-publications/press-releases/",
        "direct_items": [
            {
                "url": "https://www.boi.org.il/en/communication-and-publications/press-releases/foreign-exchange-reserves-at-the-bank-of-israel-january-2026/",
                "title": "Foreign exchange reserves at the Bank of Israel, January 2026",
                "summary": "Bank of Israel publishes its official foreign-exchange reserves update.",
                "published_at": "2026-02-05",
            },
        ],
    },
]

_SOCIAL_ASSET_QUERY_MAP = {
    "BTC": {
        "keywords": ["bitcoin", "btc", "spot bitcoin", "btc etf"],
        "subreddits": ["CryptoCurrency", "Bitcoin", "BitcoinMarkets"],
        "trend_keyword": "bitcoin",
    },
    "ETH": {
        "keywords": ["ethereum", "eth", "ether", "staking"],
        "subreddits": ["ethereum", "ethtrader", "CryptoCurrency"],
        "trend_keyword": "ethereum",
    },
    "SOL": {
        "keywords": ["solana", "sol", "solana ecosystem"],
        "subreddits": ["solana", "CryptoCurrency"],
        "trend_keyword": "solana",
    },
    "XRP": {
        "keywords": ["xrp", "ripple", "xrp payments"],
        "subreddits": ["Ripple", "CryptoCurrency"],
        "trend_keyword": "xrp",
    },
    "AAPL": {
        "keywords": ["aapl", "apple stock", "iphone demand", "apple earnings", "apple services growth"],
        "subreddits": ["stocks", "investing", "wallstreetbets", "options", "SecurityAnalysis"],
        "trend_keyword": "apple stock",
        "context_terms": ["aapl", "iphone", "services", "mac", "ipad", "vision pro", "china demand", "earnings", "guidance"],
    },
    "TSLA": {
        "keywords": ["tsla", "tesla stock", "tesla deliveries", "tesla earnings", "robotaxi"],
        "subreddits": ["stocks", "investing", "wallstreetbets", "teslainvestorsclub", "options"],
        "trend_keyword": "tesla stock",
        "context_terms": ["tsla", "tesla", "deliveries", "robotaxi", "fsd", "margins", "earnings", "guidance"],
    },
    "NVDA": {
        "keywords": ["nvda", "nvidia stock", "nvidia earnings", "ai chips", "blackwell", "datacenter gpu"],
        "subreddits": ["stocks", "investing", "wallstreetbets", "nvidia", "options", "SecurityAnalysis"],
        "trend_keyword": "nvidia stock",
        "context_terms": ["nvda", "nvidia", "blackwell", "h100", "datacenter", "cuda", "ai", "earnings", "guidance", "revenue"],
    },
    "MSFT": {
        "keywords": ["msft", "microsoft stock", "azure growth", "microsoft earnings", "copilot revenue"],
        "subreddits": ["stocks", "investing", "wallstreetbets", "options", "SecurityAnalysis"],
        "trend_keyword": "microsoft stock",
        "context_terms": ["msft", "microsoft", "azure", "copilot", "openai", "cloud", "earnings", "guidance", "revenue"],
    },
    "EURUSD": {
        "keywords": ["eurusd", "eur usd", "euro dollar"],
        "subreddits": ["Forex", "Daytrading", "investing"],
        "trend_keyword": "eur usd",
    },
    "GBPUSD": {
        "keywords": ["gbpusd", "gbp usd", "pound dollar"],
        "subreddits": ["Forex", "Daytrading", "investing"],
        "trend_keyword": "gbp usd",
    },
    "USDJPY": {
        "keywords": ["usdjpy", "usd jpy", "dollar yen"],
        "subreddits": ["Forex", "Daytrading", "investing"],
        "trend_keyword": "usd jpy",
    },
    "GOLD": {
        "keywords": ["gold", "xauusd", "bullion", "gold price"],
        "subreddits": ["Gold", "investing", "Silverbugs", "Forex"],
        "trend_keyword": "gold price",
    },
    "MARKET": {
        "keywords": ["market", "markets", "risk sentiment", "macro"],
        "subreddits": ["investing", "stocks", "CryptoCurrency", "Forex"],
        "trend_keyword": "market analysis",
    },
}


@dataclass(frozen=True)
class SocialClusterRow:
    row: dict[str, Any]
    cluster_size: int
    engagement_score: float
    attention_pulse: float


def normalize_message_module(module: Optional[str]) -> str:
    normalized = (module or "news").strip().lower() or "news"
    if normalized not in MESSAGE_MODULES:
        raise ValueError(f"Unsupported message module: {module}")
    return normalized


def source_types_for_module(module: str) -> tuple[str, ...]:
    return MESSAGE_MODULE_SOURCE_TYPES.get(normalize_message_module(module), ())


def build_message_article_key(
    message_module: str,
    *,
    canonical_url: str,
    title: str,
    published_at: Optional[datetime],
    domain: str,
    build_article_key_fn,
) -> str:
    base_key = build_article_key_fn(
        canonical_url=canonical_url,
        title=title,
        published_at=published_at,
        domain=domain,
    )
    if normalize_message_module(message_module) == "news":
        return base_key
    return f"{message_module}:{base_key}"


def task_type_for_module(message_module: str, phase: str) -> str:
    module = normalize_message_module(message_module)
    if module == "news":
        return phase
    return f"{module}_{phase}"


def social_query_profile(asset: CanonicalAsset) -> dict[str, Any]:
    profile = _SOCIAL_ASSET_QUERY_MAP.get(asset.symbol)
    if profile:
        return profile
    if asset.asset_type == "forex" and len(asset.symbol) == 6:
        base = asset.symbol[:3].lower()
        quote = asset.symbol[3:].lower()
        return {
            "keywords": [
                asset.symbol.lower(),
                f"{base} {quote}",
                f"{base}/{quote}",
                asset.display_name.lower(),
            ],
            "subreddits": ["Forex", "Daytrading", "investing"],
            "trend_keyword": f"{base} {quote}",
        }
    if asset.asset_type == "stock":
        display_name = asset.display_name.lower()
        primary_name = display_name.split(" ")[0]
        return {
            "keywords": [
                asset.symbol.lower(),
                f"{display_name} stock",
                f"{primary_name} earnings",
                f"{primary_name} guidance",
                display_name,
            ],
            "subreddits": ["stocks", "investing", "wallstreetbets", "options", "SecurityAnalysis"],
            "trend_keyword": f"{display_name} stock",
            "context_terms": [asset.symbol.lower(), primary_name, "earnings", "guidance", "revenue", "valuation", "shares"],
        }
    if asset.asset_type == "crypto":
        return {
            "keywords": [asset.symbol.lower(), asset.display_name.lower()],
            "subreddits": ["CryptoCurrency", asset.display_name.replace(" ", "")],
            "trend_keyword": asset.display_name.lower(),
        }
    if asset.asset_type == "futures":
        return {
            "keywords": [asset.symbol.lower(), asset.display_name.lower(), f"{asset.display_name.lower()} price"],
            "subreddits": ["Forex", "investing", "Daytrading"],
            "trend_keyword": f"{asset.display_name.lower()} price",
        }
    return _SOCIAL_ASSET_QUERY_MAP["MARKET"]


def load_recent_social_rows(*, since: datetime, limit: int) -> list[dict[str, Any]]:
    with get_cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT
                cs.post_id,
                cs.platform_id,
                cs.title,
                cs.content,
                cs.posted_at,
                cs.author,
                cs.url,
                cs.comments,
                cs.source_id,
                cs.raw_post_id,
                cs.created_at,
                cs.last_updated_at,
                NULL::jsonb AS clean_payload,
                rs.payload AS raw_payload,
                ds.name AS source_name,
                ds.type AS source_type,
                ds.base_url AS source_base_url
            FROM clean_data.clean_social cs
            LEFT JOIN raw_data.raw_social rs
              ON rs.post_id = cs.raw_post_id
            LEFT JOIN metadata.data_sources ds
              ON ds.source_id = cs.source_id
            WHERE COALESCE(cs.posted_at, cs.created_at) >= %s
              AND LOWER(COALESCE(ds.type, 'social')) = 'social'
            ORDER BY COALESCE(cs.posted_at, cs.created_at) DESC
            LIMIT %s
            """,
            (since, max(50, int(limit or 200))),
        )
        return cursor.fetchall() or []


def _merge_social_rows(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for group in groups:
        for row in group or []:
            payload = _coerce_payload(row.get("raw_payload"))
            url = normalize_canonical_url(str(row.get("url") or payload.get("url") or ""))
            platform_id = str(row.get("platform_id") or row.get("post_id") or "")
            title = str(row.get("title") or "").strip()
            key = (url or platform_id, title_hash(title or platform_id or url))
            if not key[0]:
                continue
            current = deduped.get(key)
            if current is None:
                deduped[key] = row
                continue
            current_posted = _parse_any_datetime(current.get("posted_at")) or _parse_any_datetime(current.get("created_at"))
            next_posted = _parse_any_datetime(row.get("posted_at")) or _parse_any_datetime(row.get("created_at"))
            if next_posted and (current_posted is None or next_posted >= current_posted):
                deduped[key] = row
    return sorted(
        deduped.values(),
        key=lambda item: _parse_any_datetime(item.get("posted_at")) or _parse_any_datetime(item.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )


def _fetch_live_social_rows(asset: CanonicalAsset, *, since: datetime, profile: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    reddit_rows = _fetch_live_reddit_rows(asset, since=since, profile=profile, limit=max(10, min(limit, 24)))
    youtube_rows = _fetch_live_youtube_rows(asset, since=since, profile=profile, limit=max(6, min(limit // 2, 10)))
    facebook_rows = _fetch_live_facebook_rows(asset, since=since, profile=profile, limit=max(6, min(limit // 2, 12)))
    return _merge_social_rows(reddit_rows, youtube_rows, facebook_rows)


def _fetch_live_reddit_rows(asset: CanonicalAsset, *, since: datetime, profile: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    try:
        from application.clients.reddit import RedditAPIClient
    except Exception as exc:  # pragma: no cover - dependency/runtime dependent
        logger.info("Reddit client unavailable for %s: %s", asset.symbol, exc)
        return []

    async def _run() -> list[dict[str, Any]]:
        client = RedditAPIClient()
        rows: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        subreddits = [str(value).strip() for value in profile.get("subreddits") or [] if value]
        keywords = [str(value).strip() for value in profile.get("keywords") or [] if value]
        max_subreddits = 5 if asset.asset_type == "stock" else 4
        max_keywords = 5 if asset.asset_type == "stock" else 3
        for subreddit in subreddits[:max_subreddits]:
            for keyword in keywords[:max_keywords]:
                try:
                    result = await client.search_posts(
                        query=keyword,
                        subreddit=subreddit,
                        sort="new",
                        limit=min(8, limit),
                        timeframe="week",
                    )
                except Exception as exc:  # pragma: no cover - network/runtime dependent
                    logger.info("Reddit search skipped for %s %s/%s: %s", asset.symbol, subreddit, keyword, exc)
                    continue
                for post in result.get("posts") or []:
                    platform_id = str(post.get("id") or "").strip()
                    if not platform_id or platform_id in seen_ids:
                        continue
                    posted_at = _parse_any_datetime(post.get("created_utc") and datetime.fromtimestamp(float(post.get("created_utc")), tz=timezone.utc))
                    if posted_at is None or posted_at < since:
                        continue
                    seen_ids.add(platform_id)
                    comments_payload = []
                    if post.get("num_comments"):
                        try:
                            comments = await client.get_post_comments(
                                subreddit=subreddit,
                                post_id=platform_id,
                                limit=min(8, int(post.get("num_comments") or 0)),
                                depth=1,
                                sort="top",
                            )
                            comments_payload = comments.get("comments") or []
                        except Exception:
                            comments_payload = []
                    rows.append(
                        {
                            "platform_id": platform_id,
                            "post_id": platform_id,
                            "title": post.get("title") or "",
                            "content": post.get("content") or "",
                            "posted_at": posted_at,
                            "author": post.get("author"),
                            "url": post.get("permalink") or post.get("url") or "",
                            "comments": comments_payload,
                            "raw_payload": {
                                "query": keyword,
                                "subreddit": post.get("subreddit") or subreddit,
                                "score": post.get("score"),
                                "upvote_ratio": post.get("upvote_ratio"),
                                "num_comments": post.get("num_comments"),
                                "comments": comments_payload,
                            },
                            "source_name": "Reddit",
                            "source_type": "social",
                            "source_base_url": "https://reddit.com",
                        }
                    )
                    if len(rows) >= limit:
                        return rows
        return rows

    try:
        return asyncio.run(_run())
    except Exception as exc:  # pragma: no cover - runtime dependent
        logger.info("Reddit live fetch skipped for %s: %s", asset.symbol, exc)
        return []


def _fetch_live_youtube_rows(asset: CanonicalAsset, *, since: datetime, profile: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    global _YOUTUBE_SEARCH_DISABLED
    if _YOUTUBE_SEARCH_DISABLED:
        return []
    api_key = os.getenv("YOUTUBE_API_KEY")
    if not api_key:
        return []
    try:
        from googleapiclient.discovery import build  # type: ignore
        from googleapiclient.errors import HttpError  # type: ignore
    except Exception:
        return []
    try:
        youtube = build("youtube", "v3", developerKey=api_key, cache_discovery=False)
    except Exception as exc:  # pragma: no cover - dependency/runtime dependent
        logger.info("YouTube client unavailable for %s: %s", asset.symbol, exc)
        return []

    queries = [str(value).strip() for value in profile.get("keywords") or [] if value]
    rows: list[dict[str, Any]] = []
    seen_video_ids: set[str] = set()
    for keyword in queries[:3]:
        query = f"{keyword} analysis" if "analysis" not in keyword.lower() else keyword
        try:
            search = youtube.search().list(
                part="snippet",
                q=query,
                type="video",
                order="date",
                maxResults=min(5, limit),
                publishedAfter=since.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            ).execute()
        except HttpError as exc:  # pragma: no cover - network/runtime dependent
            if "quota" in str(exc).lower():
                _YOUTUBE_SEARCH_DISABLED = True
            logger.info("YouTube search skipped for %s query %s: %s", asset.symbol, query, exc)
            return rows
        except Exception as exc:  # pragma: no cover - runtime dependent
            logger.info("YouTube search skipped for %s query %s: %s", asset.symbol, query, exc)
            continue
        video_ids = [item.get("id", {}).get("videoId") for item in search.get("items", []) if item.get("id", {}).get("videoId")]
        if not video_ids:
            continue
        try:
            details = youtube.videos().list(part="snippet,statistics", id=",".join(video_ids)).execute()
        except Exception as exc:  # pragma: no cover - network/runtime dependent
            logger.info("YouTube video detail skipped for %s query %s: %s", asset.symbol, query, exc)
            continue
        for item in details.get("items", []):
            video_id = str(item.get("id") or "").strip()
            if not video_id or video_id in seen_video_ids:
                continue
            snippet = item.get("snippet") or {}
            published_at = _parse_any_datetime(snippet.get("publishedAt"))
            if published_at is None or published_at < since:
                continue
            seen_video_ids.add(video_id)
            comments_payload = []
            comment_total = int((item.get("statistics") or {}).get("commentCount") or 0)
            if comment_total > 0 and len(rows) < 3:
                try:
                    comment_threads = youtube.commentThreads().list(
                        part="snippet",
                        videoId=video_id,
                        maxResults=min(6, comment_total),
                        textFormat="plainText",
                        order="relevance",
                    ).execute()
                    comments_payload = [
                        {
                            "body": ((thread.get("snippet") or {}).get("topLevelComment") or {}).get("snippet", {}).get("textDisplay", ""),
                            "score": 0,
                        }
                        for thread in comment_threads.get("items", [])
                    ]
                except Exception:
                    comments_payload = []
            rows.append(
                {
                    "platform_id": video_id,
                    "post_id": video_id,
                    "title": snippet.get("title") or "",
                    "content": snippet.get("description") or "",
                    "posted_at": published_at,
                    "author": snippet.get("channelTitle"),
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "comments": comments_payload,
                    "raw_payload": {
                        "query": query,
                        "views": (item.get("statistics") or {}).get("viewCount"),
                        "commentCount": (item.get("statistics") or {}).get("commentCount"),
                        "likeCount": (item.get("statistics") or {}).get("likeCount"),
                        "comments": comments_payload,
                    },
                    "source_name": "Youtube",
                    "source_type": "social",
                    "source_base_url": "https://www.youtube.com",
                }
            )
            if len(rows) >= limit:
                return rows
    return rows


def _fetch_live_facebook_rows(
    asset: CanonicalAsset,
    *,
    since: datetime,
    profile: dict[str, Any],
    limit: int,
) -> list[dict[str, Any]]:
    """Fetch recent posts from explicitly configured Facebook Pages.

    Facebook does not provide anonymous public search. This connector therefore
    reads only Page IDs configured by the operator and uses a Page access token.
    Asset relevance is applied later by the shared social candidate pipeline.
    """
    access_token = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    page_ids = [
        value.strip()
        for value in os.getenv("FACEBOOK_PAGE_IDS", "").split(",")
        if value.strip()
    ]
    if requests is None or not access_token or not page_ids:
        return []

    graph_version = os.getenv("FACEBOOK_GRAPH_API_VERSION", "v25.0").strip() or "v25.0"
    base_url = f"https://graph.facebook.com/{graph_version}"
    per_page_limit = max(1, min(25, int(limit or 10)))
    rows: list[dict[str, Any]] = []
    seen_post_ids: set[str] = set()
    query_hint = " | ".join(str(value) for value in (profile.get("keywords") or [])[:4])

    for page_id in page_ids:
        try:
            response = requests.get(
                f"{base_url}/{page_id}/posts",
                params={
                    "access_token": access_token,
                    "since": int(since.timestamp()),
                    "limit": per_page_limit,
                    "fields": (
                        "id,message,created_time,permalink_url,shares,"
                        "likes.limit(0).summary(true),"
                        "comments.limit(10).summary(true){id,message,created_time,like_count}"
                    ),
                },
                timeout=15,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # pragma: no cover - network/runtime dependent
            logger.info("Facebook Page fetch skipped for %s page %s: %s", asset.symbol, page_id, exc)
            continue

        for post in payload.get("data") or []:
            post_id = str(post.get("id") or "").strip()
            message = str(post.get("message") or "").strip()
            posted_at = _parse_any_datetime(post.get("created_time"))
            if not post_id or post_id in seen_post_ids or not message:
                continue
            if posted_at is None or posted_at < since:
                continue

            comments_data = (post.get("comments") or {}).get("data") or []
            comments_payload = [
                {
                    "id": comment.get("id"),
                    "body": comment.get("message") or "",
                    "created_time": comment.get("created_time"),
                    "score": int(comment.get("like_count") or 0),
                }
                for comment in comments_data
                if comment.get("message")
            ]
            likes_count = int(((post.get("likes") or {}).get("summary") or {}).get("total_count") or 0)
            comments_count = int(((post.get("comments") or {}).get("summary") or {}).get("total_count") or len(comments_payload))
            shares_count = int((post.get("shares") or {}).get("count") or 0)
            seen_post_ids.add(post_id)
            rows.append(
                {
                    "platform_id": post_id,
                    "post_id": post_id,
                    "title": message[:160],
                    "content": message,
                    "posted_at": posted_at,
                    "author": page_id,
                    "url": post.get("permalink_url") or f"https://www.facebook.com/{post_id}",
                    "comments": comments_payload,
                    "raw_payload": {
                        "platform": "facebook",
                        "page_id": page_id,
                        "query": query_hint,
                        "score": likes_count + shares_count,
                        "likes_count": likes_count,
                        "shares_count": shares_count,
                        "num_comments": comments_count,
                        "comments": comments_payload,
                    },
                    "source_name": "Facebook",
                    "source_type": "social",
                    "source_base_url": "https://www.facebook.com",
                }
            )
            if len(rows) >= limit:
                return rows
    return rows


def build_social_signal_rows(
    asset: CanonicalAsset,
    *,
    since: datetime,
    limit: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    profile = social_query_profile(asset)
    raw_rows = load_recent_social_rows(since=since, limit=max(limit * 10, 600))
    live_rows = _fetch_live_social_rows(asset, since=since, profile=profile, limit=max(16, min(limit, 24)))
    raw_rows = _merge_social_rows(live_rows, raw_rows)
    candidates = _build_social_candidates(asset, raw_rows, profile)
    clusters = _cluster_social_candidates(asset, candidates)
    rows = [
        cluster.row
        for cluster in sorted(
            clusters,
            key=lambda item: (item.attention_pulse, item.engagement_score),
            reverse=True,
        )[:limit]
    ]
    word_cloud = build_social_word_cloud(asset, rows)
    summary = {
        "candidate_posts": len(candidates),
        "signal_clusters": len(rows),
        "attention_pulse": round(_average([cluster.attention_pulse for cluster in clusters]), 4),
        "engagement_score": round(_average([cluster.engagement_score for cluster in clusters]), 4),
        "word_cloud": word_cloud,
    }
    trend_row = build_google_trends_signal(asset)
    if trend_row is not None:
        rows = [trend_row, *rows][:limit]
        summary["trend_spike"] = trend_row.get("raw_payload", {}).get("message_module_metadata", {}).get("spike_ratio")
    return rows, summary


def build_social_word_cloud(asset: CanonicalAsset, rows: list[dict[str, Any]], *, limit: int = 20) -> list[dict[str, Any]]:
    tokens = Counter()
    alias_tokens = {token for alias in asset.aliases for token in _tokenize(alias)}
    alias_tokens.update(_tokenize(asset.display_name))
    alias_tokens.update(_tokenize(asset.symbol))
    for row in rows:
        raw_payload = _coerce_payload(row.get("raw_payload"))
        metadata = raw_payload.get("message_module_metadata") if isinstance(raw_payload, dict) else {}
        seeded_terms = metadata.get("word_terms") if isinstance(metadata, dict) else None
        if isinstance(seeded_terms, list):
            for term in seeded_terms:
                term_text = str(term or "").strip().lower()
                if _is_supported_social_term(term_text, alias_tokens=alias_tokens):
                    tokens[term_text] += 2
        text = " ".join([row.get("title") or "", row.get("news_content") or row.get("content") or ""])
        for token in _tokenize(text):
            if not _is_supported_social_term(token, alias_tokens=alias_tokens):
                continue
            tokens[token] += 1
    top_terms = tokens.most_common(limit)
    if not top_terms:
        return []
    max_weight = max(weight for _term, weight in top_terms) or 1
    return [
        {
            "text": term,
            "weight": weight,
            "normalized_weight": round(weight / max_weight, 4),
        }
        for term, weight in top_terms
    ]


def build_social_module_insights(articles: list[Any]) -> dict[str, Any]:
    platform_counts: Counter[str] = Counter()
    total_posts = 0
    attention_values: list[float] = []
    engagement_values: list[float] = []
    word_cloud_tokens: Counter[str] = Counter()
    for article in articles:
        metadata = getattr(article, "module_metadata", None) or {}
        platform = str(metadata.get("platform") or metadata.get("source_kind") or "").strip()
        if platform:
            platform_counts[platform] += 1
        total_posts += int(metadata.get("post_count") or metadata.get("cluster_size") or 1)
        if metadata.get("attention_pulse") is not None:
            attention_values.append(float(metadata.get("attention_pulse")))
        if metadata.get("engagement_score") is not None:
            engagement_values.append(float(metadata.get("engagement_score")))
        signed_impact = abs(
            float(
                getattr(article, "signed_impact_calibrated", None)
                if getattr(article, "signed_impact_calibrated", None) is not None
                else getattr(article, "signed_impact_raw", 0.0) or 0.0
            )
        )
        signal_weight = max(
            1,
            int(
                round(
                    signed_impact
                    + float(metadata.get("attention_pulse") or 1.0) * 2.0
                    + float(metadata.get("engagement_score") or 0.0)
                    + min(float(metadata.get("post_count") or metadata.get("cluster_size") or 1.0), 6.0) * 0.4
                    - float(metadata.get("noise_penalty") or 0.0) * 5.0
                )
            ),
        )
        for token in metadata.get("word_terms") or []:
            term = str(token or "").strip().lower()
            if _is_supported_social_term(term):
                word_cloud_tokens[term] += signal_weight
    return {
        "post_volume": total_posts,
        "attention_pulse": round(_average(attention_values), 4) if attention_values else None,
        "engagement_score": round(_average(engagement_values), 4) if engagement_values else None,
        "top_platforms": [{"platform": key, "count": count} for key, count in platform_counts.most_common(4)],
        "word_cloud": [
            {
                "text": term,
                "weight": count,
                "normalized_weight": round(count / max(word_cloud_tokens.values()), 4),
            }
            for term, count in word_cloud_tokens.most_common(18)
        ] if word_cloud_tokens else [],
    }


def _government_country_scale_rank(country_code: str) -> int:
    normalized = _normalize_government_country_code(country_code)
    try:
        return _GOVERNMENT_COUNTRY_SCALE_ORDER.index(normalized)
    except ValueError:
        return len(_GOVERNMENT_COUNTRY_SCALE_ORDER) + 100


def _government_country_sort_key(country_code: str, *, preferred_codes: Optional[set[str]] = None) -> tuple[int, int, str]:
    normalized = _normalize_government_country_code(country_code)
    return (
        0 if preferred_codes and normalized in preferred_codes else 1,
        _government_country_scale_rank(normalized),
        normalized,
    )


def _government_lens_sort_key(item: dict[str, Any], *, preferred_codes: Optional[set[str]] = None) -> tuple[int, int, float, float, int, str]:
    country_code = _normalize_government_country_code(str(item.get("country_code") or ""))
    directness = str(item.get("directness") or "").strip().lower()
    impact_factor = float(item.get("asset_impact_factor") or 0.0)
    impact_score = abs(float(item.get("impact_score") or 0.0))
    metric_weight = 0 if item.get("metric_name") else 1
    return (
        0 if preferred_codes and country_code in preferred_codes else 1,
        _GOVERNMENT_DIRECTNESS_PRIORITY.get(directness, 20),
        -impact_factor,
        -impact_score,
        metric_weight,
        country_code,
    )


def build_government_module_insights(articles: list[Any], asset: Optional[CanonicalAsset] = None) -> dict[str, Any]:
    institutions: Counter[str] = Counter()
    countries: Counter[str] = Counter()
    direct_hits = 0
    policy_lenses: list[dict[str, Any]] = []
    institution_countries: dict[str, str] = {}
    preferred_codes = {
        _normalize_government_country_code(code)
        for code in (_government_focus_country_codes(asset) if asset is not None else [])
        if code
    }
    seen_lenses: set[tuple[str, str, str]] = set()
    for article in articles:
        metadata = getattr(article, "module_metadata", None) or {}
        institution = str(metadata.get("institution_name") or "").strip()
        country = str(metadata.get("country_code") or "").strip()
        if institution:
            institutions[institution] += 1
            institution_countries.setdefault(institution, country)
        if country:
            countries[country] += 1
        if (metadata.get("policy_match_score") or 0) >= 0.7:
            direct_hits += 1
        lens_key = (
            str(metadata.get("country_code") or ""),
            str(metadata.get("metric_name") or metadata.get("source_kind") or ""),
            str(metadata.get("asset_lens_title") or ""),
        )
        if metadata.get("asset_lens_title") and lens_key not in seen_lenses:
            seen_lenses.add(lens_key)
            policy_lenses.append(
                {
                    "title": metadata.get("asset_lens_title"),
                    "country_code": metadata.get("country_code"),
                    "country_name": metadata.get("country_name"),
                    "metric_name": metadata.get("metric_name"),
                    "metric_label": metadata.get("metric_label"),
                    "metric_value": metadata.get("metric_value"),
                    "previous_value": metadata.get("previous_value"),
                    "unit": metadata.get("unit"),
                    "sentiment_label": metadata.get("sentiment_label"),
                    "analysis_note": metadata.get("analysis_note") or getattr(article, "summary", None),
                    "asset_effect": metadata.get("asset_effect"),
                    "directness": metadata.get("directness"),
                    "asset_impact_factor": metadata.get("asset_impact_factor"),
                    "published_at": getattr(article, "published_at", None),
                    "impact_score": getattr(article, "signed_impact_raw", None),
                }
            )
    policy_lenses.sort(
        key=lambda item: _government_lens_sort_key(item, preferred_codes=preferred_codes),
    )
    top_institutions = sorted(
        institutions.items(),
        key=lambda item: (
            * _government_country_sort_key(institution_countries.get(item[0]) or "", preferred_codes=preferred_codes),
            -item[1],
            item[0],
        ),
    )
    macro_countries = sorted(
        countries.items(),
        key=lambda item: (
            * _government_country_sort_key(item[0], preferred_codes=preferred_codes),
            -item[1],
        ),
    )
    return {
        "institution_count": len(institutions),
        "country_count": len(countries),
        "direct_policy_hits": direct_hits,
        "top_institutions": [{"institution": key, "count": count} for key, count in top_institutions[:5]],
        "policy_lenses": policy_lenses[:6],
        "macro_countries": [{"country_code": key, "count": count} for key, count in macro_countries[:6]],
    }


def fetch_government_articles(asset: CanonicalAsset, *, lookback_hours: int) -> list[ProviderRunResult]:
    selected_sources = _select_government_sources(asset)
    since = datetime.now(timezone.utc) - timedelta(hours=max(lookback_hours, 24))
    provider_results: list[ProviderRunResult] = []
    for source in selected_sources:
        try:
            items = _fetch_government_source_items(asset, source, since=since)
            provider_results.append(
                ProviderRunResult(
                    name=f"{source['institution_name']} ({source['country_code']})",
                    status="ok" if items else "failed",
                    items=items,
                    errors=[] if items else ["No official items matched this asset in the selected window."],
                )
            )
        except Exception as exc:  # pragma: no cover - network/runtime dependent
            logger.warning(
                "Government source fetch failed for %s (%s): %s",
                source.get("institution_name"),
                source.get("country_code"),
                exc,
            )
            provider_results.append(
                ProviderRunResult(
                    name=f"{source['institution_name']} ({source['country_code']})",
                    status="failed",
                    items=[],
                    errors=[str(exc)],
                )
            )
    provider_results.extend(_build_government_macro_provider_results(asset, since=since))
    return provider_results


def _load_mock_government_data() -> dict[str, Any]:
    global _GOVERNMENT_MOCK_CACHE
    if _GOVERNMENT_MOCK_CACHE is not None:
        return _GOVERNMENT_MOCK_CACHE
    try:
        _GOVERNMENT_MOCK_CACHE = json.loads(_GOVERNMENT_MOCK_PATH.read_text(encoding="utf-8"))
    except Exception:
        _GOVERNMENT_MOCK_CACHE = {}
    return _GOVERNMENT_MOCK_CACHE


def _government_table_exists(table_name: str) -> bool:
    try:
        with get_cursor() as cursor:
            cursor.execute("SELECT to_regclass(%s)", (table_name,))
            row = cursor.fetchone()
            if not row:
                return False
            return bool(row[0])
    except Exception:
        return False


def _load_government_country_overviews() -> list[dict[str, Any]]:
    if _government_table_exists("government.country_sentiment") and _government_table_exists("government.countries"):
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT DISTINCT ON (cs.country_code)
                        cs.country_code,
                        c.country_name,
                        c.region,
                        cs.overall_score,
                        cs.overall_label,
                        cs.positive_count,
                        cs.neutral_count,
                        cs.negative_count,
                        cs.analyzed_at
                    FROM government.country_sentiment cs
                    JOIN government.countries c ON c.country_code = cs.country_code
                    WHERE c.is_active = TRUE
                    ORDER BY cs.country_code, cs.analyzed_at DESC
                    """
                )
                return cursor.fetchall() or []
        except Exception:
            pass
    mock_data = _load_mock_government_data()
    countries = ((mock_data.get("countries") or {}).get("countries") or [])
    return [dict(item) for item in countries]


def _load_government_country_detail(country_code: str) -> Optional[dict[str, Any]]:
    normalized = _normalize_government_country_code(country_code)
    if (
        _government_table_exists("government.metric_sentiment")
        and _government_table_exists("government.country_sentiment")
        and _government_table_exists("government.countries")
    ):
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT country_code, country_name, region
                    FROM government.countries
                    WHERE country_code = %s AND is_active = TRUE
                    """,
                    (normalized,),
                )
                country = cursor.fetchone()
                if country:
                    cursor.execute(
                        """
                        SELECT DISTINCT ON (ms.metric_name)
                            ms.metric_name,
                            ms.sentiment_label,
                            ms.sentiment_score,
                            ms.analysis_note,
                            ms.analyzed_at,
                            ms.data_date,
                            mm.metric_value,
                            mm.previous_value,
                            mm.unit,
                            mm.source
                        FROM government.metric_sentiment ms
                        LEFT JOIN government.macro_metrics mm
                          ON mm.country_code = ms.country_code
                         AND mm.metric_name = ms.metric_name
                         AND mm.data_date = ms.data_date
                        WHERE ms.country_code = %s
                        ORDER BY ms.metric_name, ms.analyzed_at DESC
                        """,
                        (normalized,),
                    )
                    metrics = cursor.fetchall() or []
                    cursor.execute(
                        """
                        SELECT overall_score, overall_label, positive_count, neutral_count, negative_count, analyzed_at
                        FROM government.country_sentiment
                        WHERE country_code = %s
                        ORDER BY analyzed_at DESC
                        LIMIT 1
                        """,
                        (normalized,),
                    )
                    overall = cursor.fetchone() or {}
                    return {"country": dict(country), "overall": dict(overall), "metrics": [dict(item) for item in metrics]}
        except Exception:
            pass
    mock_data = _load_mock_government_data()
    detail = (mock_data.get("country_details") or {}).get(normalized)
    if detail:
        return dict(detail)
    overviews = {str(item.get("country_code") or ""): item for item in _load_government_country_overviews()}
    overview = overviews.get(normalized)
    if not overview:
        return None
    return {
        "country": {
            "code": normalized,
            "name": overview.get("country_name") or _GOVERNMENT_COUNTRY_NAME_OVERRIDES.get(normalized) or normalized,
            "region": overview.get("region"),
        },
        "overall": {
            "score": float(overview.get("overall_score") or 0.0),
            "label": overview.get("overall_label") or "neutral",
            "positive_count": int(overview.get("positive_count") or 0),
            "neutral_count": int(overview.get("neutral_count") or 0),
            "negative_count": int(overview.get("negative_count") or 0),
            "analyzed_at": overview.get("analyzed_at"),
        },
        "metrics": [],
    }


def _normalize_government_country_code(country_code: str) -> str:
    normalized = str(country_code or "").strip().upper()
    if normalized == "UK":
        return "GB"
    if normalized == "EU":
        return "EZ"
    return normalized


def _forex_base_country_codes(asset: CanonicalAsset) -> set[str]:
    if asset.asset_type != "forex" or len(asset.symbol) != 6:
        return set()
    return {
        _normalize_government_country_code(code)
        for code in _FOREX_COUNTRY_CODES.get(asset.symbol[:3], ())
        if code
    }


def _forex_quote_country_codes(asset: CanonicalAsset) -> set[str]:
    if asset.asset_type != "forex" or len(asset.symbol) != 6:
        return set()
    return {
        _normalize_government_country_code(code)
        for code in _FOREX_COUNTRY_CODES.get(asset.symbol[3:], ())
        if code
    }


def _government_focus_country_codes(asset: CanonicalAsset) -> list[str]:
    if asset.asset_type == "forex" and len(asset.symbol) == 6:
        return sorted({*_forex_base_country_codes(asset), *_forex_quote_country_codes(asset)})
    hinted = _GOVERNMENT_COUNTRY_LENS_HINTS.get(asset.symbol)
    if hinted:
        return [_normalize_government_country_code(code) for code in hinted]
    if asset.asset_type == "stock":
        return ["US"]
    if asset.asset_type == "crypto":
        return ["US", "GB", "SG"]
    if asset.asset_type == "futures":
        return ["US", "GB", "CH"]
    return ["US"]


def _government_metric_relevance(asset: CanonicalAsset, metric_name: str, country_code: str) -> float:
    metric_weight = (_GOVERNMENT_METRIC_PRIORITY.get(asset.asset_type, {}) or {}).get(metric_name, 0.16)
    if asset.symbol == "NVDA" and country_code in {"US", "CN", "KR", "JP"}:
        metric_weight += 0.06
    if asset.asset_type == "crypto" and country_code in {"US", "SG", "GB"}:
        metric_weight += 0.04
    return min(0.72, round(metric_weight, 4))


def _government_asset_effect(asset: CanonicalAsset, *, country_code: str, country_name: str, sentiment_label: str, metric_name: Optional[str] = None) -> str:
    sentiment = str(sentiment_label or "neutral").lower()
    if asset.asset_type == "forex" and len(asset.symbol) == 6:
        normalized_country = _normalize_government_country_code(country_code)
        base_codes = _forex_base_country_codes(asset)
        quote_codes = _forex_quote_country_codes(asset)
        if normalized_country in base_codes:
            if sentiment == "positive":
                return f"{country_name} policy conditions are supportive for the base currency in {asset.display_name}."
            if sentiment == "negative":
                return f"{country_name} policy conditions are a headwind for the base currency in {asset.display_name}."
            return f"{country_name} policy conditions leave the base currency in {asset.display_name} balanced."
        if normalized_country in quote_codes:
            if sentiment == "positive":
                return f"{country_name} policy conditions strengthen the quote side and weigh on {asset.display_name}."
            if sentiment == "negative":
                return f"{country_name} policy conditions soften the quote side and support {asset.display_name}."
            return f"{country_name} policy conditions leave the quote side of {asset.display_name} balanced."
    if asset.asset_type == "stock":
        if sentiment == "positive":
            return f"The macro backdrop is supportive for {asset.display_name} valuations and demand."
        if sentiment == "negative":
            return f"The macro backdrop is a headwind for {asset.display_name} valuations and sector demand."
        return f"The macro backdrop leaves {asset.display_name} balanced for now."
    if asset.asset_type == "crypto":
        if sentiment == "positive":
            return f"The policy backdrop is supportive for {asset.display_name} liquidity and risk appetite."
        if sentiment == "negative":
            return f"The policy backdrop is a headwind for {asset.display_name} liquidity and risk appetite."
        return f"The policy backdrop is mixed for {asset.display_name}."
    if asset.symbol == "GOLD":
        if sentiment == "positive":
            return f"The latest government backdrop is supportive for gold demand and reserve appetite."
        if sentiment == "negative":
            return f"The latest government backdrop is a headwind for gold pricing and reserve demand."
        return "The latest government backdrop is balanced for gold."
    if sentiment == "positive":
        return f"The latest government backdrop is supportive for {asset.display_name}."
    if sentiment == "negative":
        return f"The latest government backdrop is a headwind for {asset.display_name}."
    return f"The latest government backdrop is mixed for {asset.display_name}."


def _government_directness(asset: CanonicalAsset, *, country_code: str, metric_name: Optional[str] = None) -> str:
    normalized_country = _normalize_government_country_code(country_code)
    if asset.asset_type == "forex":
        quote_codes = _forex_quote_country_codes(asset)
        if normalized_country in quote_codes:
            return "quote-currency-lens"
        return "base-currency-lens"
    if asset.asset_type == "stock":
        return "valuation-lens" if metric_name in {"interest_rate", "bond_yield_10y"} else "growth-lens"
    if asset.asset_type == "crypto":
        return "liquidity-lens" if metric_name in {"interest_rate", "bond_yield_10y", "inflation"} else "policy-lens"
    if asset.symbol == "GOLD":
        return "real-rate-lens" if metric_name in {"interest_rate", "bond_yield_10y", "inflation"} else "commodity-lens"
    return "macro-lens"


def _government_country_relevance_bonus(asset: CanonicalAsset, country_code: str) -> float:
    normalized_country = _normalize_government_country_code(country_code)
    if asset.asset_type == "market":
        return 0.24
    if asset.asset_type == "forex":
        if normalized_country in _forex_base_country_codes(asset):
            return 0.28
        if normalized_country in _forex_quote_country_codes(asset):
            return 0.26
        return 0.05
    if asset.symbol == "GOLD":
        return 0.2 if normalized_country in {"US", "GB", "CH", "AU", "EZ", "PT"} else 0.07
    if asset.asset_type == "crypto":
        return 0.18 if normalized_country in {"US", "GB", "SG", "EZ"} else 0.06
    if asset.asset_type == "stock":
        return 0.16 if normalized_country in {"US", "CN", "JP", "KR"} else 0.05
    return 0.08


def tune_government_article_for_asset(asset: CanonicalAsset, raw_payload: Optional[dict[str, Any]]) -> dict[str, Any]:
    payload = dict(raw_payload or {})
    metadata = _coerce_payload(payload.get("message_module_metadata"))
    country_code = _normalize_government_country_code(str(metadata.get("country_code") or payload.get("country_code") or ""))
    country_name = str(
        metadata.get("country_name")
        or payload.get("country_name")
        or _GOVERNMENT_COUNTRY_NAME_OVERRIDES.get(country_code)
        or country_code
    ).strip()
    metric_name = str(metadata.get("metric_name") or "").strip().lower()
    metric_label = str(metadata.get("metric_label") or _GOVERNMENT_METRIC_LABELS.get(metric_name) or "Policy Lens").strip()
    sentiment_label = str(metadata.get("sentiment_label") or payload.get("sentiment_label") or "neutral").strip().lower()
    analysis_note = str(metadata.get("analysis_note") or "").strip()
    directness = _government_directness(asset, country_code=country_code, metric_name=metric_name or None)
    asset_effect = (
        "Government macro conditions are shaping broad risk sentiment, rates, and cross-asset pricing."
        if asset.asset_type == "market"
        else _government_asset_effect(
            asset,
            country_code=country_code,
            country_name=country_name,
            sentiment_label=sentiment_label,
            metric_name=metric_name or None,
        )
    )
    country_bonus = _government_country_relevance_bonus(asset, country_code)
    metric_bonus = 0.22 if asset.asset_type == "market" and not metric_name else (
        0.18 if asset.asset_type == "market" else _government_metric_relevance(asset, metric_name, country_code)
    )
    base_bonus = float(payload.get("relevance_bonus") or 0.08)
    relevance_bonus = min(0.78, base_bonus + country_bonus + metric_bonus * 0.72)
    relevance_multiplier = min(
        1.34,
        max(
            float(payload.get("relevance_multiplier") or 1.0),
            1.02 + metric_bonus * 0.2 + country_bonus * 0.12,
        ),
    )
    impact_factor = min(1.45, 0.58 + relevance_bonus + max(0.0, relevance_multiplier - 1.0))
    tuned_metadata = {
        **metadata,
        "country_code": country_code,
        "country_name": country_name,
        "metric_name": metric_name or metadata.get("metric_name"),
        "metric_label": metric_label if metric_name else (metadata.get("metric_label") or metric_label),
        "sentiment_label": sentiment_label,
        "analysis_note": analysis_note,
        "directness": directness,
        "asset_effect": asset_effect,
        "asset_lens_title": (
            f"{country_name} {metric_label} backdrop"
            if asset.asset_type == "market"
            else f"{country_name} {metric_label} lens for {asset.symbol}"
        ),
        "asset_impact_factor": round(impact_factor, 4),
    }
    return {
        "relevance_bonus": round(relevance_bonus, 4),
        "relevance_multiplier": round(relevance_multiplier, 4),
        "source_credibility_override": float(payload.get("source_credibility_override") or 0.9),
        "module_metadata": tuned_metadata,
    }


def _government_metric_item(
    asset: CanonicalAsset,
    *,
    country_code: str,
    country_name: str,
    region: Optional[str],
    metric: dict[str, Any],
) -> DiscoveredArticle:
    metric_name = str(metric.get("metric_name") or "").strip().lower()
    metric_label = _GOVERNMENT_METRIC_LABELS.get(metric_name, metric_name.replace("_", " ").title())
    unit = str(metric.get("unit") or "").strip()
    value = metric.get("metric_value")
    previous_value = metric.get("previous_value")
    sentiment_label = str(metric.get("sentiment_label") or "neutral").lower()
    analysis_note = str(metric.get("analysis_note") or "").strip()
    data_date = _parse_any_datetime(metric.get("data_date"))
    analyzed_at = _parse_any_datetime(metric.get("analyzed_at"))
    published_at = data_date or analyzed_at or datetime.now(timezone.utc)
    source_name = str(metric.get("source") or "government_macro").strip() or "government_macro"
    homepage = _government_source_homepage(country_code)
    title = f"{country_name} {metric_label} update"
    if value is not None:
        title = f"{country_name} {metric_label}: {value}{unit}"
    summary = analysis_note or f"{country_name} {metric_label} snapshot from the government macro dashboard."
    body_parts = [
        f"Government macro update from {country_name}.",
        f"{country_name} {metric_label} is {value}{unit}." if value is not None else f"{country_name} {metric_label} snapshot is available.",
        f"Previous value was {previous_value}{unit}." if previous_value is not None else "",
        summary,
    ]
    if data_date:
        body_parts.append(f"Underlying data date: {data_date.date().isoformat()}.")
    if analyzed_at:
        body_parts.append(f"Dashboard analyzed at: {analyzed_at.date().isoformat()}.")
    policy_match = min(0.94, 0.34 + (_GOVERNMENT_METRIC_PRIORITY.get("forex", {}) or {}).get(metric_name, 0.16))
    metadata = {
        "country_code": country_code,
        "country_name": country_name,
        "country_region": region,
        "institution_name": f"{country_name} Macro Lens",
        "institution_type": "macro_dashboard",
        "source_kind": "macro_metric",
        "metric_name": metric_name,
        "metric_label": metric_label,
        "metric_value": value,
        "previous_value": previous_value,
        "unit": unit,
        "sentiment_label": sentiment_label,
        "analysis_note": summary,
        "policy_match_score": round(policy_match, 4),
        "source_label": source_name,
        "data_date": data_date.isoformat() if data_date else None,
        "analyzed_at": analyzed_at.isoformat() if analyzed_at else None,
        "snapshot_as_of": (data_date or analyzed_at).isoformat() if (data_date or analyzed_at) else None,
        "headline": title,
    }
    return DiscoveredArticle(
        source_name=f"{country_name} Macro Lens",
        source_homepage=homepage,
        title=title,
        url=homepage,
        summary=summary[:1200],
        published_at=published_at,
        body=" ".join(part for part in body_parts if part).strip(),
        discovered_via="government_macro",
        raw_payload={
            "country_code": country_code,
            "country_name": country_name,
            "institution_name": f"{country_name} Macro Lens",
            "institution_type": "macro_dashboard",
            "source_type": "macro_dashboard",
            "policy_match_score": round(policy_match, 4),
            "message_module_metadata": metadata,
            "source_credibility_override": 0.9,
            "relevance_bonus": 0.12,
            "relevance_multiplier": 1.02,
        },
    )


def _government_overview_item(asset: CanonicalAsset, overview: dict[str, Any]) -> DiscoveredArticle:
    country_code = _normalize_government_country_code(str(overview.get("country_code") or ""))
    country_name = str(overview.get("country_name") or _GOVERNMENT_COUNTRY_NAME_OVERRIDES.get(country_code) or country_code).strip()
    region = overview.get("region")
    sentiment_label = str(overview.get("overall_label") or "neutral").lower()
    score_value = float(overview.get("overall_score") or 0.0)
    analyzed_at = _parse_any_datetime(overview.get("analyzed_at"))
    published_at = analyzed_at or datetime.now(timezone.utc)
    homepage = _government_source_homepage(country_code)
    title = f"{country_name} government backdrop"
    summary = (
        f"{country_name} overall government sentiment is {sentiment_label} "
        f"(score {score_value:+.2f}) with {int(overview.get('positive_count') or 0)} positive and "
        f"{int(overview.get('negative_count') or 0)} negative lenses."
    )
    metadata = {
        "country_code": country_code,
        "country_name": country_name,
        "country_region": region,
        "institution_name": f"{country_name} Macro Lens",
        "institution_type": "macro_dashboard",
        "source_kind": "macro_overview",
        "sentiment_label": sentiment_label,
        "analysis_note": summary,
        "policy_match_score": 0.62,
        "overview_score": round(score_value, 4),
        "positive_count": int(overview.get("positive_count") or 0),
        "neutral_count": int(overview.get("neutral_count") or 0),
        "negative_count": int(overview.get("negative_count") or 0),
        "analyzed_at": analyzed_at.isoformat() if analyzed_at else None,
        "snapshot_as_of": analyzed_at.isoformat() if analyzed_at else None,
        "headline": title,
    }
    return DiscoveredArticle(
        source_name=f"{country_name} Macro Lens",
        source_homepage=homepage,
        title=title,
        url=homepage,
        summary=summary[:1200],
        published_at=published_at,
        body=summary,
        discovered_via="government_macro_overview",
        raw_payload={
            "country_code": country_code,
            "country_name": country_name,
            "institution_name": f"{country_name} Macro Lens",
            "institution_type": "macro_dashboard",
            "source_type": "macro_dashboard",
            "policy_match_score": 0.62,
            "message_module_metadata": metadata,
            "source_credibility_override": 0.88,
            "relevance_bonus": 0.08,
            "relevance_multiplier": 1.0,
        },
    )


def _build_government_macro_provider_results(asset: CanonicalAsset, *, since: datetime) -> list[ProviderRunResult]:
    overviews = {
        _normalize_government_country_code(str(item.get("country_code") or "")): item
        for item in _load_government_country_overviews()
    }
    mock_data = _load_mock_government_data()
    detail_keys = {
        _normalize_government_country_code(str(key or ""))
        for key in (mock_data.get("country_details") or {}).keys()
    }
    preferred_codes = [_normalize_government_country_code(code) for code in _government_focus_country_codes(asset)]
    country_codes = sorted(
        {code for code in [*overviews.keys(), *detail_keys] if code},
        key=lambda code: (
            0 if code in preferred_codes else 1,
            0 if code in {"US", "EZ", "GB", "CN", "JP", "AU", "CH", "SG", "CA", "NZ", "IN"} else 1,
            code,
        ),
    )
    provider_results: list[ProviderRunResult] = []
    for country_code in country_codes:
        overview = overviews.get(country_code)
        detail = _load_government_country_detail(country_code)
        if detail is None and overview is None:
            continue
        country = (detail or {}).get("country") or {}
        country_name = str(country.get("name") or country.get("country_name") or (overview or {}).get("country_name") or _GOVERNMENT_COUNTRY_NAME_OVERRIDES.get(country_code) or country_code).strip()
        region = country.get("region") or (overview or {}).get("region")
        items: list[DiscoveredArticle] = []
        metrics = list((detail or {}).get("metrics") or [])
        for metric in metrics:
            metric_name = str(metric.get("metric_name") or "").strip().lower()
            if not metric_name:
                continue
            items.append(
                _government_metric_item(
                    asset,
                    country_code=country_code,
                    country_name=country_name,
                    region=region,
                    metric=metric,
                )
            )
        if not items and overview:
            items.append(_government_overview_item(asset, overview))
        provider_results.append(
            ProviderRunResult(
                name=f"{country_name} Macro Lens",
                status="ok" if items else "failed",
                items=items,
                errors=[] if items else ["No macro dashboard lenses matched this asset yet."],
                used_fallback=bool(overview and not metrics),
                discovered_via="macro_dashboard",
            )
        )
    return provider_results


def build_government_raw_payload(asset: CanonicalAsset, source: dict[str, Any], article: dict[str, Any], match_score: float) -> dict[str, Any]:
    text = f"{article.get('title', '')} {article.get('summary', '')}"
    policy_score = min(1.0, match_score + 0.18 * _keyword_hits(text, _GOVERNMENT_POLICY_KEYWORDS))
    source_kind = "official_policy"
    if _contains_any(text, ("crypto", "digital asset", "stablecoin", "token", "virtual asset")):
        source_kind = "official_regulation"
    elif _contains_any(text, ("gold", "reserve", "bullion")):
        source_kind = "official_reserve"
    return {
        "country_code": source.get("country_code"),
        "country_name": source.get("country_name"),
        "institution_name": source.get("institution_name"),
        "institution_type": source.get("institution_type", "government"),
        "source_type": source.get("source_type") or article.get("source_type") or "rss",
        "policy_match_score": round(policy_score, 4),
        "message_module_metadata": {
            "country_code": source.get("country_code"),
            "country_name": source.get("country_name"),
            "institution_name": source.get("institution_name"),
            "institution_type": source.get("institution_type", "government"),
            "source_kind": source_kind,
            "source_homepage": source.get("homepage"),
            "source_url": article.get("url"),
            "headline": article.get("title"),
            "analysis_note": article.get("summary"),
            "policy_match_score": round(policy_score, 4),
        },
        "source_credibility_override": 0.94,
        "relevance_bonus": 0.08,
        "relevance_multiplier": 1.02,
    }


def build_google_trends_signal(asset: CanonicalAsset) -> Optional[dict[str, Any]]:
    keyword = social_query_profile(asset).get("trend_keyword")
    if not keyword:
        return None
    try:
        from pytrends.request import TrendReq  # type: ignore
    except Exception:
        return None
    try:
        pytrends = TrendReq(hl="en-US", tz=0)
        pytrends.build_payload([keyword], timeframe="now 7-d")
        interest = pytrends.interest_over_time()
    except Exception as exc:  # pragma: no cover - network/runtime dependent
        logger.info("Google Trends fetch skipped for %s: %s", asset.symbol, exc)
        return None
    if interest is None or interest.empty or keyword not in interest.columns:
        return None
    values = [int(value) for value in interest[keyword].tolist() if value is not None]
    if len(values) < 5:
        return None
    current = float(values[-1])
    baseline = float(sum(values[:-1]) / max(len(values) - 1, 1))
    if baseline <= 0:
        return None
    spike_ratio = current / baseline
    if spike_ratio < 1.35 and current < 55:
        return None
    attention_multiplier = min(1.45, 0.9 + (spike_ratio - 1.0) * 0.35 + current / 250.0)
    text = (
        f"Google search attention for {asset.display_name} accelerated to an interest score of {int(current)} "
        f"versus a recent baseline of {baseline:.1f}. Search attention can amplify short-term social momentum."
    )
    return {
        "title": f"Search attention spikes for {asset.display_name}",
        "news_content": text,
        "content": text,
        "url": f"https://trends.google.com/trends/explore?q={keyword.replace(' ', '+')}",
        "published_at": datetime.now(timezone.utc),
        "created_at": datetime.now(timezone.utc),
        "source_name": "Google Trends",
        "raw_payload": {
            "message_module_metadata": {
                "platform": "google_trends",
                "source_kind": "Google Trends",
                "attention_pulse": round(attention_multiplier, 4),
                "engagement_score": round(current / 100.0, 4),
                "post_count": 1,
                "word_terms": _tokenize(keyword),
                "spike_ratio": round(spike_ratio, 4),
                "current_interest": round(current, 2),
                "baseline_interest": round(baseline, 2),
            },
            "source_credibility_override": _SOCIAL_PLATFORM_BASE_CREDIBILITY["google_trends"],
            "relevance_bonus": 0.18 if asset.asset_type in {"crypto", "stock"} else 0.1,
            "relevance_multiplier": round(attention_multiplier, 4),
        },
    }


def _select_government_sources(asset: CanonicalAsset) -> list[dict[str, Any]]:
    preferred_codes = {_normalize_government_country_code(code) for code in _government_focus_country_codes(asset)}
    selected = list(_GOVERNMENT_RSS_SOURCES)
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for source in [*selected, *_GOVERNMENT_HTML_FALLBACK_ITEMS]:
        key = (str(source.get("country_code") or ""), str(source.get("institution_name") or ""))
        deduped.setdefault(key, source)
    ordered = list(deduped.values())
    ordered.sort(
        key=lambda source: (
            0 if _normalize_government_country_code(str(source.get("country_code") or "")) in preferred_codes else 1,
            str(source.get("country_name") or ""),
            str(source.get("institution_name") or ""),
        )
    )
    return ordered


def _country_codes_for_asset(asset: CanonicalAsset) -> set[str]:
    if asset.asset_type == "forex" and len(asset.symbol) == 6:
        base = asset.symbol[:3]
        quote = asset.symbol[3:]
        return set(_FOREX_COUNTRY_CODES.get(base, ())) | set(_FOREX_COUNTRY_CODES.get(quote, ()))
    if asset.asset_type == "stock":
        return {"US"}
    if asset.asset_type == "futures" and asset.symbol == "GOLD":
        return {"US", "EU", "UK", "CH", "PT"}
    if asset.asset_type == "crypto":
        return {"US", "EU", "UK", "SG"}
    return set()


def _fetch_government_source_items(asset: CanonicalAsset, source: dict[str, Any], *, since: datetime) -> list[DiscoveredArticle]:
    items: list[DiscoveredArticle] = []
    items.extend(_fetch_rss_items(asset, source, since=since))
    items.extend(_direct_government_items(asset, source, since=since))
    deduped: dict[tuple[str, str], DiscoveredArticle] = {}
    for item in items:
        key = (normalize_canonical_url(item.url), title_hash(item.title))
        deduped[key] = item
    return sorted(
        deduped.values(),
        key=lambda entry: entry.published_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )[:12]


def _fetch_rss_items(asset: CanonicalAsset, source: dict[str, Any], *, since: datetime) -> list[DiscoveredArticle]:
    rss_url = source.get("rss_url")
    if not rss_url:
        return []
    xml_text = _download_text(rss_url)
    if not xml_text:
        return []
    root = ElementTree.fromstring(xml_text)
    items: list[DiscoveredArticle] = []
    entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for entry in entries:
        title = _first_text(entry, ("title", "{http://www.w3.org/2005/Atom}title"))
        link = _first_link(entry)
        summary = _first_text(
            entry,
            (
                "description",
                "summary",
                "{http://www.w3.org/2005/Atom}summary",
                "{http://www.w3.org/2005/Atom}content",
            ),
        )
        published = _parse_any_datetime(
            _first_text(
                entry,
                (
                    "pubDate",
                    "published",
                    "updated",
                    "{http://www.w3.org/2005/Atom}published",
                    "{http://www.w3.org/2005/Atom}updated",
                ),
            )
        )
        if not title or not link:
            continue
        if published and published < since:
            continue
        match_score = _government_official_match_score(asset, source, title=title, summary=summary)
        if match_score < 0.08:
            continue
        raw_payload = build_government_raw_payload(asset, source, {"title": title, "summary": summary, "url": link}, match_score)
        items.append(
            DiscoveredArticle(
                source_name=f"{source['institution_name']} ({source['country_code']})",
                source_homepage=source.get("homepage") or source.get("rss_url") or "",
                title=_clean_text(title),
                url=link,
                summary=_clean_text(summary)[:1200],
                published_at=published,
                body=_clean_text(summary)[:2500],
                discovered_via="rss",
                raw_payload=raw_payload,
            )
        )
    return items


def _direct_government_items(asset: CanonicalAsset, source: dict[str, Any], *, since: datetime) -> list[DiscoveredArticle]:
    out: list[DiscoveredArticle] = []
    for item in source.get("direct_items") or []:
        published = _parse_any_datetime(item.get("published_at"))
        if published and published < since - timedelta(days=60):
            continue
        title = str(item.get("title") or "").strip()
        summary = str(item.get("summary") or "").strip()
        match_score = _government_official_match_score(asset, source, title=title, summary=summary)
        if match_score < 0.06:
            continue
        out.append(
            DiscoveredArticle(
                source_name=f"{source['institution_name']} ({source['country_code']})",
                source_homepage=source.get("homepage") or "",
                title=title,
                url=str(item.get("url") or "").strip(),
                summary=summary,
                published_at=published,
                body=summary,
                discovered_via="official_direct",
                raw_payload=build_government_raw_payload(asset, source, item, match_score),
            )
        )
    return out


def _build_social_candidates(asset: CanonicalAsset, rows: list[dict[str, Any]], profile: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    keyword_terms = {term.lower() for term in profile.get("keywords") or []}
    preferred_subreddits = {sub.lower() for sub in profile.get("subreddits") or []}
    for row in rows:
        payload = _coerce_payload(row.get("raw_payload")) or _coerce_payload(row.get("clean_payload"))
        title = _clean_text(row.get("title"))
        platform = _social_platform(row, payload)
        raw_body = _clean_text(row.get("content"))
        raw_comments = _flatten_social_comments(row.get("comments"), payload.get("comments"))
        body = _sanitize_social_body(title=title, body=raw_body, platform=platform)
        comments_text = _sanitize_social_comments(raw_comments, platform=platform)
        combined = " ".join(part for part in [title, body, comments_text] if part).strip()
        if not combined:
            continue
        source_name = str(row.get("source_name") or platform.title()).strip() or platform.title()
        relevance = compute_relevance(asset, title=title, body=combined[:6000], summary=body[:400])
        title_or_query = " ".join(
            part
            for part in [
                str(payload.get("query") or payload.get("search_query") or ""),
                str(payload.get("subreddit") or ""),
                title,
            ]
            if part
        ).lower()
        query_hint_hits = _keyword_hits(title_or_query, keyword_terms) if keyword_terms else 0
        preferred_subreddit = str(payload.get("subreddit") or row.get("source_name") or "").strip().lower() in preferred_subreddits
        if relevance.relevance < 0.12 and query_hint_hits == 0 and not preferred_subreddit:
            continue
        engagement = _social_engagement_score(platform, payload)
        focus_penalty = _social_asset_focus_penalty(
            asset,
            title=title,
            body=raw_body or body,
            payload=payload,
        )
        stock_context_penalty = _social_stock_context_penalty(
            asset,
            profile=profile,
            title=title,
            body=raw_body or body,
            payload=payload,
        )
        noise_penalty = min(
            0.72,
            _social_noise_penalty(title=title, body=raw_body or body, platform=platform, engagement=engagement)
            + focus_penalty
            + stock_context_penalty,
        )
        informative_tokens = len(_tokenize(" ".join(part for part in [body, comments_text] if part)))
        if (focus_penalty + stock_context_penalty) >= 0.24 and relevance.relevance < 0.42 and engagement < 4.5:
            continue
        if relevance.relevance < 0.18 and noise_penalty >= 0.35:
            continue
        if relevance.relevance < 0.24 and noise_penalty >= 0.3:
            continue
        if asset.asset_type == "stock" and stock_context_penalty >= 0.2 and relevance.relevance < 0.45:
            continue
        if platform == "youtube" and informative_tokens < 18 and noise_penalty >= 0.32:
            continue
        posted_at = _parse_any_datetime(row.get("posted_at")) or _parse_any_datetime(row.get("created_at")) or datetime.now(timezone.utc)
        canonical_url = normalize_canonical_url(str(row.get("url") or payload.get("url") or ""))
        if not canonical_url:
            canonical_url = f"{platform}:{row.get('platform_id') or row.get('post_id')}"
        out.append(
            {
                "post_id": row.get("post_id"),
                "platform_id": row.get("platform_id"),
                "platform": platform,
                "source_name": source_name,
                "subreddit": payload.get("subreddit"),
                "author": row.get("author"),
                "title": title,
                "body": body,
                "comments_text": comments_text,
                "combined_text": combined,
                "posted_at": posted_at,
                "url": canonical_url,
                "relevance": relevance.relevance,
                "matched_aliases": relevance.matched_aliases,
                "engagement_score": engagement,
                "noise_penalty": noise_penalty,
                "focus_penalty": focus_penalty,
                "payload": payload,
                "top_terms": _top_social_terms(asset, title, body, comments_text),
            }
        )
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for candidate in out:
        key = (candidate["url"], title_hash(candidate["title"]))
        current = deduped.get(key)
        if current is None or (candidate["engagement_score"] * max(candidate["relevance"], 0.12)) > (
            current["engagement_score"] * max(current["relevance"], 0.12)
        ):
            deduped[key] = candidate
    return list(deduped.values())


def _cluster_social_candidates(asset: CanonicalAsset, candidates: list[dict[str, Any]]) -> list[SocialClusterRow]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        posted_at = candidate["posted_at"]
        bucket = posted_at.replace(minute=0, second=0, microsecond=0, hour=(posted_at.hour // 6) * 6)
        primary_topic = (candidate["matched_aliases"][0] if candidate["matched_aliases"] else "") or str(candidate["payload"].get("query") or candidate["payload"].get("search_query") or "").lower()
        title_signature = " ".join(_tokenize(candidate["title"])[:4]) or "topic"
        cluster_key = f"{candidate['platform']}|{bucket.isoformat()}|{primary_topic}|{title_signature}"
        grouped[cluster_key].append(candidate)

    clusters: list[SocialClusterRow] = []
    for cluster_key, cluster_items in grouped.items():
        ranked = sorted(
            cluster_items,
            key=lambda item: (item["engagement_score"] * max(item["relevance"], 0.15), item["posted_at"]),
            reverse=True,
        )
        representative = ranked[0]
        cluster_size = len(ranked)
        total_engagement = sum(float(item["engagement_score"]) for item in ranked)
        avg_noise = _average([float(item["noise_penalty"]) for item in ranked])
        attention_pulse = min(1.55, 0.85 + 0.20 * math.log1p(cluster_size) + 0.12 * math.log1p(max(total_engagement, 0.0)))
        relevance_bonus = min(0.24, 0.06 * math.log1p(cluster_size) + max(0.0, attention_pulse - 1.0) * 0.12 - avg_noise * 0.16)
        relevance_multiplier = min(1.45, max(0.82, 1.0 + (attention_pulse - 1.0) * 0.25 - avg_noise * 0.22))
        raw_payload = {
            "message_module_metadata": {
                "platform": representative["platform"],
                "source_kind": representative["source_name"],
                "subreddit": representative.get("subreddit"),
                "author": representative.get("author"),
                "cluster_size": cluster_size,
                "post_count": cluster_size,
                "engagement_score": round(total_engagement, 4),
                "attention_pulse": round(attention_pulse, 4),
                "noise_penalty": round(avg_noise, 4),
                "word_terms": representative["top_terms"],
                "cluster_signature": cluster_key,
            },
            "source_credibility_override": _social_source_credibility(representative["platform"], total_engagement, avg_noise),
            "relevance_bonus": round(relevance_bonus, 4),
            "relevance_multiplier": round(relevance_multiplier, 4),
        }
        row = {
            "title": representative["title"],
            "news_content": _build_social_cluster_body(ranked),
            "content": _build_social_cluster_body(ranked),
            "published_at": representative["posted_at"],
            "created_at": representative["posted_at"],
            "url": representative["url"],
            "source_name": representative["source_name"],
            "raw_payload": raw_payload,
        }
        clusters.append(
            SocialClusterRow(
                row=row,
                cluster_size=cluster_size,
                engagement_score=round(total_engagement, 4),
                attention_pulse=round(attention_pulse, 4),
            )
        )
    return clusters


def _build_social_cluster_body(cluster_items: list[dict[str, Any]]) -> str:
    representative = cluster_items[0]
    snippets = []
    if representative.get("body"):
        snippets.append(representative["body"][:1200])
    supporting = [item["body"][:320] for item in cluster_items[1:3] if item.get("body")]
    if supporting:
        snippets.append("Supporting chatter: " + " | ".join(supporting))
    comment_summaries = [item["comments_text"][:220] for item in cluster_items[:2] if item.get("comments_text")]
    if comment_summaries:
        snippets.append("Comment tone: " + " | ".join(comment_summaries))
    return "\n\n".join(snippet for snippet in snippets if snippet)


def _social_platform(row: dict[str, Any], payload: dict[str, Any]) -> str:
    source_name = str(row.get("source_name") or "").lower()
    url = str(row.get("url") or payload.get("url") or "").lower()
    if "youtube" in source_name or "youtube.com" in url:
        return "youtube"
    if "facebook" in source_name or "facebook.com" in url or payload.get("platform") == "facebook":
        return "facebook"
    if "trend" in source_name:
        return "google_trends"
    return "reddit"


def _social_engagement_score(platform: str, payload: dict[str, Any]) -> float:
    score = _coerce_float(payload.get("score")) or 0.0
    num_comments = _coerce_float(payload.get("num_comments") or payload.get("comments_count")) or 0.0
    upvote_ratio = _coerce_float(payload.get("upvote_ratio")) or 0.0
    view_count = _coerce_float(payload.get("view_count") or payload.get("views")) or 0.0
    comment_count = _coerce_float(payload.get("commentCount")) or 0.0
    if comment_count and num_comments <= 0:
        num_comments = comment_count
    base = math.log1p(max(score, 0.0)) + 0.9 * math.log1p(max(num_comments, 0.0))
    if platform == "youtube":
        base += 0.25 * math.log1p(max(view_count, 0.0))
    if upvote_ratio > 0:
        base += max(0.0, min(0.35, upvote_ratio - 0.5))
    return round(max(0.05, base), 4)


def _social_noise_penalty(*, title: str, body: str, platform: str, engagement: float) -> float:
    penalty = 0.0
    if len(_tokenize(title)) <= 3:
        penalty += 0.16
    if len(_tokenize(body)) <= 18:
        penalty += 0.14
    if engagement < 0.35:
        penalty += 0.18
    if any(pattern.search(title) or pattern.search(body) for pattern in _SOCIAL_PROMOTION_PATTERNS):
        penalty += 0.24
    if any(pattern.search(title) or pattern.search(body) for pattern in _SOCIAL_GENERIC_PATTERNS):
        penalty += 0.18
    if platform == "youtube" and ("challenge" in body.lower() or "broker" in body.lower()):
        penalty += 0.16
    return round(min(0.62, penalty), 4)


def _social_source_credibility(platform: str, engagement_score: float, noise_penalty: float) -> float:
    base = _SOCIAL_PLATFORM_BASE_CREDIBILITY.get(platform, 0.54)
    boost = min(0.18, 0.035 * math.log1p(max(engagement_score, 0.0)))
    penalty = min(0.22, noise_penalty * 0.5)
    return round(max(0.32, min(0.92, base + boost - penalty)), 4)


def _social_asset_focus_penalty(asset: CanonicalAsset, *, title: str, body: str, payload: dict[str, Any]) -> float:
    text = " ".join(part for part in [title, body, str(payload.get("query") or "")] if part)
    cashtags = {match.strip("$").lower() for match in re.findall(r"\$[A-Za-z]{2,6}\b", text)}
    asset_tokens = {asset.symbol.lower()}
    asset_tokens.update(_tokenize(asset.display_name))
    competitor_cashtags = {tag for tag in cashtags if tag not in asset_tokens}
    penalty = 0.0
    if len(competitor_cashtags) >= 4:
        penalty += 0.22
    if len(competitor_cashtags) >= 8:
        penalty += 0.12
    if asset.asset_type == "stock" and (text.count(",") >= 4 or len(competitor_cashtags) >= 4):
        penalty += 0.1
    if re.search(r"\b(?:what should i do|most trending stocks|most shorted stocks|top \d+ stocks)\b", text, re.IGNORECASE):
        penalty += 0.18
    return round(min(0.46, penalty), 4)


def _social_stock_context_penalty(
    asset: CanonicalAsset,
    *,
    profile: dict[str, Any],
    title: str,
    body: str,
    payload: dict[str, Any],
) -> float:
    if asset.asset_type != "stock":
        return 0.0
    text = " ".join(
        part for part in [title, body, str(payload.get("query") or ""), str(payload.get("subreddit") or "")] if part
    ).lower()
    context_terms = {str(term).strip().lower() for term in profile.get("context_terms") or [] if term}
    finance_terms = {
        str(term).strip().lower()
        for term in (profile.get("finance_terms") or _SOCIAL_DEFAULT_FINANCE_TERMS)
        if str(term).strip()
    }
    consumer_noise_terms = {
        "repair",
        "broken",
        "applecare",
        "airpods",
        "ipad question",
        "support",
        "driver issue",
        "windows install",
        "tv app",
        "sleeping",
        "battery",
    }
    context_hits = _keyword_hits(text, context_terms) if context_terms else 0
    finance_hits = _keyword_hits(text, finance_terms)
    penalty = 0.0
    if context_hits == 0:
        penalty += 0.14
    if finance_hits == 0:
        penalty += 0.16
    if any(term in text for term in consumer_noise_terms):
        penalty += 0.18
    if re.search(r"\b(?:how do i fix|tech support|help me fix|repair shop|controller|headphones?)\b", text):
        penalty += 0.18
    return round(min(0.42, penalty), 4)


def _government_match_score(asset: CanonicalAsset, source: dict[str, Any], *, title: str, summary: str) -> float:
    combined = f"{title or ''} {summary or ''}".strip()
    relevance = compute_relevance(asset, title=title or "", body=combined, summary=summary or "")
    score = float(relevance.relevance)
    score += 0.05 * _keyword_hits(combined, _GOVERNMENT_POLICY_KEYWORDS)
    if source.get("country_code") in _country_codes_for_asset(asset):
        score += 0.18 if asset.asset_type == "forex" else 0.08
    if asset.asset_type == "crypto" and _contains_any(combined, ("crypto", "digital asset", "stablecoin", "virtual asset", "token")):
        score += 0.18
    if asset.asset_type == "futures" and asset.symbol == "GOLD" and _contains_any(combined, ("gold", "bullion", "reserve", "reserves")):
        score += 0.16
    return round(min(1.0, score), 4)


def _government_official_match_score(asset: CanonicalAsset, source: dict[str, Any], *, title: str, summary: str) -> float:
    combined = f"{title or ''} {summary or ''}".strip()
    asset_score = _government_match_score(asset, source, title=title, summary=summary)
    policy_hits = _keyword_hits(combined, _GOVERNMENT_POLICY_KEYWORDS)
    source_keywords = tuple(str(term).strip().lower() for term in source.get("include_title_keywords") or [] if term)
    source_hits = _keyword_hits(combined, source_keywords) if source_keywords else 0
    score = 0.04 + (policy_hits * 0.08) + (source_hits * 0.04)
    if source.get("country_code") in _country_codes_for_asset(asset):
        score += 0.08
    score += min(0.52, asset_score * 0.42)
    return round(min(1.0, score), 4)


def _government_source_homepage(country_code: str) -> str:
    normalized_country = _normalize_government_country_code(country_code)
    for source in [*_GOVERNMENT_RSS_SOURCES, *_GOVERNMENT_HTML_FALLBACK_ITEMS]:
        if _normalize_government_country_code(str(source.get("country_code") or "")) != normalized_country:
            continue
        homepage = str(source.get("homepage") or source.get("rss_url") or "").strip()
        if homepage:
            return homepage
    return ""


def _download_text(url: str, *, timeout: int = 10) -> str:
    request = Request(url, headers=_HTTP_HEADERS)
    try:
        with urlopen(request, timeout=timeout) as response:  # pragma: no cover - network/runtime dependent
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="replace")
    except URLError:
        if requests is None:  # pragma: no cover
            raise
        response = requests.get(url, headers=_HTTP_HEADERS, timeout=timeout, verify=False)
        response.raise_for_status()
        response.encoding = response.encoding or "utf-8"
        return response.text


def _first_text(element: ElementTree.Element, tags: tuple[str, ...]) -> str:
    for tag in tags:
        node = element.find(tag)
        if node is not None and node.text:
            return _clean_text(node.text)
    return ""


def _first_link(element: ElementTree.Element) -> str:
    link_node = element.find("link")
    if link_node is not None:
        href = link_node.attrib.get("href") or (link_node.text or "")
        if href:
            return href.strip()
    atom_link = element.find("{http://www.w3.org/2005/Atom}link")
    if atom_link is not None:
        href = atom_link.attrib.get("href") or (atom_link.text or "")
        if href:
            return href.strip()
    return ""


def _parse_any_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    for candidate in (lambda raw: datetime.fromisoformat(raw.replace("Z", "+00:00")), parsedate_to_datetime):
        try:
            parsed = candidate(text)
            if parsed is None:
                continue
            return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except Exception:
            continue
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def _coerce_payload(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _flatten_social_comments(*values: Any) -> str:
    chunks: list[str] = []
    for value in values:
        chunks.extend(_flatten_social_comment_value(value))
    cleaned = [_clean_text(chunk) for chunk in chunks if _clean_text(chunk)]
    deduped: list[str] = []
    seen: set[str] = set()
    for item in cleaned:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return " | ".join(deduped[:6])


def _flatten_social_comment_value(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            return [value]
        return _flatten_social_comment_value(parsed)
    if isinstance(value, dict):
        out: list[str] = []
        for key in ("comment", "body", "text", "textDisplay"):
            if value.get(key):
                out.append(str(value.get(key)))
        if value.get("replies"):
            out.extend(_flatten_social_comment_value(value.get("replies")))
        return out
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            out.extend(_flatten_social_comment_value(item))
        return out
    return [str(value)]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = html.unescape(str(value))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _sanitize_social_body(*, title: str, body: str, platform: str) -> str:
    if not body:
        return ""
    cleaned = re.sub(r"https?://\S+", " ", body)
    cleaned = re.sub(r"#\w+", " ", cleaned)
    fragments = re.split(r"(?:\n|[.!?])+", cleaned)
    selected: list[str] = []
    seen: set[str] = set()
    title_tokens = set(_tokenize(title))
    for fragment in fragments:
        text = _clean_text(fragment)
        if not text:
            continue
        lowered = text.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        token_count = len(_tokenize(text))
        if token_count < 5:
            continue
        if any(pattern.search(text) for pattern in _SOCIAL_BOILERPLATE_PATTERNS):
            continue
        if platform == "youtube" and token_count < 8 and not (set(_tokenize(text)) - title_tokens):
            continue
        selected.append(text)
        if len(selected) >= 4:
            break
    if not selected:
        fallback = _clean_text(cleaned)[:280]
        return fallback if len(_tokenize(fallback)) >= 6 else ""
    return ". ".join(selected)[:1200]


def _sanitize_social_comments(comments_text: str, *, platform: str) -> str:
    if not comments_text:
        return ""
    selected: list[str] = []
    seen: set[str] = set()
    for fragment in comments_text.split("|"):
        text = _clean_text(fragment)
        if not text:
            continue
        lowered = text.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        token_count = len(_tokenize(text))
        if token_count < 4 or token_count > 26:
            continue
        if any(pattern.search(text) for pattern in _SOCIAL_BOILERPLATE_PATTERNS):
            continue
        if platform == "youtube" and re.search(r"[^\w\s]{4,}", text):
            continue
        selected.append(text)
        if len(selected) >= 3:
            break
    return " | ".join(selected)


def _tokenize(value: Any) -> list[str]:
    return re.findall(r"[a-z0-9]{3,}", _clean_text(value).lower())


def _keyword_hits(text: str, keywords: set[str] | tuple[str, ...] | list[str]) -> int:
    haystack = f" {_clean_text(text).lower()} "
    count = 0
    for keyword in keywords:
        needle = f" {str(keyword).strip().lower()} "
        if needle.strip() and needle in haystack:
            count += 1
    return count


def _contains_any(text: str, keywords: tuple[str, ...] | list[str]) -> bool:
    return _keyword_hits(text, keywords) > 0


def _top_social_terms(asset: CanonicalAsset, *parts: Any, limit: int = 8) -> list[str]:
    alias_tokens = {token for alias in asset.aliases for token in _tokenize(alias)}
    alias_tokens.update(_tokenize(asset.display_name))
    counts = Counter()
    for part in parts:
        for token in _tokenize(part):
            if not _is_supported_social_term(token, alias_tokens=alias_tokens):
                continue
            counts[token] += 1
    return [term for term, _count in counts.most_common(limit)]


def _is_supported_social_term(token: str, *, alias_tokens: Optional[set[str]] = None) -> bool:
    normalized = str(token or "").strip().lower()
    if not normalized or len(normalized) < 3:
        return False
    if alias_tokens and normalized in alias_tokens:
        return False
    if normalized in _SOCIAL_STOPWORDS:
        return False
    if any(char.isdigit() for char in normalized):
        return False
    if len(set(normalized)) == 1:
        return False
    return True


def _coerce_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _average(values: list[float]) -> float:
    cleaned = [float(value) for value in values if value is not None]
    if not cleaned:
        return 0.0
    return sum(cleaned) / len(cleaned)
