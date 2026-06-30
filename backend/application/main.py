from fastapi import FastAPI, HTTPException, Query, Body, Depends, Request, Response
from fastapi.middleware.cors import CORSMiddleware
import unicodedata
import importlib.util
from typing import Awaitable, Callable, Dict, Any, Optional
import hashlib
from pydantic import BaseModel
import json
from pathlib import Path
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
import asyncio
import re
from presentation import routes
from presentation import blog_routes
from psycopg2.extras import RealDictCursor
import httpx
from database.scripts import influencer_commission
from database.scripts import user_auth, user_preference
import time
import uuid
import os
from urllib.parse import parse_qs, unquote, urlparse
from application.helper.logging import setup_logging, log_request, log_response, log_error
from application.services.chart_pattern_summary import get_chart_pattern_summary
from database.db_pool import close_pool, init_pool
from application.clients.correlation import CorrelationAnalyzer
from application.clients.chatgpt_client import ChatGPTClient, ChatGPTRequest, ChatMessagesRequest
from application.clients.chat_logic import generate_chat_reply_new, handle_landing_chat
from application.clients.deepseek_client import DeepSeekClient
from application.clients.whale_tracking import BlockCypherClient
from application.clients.news_sentiment import NewsSentimentClient
from application.clients.social_sentiment import SocialSentimentClient, _score_text
from application.clients.reddit import RedditAPIClient
from application.clients.government_client import get_government_client
from database.scripts import data_request


from application.services.market_shake import MarketShakeService
from application.services.market_data_provider import get_market_data_service
from application.services.messages import MessageIntelligenceService
from application.services.chat_turn import AnonQuota, ChatTurnDeps, ChatTurnRequest, ChatTurnService
from application.services.messages.cache import ensure_message_impact_schema
from application.services.messages.tasks import MessageTaskQueue
from application.services.stock_snapshots import load_stock_top_list_db_first
from application.cache.cache_service import cache_first, refresh_and_persist
from application.cache.price_cache import price_cache
from application.cache.price_queue import PriceRefreshQueue

logger = setup_logging()
load_dotenv(dotenv_path='../../.env')

tags_metadata = [
    {"name": "Chat AI Models", "description": "AI models for chat, sentiment analysis and forecasting."},
    {"name": "Whale", "description": "Whale tracking and large transaction analytics."},
    {"name": "News", "description": "News sentiment and analytics for all asset types."},
    {"name": "Reddit", "description": "Reddit data ingestion and analytics."},
]

app = FastAPI(title="SafeCapitAI Investment Assistant API", version="1.0", openapi_tags=tags_metadata)


# External Safeguard Flask backend proxy
EXTERNAL_SAFEGUARD_BACKEND_URL = os.getenv(
    "EXTERNAL_SAFEGUARD_BACKEND_URL",
    "http://127.0.0.1:5001",
)


async def _external_get(path: str, params: dict):
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{EXTERNAL_SAFEGUARD_BACKEND_URL}{path}",
                params=params,
            )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"External Safeguard backend unavailable: {exc}",
        )

try:
    from comp5703_app.api.routes import router as comp5703_api_router
    from comp5703_app.db.session import init_db as init_comp5703_db
    from comp5703_app.m5.api import router as comp5703_m5_router
except Exception as exc:  # pragma: no cover - optional integrated module guard
    comp5703_api_router = None
    comp5703_m5_router = None
    init_comp5703_db = None
    logger.warning("COMP5703 integration disabled during import: %s", exc)

@app.on_event("startup")
async def on_startup():
    init_pool()
    if init_comp5703_db is not None:
        init_comp5703_db()
    ensure_disclaimer_table_exists()
    ensure_message_impact_schema()
    # Initialize price cache (connect to Redis; falls back to in-process L1-only mode if unavailable)
    await price_cache.initialize()
    # Start price refresh queue (3 worker coroutines)
    await refresh_queue.start()
    for queue in message_task_queues:
        await queue.start()
    # Warm up social sentiment cache in the background at startup to avoid timeout on first request
    asyncio.create_task(_warmup_social_sentiment_cache())


@app.on_event("shutdown")
async def on_shutdown():
    for queue in reversed(message_task_queues):
        await queue.stop()
    await refresh_queue.stop()
    await price_cache.close()
    close_pool()


async def _warmup_social_sentiment_cache():
    """Pre-compute social sentiment once in the background at startup and store the result in cache.
    This ensures the first user request hits the cache instead of timing out."""
    try:
        await asyncio.sleep(5)  # Wait for the database connection to be ready
        logger.info("🔥 [Warmup] Starting social sentiment cache warmup...")
        now = datetime.now(timezone.utc)
        start_dt = now - timedelta(hours=24)
        end_dt = now
        effective_limit = 100
        posts_df = await asyncio.to_thread(
            data_request.get_social_posts,
            start_time=start_dt,
            end_time=end_dt,
            limit=effective_limit
        )
        if posts_df is not None and not posts_df.empty:
            posts = posts_df.to_dict(orient="records")
            cache_key = (start_dt.isoformat(), end_dt.isoformat(), effective_limit, len(posts))
            await asyncio.to_thread(
                social_sentiment_client.summarize_posts,
                posts,
                cache_key
            )
            logger.info(f"✅ [Warmup] Social sentiment cache warmed up with {len(posts)} posts.")
        else:
            logger.warning("⚠️ [Warmup] No social posts found for warmup window.")
    except Exception as e:
        logger.warning(f"⚠️ [Warmup] Social sentiment warmup failed (non-critical): {e}")
    
origins_env = os.getenv("FRONTEND_ORIGINS", "")
origins = [origin.strip() for origin in origins_env.split(",") if origin.strip()]
if not origins:
    origins = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
USE_STRIPE_MOCK = os.getenv("STRIPE_MOCK", "FALSE").lower() == "true"



@app.middleware("http")
async def log_all_requests(request: Request, call_next):
    start_time = time.time()

    # Log incoming request
    logger.info(
        f"🌐 REQUEST → {request.method} {request.url.path}"
        f" | query={dict(request.query_params)}"
    )

    response = await call_next(request)

    duration = round((time.time() - start_time) * 1000, 2)

    # Log response
    logger.info(
        f"✅ RESPONSE ← {request.method} {request.url.path}"
        f" | status={response.status_code}"
        f" | {duration}ms"
    )

    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"^https?://(localhost|127\\.0\\.0\\.1)(:\\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

correlation_analyzer = CorrelationAnalyzer()
chatgpt_client = ChatGPTClient()
deepseek_client = DeepSeekClient()
blockcypher_client = BlockCypherClient()
news_client = NewsSentimentClient()
social_sentiment_client = SocialSentimentClient()
reddit_client = RedditAPIClient()
market_shake_service = MarketShakeService()
DATABASE_URL = os.getenv("DATABASE_URL")
USING_MOCK_DATA = os.getenv('USING_MOCK_DATA', 'FALSE').upper() == 'TRUE'
market_data_service = get_market_data_service(using_mock_data=USING_MOCK_DATA)
message_intelligence_service = MessageIntelligenceService()

# ── Asset-type mapping (cache key prefix → asset_type) ────────────────────

GOVERNMENT_COUNTRY_REGION_MAP = {
    "US": "north_america",
    "CA": "north_america",
    "MX": "north_america",
    "PA": "central_america",
    "CR": "central_america",
    "GT": "central_america",
    "DO": "caribbean",
    "AR": "south_america",
    "BO": "south_america",
    "BR": "south_america",
    "CL": "south_america",
    "CO": "south_america",
    "EC": "south_america",
    "PE": "south_america",
    "PY": "south_america",
    "UY": "south_america",
    "AL": "europe",
    "AM": "europe",
    "AT": "europe",
    "BE": "europe",
    "BG": "europe",
    "CH": "europe",
    "CY": "europe",
    "CZ": "europe",
    "DE": "europe",
    "DK": "europe",
    "EE": "europe",
    "ES": "europe",
    "EU": "europe",
    "FI": "europe",
    "FR": "europe",
    "GE": "europe",
    "GR": "europe",
    "HR": "europe",
    "HU": "europe",
    "IE": "europe",
    "IS": "europe",
    "IT": "europe",
    "LT": "europe",
    "LU": "europe",
    "LV": "europe",
    "MK": "europe",
    "MT": "europe",
    "NL": "europe",
    "NO": "europe",
    "PT": "europe",
    "RO": "europe",
    "RS": "europe",
    "SE": "europe",
    "SI": "europe",
    "SK": "europe",
    "UA": "europe",
    "UK": "europe",
    "DZ": "africa",
    "BW": "africa",
    "CI": "africa",
    "EG": "africa",
    "ET": "africa",
    "GH": "africa",
    "KE": "africa",
    "MA": "africa",
    "MG": "africa",
    "NG": "africa",
    "TN": "africa",
    "ZA": "africa",
    "ZM": "africa",
    "ZW": "africa",
    "AE": "middle_east",
    "BH": "middle_east",
    "IL": "middle_east",
    "IQ": "middle_east",
    "IR": "middle_east",
    "JO": "middle_east",
    "KW": "middle_east",
    "OM": "middle_east",
    "QA": "middle_east",
    "SA": "middle_east",
    "TR": "middle_east",
    "KZ": "central_asia",
    "UZ": "central_asia",
    "BD": "south_asia",
    "IN": "south_asia",
    "LK": "south_asia",
    "NP": "south_asia",
    "PK": "south_asia",
    "CN": "east_asia",
    "JP": "east_asia",
    "KR": "east_asia",
    "ID": "southeast_asia",
    "KH": "southeast_asia",
    "LA": "southeast_asia",
    "MM": "southeast_asia",
    "MY": "southeast_asia",
    "PH": "southeast_asia",
    "SG": "southeast_asia",
    "TH": "southeast_asia",
    "VN": "southeast_asia",
    "AU": "oceania",
    "NZ": "oceania",
}

GOVERNMENT_TARGET_FILL_COUNTRIES = {
    "AE": {"country_name": "United Arab Emirates", "region": "middle_east"},
    "AU": {"country_name": "Australia", "region": "oceania"},
    "BE": {"country_name": "Belgium", "region": "europe"},
    "BH": {"country_name": "Bahrain", "region": "middle_east"},
    "BR": {"country_name": "Brazil", "region": "south_america"},
    "CA": {"country_name": "Canada", "region": "north_america"},
    "CN": {"country_name": "China", "region": "east_asia"},
    "DE": {"country_name": "Germany", "region": "europe"},
    "DZ": {"country_name": "Algeria", "region": "africa"},
    "EU": {"country_name": "European Union", "region": "europe"},
    "ES": {"country_name": "Spain", "region": "europe"},
    "FR": {"country_name": "France", "region": "europe"},
    "IN": {"country_name": "India", "region": "south_asia"},
    "IT": {"country_name": "Italy", "region": "europe"},
    "JP": {"country_name": "Japan", "region": "east_asia"},
    "KR": {"country_name": "South Korea", "region": "east_asia"},
    "LA": {"country_name": "Laos", "region": "southeast_asia"},
    "MN": {"country_name": "Mongolia", "region": "east_asia"},
    "MX": {"country_name": "Mexico", "region": "north_america"},
    "NL": {"country_name": "Netherlands", "region": "europe"},
    "PL": {"country_name": "Poland", "region": "europe"},
    "RO": {"country_name": "Romania", "region": "europe"},
    "SA": {"country_name": "Saudi Arabia", "region": "middle_east"},
    "TR": {"country_name": "Turkey", "region": "middle_east"},
    "UK": {"country_name": "United Kingdom", "region": "europe"},
    "US": {"country_name": "United States", "region": "north_america"},
    "ZA": {"country_name": "South Africa", "region": "africa"},
    "ZM": {"country_name": "Zambia", "region": "africa"},
}

GOVERNMENT_TARGET_METRIC_ORDER = (
    "inflation",
    "interest_rate",
    "employment",
    "gdp",
    "pmi",
    "bond_yield_10y",
)

GOVERNMENT_TARGET_METRIC_TITLES = {
    "inflation": "Inflation",
    "interest_rate": "Interest Rate",
    "employment": "Employment",
    "gdp": "GDP",
    "pmi": "PMI",
    "bond_yield_10y": "Bond Yield 10 Years",
}

GOVERNMENT_COUNTRY_DETAIL_TARGETS = (
    (5, {"US", "CN"}),
    (4, {"JP", "UK"}),
    (3, {"AU", "CA", "IN"}),
    (2, set()),
)

GOVERNMENT_DIRECT_INDICATOR_KEYWORDS = (
    "policy rate",
    "interest rate",
    "bank rate",
    "overnight rate",
    "overnight policy rate",
    "deposit rate",
    "lending rate",
    "repo rate",
    "official repo rate",
    "cash rate",
    "ocr",
    "opr",
    "key policy rate",
    "discount rate",
    "marginal lending facility",
    "standing deposit facility",
    "inflation",
    "headline inflation",
    "core inflation",
    "cpi",
    "ppi",
    "ccpi",
    "hicp",
    "price index",
    "gdp",
    "gross domestic product",
    "economic growth",
    "economic outlook",
    "pmi",
    "purchasing managers",
    "employment",
    "unemployment",
    "jobless",
    "industrial production",
    "capacity utilization",
    "consumer credit",
    "money stock",
    "foreign reserves",
    "foreign exchange reserves",
    "international reserves",
    "official reserve assets",
    "reserve money",
    "monetary base",
    "money supply",
    "m2",
    "m3",
    "exchange rate",
    "foreign exchange",
    "fx turnover",
    "interbank rate",
    "current account",
    "current account balance",
    "balance of payments",
    "international investment position",
    "financial statistics report",
    "weekly statistical supplement",
    "external sector",
    "deposits",
    "loans",
    "commodity price",
    "commodity prices",
    "market price",
    "market prices",
    "local prices",
    "fob prices",
    "treasury bill",
    "treasury bond",
    "government bond",
    "government securities",
    "government securities auction",
    "bond yield",
    "yield curve",
    "open market operations",
    "market operations",
    "reverse repo",
    "liquidity",
    "monetary policy committee",
    "monetary policy decision",
    "monetary policy summary",
    "monetary policy review",
    "monetary policy statement",
    "statement on monetary policy",
    "monetary policy report",
    "summary of opinions",
    "policy minutes",
    "economic bulletin",
    "economic update",
    "economic review",
    "state of the economy",
    "quarterly report",
    "macroeconomic projections",
    "macroeconomic forecasts",
    "current macroeconomic and financial situation",
    "budget policy statement",
    "budget execution",
    "budget revenues",
    "debt management",
    "public debt",
    "policy decision",
    "credit growth",
    "financial stability",
    "financial conditions",
    "tankan",
)

GOVERNMENT_OFF_TOPIC_METRIC_KEYWORDS = (
    "management committee",
    "appointment",
    "appointments",
    "appointed",
    "changes to governing council",
    "governing council member",
    "deputy governor",
    "retirement",
    "retire",
    "resignation",
    "departure",
    "leaving",
    "speaker",
    "speech",
    "opening statement",
    "conference",
    "forum",
    "workshop",
    "seminar",
    "delegation",
    "academy",
    "memorandum",
    "podcast",
    "webcast",
    "compliance order",
    "unauthorised firm",
    "unauthorized firm",
    "commemorative coin",
    "digital payments",
    "climate target",
    "responsible investment",
    "distributed ledger",
    "technology",
    "sandbox",
    "virtual asset",
    "fintech",
    "payment institution",
    "crowdfunding",
    "ambassador",
    "courtesy visit",
    "museum",
    "anchor of stability",
    "new players, old risks",
)

GOVERNMENT_NUMERIC_SIGNAL_RE = re.compile(
    r"(?:\d+(?:[.,]\d+)?\s*(?:%|percent|bps|basis points|points|index|million|billion|trillion|bn|mn))"
    r"|(?:(?:policy rate|interest rate|bank rate|discount rate|overnight rate|deposit rate|lending rate|inflation|cpi|ppi|gdp|pmi|yield|employment|unemployment|reserves?|current account|balance of payments|exchange rate|money supply|m2|m3|deposits?|loans?|industrial production|treasury bill|treasury bond|government bond|government securities|commodity prices?|market prices?)[^\n]{0,32}?\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)

GOVERNMENT_PUBLICATION_KEYWORDS = (
    "monetary policy statement",
    "statement on monetary policy",
    "monetary policy report",
    "monetary policy review",
    "inflation report",
    "inflation expectations",
    "economic bulletin",
    "economic update",
    "economic review",
    "quarterly report",
    "quarterly economic review",
    "monthly report",
    "monthly reports",
    "macroeconomic forecasts",
    "macroeconomic projections",
    "economic projections",
    "consumer expectations survey",
    "statistical release",
    "policy minutes",
    "summary of opinions",
    "monetary policy summary",
    "money stock measures",
    "consumer credit",
    "industrial production",
    "yield curve",
    "financial conditions",
    "state of the economy",
    "current macroeconomic and financial situation",
    "budget policy statement",
    "budget execution",
    "budget revenues",
    "financial stability report",
    "external sector performance",
    "balance of payments",
    "money market",
    "government securities market",
    "treasury bills",
    "government securities auctions",
)

GOVERNMENT_SPECIFIC_RELEASE_KEYWORDS = (
    "money stock measures",
    "money and credit",
    "industrial production",
    "capacity utilization",
    "consumer credit",
    "consumer price index",
    "harmonised index of consumer prices",
    "consumer expectations survey",
    "official reserve assets",
    "foreign exchange reserves",
    "inflation expectations",
    "balance of payments",
    "international investment position",
    "current account",
    "monthly balance of payments",
    "monetary base",
    "tankan",
    "purchasing managers index",
    "policy repo rate",
    "cash rate target",
    "bank rate",
    "selic rate",
    "policy rate announcement",
    "monetary policy summary",
    "monetary policy report",
    "statement on monetary policy",
    "summary of opinions",
    "discount rate minutes",
    "quarterly bulletin",
    "economic bulletin",
    "economic projections",
    "effective interest rates",
    "focus-market readout",
    "treasury bill yields",
    "financial markets statement",
    "domestic liquidity conditions",
    "inflation and financial conditions",
    "foreign exchange transactions",
    "regional network",
    "budget policy statement",
    "debt management strategy",
    "medium term debt management strategy",
    "macroeconomic projections",
    "financial statistics report",
    "weekly statistical supplement",
    "money market operations",
    "yield curve",
    "corra",
)

GOVERNMENT_COLLECTION_URL_KEYWORDS = (
    "/pressreleases.htm",
    "/pub/economic-bulletin/html/index",
    "/pub/projections/html/index",
    "/press/govcdec/mopo/html/index",
    "/stats/euro-area/balance-of-payments/html/index",
    "/publications/reports/monthly-reports/current-monthly-reports",
    "/pubblicazioni/bollettino-economico/index",
    "/en/publications/rpm-en",
)

GOVERNMENT_RATE_TIGHTENING_KEYWORDS = (
    "increase the cash rate",
    "increased the cash rate",
    "raise the cash rate",
    "raised the cash rate",
    "rate hike",
    "hiked",
    "higher rates",
    "policy rate increased",
    "benchmark rate increased",
    "repo rate increased",
    "tightening",
    "raise interest rates",
    "raised interest rates",
    "increase in inflation",
    "inflation accelerated",
    "inflation rose",
    "picked up materially",
    "above target",
    "weigh on growth",
    "revised down",
    "recovery to weaken",
)

GOVERNMENT_RATE_EASING_KEYWORDS = (
    "reduce the rate",
    "reduced the rate",
    "rate cut",
    "reduced interest rate",
    "lowered the policy rate",
    "lowering the policy rate",
    "easing",
    "inflation expected to fall",
    "inflation will fall",
    "inflation declined",
    "inflation slowed",
    "recovery",
    "growth increased",
    "surplus",
    "reserves increased",
    "reserves reached",
    "within the target band",
    "around the target midpoint",
)

GOVERNMENT_NEGATIVE_SIGNAL_KEYWORDS = (
    "accelerated",
    "higher inflation",
    "inflation pressure",
    "inflationary",
    "decrease in foreign reserves",
    "decrease of reserves",
    "fell",
    "declined",
    "depreciation",
    "deficit",
    "uncertainty",
    "conflict",
    "trade tensions",
    "elevated",
    "slower than previously estimated",
)

GOVERNMENT_POSITIVE_SIGNAL_KEYWORDS = (
    "reduced by",
    "cut by",
    "expected to fall",
    "target midpoint",
    "supporting a recovery",
    "stable execution",
    "rise in revenues",
    "growth is projected",
    "foreign reserves reached",
    "current account recorded a surplus",
    "within target",
    "economic recovery",
)

_GOVERNMENT_SOURCE_REGISTRY_CACHE: Optional[list[Dict[str, Any]]] = None
_GOVERNMENT_CURATED_FALLBACKS_CACHE: Optional[Dict[str, list[Dict[str, Any]]]] = None
_GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE: Optional[Dict[str, Dict[str, Any]]] = None


def _government_backend_root() -> Path:
    current = Path(__file__).resolve()
    for candidate in [current.parent.parent, *current.parents]:
        if (candidate / "_lib").exists() and (candidate / "application").exists():
            return candidate
        if (candidate / "backend" / "_lib").exists() and (candidate / "backend" / "application").exists():
            return candidate / "backend"
    return current.parent.parent


def _government_project_root() -> Path:
    backend_root = _government_backend_root()
    if (backend_root.parent / "data").exists():
        return backend_root.parent
    if (backend_root / "data").exists():
        return backend_root
    return backend_root.parent


def _government_normalize_text(value: Any) -> str:
    text = unquote(str(value or ""))
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = text.replace("%", " % ")
    text = re.sub(r"[/_?=&:#.+,-]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _government_url_text(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    query = parse_qs(parsed.query or "")
    title_bits = []
    for key in ("title", "headline", "name"):
        title_bits.extend(query.get(key, []))
    parts = [parsed.netloc, parsed.path, parsed.fragment, " ".join(title_bits)]
    return _government_normalize_text(" ".join(parts))


def _government_humanize_url(value: Any) -> str:
    text = _government_url_text(value)
    if not text:
        return ""
    tokens = [
        token for token in text.split()
        if token not in {"www", "http", "https", "com", "org", "net", "html", "htm", "php", "aspx", "pdf"}
    ]
    if not tokens:
        return ""
    text = " ".join(tokens)
    return text[:1].upper() + text[1:]


def _government_target_metric_count(country_code: Optional[str]) -> int:
    return len(GOVERNMENT_TARGET_METRIC_ORDER)


def _government_has_off_topic_keyword(text: str) -> bool:
    return any(keyword in text for keyword in GOVERNMENT_OFF_TOPIC_METRIC_KEYWORDS)


def _government_has_indicator_keyword(text: str) -> bool:
    return any(keyword in text for keyword in GOVERNMENT_DIRECT_INDICATOR_KEYWORDS)


def _government_has_publication_keyword(text: str) -> bool:
    return any(keyword in text for keyword in GOVERNMENT_PUBLICATION_KEYWORDS)


def _government_sentiment_label(score: float) -> str:
    if score > 0.05:
        return "positive"
    if score < -0.05:
        return "negative"
    return "neutral"


def _government_infer_metric_name(text: str) -> str:
    if any(keyword in text for keyword in ("inflation", "cpi", "ppi", "ccpi", "hicp", "price index")):
        return "inflation"
    if any(keyword in text for keyword in ("policy rate", "interest rate", "bank rate", "cash rate", "ocr", "opr", "repo rate", "key policy rate", "overnight policy rate", "discount rate")):
        return "interest_rate"
    if any(keyword in text for keyword in ("bond yield", "government bond", "treasury bond", "10-year bond", "10 year bond", "10y yield", "yield curve")):
        return "bond_yield_10y"
    if any(keyword in text for keyword in ("gdp", "growth", "economic growth", "economic update", "economic review", "economic bulletin", "economic outlook", "state of the economy", "macroeconomic projections", "macroeconomic forecasts")):
        return "gdp"
    if any(keyword in text for keyword in ("pmi", "business conditions", "economic sentiment", "manufacturing production", "manufacturing value added")):
        return "pmi"
    if any(keyword in text for keyword in ("employment", "unemployment", "labour market", "jobless")):
        return "employment"
    if any(keyword in text for keyword in ("reserves", "balance of payments", "current account", "exchange rate", "money market", "liquidity", "treasury", "bond", "securities", "m2", "m3", "money supply", "deposits", "loans", "commodity price", "market price", "fob prices", "local prices", "consumer credit", "industrial production", "yield curve", "market operations")):
        return "fx"
    return "finance_general"


def _government_metric_score(metric: Dict[str, Any]) -> float:
    try:
        current_score = float(metric.get("sentiment_score") or 0.0)
    except (TypeError, ValueError):
        current_score = 0.0
    if abs(current_score) > 1e-9:
        return round(max(min(current_score, 0.95), -0.95), 4)

    hint = metric.get("sentiment_score_hint")
    if hint is not None:
        try:
            hinted = float(hint)
            return round(max(min(hinted, 0.95), -0.95), 4)
        except (TypeError, ValueError):
            pass

    text = _government_metric_text(metric)
    if not text:
        return 0.0

    score = 0.0
    if any(keyword in text for keyword in GOVERNMENT_RATE_TIGHTENING_KEYWORDS):
        score -= 0.22
    if any(keyword in text for keyword in GOVERNMENT_RATE_EASING_KEYWORDS):
        score += 0.20
    if any(keyword in text for keyword in GOVERNMENT_NEGATIVE_SIGNAL_KEYWORDS):
        score -= 0.12
    if any(keyword in text for keyword in GOVERNMENT_POSITIVE_SIGNAL_KEYWORDS):
        score += 0.12

    if any(keyword in text for keyword in ("policy rate", "interest rate", "cash rate", "ocr", "repo rate", "key policy rate")):
        if any(keyword in text for keyword in ("increase", "raised", "higher", "hike", "tightening")):
            score -= 0.12
        elif any(keyword in text for keyword in ("reduce", "reduced", "cut", "lower", "easing")):
            score += 0.12
        elif any(keyword in text for keyword in ("hold", "held", "maintain", "maintained", "unchanged")):
            score += 0.02

    if any(keyword in text for keyword in ("inflation", "cpi", "ppi", "ccpi", "hicp")):
        if any(keyword in text for keyword in ("accelerated", "higher", "rise", "rose", "picked up", "above target")):
            score -= 0.18
        elif any(keyword in text for keyword in ("fall", "fell", "declined", "slowed", "down", "below target")):
            score += 0.16

    if any(keyword in text for keyword in ("reserves", "current account", "balance of payments", "external sector", "money supply", "m2")):
        if any(keyword in text for keyword in ("surplus", "reached", "increase", "increased", "higher")):
            score += 0.10
        elif any(keyword in text for keyword in ("decrease", "decreased", "decline", "declined", "deficit", "depreciation")):
            score -= 0.10

    if any(keyword in text for keyword in ("gdp", "growth", "economic growth")):
        if any(keyword in text for keyword in ("grow", "recovery", "increase", "accelerate")):
            score += 0.10
        if any(keyword in text for keyword in ("weigh on growth", "weaken", "revised down", "slower")):
            score -= 0.14

    if abs(score) < 0.01 and (_government_has_indicator_keyword(text) or _government_has_publication_keyword(text)):
        score = 0.02

    return round(max(min(score, 0.95), -0.95), 4)


def _government_enrich_metric(metric: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(metric or {})
    source = enriched.get("source") or enriched.get("url")
    if source and not enriched.get("source"):
        enriched["source"] = source
    derived_title = _government_humanize_url(source)
    if not enriched.get("title") and not (enriched.get("headline") or enriched.get("analysis_note")) and derived_title:
        enriched["title"] = derived_title
    text = _government_metric_text(enriched)
    if not enriched.get("metric_name"):
        enriched["metric_name"] = _government_infer_metric_name(text)
    score = _government_metric_score(enriched)
    enriched["sentiment_score"] = score
    enriched["sentiment_label"] = enriched.get("sentiment_label") or _government_sentiment_label(score)
    return enriched


def _government_has_generic_title(metric: Dict[str, Any]) -> bool:
    title = _government_normalize_text(
        metric.get("title") or metric.get("headline") or metric.get("analysis_note")
    )
    if not title:
        return False
    generic_titles = (
        "press releases reserve bank of india",
        "press release",
        "press releases",
        "official update",
        "news release",
    )
    return any(title == item or title.startswith(f"{item} ") for item in generic_titles)


def _government_dedupe_metrics(metrics: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    deduped: list[Dict[str, Any]] = []
    seen = set()
    for metric in metrics:
        source = str(metric.get("source") or metric.get("url") or "").strip().lower()
        title = str(metric.get("title") or metric.get("headline") or metric.get("analysis_note") or "").strip().lower()
        if source:
            parsed = urlparse(source)
            normalized_source = f"{parsed.netloc.lower().lstrip('www.')}{parsed.path.rstrip('/').lower()}"
            if parsed.query:
                normalized_source = f"{normalized_source}?{parsed.query.lower()}"
            key = normalized_source
        else:
            key = title
        if key in seen:
            continue
        seen.add(key)
        deduped.append(metric)
    return deduped


def _government_metric_sort_key(metric: Dict[str, Any]) -> tuple[int, int, float, str]:
    text = _government_metric_text(metric)
    score = abs(float(metric.get("sentiment_score") or 0.0))
    quality = 0
    if _government_has_indicator_keyword(text):
        quality += 2
    if _government_has_publication_keyword(text):
        quality += 1
    if _government_metric_has_numeric_signal(metric):
        quality += 4
    if _government_has_specific_release_signal(metric):
        quality += 2
    if _government_is_collection_page(metric):
        quality -= 6
    if _government_has_generic_title(metric):
        quality -= 2
    priority = (
        3
        if metric.get("manual_reference")
        else 2
        if metric.get("source_registry_reference") and not metric.get("reference_hub")
        else 1
        if metric.get("source_registry_reference")
        else 0
    )
    published_at = str(metric.get("published_at") or metric.get("date") or "")
    return (priority, quality, score, published_at)


def _load_government_source_module_entries(module_path: Path, attr_name: str) -> list[Dict[str, Any]]:
    if not module_path.exists():
        return []
    try:
        spec = importlib.util.spec_from_file_location(f"{module_path.stem}_runtime", module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        return list(getattr(module, attr_name, []) or [])
    except Exception as exc:
        logger.warning(f"Failed to load government source registry module '{module_path.name}': {exc}")
        return []


def _government_source_entry_key(entry: Dict[str, Any]) -> tuple[str, str, str, str]:
    normalized_code = str(entry.get("country_code") or "").upper()
    institution_name = str(entry.get("institution_name") or "").strip().lower()
    source_type = str(entry.get("source_type") or "").strip().lower()
    identity = (
        str(entry.get("rss_url") or "").strip().lower()
        or str(entry.get("base_url") or "").strip().lower()
        or str((entry.get("list_urls") or [""])[0]).strip().lower()
    )
    return normalized_code, institution_name, source_type, identity


def _government_dedupe_source_registry_entries(entries: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    deduped: list[Dict[str, Any]] = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key = _government_source_entry_key(entry)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(dict(entry))
    return deduped


def _load_government_source_registry() -> list[Dict[str, Any]]:
    global _GOVERNMENT_SOURCE_REGISTRY_CACHE
    if _GOVERNMENT_SOURCE_REGISTRY_CACHE is not None:
        return _GOVERNMENT_SOURCE_REGISTRY_CACHE

    project_root = _government_project_root()
    backend_root = _government_backend_root()
    data_root = project_root / "data"
    if not data_root.exists():
        data_root = backend_root / "data"
    if not data_root.exists():
        _GOVERNMENT_SOURCE_REGISTRY_CACHE = []
        return _GOVERNMENT_SOURCE_REGISTRY_CACHE

    entries = []
    entries.extend(_load_government_source_module_entries(data_root / "government_sources.py", "GOVERNMENT_SOURCES"))
    entries.extend(
        _load_government_source_module_entries(
            data_root / "government_priority_sources.py",
            "PRIORITY_GOVERNMENT_SOURCES",
        )
    )
    _GOVERNMENT_SOURCE_REGISTRY_CACHE = _government_dedupe_source_registry_entries(entries)
    return _GOVERNMENT_SOURCE_REGISTRY_CACHE


def _load_government_curated_fallbacks() -> Dict[str, list[Dict[str, Any]]]:
    global _GOVERNMENT_CURATED_FALLBACKS_CACHE
    if _GOVERNMENT_CURATED_FALLBACKS_CACHE is not None:
        return _GOVERNMENT_CURATED_FALLBACKS_CACHE

    fallback_paths = [
        _government_backend_root() / "_lib" / "government_curated_indicator_fallbacks.json",
        _government_backend_root() / "_lib" / "government_curated_indicator_supplements.json",
    ]

    loaded: Dict[str, list[Dict[str, Any]]] = {}
    for fallback_path in fallback_paths:
        if not fallback_path.exists():
            continue
        try:
            with open(fallback_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            for country_code, entries in dict(raw or {}).items():
                normalized_code = str(country_code or "").upper()
                if not normalized_code or not isinstance(entries, list):
                    continue
                loaded.setdefault(normalized_code, []).extend(
                    dict(entry or {}) for entry in entries if isinstance(entry, dict)
                )
        except Exception as exc:
            logger.warning(
                f"Failed to load curated government indicator fallbacks from '{fallback_path.name}': {exc}"
            )
    _GOVERNMENT_CURATED_FALLBACKS_CACHE = loaded
    return _GOVERNMENT_CURATED_FALLBACKS_CACHE


def _load_government_indicator_link_catalog() -> Dict[str, Dict[str, Any]]:
    global _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE
    if _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE is not None:
        return _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE

    catalog_paths = [
        _government_backend_root() / "_lib" / "government_latest_indicator_links.json",
        _government_backend_root() / "_lib" / "government_indicator_link_overrides.json",
    ]
    if not any(path.exists() for path in catalog_paths):
        _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE = {}
        return _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE

    normalized_catalog: Dict[str, Dict[str, Any]] = {}
    for catalog_path in catalog_paths:
        if not catalog_path.exists():
            continue
        try:
            with open(catalog_path, "r", encoding="utf-8-sig") as f:
                raw_catalog = json.load(f)
        except Exception as exc:
            logger.warning(
                f"Failed to load government indicator link catalog '{catalog_path.name}': {exc}"
            )
            continue

        catalog_body = dict(raw_catalog or {})
        if isinstance(catalog_body.get("countries"), dict):
            catalog_body = dict(catalog_body.get("countries") or {})

        for country_code, meta in catalog_body.items():
            normalized_code = str(country_code or "").strip().upper()
            if not normalized_code:
                continue

            normalized_metrics: Dict[str, Dict[str, str]] = {}
            raw_metrics = (meta or {}).get("metrics") or {}
            metric_items = []
            if isinstance(raw_metrics, dict):
                metric_items = list(raw_metrics.items())
            elif isinstance(raw_metrics, list):
                metric_items = [
                    (metric_meta.get("metric_name"), metric_meta)
                    for metric_meta in raw_metrics
                    if isinstance(metric_meta, dict)
                ]

            for metric_name, metric_meta in metric_items:
                metric_meta = dict(metric_meta or {})
                normalized_metric_name = str(
                    metric_name
                    or metric_meta.get("metric_name")
                    or metric_meta.get("name")
                    or ""
                ).strip().lower()
                if normalized_metric_name not in GOVERNMENT_TARGET_METRIC_ORDER:
                    continue
                source = str(metric_meta.get("source") or "").strip()
                if not source:
                    continue
                normalized_metrics[normalized_metric_name] = {
                    "title": str(
                        metric_meta.get("title")
                        or GOVERNMENT_TARGET_METRIC_TITLES.get(normalized_metric_name)
                        or normalized_metric_name
                    ),
                    "source": source,
                }

            existing_country = normalized_catalog.setdefault(
                normalized_code,
                {
                    "country_name": "",
                    "region": "",
                    "te_slug": "",
                    "metrics": {},
                },
            )
            if str((meta or {}).get("country_name") or "").strip():
                existing_country["country_name"] = str((meta or {}).get("country_name") or "").strip()
            if str((meta or {}).get("region") or "").strip():
                existing_country["region"] = str((meta or {}).get("region") or "").strip().lower()
            if str((meta or {}).get("te_slug") or "").strip():
                existing_country["te_slug"] = str((meta or {}).get("te_slug") or "").strip().lower()
            existing_country["metrics"].update(normalized_metrics)

    _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE = normalized_catalog
    return _GOVERNMENT_INDICATOR_LINK_CATALOG_CACHE


def _government_catalog_country_meta(country_code: Optional[str]) -> Dict[str, Any]:
    normalized_code = str(country_code or "").strip().upper()
    if not normalized_code:
        return {}
    return dict(_load_government_indicator_link_catalog().get(normalized_code) or {})


def _government_catalog_metric_meta(country_code: Optional[str], metric_name: str) -> Dict[str, Any]:
    country_meta = _government_catalog_country_meta(country_code)
    metrics = dict(country_meta.get("metrics") or {})
    return dict(metrics.get(str(metric_name or "").strip().lower()) or {})


def _government_metric_display_title(metric_name: str) -> str:
    return GOVERNMENT_TARGET_METRIC_TITLES.get(str(metric_name or "").strip().lower(), "Economic Update")


def _government_reference_analysis_note(metric_name: str, country_name: str) -> str:
    metric_title = _government_metric_display_title(metric_name)
    if metric_name == "employment":
        return (
            f"Latest Employment reference for {country_name}, anchored to the newest "
            "country unemployment-rate page."
        )
    if metric_name == "gdp":
        return f"Latest GDP reference for {country_name}, anchored to the newest GDP-growth page."
    if metric_name == "pmi":
        return (
            f"Latest PMI reference for {country_name}, anchored to the newest "
            "manufacturing, business-conditions, or industrial-activity page."
        )
    if metric_name == "bond_yield_10y":
        return (
            f"Latest Bond Yield 10 Years reference for {country_name}, anchored to the newest "
            "10-year government-bond, sovereign yield-curve, or government-securities page."
        )
    return f"Latest {metric_title} reference page for {country_name}."


def _government_build_catalog_metric(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    metric_name: str,
) -> Optional[Dict[str, Any]]:
    metric_meta = _government_catalog_metric_meta(country_code, metric_name)
    source = str(metric_meta.get("source") or "").strip()
    if not source:
        return None

    resolved_country_name = _government_country_name_for_code(country_code, country_name)
    resolved_region = _government_region_for_code(country_code, region)
    metric_title = _government_metric_display_title(metric_name)
    headline = f"Latest {metric_title} data for {resolved_country_name}"
    metric = {
        "country_code": str(country_code or "").strip().upper(),
        "country_name": resolved_country_name,
        "region": resolved_region,
        "metric_name": metric_name,
        "title": headline,
        "headline": headline,
        "analysis_note": _government_reference_analysis_note(metric_name, resolved_country_name),
        "source": source,
        "sentiment_score_hint": 0.0,
        "sentiment_label": "neutral",
        "curated_reference": True,
        "catalog_reference": True,
    }
    return _government_enrich_metric(metric)


def _government_resolve_target_metric_name(metric: Dict[str, Any]) -> Optional[str]:
    enriched = _government_enrich_metric(metric)
    metric_name = str(enriched.get("metric_name") or "").strip().lower()
    if metric_name in GOVERNMENT_TARGET_METRIC_ORDER:
        return metric_name

    text = _government_metric_text(enriched)
    if any(
        keyword in text
        for keyword in (
            "bond yield",
            "government bond",
            "treasury bond",
            "treasury bill",
            "10-year bond",
            "10 year bond",
            "10y bond",
            "10y yield",
            "yield curve",
        )
    ):
        return "bond_yield_10y"
    if any(
        keyword in text
        for keyword in (
            "manufacturing pmi",
            "services pmi",
            "pmi",
            "purchasing managers",
            "business conditions",
            "economic sentiment",
            "manufacturing production",
            "manufacturing value added",
            "manufacturing output",
        )
    ):
        return "pmi"
    if any(keyword in text for keyword in ("employment", "unemployment", "labour market", "jobless")):
        return "employment"
    if any(
        keyword in text
        for keyword in (
            "policy rate",
            "interest rate",
            "bank rate",
            "cash rate",
            "ocr",
            "opr",
            "repo rate",
            "discount rate",
        )
    ):
        return "interest_rate"
    if any(keyword in text for keyword in ("inflation", "cpi", "ppi", "ccpi", "hicp", "price index")):
        return "inflation"
    if any(
        keyword in text
        for keyword in (
            "gdp",
            "gross domestic product",
            "economic growth",
            "macroeconomic projections",
            "macroeconomic forecasts",
        )
    ):
        return "gdp"
    return None


def _government_finalize_metric_candidate(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    metric_name: str,
    metric: Dict[str, Any],
) -> Dict[str, Any]:
    resolved = _government_enrich_metric(metric)
    resolved_country_name = _government_country_name_for_code(country_code, country_name)
    resolved_region = _government_region_for_code(country_code, region)
    catalog_metric = _government_catalog_metric_meta(country_code, metric_name)
    metric_title = _government_metric_display_title(metric_name)

    resolved["country_code"] = str(country_code or "").strip().upper()
    resolved["country_name"] = resolved_country_name
    resolved["region"] = resolved_region
    resolved["metric_name"] = metric_name
    if not resolved.get("source") and catalog_metric.get("source"):
        resolved["source"] = catalog_metric.get("source")
    if not resolved.get("title") and not resolved.get("headline"):
        headline = f"Latest {metric_title} data for {resolved_country_name}"
        resolved["title"] = headline
        resolved["headline"] = headline
    elif not resolved.get("headline"):
        resolved["headline"] = resolved.get("title")
    if not resolved.get("analysis_note"):
        resolved["analysis_note"] = _government_reference_analysis_note(metric_name, resolved_country_name)
    return resolved


def _build_government_reference_metric(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    entry: Dict[str, Any],
    *,
    source_registry_reference: bool = False,
    manual_reference: bool = False,
) -> Dict[str, Any]:
    metric = {
        "country_code": country_code,
        "country_name": _government_country_name_for_code(country_code, country_name),
        "region": _government_region_for_code(country_code, region),
        "metric_name": entry.get("metric_name"),
        "title": entry.get("title") or entry.get("headline"),
        "headline": entry.get("headline") or entry.get("title"),
        "analysis_note": entry.get("analysis_note") or entry.get("summary"),
        "source": entry.get("source") or entry.get("url"),
        "published_at": entry.get("published_at"),
        "sentiment_score_hint": entry.get("sentiment_score_hint"),
        "curated_reference": True,
        "source_registry_reference": source_registry_reference,
        "manual_reference": manual_reference,
    }
    return _government_enrich_metric(metric)


def _government_reference_profile_for_url(source_entry: Dict[str, Any], url: str) -> Dict[str, Any]:
    institution_name = str(source_entry.get("institution_name") or source_entry.get("country_name") or "Official source").strip()
    hint_parts = [
        source_entry.get("institution_name"),
        source_entry.get("country_name"),
        url,
        " ".join(source_entry.get("candidate_title_keywords") or []),
        " ".join(source_entry.get("include_title_keywords") or []),
    ]
    hint_text = _government_normalize_text(" ".join(str(part or "") for part in hint_parts))

    metric_name = "finance_general"
    title = f"{institution_name} economic bulletin and financial stability report releases"
    summary = (
        f"Publication hub used to reinforce official economic bulletin, financial stability report, "
        f"and macro-financial coverage from {institution_name}."
    )

    if any(keyword in hint_text for keyword in ("monetary policy", "policy rate", "bank rate", "cash rate", "repo rate", "copom", "fomc", "mpc", "monetarypolicy")):
        metric_name = "interest_rate"
        title = f"{institution_name} monetary policy report and policy decision releases"
        summary = (
            f"Official monetary policy report, policy decision, and rate-setting releases from {institution_name}."
        )
    elif any(keyword in hint_text for keyword in ("inflation", "cpi", "price", "hicp", "ppi", "inflation expectations")):
        metric_name = "inflation"
        title = f"{institution_name} inflation report and price releases"
        summary = (
            f"Official inflation report, price-level, and inflation-expectations publications from {institution_name}."
        )
    elif any(keyword in hint_text for keyword in ("balance of payments", "current account", "exchange", "foreign exchange", "reserves", "external", "iip")):
        metric_name = "fx"
        title = f"{institution_name} balance of payments and exchange-rate releases"
        summary = (
            f"Official balance of payments, reserves, current-account, and exchange-rate releases from {institution_name}."
        )
    elif any(keyword in hint_text for keyword in ("gdp", "growth", "economic bulletin", "economic review", "economic update", "outlook", "forecast", "projections", "monthly report", "quarterly report", "tankan", "state of the economy")):
        metric_name = "gdp"
        title = f"{institution_name} economic bulletin and macroeconomic projections"
        summary = (
            f"Official economic bulletin, growth, inflation, and macroeconomic projections from {institution_name}."
        )
    elif any(keyword in hint_text for keyword in ("bond", "yield", "securities", "credit", "money stock", "consumer credit", "industrial production", "liquidity", "market operations", "financial stability")):
        metric_name = "finance_general"
        title = f"{institution_name} financial stability report and market operations"
        summary = (
            f"Official financial stability report, liquidity, credit, and market-operations releases from {institution_name}."
        )

    return {
        "url": url,
        "title": title,
        "summary": summary,
        "metric_name": metric_name,
        "published_at": datetime.now(timezone.utc).date().isoformat(),
    }


def _government_source_registry_metrics(country_code: str, country_name: Optional[str], region: Optional[str]) -> list[Dict[str, Any]]:
    metrics: list[Dict[str, Any]] = []
    normalized_code = str(country_code or "").upper()
    for source_entry in _load_government_source_registry():
        if str(source_entry.get("country_code") or "").upper() != normalized_code:
            continue
        for direct_item in source_entry.get("direct_items") or []:
            candidate = _build_government_reference_metric(
                normalized_code,
                country_name or source_entry.get("country_name"),
                region or _government_region_for_code(normalized_code),
                dict(direct_item or {}),
                source_registry_reference=True,
            )
            if _is_direct_indicator_metric(candidate):
                metrics.append(candidate)
    return metrics


def _government_source_registry_publication_metrics(country_code: str, country_name: Optional[str], region: Optional[str]) -> list[Dict[str, Any]]:
    metrics: list[Dict[str, Any]] = []
    normalized_code = str(country_code or "").upper()
    for source_entry in _load_government_source_registry():
        if str(source_entry.get("country_code") or "").upper() != normalized_code:
            continue

        direct_item_urls = {
            str((direct_item or {}).get("url") or "").strip()
            for direct_item in source_entry.get("direct_items") or []
            if str((direct_item or {}).get("url") or "").strip()
        }
        reference_urls = []
        rss_url = str(source_entry.get("rss_url") or "").strip()
        if rss_url:
            reference_urls.append(rss_url)
        for list_url in source_entry.get("list_urls") or []:
            normalized_url = str(list_url or "").strip()
            if normalized_url:
                reference_urls.append(normalized_url)
        base_url = str(source_entry.get("base_url") or "").strip()
        if base_url:
            reference_urls.append(base_url)

        seen_urls = set()
        for url in reference_urls:
            if not url or url in seen_urls or url in direct_item_urls:
                continue
            seen_urls.add(url)
            entry = _government_reference_profile_for_url(source_entry, url)
            candidate = _build_government_reference_metric(
                normalized_code,
                country_name or source_entry.get("country_name"),
                region or _government_region_for_code(normalized_code),
                entry,
                source_registry_reference=True,
            )
            candidate["reference_hub"] = True
            if _is_direct_indicator_metric(candidate):
                metrics.append(candidate)
    return metrics


def _government_minimum_reference_metrics(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    existing_metrics: list[Dict[str, Any]],
) -> list[Dict[str, Any]]:
    normalized_code = str(country_code or "").upper()
    fill_target = min(_government_target_metric_count(normalized_code), 3)
    if len(existing_metrics) >= fill_target:
        return []

    candidate_urls: list[str] = []
    for source_entry in _load_government_source_registry():
        if str(source_entry.get("country_code") or "").upper() != normalized_code:
            continue
        for url in [
            *[str(item or "").strip() for item in source_entry.get("list_urls") or []],
            str(source_entry.get("base_url") or "").strip(),
            str(source_entry.get("rss_url") or "").strip(),
        ]:
            if url and url not in candidate_urls:
                candidate_urls.append(url)

    if not candidate_urls:
        fallback_source = next(
            (
                str(metric.get("source") or metric.get("url") or "").strip()
                for metric in existing_metrics
                if str(metric.get("source") or metric.get("url") or "").strip()
            ),
            "",
        )
        if fallback_source:
            candidate_urls.append(fallback_source)
    elif len(candidate_urls) < max(0, fill_target - len(existing_metrics)):
        while len(candidate_urls) < max(0, fill_target - len(existing_metrics)):
            candidate_urls.append(candidate_urls[-1])

    metrics: list[Dict[str, Any]] = []
    for index, url in enumerate(candidate_urls[: max(0, fill_target - len(existing_metrics))], start=1):
        entry = {
            "url": url,
            "title": (
                f"{_government_country_name_for_code(normalized_code, country_name)} economic bulletin "
                f"reference {index}"
            ),
            "summary": (
                f"Fallback economic bulletin and macroeconomic projections reference for "
                f"{_government_country_name_for_code(normalized_code, country_name)} used to avoid "
                "single-item country detail cards in the simulated pipeline."
            ),
            "metric_name": "gdp",
            "published_at": datetime.now(timezone.utc).date().isoformat(),
        }
        candidate = _build_government_reference_metric(
            normalized_code,
            country_name,
            region,
            entry,
            source_registry_reference=True,
        )
        candidate["reference_hub"] = True
        if _is_direct_indicator_metric(candidate):
            metrics.append(candidate)
    return metrics


def _government_manual_fallback_metrics(country_code: str, country_name: Optional[str], region: Optional[str]) -> list[Dict[str, Any]]:
    metrics: list[Dict[str, Any]] = []
    normalized_code = str(country_code or "").upper()
    for entry in _load_government_curated_fallbacks().get(normalized_code, []):
        candidate = _build_government_reference_metric(
            normalized_code,
            country_name,
            region,
            entry,
            manual_reference=True,
        )
        if _is_direct_indicator_metric(candidate):
            metrics.append(candidate)
    return metrics


def _government_prepare_metric_candidates(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    raw_metrics: Any,
) -> list[Dict[str, Any]]:
    candidates: list[Dict[str, Any]] = []
    if isinstance(raw_metrics, list):
        for raw_metric in raw_metrics:
            if not isinstance(raw_metric, dict):
                continue
            candidate = _government_enrich_metric(raw_metric)
            if _is_direct_indicator_metric(candidate):
                candidates.append(candidate)

    candidates.extend(_government_source_registry_metrics(country_code, country_name, region))
    candidates.extend(_government_manual_fallback_metrics(country_code, country_name, region))

    candidates.sort(key=_government_metric_sort_key, reverse=True)
    deduped = _government_dedupe_metrics(candidates)
    selected_by_metric: Dict[str, Dict[str, Any]] = {}
    for candidate in deduped:
        resolved_metric_name = _government_resolve_target_metric_name(candidate)
        if not resolved_metric_name or resolved_metric_name in selected_by_metric:
            continue
        selected_by_metric[resolved_metric_name] = _government_finalize_metric_candidate(
            country_code,
            country_name,
            region,
            resolved_metric_name,
            candidate,
        )

    completed_metrics: list[Dict[str, Any]] = []
    for metric_name in GOVERNMENT_TARGET_METRIC_ORDER:
        metric = selected_by_metric.get(metric_name)
        if not metric:
            metric = _government_build_catalog_metric(country_code, country_name, region, metric_name)
        if metric:
            completed_metrics.append(metric)
    return completed_metrics


def _government_region_for_code(country_code: Optional[str], current_region: Optional[str] = None) -> str:
    normalized_region = str(current_region or "").strip().lower()
    if normalized_region and normalized_region != "other":
        return normalized_region
    code = str(country_code or "").strip().upper()
    catalog_region = str(_government_catalog_country_meta(code).get("region") or "").strip().lower()
    if catalog_region:
        return catalog_region
    return GOVERNMENT_COUNTRY_REGION_MAP.get(code, normalized_region or "other")


def _government_country_name_for_code(country_code: Optional[str], current_name: Optional[str] = None) -> str:
    name = str(current_name or "").strip()
    if name:
        return name
    code = str(country_code or "").strip().upper()
    catalog_name = str(_government_catalog_country_meta(code).get("country_name") or "").strip()
    if catalog_name:
        return catalog_name
    return (GOVERNMENT_TARGET_FILL_COUNTRIES.get(code) or {}).get("country_name", code or "Unknown")


def _normalize_government_country_record(record: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(record or {})
    code = normalized.get("country_code") or normalized.get("code")
    normalized["country_name"] = _government_country_name_for_code(code, normalized.get("country_name") or normalized.get("name"))
    normalized["region"] = _government_region_for_code(
        code,
        normalized.get("region"),
    )
    return normalized


def _government_metric_text(metric: Dict[str, Any]) -> str:
    source = str(metric.get("source") or metric.get("url") or "")
    source_text = _government_url_text(source)
    parts = [
        metric.get("title"),
        metric.get("headline"),
        metric.get("analysis_note"),
        source_text,
    ]
    return _government_normalize_text(" ".join(str(part or "") for part in parts))


def _government_metric_content_text(metric: Dict[str, Any]) -> str:
    parts = [
        metric.get("title"),
        metric.get("headline"),
        metric.get("analysis_note"),
    ]
    return _government_normalize_text(" ".join(str(part or "") for part in parts))


def _government_metric_has_numeric_signal(metric: Dict[str, Any]) -> bool:
    content_text = _government_metric_content_text(metric)
    if GOVERNMENT_NUMERIC_SIGNAL_RE.search(content_text):
        return True
    for field in ("metric_value", "previous_value"):
        value = metric.get(field)
        if value not in (None, ""):
            return True
    return False


def _government_is_collection_page(metric: Dict[str, Any]) -> bool:
    if metric.get("reference_hub"):
        return True

    source = str(metric.get("source") or metric.get("url") or "").strip().lower()
    if not source:
        return False

    parsed = urlparse(source)
    path = parsed.path.rstrip("/").lower()
    query = parse_qs(parsed.query)

    if any(keyword in source for keyword in GOVERNMENT_COLLECTION_URL_KEYWORDS):
        return True

    if path in {
        "",
        "/",
        "/statistics",
        "/publications",
        "/media",
        "/news",
        "/en",
        "/english",
        "/monetary-policy-report",
        "/monetary-policy-summary-and-minutes",
        "/rates/exchange",
    }:
        if any("content" in str(value).lower() for value in query.get("q", [])):
            return False
        return True

    if path.endswith("/index.en.html"):
        if re.search(r"/20\d{2}/\d{2}/[^/]+/index\.en\.html$", path):
            return False
        return True

    if path.endswith("/index.html") and not (
        query.get("id")
        or query.get("Id")
        or query.get("prid")
        or re.search(r"/\d{6,}/index\.html$", path)
        or re.search(r"/20\d{2}/\d{2}/[^/]+/index\.html$", path)
    ):
        return True

    if "bs_pressreleasedisplay.aspx" in path and not query.get("prid"):
        return True

    if path.endswith("/focusmarketreadout") or path.endswith("/copomstatements"):
        return True

    return False


def _government_has_specific_url_signal(source: str) -> bool:
    if not source:
        return False

    parsed = urlparse(source)
    path = parsed.path.lower()
    query = parse_qs(parsed.query)
    source_text = _government_url_text(source)

    if any(query.get(key) for key in ("prid", "id", "Id")):
        return True
    if path.endswith((".pdf", ".xls", ".xlsx")):
        return True
    if "current/default.htm" in path or "current/default.html" in path:
        return True
    if re.search(r"/(?:t\d{8}_\d+|[a-z]{2,}\d{6,}|.*--\d{6,})(?:/|$)", path):
        return True
    if any(fragment in path for fragment in (
        "/exchange-rates.html",
        "/interest-rates/corra/",
        "/effective-interest-rates/",
        "/money-and-credit/",
        "/harmonised-index-of-consumer-prices-",
        "/treasurybilloriginalmaturities",
    )):
        return True
    if re.search(r"/20\d{2}/", path) and any(
        keyword in source_text
        for keyword in (
            *GOVERNMENT_SPECIFIC_RELEASE_KEYWORDS,
            "money and credit",
            "effective interest rates",
            "exchange rates",
            "consumer expectations survey",
        )
    ):
        return True
    return False


def _government_has_specific_release_signal(metric: Dict[str, Any]) -> bool:
    content_text = _government_metric_content_text(metric)
    source = str(metric.get("source") or metric.get("url") or "")
    combined_text = _government_normalize_text(f"{content_text} {_government_url_text(source)}")
    if any(keyword in combined_text for keyword in GOVERNMENT_SPECIFIC_RELEASE_KEYWORDS):
        return True
    source_text = _government_url_text(source)
    if any(
        keyword in source_text
        for keyword in (
            *GOVERNMENT_SPECIFIC_RELEASE_KEYWORDS,
            "money and credit",
            "effective interest rates",
            "exchange rates",
            "consumer expectations survey",
        )
    ):
        return _government_has_specific_url_signal(source)
    return False


def _is_direct_indicator_metric(metric: Dict[str, Any]) -> bool:
    content_text = _government_metric_content_text(metric)
    source = str(metric.get("source") or metric.get("url") or "")
    text = _government_normalize_text(f"{content_text} {_government_url_text(source)}")
    if not text or not source:
        return False

    if _government_is_collection_page(metric):
        return False

    has_indicator_keyword = _government_has_indicator_keyword(text)
    has_publication_keyword = _government_has_publication_keyword(text)
    has_numeric_signal = _government_metric_has_numeric_signal(metric)
    has_specific_release_signal = _government_has_specific_release_signal(metric)
    is_curated_reference = bool(metric.get("curated_reference")) or bool(metric.get("source_registry_reference"))

    if _government_has_off_topic_keyword(text):
        return False
    if not (has_indicator_keyword or has_publication_keyword or has_specific_release_signal):
        return False
    if has_numeric_signal:
        return True
    if _government_has_generic_title(metric):
        return False
    if has_specific_release_signal and (has_indicator_keyword or has_publication_keyword or is_curated_reference):
        return True
    return False


def _filter_government_metrics(metrics: Any) -> list[Dict[str, Any]]:
    if not isinstance(metrics, list):
        return []
    filtered = []
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        enriched = _government_enrich_metric(metric)
        if _is_direct_indicator_metric(enriched):
            filtered.append(enriched)
    filtered.sort(key=_government_metric_sort_key, reverse=True)
    return _government_dedupe_metrics(filtered)


def _government_overall_from_metrics(metrics: Any, analyzed_at: Optional[str] = None) -> Dict[str, Any]:
    valid_metrics = [metric for metric in metrics or [] if isinstance(metric, dict)]
    scores = []
    for metric in valid_metrics:
        try:
            scores.append(float(metric.get("sentiment_score") or 0.0))
        except (TypeError, ValueError):
            scores.append(0.0)

    average_score = round(sum(scores) / len(scores), 4) if scores else 0.0
    if average_score > 0.05:
        label = "positive"
    elif average_score < -0.05:
        label = "negative"
    else:
        label = "neutral"

    return {
        "score": average_score,
        "label": label,
        "positive_count": sum(1 for metric in valid_metrics if str(metric.get("sentiment_label") or "").lower() == "positive"),
        "neutral_count": sum(1 for metric in valid_metrics if str(metric.get("sentiment_label") or "").lower() == "neutral"),
        "negative_count": sum(1 for metric in valid_metrics if str(metric.get("sentiment_label") or "").lower() == "negative"),
        "analyzed_at": analyzed_at or datetime.now(timezone.utc).isoformat(),
    }


def _build_government_country_summary(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    overall: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    resolved_overall = dict(overall or {})
    return {
        "country_code": country_code,
        "country_name": _government_country_name_for_code(country_code, country_name),
        "region": _government_region_for_code(country_code, region),
        "overall_score": float(resolved_overall.get("score") or 0.0),
        "overall_label": resolved_overall.get("label") or "neutral",
        "positive_count": int(resolved_overall.get("positive_count") or 0),
        "neutral_count": int(resolved_overall.get("neutral_count") or 0),
        "negative_count": int(resolved_overall.get("negative_count") or 0),
    }


def _government_country_summary_metric_count(country: Dict[str, Any]) -> int:
    return (
        int(country.get("positive_count") or 0)
        + int(country.get("neutral_count") or 0)
        + int(country.get("negative_count") or 0)
    )


def _government_detail_for_summary_backfill(
    country_code: str,
    country_name: Optional[str],
    region: Optional[str],
    prepared_mock: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    normalized_code = str(country_code or "").strip().upper()
    if not normalized_code:
        return None

    prepared_details = dict((prepared_mock or {}).get("country_details") or {})
    detail = prepared_details.get(normalized_code)
    if detail and detail.get("metrics"):
        return detail

    metrics = _government_prepare_metric_candidates(normalized_code, country_name, region, [])
    if not metrics:
        return None

    return {
        "country": {
            "code": normalized_code,
            "name": _government_country_name_for_code(normalized_code, country_name),
            "region": _government_region_for_code(normalized_code, region),
        },
        "overall": _government_overall_from_metrics(metrics),
        "metrics": metrics,
    }


def _government_backfill_country_summaries(
    payload: Dict[str, Any],
    prepared_mock: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    normalized = _normalize_government_countries_payload(payload)
    rebuilt_countries = []

    for country in normalized.get("countries") or []:
        normalized_country = _normalize_government_country_record(country)
        country_code = str(normalized_country.get("country_code") or "").strip().upper()
        if country_code and _government_country_summary_metric_count(normalized_country) <= 0:
            detail = _government_detail_for_summary_backfill(
                country_code,
                normalized_country.get("country_name"),
                normalized_country.get("region"),
                prepared_mock=prepared_mock,
            )
            if detail:
                normalized_country = _build_government_country_summary(
                    country_code,
                    detail.get("country", {}).get("name") or normalized_country.get("country_name"),
                    detail.get("country", {}).get("region") or normalized_country.get("region"),
                    overall=detail.get("overall"),
                )
        rebuilt_countries.append(normalized_country)

    normalized["countries"] = rebuilt_countries
    normalized["count"] = len(rebuilt_countries)
    return normalized


def _augment_government_countries_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized = _normalize_government_countries_payload(payload)
    countries = normalized.get("countries") or []
    seen_codes = {
        str(country.get("country_code") or country.get("code") or "").strip().upper()
        for country in countries
        if str(country.get("country_code") or country.get("code") or "").strip()
    }

    target_catalog = _load_government_indicator_link_catalog()
    target_fill_source: Dict[str, Dict[str, Any]] = {}
    for country_code, meta in GOVERNMENT_TARGET_FILL_COUNTRIES.items():
        target_fill_source[str(country_code).strip().upper()] = dict(meta or {})
    for country_code, meta in target_catalog.items():
        normalized_code = str(country_code).strip().upper()
        if not normalized_code:
            continue
        existing_meta = target_fill_source.setdefault(normalized_code, {})
        merged_meta = dict(existing_meta)
        merged_meta.update(dict(meta or {}))
        target_fill_source[normalized_code] = merged_meta

    for country_code, meta in target_fill_source.items():
        if country_code in seen_codes:
            continue
        fallback_detail = _generate_generic_country_mock(country_code)
        countries.append(
            _build_government_country_summary(
                country_code,
                meta.get("country_name"),
                meta.get("region"),
                overall=fallback_detail.get("overall"),
            )
        )
        seen_codes.add(country_code)

    normalized["countries"] = countries
    normalized["count"] = len(countries)
    normalized.setdefault("success", True)
    return normalized


def _build_government_global_payload(countries_payload: Dict[str, Any], base_payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    countries = countries_payload.get("countries") or []
    scores = []
    for country in countries:
        try:
            scores.append(float(country.get("overall_score") or 0.0))
        except (TypeError, ValueError):
            scores.append(0.0)

    global_score = round(sum(scores) / len(scores), 4) if scores else 0.0
    if global_score > 0.05:
        global_label = "positive"
    elif global_score < -0.05:
        global_label = "negative"
    else:
        global_label = "neutral"

    base = dict(base_payload or {})
    return {
        "global_score": global_score,
        "global_label": global_label,
        "countries_count": len(countries),
        "analyzed_at": base.get("analyzed_at") or datetime.now(timezone.utc).isoformat(),
        "is_mock": base.get("is_mock"),
    }


def _normalize_government_countries_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(payload or {})
    countries = normalized.get("countries")
    if isinstance(countries, list):
        normalized["countries"] = [_normalize_government_country_record(country) for country in countries]
        normalized["count"] = len(normalized["countries"])
    return normalized


def _normalize_government_country_detail_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(payload or {})
    country = dict(normalized.get("country") or {})
    code = (
        country.get("code")
        or normalized.get("country_code")
        or normalized.get("code")
    )
    country["name"] = _government_country_name_for_code(code, country.get("name"))
    country["region"] = _government_region_for_code(code, country.get("region"))
    normalized["country"] = country
    filtered_metrics = _government_prepare_metric_candidates(
        str(code or "").upper(),
        country.get("name"),
        country.get("region"),
        normalized.get("metrics"),
    )
    normalized["metrics"] = filtered_metrics
    analyzed_at = dict(normalized.get("overall") or {}).get("analyzed_at")
    normalized["overall"] = _government_overall_from_metrics(filtered_metrics, analyzed_at=analyzed_at)
    if not filtered_metrics:
        normalized["message"] = "No validated direct economic-indicator items are available for this country yet."
    normalized.setdefault("success", True)
    return normalized


def _normalize_government_news_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(payload or {})
    items = normalized.get("items")
    if not isinstance(items, list):
        return normalized
    normalized_items = []
    for item in items:
        normalized_item = dict(item or {})
        normalized_item["region"] = _government_region_for_code(
            normalized_item.get("country_code"),
            normalized_item.get("region"),
        )
        normalized_items.append(normalized_item)
    normalized["items"] = normalized_items
    normalized["count"] = len(normalized_items)
    return normalized


def _government_prepared_mock_paths() -> list[Path]:
    configured_path = os.getenv("GOVERNMENT_DATA_SNAPSHOT") or os.getenv("GOVERNMENT_NEWS_OUTPUT_JSON")
    candidates = []
    if configured_path:
        candidates.append(Path(configured_path))
    candidates.extend([
        _government_project_root() / "data" / "government" / "latest_government_data.json",
        _government_backend_root() / "_lib" / "mock_government_data.json",
    ])

    resolved_paths = []
    seen = set()
    for candidate in candidates:
        try:
            key = str(candidate.resolve())
        except Exception:
            key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        resolved_paths.append(candidate)
    return resolved_paths


def _prepare_government_mock_bundle(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    prepared = dict(raw_data or {})
    filtered_details = {}
    for country_code, detail in (prepared.get("country_details") or {}).items():
        normalized_detail = _normalize_government_country_detail_payload(detail or {})
        normalized_detail["is_mock"] = True
        filtered_details[str(country_code).upper()] = normalized_detail

    countries_payload = _augment_government_countries_payload(prepared.get("countries") or {})
    rebuilt_countries = []
    for country in countries_payload.get("countries") or []:
        normalized_country = _normalize_government_country_record(country)
        country_code = str(normalized_country.get("country_code") or "").strip().upper()
        detail = filtered_details.get(country_code)
        if not detail:
            detail = _generate_generic_country_mock(country_code)
            detail["is_mock"] = True
            filtered_details[country_code] = detail
        if detail:
            normalized_country = _build_government_country_summary(
                country_code,
                detail.get("country", {}).get("name") or normalized_country.get("country_name"),
                detail.get("country", {}).get("region") or normalized_country.get("region"),
                overall=detail.get("overall"),
            )
        rebuilt_countries.append(normalized_country)

    countries_payload["countries"] = rebuilt_countries
    countries_payload["count"] = len(rebuilt_countries)
    countries_payload["is_mock"] = True

    global_payload = _build_government_global_payload(
        countries_payload,
        {**dict(prepared.get("global_sentiment") or {}), "is_mock": True},
    )
    global_payload["is_mock"] = True

    prepared["countries"] = countries_payload
    prepared["country_details"] = filtered_details
    prepared["global_sentiment"] = global_payload
    return prepared


def _load_prepared_government_mock_bundle() -> Optional[Dict[str, Any]]:
    for mock_file in _government_prepared_mock_paths():
        if not mock_file.exists():
            continue
        try:
            with open(mock_file, "r", encoding="utf-8-sig") as f:
                raw_data = json.load(f)
            prepared = _prepare_government_mock_bundle(raw_data)
            prepared["snapshot_source"] = str(mock_file)
            return prepared
        except Exception as exc:
            logger.warning("Failed to load government snapshot '%s': %s", mock_file, exc)
    return None

_MARKET_TO_ASSET_TYPE = {
    "crypto":  "crypto",
    "stocks":  "stock",
    "stock":   "stock",
    "forex":   "forex",
    "fx":      "forex",
    "futures": "futures",
}


# ── Background refresh function (called by queue workers) ─────────────────
async def _refresh_price_fn(cache_key: str) -> None:
    registered = _CACHE_REFRESHERS.get(cache_key)
    if not registered:
        logger.warning("[CacheRefresh] No registered fetcher for '%s'", cache_key)
        await price_cache.release_refresh(cache_key)
        return

    asset_type, fetch_fn = registered
    await refresh_and_persist(
        cache_key,
        asset_type,
        fetch_fn,
        log_prefix="CacheRefresh",
    )


_CACHE_REFRESHERS: dict[str, tuple[str, Callable[[], Awaitable[Any]]]] = {}


def _register_refresh(cache_key: str, asset_type: str, fetch_fn: Callable[[], Awaitable[Any]]) -> None:
    _CACHE_REFRESHERS[cache_key] = (asset_type, fetch_fn)


def _build_param_cache_key(prefix: str, params: Dict[str, Any]) -> str:
    payload = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
    return f"{prefix}:{digest}"


async def _read_l3_snapshot(cache_key: str) -> Optional[dict]:
    def _query():
        try:
            with get_cursor() as cur:
                cur.execute(
                    "SELECT data, last_updated_at FROM cache.price_snapshot WHERE cache_key = %s",
                    (cache_key,),
                )
                return cur.fetchone()
        except Exception:
            return None

    return await asyncio.to_thread(_query)


def _format_market_tickers(tickers: Optional[str], market: Optional[str]) -> Optional[str]:
    if not tickers:
        return tickers
    prefix = "CRYPTO:" if market == "crypto" else "FOREX:" if market == "forex" else ""
    if not prefix:
        return tickers
    return ",".join(
        [
            f"{prefix}{ticker.strip().upper()}" if not ticker.strip().startswith(prefix) else ticker.strip().upper()
            for ticker in tickers.split(",")
            if ticker.strip()
        ]
    )


def _normalize_market_summary_ticker(ticker: str, market: str) -> str:
    normalized = (ticker or "").strip().upper()
    if market == "forex":
        normalized = normalized.replace("C:", "").replace("FOREX:", "")
        normalized = normalized.replace("/", "").replace("-", "").replace(" ", "")
    return normalized


def _parse_social_time(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    if re.match(r"^\d{8}T\d{6}$", value):
        return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    if re.match(r"^\d{8}T\d{4}$", value):
        return datetime.strptime(value, "%Y%m%dT%H%M").replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


# ── Cache-first helper ─────────────────────────────────────────────────────
async def _cache_first(cache_key: str, asset_type: str, fetch_fn) -> Any:
    """
    Universal cache-first read with background refresh.

    Flow:
      1. L1/L2 fresh hit  → return immediately
      2. L1/L2 stale      → enqueue refresh (if not already running)
                            → return stale data
      3. Cold start        → try L3 (DB snapshot)
                            → if still nothing, call fetch_fn() directly
    """
    entry = await price_cache.get(cache_key)

    if entry and price_cache.is_fresh(entry):
        return entry.data

    # Enqueue background refresh (deduplicated)
    if not price_cache.is_refreshing(cache_key):
        claimed = await price_cache.claim_refresh(cache_key)
        if claimed:
            await refresh_queue.enqueue(cache_key)

    # Return stale L1/L2 data while refresh runs
    if entry:
        return entry.data

    # Cold start: try L3 DB snapshot first
    row = await _read_l3_snapshot(cache_key)
    if row:
        data, updated_at = row
        await price_cache.set(cache_key, asset_type, data)
        return data

    # Truly cold: block on a direct API call
    data = await fetch_fn()
    await price_cache.set(cache_key, asset_type, data)
    return data


# ── Refresh queue (forward-declared here; started in on_startup) ───────────
refresh_queue = PriceRefreshQueue(
    refresh_fn=_refresh_price_fn,
    num_workers=max(1, int(os.getenv("PRICE_REFRESH_WORKERS", "2"))),
)
message_news_refresh_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="news_refresh",
    worker_name_prefix="message-refresh",
    num_workers=min(8, max(1, int(os.getenv("MESSAGE_REFRESH_WORKERS", "4")))),
    recover_on_start=True,
)
message_government_refresh_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="government_refresh",
    worker_name_prefix="message-government-refresh",
    num_workers=min(4, max(1, int(os.getenv("MESSAGE_GOVERNMENT_REFRESH_WORKERS", "2")))),
    recover_on_start=True,
)
message_social_refresh_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="social_refresh",
    worker_name_prefix="message-social-refresh",
    num_workers=min(4, max(1, int(os.getenv("MESSAGE_SOCIAL_REFRESH_WORKERS", "2")))),
    recover_on_start=True,
)
message_impact_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="impact_enrichment",
    worker_name_prefix="message-impact",
    num_workers=max(1, int(os.getenv("MESSAGE_IMPACT_WORKERS", "3"))),
    batch_task_type="impact_enrichment",
    batch_size=max(1, int(os.getenv("MESSAGE_IMPACT_BATCH_SIZE", os.getenv("MESSAGE_FINBERT_BATCH_SIZE", "16")))),
)
message_government_impact_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="government_impact_enrichment",
    worker_name_prefix="message-government-impact",
    num_workers=min(2, max(1, int(os.getenv("MESSAGE_GOVERNMENT_IMPACT_WORKERS", "1")))),
    batch_task_type="government_impact_enrichment",
    batch_size=max(1, int(os.getenv("MESSAGE_GOVERNMENT_IMPACT_BATCH_SIZE", os.getenv("MESSAGE_FINBERT_BATCH_SIZE", "12")))),
)
message_social_impact_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="social_impact_enrichment",
    worker_name_prefix="message-social-impact",
    num_workers=min(2, max(1, int(os.getenv("MESSAGE_SOCIAL_IMPACT_WORKERS", "1")))),
    batch_task_type="social_impact_enrichment",
    batch_size=max(1, int(os.getenv("MESSAGE_SOCIAL_IMPACT_BATCH_SIZE", os.getenv("MESSAGE_FINBERT_BATCH_SIZE", "10")))),
)
message_price_response_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="price_response",
    worker_name_prefix="message-price",
    num_workers=min(2, max(1, int(os.getenv("MESSAGE_PRICE_RESPONSE_WORKERS", "1")))),
)
message_government_price_response_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="government_price_response",
    worker_name_prefix="message-government-price",
    num_workers=max(1, int(os.getenv("MESSAGE_GOVERNMENT_PRICE_RESPONSE_WORKERS", "1"))),
)
message_social_price_response_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="social_price_response",
    worker_name_prefix="message-social-price",
    num_workers=max(1, int(os.getenv("MESSAGE_SOCIAL_PRICE_RESPONSE_WORKERS", "1"))),
)
message_calibration_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="calibration_refresh",
    worker_name_prefix="message-calibration",
    num_workers=max(1, int(os.getenv("MESSAGE_CALIBRATION_WORKERS", "1"))),
)
message_government_calibration_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="government_calibration_refresh",
    worker_name_prefix="message-government-calibration",
    num_workers=max(1, int(os.getenv("MESSAGE_GOVERNMENT_CALIBRATION_WORKERS", "1"))),
)
message_social_calibration_queue = MessageTaskQueue(
    handler=message_intelligence_service.handle_background_task,
    task_type="social_calibration_refresh",
    worker_name_prefix="message-social-calibration",
    num_workers=max(1, int(os.getenv("MESSAGE_SOCIAL_CALIBRATION_WORKERS", "1"))),
)
message_task_queues = [
    message_news_refresh_queue,
    message_government_refresh_queue,
    message_social_refresh_queue,
    message_impact_queue,
    message_government_impact_queue,
    message_social_impact_queue,
    message_price_response_queue,
    message_government_price_response_queue,
    message_social_price_response_queue,
    message_calibration_queue,
    message_government_calibration_queue,
    message_social_calibration_queue,
]


def classify_social_item_sentiment(score: float) -> str:
    if score > 0.15:
        return "positive"
    if score < -0.15:
        return "negative"
    return "neutral"

from database.db_pool import get_conn, release_conn, get_cursor

def get_db_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL not set")
    return get_conn()

DISCLAIMER_ACCEPTANCES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS disclaimer_acceptances (
  id SERIAL PRIMARY KEY,
  session_id TEXT NOT NULL,
  disclaimer_version TEXT NOT NULL,
  disclaimer_hash TEXT NOT NULL,
  country TEXT,
  accepted BOOLEAN DEFAULT TRUE,
  accepted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  ip_address TEXT,
  user_id INTEGER NULL
);
"""

def ensure_disclaimer_table_exists():
    conn = None
    cur = None
    try:
        conn = get_db_conn()
        cur = conn.cursor()
        cur.execute(DISCLAIMER_ACCEPTANCES_TABLE_SQL)
        conn.commit()
        logger.info("✅ Ensured disclaimer_acceptances table exists")
    except Exception as e:
        logger.error(f"❌ Failed ensuring disclaimer_acceptances table: {e}")
        # Don’t crash startup; but you can choose to raise if you want hard-fail
    finally:
        if cur:
            cur.close()
        if conn:
            release_conn(conn)

@app.get("/")
async def root():
    endpoint = "GET /"
    log_request(logger, endpoint, {})
    response = {"message": "Stock Correlation API", "version": "1.0", "timestamp": datetime.now().isoformat()}
    log_response(logger, endpoint, response)
    return response


@app.get("/api/startup-status")
def comp5703_startup_status():
    return {
        "data": {
            "state": "ready",
            "totalSteps": 1,
            "completedSteps": 1,
            "progress": 100,
            "currentStep": "SafeCapitAI backend ready",
            "message": "SafeCapitAI backend is serving integrated COMP5703 routes.",
            "ready": True,
            "startedAt": None,
            "finishedAt": time.time(),
        }
    }


@app.get("/api/market-shake/summary")
async def get_market_shake_summary():
    endpoint = "GET /api/market-shake/summary"
    log_request(logger, endpoint, {})
    try:
        result = market_shake_service.get_summary()
        log_response(logger, endpoint, {"assets_count": len(result.get("assets", []))}, success=True)
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market-shake/events")
async def get_market_shake_events(
    scope: str = Query("single", description="single | combined"),
    asset: str = Query("Bitcoin", description="Asset name. Used only in single mode."),
    topN: int = Query(5, ge=1, le=50),
    window: int = Query(126, ge=5, le=1000),
    mergeGap: int = Query(180, ge=0, le=2000),
    combinedBaseline: str = Query("normalized", description="combined baseline: normalized | geomean"),
):
    endpoint = "GET /api/market-shake/events"
    params = {
        "scope": scope,
        "asset": asset,
        "topN": topN,
        "window": window,
        "mergeGap": mergeGap,
        "combinedBaseline": combinedBaseline,
    }
    log_request(logger, endpoint, params)
    try:
        normalized_scope = scope.lower()
        if normalized_scope not in {"single", "combined"}:
            raise HTTPException(status_code=400, detail="Invalid scope. Must be 'single' or 'combined'.")
        baseline = combinedBaseline.lower()
        if baseline not in {"normalized", "geomean"}:
            raise HTTPException(status_code=400, detail="Invalid combinedBaseline. Must be 'normalized' or 'geomean'.")

        result = market_shake_service.get_events(
            scope=normalized_scope,
            asset=asset if normalized_scope == "single" else "Bitcoin",
            top_n=topN,
            window=window,
            merge_gap=mergeGap,
            combined_baseline=baseline,
        )
        log_response(
            logger,
            endpoint,
            {"series_count": len(result.get("series", [])), "events_count": len(result.get("events", []))},
            success=True,
        )
        return result
    except ValueError as ve:
        log_error(logger, endpoint, ve)
        raise HTTPException(status_code=400, detail=str(ve))
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/correlation")
async def calculate_correlation(request: Dict[str, Any] = Body(...)):
    """
    Calculate correlation matrix for given symbols with pre-fetched stock data
    """
    endpoint = "POST /api/correlation"
    params = {
        "symbols": request.get("symbols", []),
        "start_date": request.get("start_date"),
        "end_date": request.get("end_date"),
        "data_points": sum(len(data) for data in request.get("stock_data", {}).values())
    }
    log_request(logger, endpoint, params)
    
    try:
        symbols = request.get("symbols", [])
        raw_stock_data = request.get("stock_data", {})
        start_date = request.get("start_date")
        end_date = request.get("end_date")
        
        if not symbols or not raw_stock_data:
            raise HTTPException(status_code=400, detail="symbols and stock_data are required")
        
        formatted_stock_data = {}
        for symbol, data_points in raw_stock_data.items():
            formatted_data = []
            for item in data_points:
                formatted_data.append({
                    'date': datetime.fromtimestamp(item['t'] / 1000).strftime('%Y-%m-%d') if 't' in item else item.get('timestamp'),
                    'open': item.get('o', item.get('open')),
                    'high': item.get('h', item.get('high')),
                    'low': item.get('l', item.get('low')),
                    'close': item.get('c', item.get('close', item.get('price'))),
                    'volume': item.get('v', item.get('volume')),
                    'timestamp': item.get('t', item.get('timestamp'))
                })
            formatted_stock_data[symbol] = formatted_data
        
        # Calculate correlation matrix
        correlation_result = correlation_analyzer.calculate_correlation_matrix(formatted_stock_data)
        correlation_result["symbols"] = symbols
        correlation_result["period"] = f"{start_date} to {end_date}" if start_date and end_date else "N/A"
        
        log_response(logger, endpoint, correlation_result, success=True)
        return correlation_result
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/stock/{symbol}")
async def get_stock_data(symbol: str, start_date: str, end_date: str):
    """Get historical data for a single stock"""
    endpoint = f"GET /api/stock/{symbol}"
    params = {"symbol": symbol, "start_date": start_date, "end_date": end_date}
    log_request(logger, endpoint, params)
    
    try:
        cache_key = _build_param_cache_key("stock_history", params)

        async def _fetch():
            return await market_data_service.get_stock_history(symbol, start_date, end_date)

        _register_refresh(cache_key, "stock", _fetch)
        data = await cache_first(cache_key, "stock", _fetch, refresh_queue=refresh_queue)
        response = {"symbol": symbol, "data": data}
        log_response(logger, endpoint, response)
        return response
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/historical/ticker")
async def get_unified_historical_data(
    ticker: str = Query(..., description="Ticker symbol (e.g., BTCUSD, X:BTCUSD, AAPL, C:EURUSD)"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    market: str = Query(..., description="Market type: crypto, stocks, forex"),
    timespan: str = Query("day", description="Time interval (default: day)")
):
    """
    Get unified historical OHLCV data for crypto/stock/forex.
    Automatically adds market-specific prefixes (X: for crypto, C: for forex) if not present.
    """
    endpoint = "GET /api/historical/ticker"
    log_request(logger, endpoint, {"ticker": ticker, "start_date": start_date, "end_date": end_date, "market": market})
    
    try:
        if market not in ["crypto", "stocks", "forex"]:
            raise HTTPException(status_code=400, detail="Invalid market type. Must be 'crypto', 'stocks', or 'forex'")

        params = {
            "ticker": ticker.upper(),
            "start_date": start_date,
            "end_date": end_date,
            "market": market,
            "timespan": timespan,
        }
        cache_key = _build_param_cache_key("historical_ticker", params)
        asset_type = _MARKET_TO_ASSET_TYPE.get(market, "default")

        async def _fetch():
            return await market_data_service.get_unified_historical_data(
                ticker=ticker,
                start_date=start_date,
                end_date=end_date,
                market=market,
                timespan=timespan,
            )

        _register_refresh(cache_key, asset_type, _fetch)
        result = await cache_first(cache_key, asset_type, _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, result, success=result.get("success", False))
        
        if not result.get("success"):
            raise HTTPException(status_code=404, detail=result.get("error", "Failed to fetch historical data"))
        
        return result
    
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/mock/scenarios")
async def get_mock_scenarios():
    endpoint = "GET /api/mock/scenarios"
    log_request(logger, endpoint, {})
    
    try:
        if not USING_MOCK_DATA:
            return {
                "success": False,
                "message": "Mock data mode is not enabled. Set USING_MOCK_DATA=TRUE in .env",
                "scenarios": []
            }
        
        mock_data_dir = Path(__file__).parent.parent / "_lib"
        index_path = mock_data_dir / "mock_data_index.json"
        
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Mock data index not found")
        
        with open(index_path, 'r', encoding='utf-8') as f:
            index_data = json.load(f)
        
        log_response(logger, endpoint, {"scenarios_count": len(index_data.get("scenarios", []))}, success=True)
        
        return {
            "success": True,
            "using_mock_data": USING_MOCK_DATA,
            "info": index_data.get("mock_data_info", ""),
            "usage": index_data.get("usage", ""),
            "total_datasets": index_data.get("total_datasets", 0),
            "scenarios": index_data.get("scenarios", [])
        }
    
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

class TickerNormalizerRequest(BaseModel):
    text: str

@app.post("/api/deepseek/tickernormalizer", tags=["Chat AI Models"])
async def normalize_tickers(request: TickerNormalizerRequest):
    """
    Extract and normalize stock/crypto tickers from natural language text
    """
    endpoint = "POST /api/deepseek/tickernormalizer"
    params = {"text": request.text[:100] + "..." if len(request.text) > 100 else request.text}
    log_request(logger, endpoint, params)
    
    try:
        result = await deepseek_client.normalize_tickers(request.text)
        log_response(logger, endpoint, {"tickers": result["tickers"], "count": result["count"]}, success=True)
        return result
        
    except httpx.HTTPStatusError as e:
        error_msg = f"Third-party API error: {e.response.status_code}"
        log_error(logger, endpoint, error_msg)
        raise HTTPException(status_code=502, detail=error_msg)
    except httpx.TimeoutException:
        error_msg = "Third-party API timeout"
        log_error(logger, endpoint, error_msg)
        raise HTTPException(status_code=504, detail=error_msg)
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))
    

@app.post("/api/deepseek/correlationsummary", tags=["Chat AI Models"])
async def correlation_summary(correlation_data: Dict[str, Any] = Body(...)):
    """
    Generate AI-powered correlation analysis summary using DeepSeek API
    """
    endpoint = "POST /api/deepseek/correlationsummary"
    log_request(logger, endpoint, {"data_keys": list(correlation_data.keys()) if isinstance(correlation_data, dict) else []})
    
    try:
        # Validate input
        if not correlation_data or not isinstance(correlation_data, dict):
            raise HTTPException(status_code=400, detail="correlation_data must be a non-empty dictionary")
        
        # Use mock data if USING_MOCK_DATA is enabled
        if USING_MOCK_DATA:
            import asyncio
            logger.info("[MOCK MODE] Using mock DeepSeek analysis data")
            
            # Sleep for 2 seconds to simulate API call
            await asyncio.sleep(2)
            
            # Load mock data
            mock_file = Path(__file__).parent.parent / "_lib" / "mock_deepseek_analysis.json"
            
            if not mock_file.exists():
                raise HTTPException(status_code=404, detail="Mock DeepSeek analysis file not found")
            
            with open(mock_file, 'r', encoding='utf-8') as f:
                result = json.load(f)
            
            return result
        
        # Call DeepSeek client for real API mode
        result = await deepseek_client.generate_correlation_summary(correlation_data)
        
        # Log response
        log_response(
            logger, 
            endpoint, 
            {
                "source": result.get("source", "api"),
                "has_title": bool(result.get("title")),
                "has_summary": bool(result.get("summary"))
            }, 
            success=True
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, f"Failed to generate correlation summary: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate correlation summary")
    
    
@app.get("/api/market-summary/technical-indicators")
async def get_market_summary_with_technical_indicators(
    ticker: str = Query(..., description="Ticker symbol (e.g., BTC, AAPL, EUR/USD)"),
    market: str = Query(..., description="Market type: crypto, stock, forex, futures"),
    days: int = Query(12, ge=5, le=400, description="Number of days for historical data (5-400)")
):
    """
    Get market summary with technical indicators for the last N days
    Returns: 24h High/Low, Volume, SMA, EMA, MACD, RSI, 24h Change, N-day Change
    """
    endpoint = f"GET /api/market-summary/technical-indicators"
    log_request(logger, endpoint, {"ticker": ticker, "market": market, "days": days})
    
    try:
        # Validate market type
        valid_markets = ["crypto", "stock", "forex", "futures"]
        if market not in valid_markets:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid market type. Must be one of: {', '.join(valid_markets)}"
            )

        normalized_ticker = _normalize_market_summary_ticker(ticker, market)
        cache_key = f"market_summary:{normalized_ticker}:{market}:{days}"
        asset_type = _MARKET_TO_ASSET_TYPE.get(market, "default")

        async def _fetch():
            return await market_data_service.get_market_summary_with_indicators(
                ticker=normalized_ticker or ticker,
                market=market,
                days=days,
            )

        _register_refresh(cache_key, asset_type, _fetch)
        result = await cache_first(cache_key, asset_type, _fetch, refresh_queue=refresh_queue)

        if not result.get("success"):
            raise HTTPException(status_code=404, detail=result.get("error", "Failed to fetch market data"))

        log_response(logger, endpoint, result)
        return result

    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, str(e))
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/chart-pattern/summary")
async def chart_pattern_summary(
    symbol: str = Query(..., description="Ticker symbol, e.g. AAPL"),
    interval: str = Query("1d", description="Pattern interval: 1h, 1d, or 1wk"),
    limit: int = Query(3, description="Number of recent patterns to return"),
):
    endpoint = "GET /api/chart-pattern/summary"
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    log_request(logger, endpoint, params)

    try:
        summary = await _external_get(
            "/patterns/summary",
            {
                "ticker": symbol,
                "interval": interval,
            },
        )

        recent_patterns = await _external_get(
            "/patterns",
            {
                "ticker": symbol,
                "interval": interval,
                "limit": limit,
            },
        )

        total = summary.get("total", 0) or 0
        bullish = summary.get("bullish", 0) or 0
        bearish = summary.get("bearish", 0) or 0
        neutral = summary.get("neutral", 0) or 0

        if bullish > bearish and bullish > neutral:
            overall_signal = "bullish"
        elif bearish > bullish and bearish > neutral:
            overall_signal = "bearish"
        else:
            overall_signal = "neutral"

        top_patterns = []
        for item in recent_patterns[:limit]:
            top_patterns.append(
                {
                    "pattern": item.get("name") or item.get("pattern") or "Unknown Pattern",
                    "signal": item.get("signal") or "neutral",
                    "family": item.get("family") or "technical",
                    "score": item.get("score"),
                    "time": item.get("end_time") or item.get("time"),
                }
            )

        pattern_scores = [
            float(p["score"])
            for p in top_patterns
            if p.get("score") is not None
        ]
        display_score = round(sum(pattern_scores) / len(pattern_scores) * 100, 2) if pattern_scores else 0

        result = {
            "symbol": symbol,
            "interval": interval,
            "overallSignal": overall_signal,
            "score": display_score,
            "summary": summary,
            "topPatterns": top_patterns,
            "shortTerm": {
                "trend": overall_signal,
                "value": display_score,
                "confidence": None,
                "patterns": [p["pattern"] for p in top_patterns],
            },
            "midTerm": None,
            "longTerm": None,
            "source": "external_safeguard",
        }

        log_response(
            logger,
            endpoint,
            {
                "symbol": result.get("symbol"),
                "overallSignal": result.get("overallSignal"),
                "score": result.get("score"),
            },
            success=True,
        )
        return result

    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        log_error(logger, endpoint, str(exc))
        raise HTTPException(status_code=500, detail=str(exc))

    except Exception as exc:
        log_error(logger, endpoint, exc)
        raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/assets/search")
async def search_assets(
    query: str = Query(..., min_length=1, description="Asset query such as AAPL, PLTR, USD/CAD, USDCAD, gold"),
    market: Optional[str] = Query(None, description="Optional market hint: crypto, stock, forex, futures"),
    limit: int = Query(20, ge=1, le=50),
):
    endpoint = "GET /api/assets/search"
    params = {"query": query, "market": market, "limit": limit}
    log_request(logger, endpoint, params)
    try:
        result = user_preference.search_watchlist_assets(query=query, limit=limit, category=market)
        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("message", "Asset search failed"))
        log_response(logger, endpoint, {"count": result.get("count", 0)}, success=True)
        return result
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/api/comprehensive/top_list")   
async def get_comprehensive_top_list(
    market: str = Query("stocks", description="Market type: stocks, forex, futures, crypto")
):
    endpoint = f"GET /api/comprehensive/top_list?market={market}"
    log_request(logger, endpoint, {"market": market})
    
    try:
        valid_markets = ["stocks", "forex", "futures", "crypto"]
        if market not in valid_markets:
            raise HTTPException(status_code=400, detail=f"Invalid market type. Must be one of: {', '.join(valid_markets)}")

        cache_key = "market_list:stocks:v4" if market == "stocks" else f"market_list:{market}"
        asset_type = "stock_snapshot" if market == "stocks" else _MARKET_TO_ASSET_TYPE.get(market, "default")

        async def _fetch():
            return await market_data_service.get_comprehensive_market_data(
                market=market,
                limit=50,
                stock_loader=load_stock_top_list_db_first,
            )

        _register_refresh(cache_key, asset_type, _fetch)
        result = await cache_first(cache_key, asset_type, _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, {"count": result.get("count", 0)}, success=result.get("success", False))
        return result

        raise HTTPException(status_code=400, detail=f"Unsupported market type: {market}")
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))
    


@app.post("/api/ai/generate-report", tags=["Chat AI Models"])
async def generate_ai_report(request: ChatGPTRequest):
    """Generate AI research report based on user query"""
    endpoint = "POST /api/ai/generate-report"
    params = {
        "query": request.query[:100] + "..." if len(request.query) > 100 else request.query,
        "model": request.model,
        "max_tokens": request.max_tokens,
        "temperature": request.temperature
    }
    log_request(logger, endpoint, params)
    
    try:
        result = await chatgpt_client.generate_report(
            query=request.query,
            model=request.model,
            max_tokens=request.max_tokens,
            temperature=request.temperature
        )
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ai/chat", tags=["Chat AI Models"])
async def chat_with_ai(request: ChatMessagesRequest):
    """Chat with AI assistant with conversation context"""
    endpoint = "POST /api/ai/chat"
    params = {
        "model": request.model,
        "messages_count": len(request.messages),
        "max_tokens": request.max_tokens,
        "temperature": request.temperature
    }
    log_request(logger, endpoint, params)
    
    try:
        # Convert Pydantic models to dict for the rule-based chat logic.
        messages_dict = [{"role": msg.role, "content": msg.content} for msg in request.messages]

        result = generate_chat_reply_new(messages_dict)
        if result is None:
            result = {
                "success": False,
                "error": "No response generated by chat logic.",
                "content": None,
            }
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ai/landing-chat", tags=["Chat AI Models"])
async def landing_chat(request: ChatMessagesRequest):
    """
    Scripted (rule-based) landing chat flow for logged-out visitors.
    Business logic is delegated to application.clients.chat_logic.
    """
    endpoint = "POST /api/ai/landing-chat"
    params = {
        "model": request.model,
        "messages_count": len(request.messages),
        "max_tokens": request.max_tokens,
        "temperature": request.temperature,
    }
    log_request(logger, endpoint, params)

    try:
        messages_dict = [{"role": msg.role, "content": msg.content} for msg in request.messages]
        result = await handle_landing_chat(
            messages=messages_dict,
            model=request.model,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════
# Market Copilot — POST /api/chat/turn (aggregation engine)
# The logged-in smart chat; the scripted /api/ai/landing-chat flow above
# serves logged-out visitors.
# Orchestration lives in application/services/chat_turn; this block only wires
# the existing service instances into ChatTurnDeps and exposes the route.
# ═══════════════════════════════════════════════════════════════════════════

async def _chat_turn_fetch_price(ticker: str, market: str) -> Dict[str, Any]:
    market_key = "stock" if market == "stocks" else market
    normalized_ticker = _normalize_market_summary_ticker(ticker, market_key)
    cache_key = f"market_summary:{normalized_ticker}:{market_key}:90"
    asset_type = _MARKET_TO_ASSET_TYPE.get(market_key, "default")

    async def _fetch():
        return await market_data_service.get_market_summary_with_indicators(
            ticker=normalized_ticker or ticker,
            market=market_key,
            days=90,
        )

    _register_refresh(cache_key, asset_type, _fetch)
    return await cache_first(cache_key, asset_type, _fetch, refresh_queue=refresh_queue)


async def _chat_turn_fetch_news(asset: str, asset_type: str) -> Dict[str, Any]:
    return await asyncio.to_thread(
        message_intelligence_service.get_news_summary,
        asset=asset,
        asset_type=asset_type,
        display_name=None,
        lookback_hours=240,
    )


async def _chat_turn_fetch_social(asset: str, asset_type: str) -> Dict[str, Any]:
    return await asyncio.to_thread(
        message_intelligence_service.get_social_summary,
        asset=asset,
        asset_type=asset_type,
        display_name=None,
        lookback_hours=240,
    )


async def _chat_turn_fetch_government(asset: str, asset_type: str) -> Dict[str, Any]:
    return await asyncio.to_thread(
        message_intelligence_service.get_government_summary,
        asset=asset,
        asset_type=asset_type,
        display_name=None,
        lookback_hours=240,
    )


async def _chat_turn_fetch_whale() -> Dict[str, Any]:
    return await blockcypher_client.get_large_transactions(limit=10, min_value=100000000)


async def _chat_turn_fetch_shake() -> Dict[str, Any]:
    return await asyncio.to_thread(market_shake_service.get_summary)


async def _chat_turn_search_assets(query: str, market: Optional[str], limit: int) -> Dict[str, Any]:
    return await asyncio.to_thread(
        user_preference.search_watchlist_assets,
        query=query,
        limit=limit,
        category=market,
    )


async def _chat_turn_semantic_parse(messages: list) -> Optional[str]:
    """Tier-2 semantic parse via ChatGPT — low temperature, JSON-only output."""
    result = await chatgpt_client.chat_with_context(
        messages=messages,
        model=os.getenv("CHAT_TIER2_MODEL", "gpt-4o-mini"),
        max_tokens=400,
        temperature=0.1,
    )
    return result.get("content") if result.get("success") else None


chat_turn_service = ChatTurnService(
    ChatTurnDeps(
        fetch_price=_chat_turn_fetch_price,
        fetch_news_summary=_chat_turn_fetch_news,
        fetch_social_summary=_chat_turn_fetch_social,
        fetch_government_summary=_chat_turn_fetch_government,
        fetch_whale=_chat_turn_fetch_whale,
        fetch_shake_summary=_chat_turn_fetch_shake,
        search_assets=_chat_turn_search_assets,
        llm_conclusion=deepseek_client.generate_chat_conclusion,
        semantic_parse=_chat_turn_semantic_parse,
    ),
    AnonQuota(),
)

def _chat_is_authenticated(http_request: Request) -> bool:
    """True if the request carries a valid JWT — via the Authorization: Bearer
    header (how the SPA sends it) or the access-token cookie. Non-raising."""
    from jose import jwt as _jose_jwt

    token: Optional[str] = None
    auth_header = http_request.headers.get("authorization") or http_request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    if not token:
        try:
            token = user_auth.get_access_token_from_request(http_request)
        except Exception:
            token = None
    if not token:
        return False
    try:
        _jose_jwt.decode(
            token,
            os.getenv("SECRET_KEY"),
            algorithms=[os.getenv("ALGORITHM", "HS256")],
        )
        return True
    except Exception:
        return False


@app.post("/api/chat/turn", tags=["Chat AI Models"])
async def chat_turn(http_request: Request, http_response: Response, payload: ChatTurnRequest):
    """Market Copilot chat turn: asset/intent resolution -> parallel evidence
    fan-out across real data modules -> Tier-0/Tier-1 conclusion."""
    endpoint = "POST /api/chat/turn"
    log_request(logger, endpoint, {"message": payload.message[:80], "history": len(payload.conversation)})
    try:
        authenticated = _chat_is_authenticated(http_request)
        result = await chat_turn_service.run_turn(payload, authenticated=authenticated, anon_id=None)
        log_response(
            logger,
            endpoint,
            {"kind": result.get("kind"), "evidence_count": len(result.get("evidence", []))},
            success=True,
        )
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/whale/btc", tags=["Whale"])
async def get_btc_whale_transactions(
    limit: int = 50,
    min_value: int = 100000000
):
    """Get large BTC transactions (whale activity)"""
    endpoint = "GET /api/whale/btc"
    params = {"limit": limit, "min_value": min_value}
    log_request(logger, endpoint, params)
    
    try:
        result = await blockcypher_client.get_large_transactions(
            limit=limit,
            min_value=min_value
        )
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))
    

@app.get("/api/news/sentiment",tags=["News"])
async def get_news_sentiment(
    tickers: Optional[str] = None,
    topics: Optional[str] = None,
    time_from: Optional[str] = None,
    time_to: Optional[str] = None,
    sort: str = "LATEST",
    limit: int = 50,
    market: Optional[str] = None
):
    endpoint = "GET /api/news/sentiment"
    log_request(logger, endpoint, {
        "tickers": tickers,
        "topics": topics,
        "time_from": time_from,
        "time_to": time_to,
        "sort": sort,
        "limit": limit,
        "market": market
    })
    
    try:
        formatted_tickers = _format_market_tickers(tickers, market)
        cache_params = {
            "tickers": formatted_tickers,
            "topics": topics,
            "time_from": time_from,
            "time_to": time_to,
            "sort": sort,
            "limit": limit,
            "market": market,
            "mock": USING_MOCK_DATA,
        }
        cache_key = _build_param_cache_key("news_sentiment", cache_params)

        async def _fetch():
            if USING_MOCK_DATA:
                if market == "crypto":
                    mock_file = Path(__file__).parent.parent / "_lib" / "mock_news_sentiment_crypto.json"
                elif market == "forex":
                    mock_file = Path(__file__).parent.parent / "_lib" / "mock_news_sentiment_forex.json"
                else:
                    mock_file = Path(__file__).parent.parent / "_lib" / "mock_news_sentiment_stocks.json"

                logger.info(f"[MOCK MODE] Loading mock data from: {mock_file}")
                if not mock_file.exists():
                    logger.warning(f"[MOCK MODE] Mock file not found: {mock_file}; returning empty feed")
                    mock_data = {"feed": []}
                else:
                    with open(mock_file, "r", encoding="utf-8") as f:
                        mock_data = json.load(f)

                articles = mock_data.get("feed") or mock_data.get("items", [])
                news_items = []
                for article in articles:
                    ticker_sentiments = []
                    raw_sentiments = article.get("ticker_sentiments") or article.get("ticker_sentiment", [])
                    for ts in raw_sentiments:
                        ticker_sentiments.append(
                            {
                                "ticker": ts.get("ticker"),
                                "relevance_score": float(ts.get("relevance_score", 0)),
                                "sentiment_score": float(ts.get("sentiment_score") or ts.get("ticker_sentiment_score", 0)),
                                "sentiment_label": ts.get("sentiment_label") or ts.get("ticker_sentiment_label", "Neutral"),
                            }
                        )

                    topics_list = []
                    for topic in article.get("topics", []):
                        topics_list.append(
                            {
                                "topic": topic.get("topic"),
                                "relevance_score": float(topic.get("relevance_score", 0)),
                            }
                        )

                    news_items.append(
                        {
                            "title": article.get("title"),
                            "url": article.get("url"),
                            "time_published": article.get("time_published"),
                            "authors": article.get("authors", []),
                            "summary": article.get("summary"),
                            "banner_image": article.get("banner_image"),
                            "source": article.get("source"),
                            "category": article.get("category") or article.get("category_within_source"),
                            "source_domain": article.get("source_domain"),
                            "overall_sentiment_score": float(article.get("overall_sentiment_score", 0)),
                            "overall_sentiment_label": article.get("overall_sentiment_label", "Neutral"),
                            "ticker_sentiments": ticker_sentiments,
                            "topics": topics_list,
                        }
                    )

                if tickers:
                    requested_tickers = [ticker.strip().upper() for ticker in tickers.split(",") if ticker.strip()]
                    filtered_items = []
                    for item in news_items:
                        item_tickers = []
                        for ts in item.get("ticker_sentiments", []):
                            ticker_value = ts.get("ticker", "")
                            if market == "forex" and ticker_value.startswith("FOREX:"):
                                item_tickers.append(ticker_value.replace("FOREX:", ""))
                            elif market == "crypto" and ticker_value.startswith("CRYPTO:"):
                                item_tickers.append(ticker_value.replace("CRYPTO:", ""))
                            else:
                                item_tickers.append(ticker_value)
                        if any(requested in item_tickers for requested in requested_tickers):
                            filtered_items.append(item)
                    news_items = filtered_items

                news_items = news_items[:limit]
                return {
                    "success": True,
                    "provider": "Mock Data",
                    "items": news_items,
                    "count": len(news_items),
                    "sentiment_score_definition": mock_data.get("sentiment_score_definition"),
                }

            logger.info(f"[API MODE] Formatted tickers: {formatted_tickers}")
            return await news_client.get_news_sentiment(
                tickers=formatted_tickers,
                topics=topics,
                time_from=time_from,
                time_to=time_to,
                sort=sort,
                limit=limit,
                market=market,
            )

        _register_refresh(cache_key, "news", _fetch)
        result = await cache_first(cache_key, "news", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result

    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/news/sentiment/summary", tags=["News"])
async def get_news_sentiment_summary(
    tickers: Optional[str] = None,
    topics: Optional[str] = None,
    time_from: Optional[str] = None,
    time_to: Optional[str] = None,
    sort: str = "LATEST",
    limit: int = 1000,
    market: Optional[str] = None,
    window_hours: int = 24
):
    endpoint = "GET /api/news/sentiment/summary"
    log_request(logger, endpoint, {
        "tickers": tickers,
        "topics": topics,
        "time_from": time_from,
        "time_to": time_to,
        "sort": sort,
        "limit": limit,
        "market": market,
        "window_hours": window_hours
    })

    try:
        now = datetime.utcnow()
        if not time_to:
            time_to = now.strftime("%Y%m%dT%H%M")
        if not time_from:
            time_from = (now - timedelta(hours=window_hours)).strftime("%Y%m%dT%H%M")

        formatted_tickers = _format_market_tickers(tickers, market)
        effective_limit = min(limit, 200)
        cache_params = {
            "tickers": formatted_tickers,
            "topics": topics,
            "time_from": time_from,
            "time_to": time_to,
            "sort": sort,
            "limit": effective_limit,
            "market": market,
            "window_hours": window_hours,
            "mock": USING_MOCK_DATA,
        }
        cache_key = _build_param_cache_key("news_sentiment_summary", cache_params)

        async def _fetch():
            if USING_MOCK_DATA:
                if market == "crypto":
                    mock_file = Path(__file__).parent.parent / "_lib" / "mock_news_sentiment_crypto.json"
                elif market == "forex":
                    mock_file = Path(__file__).parent.parent / "_lib" / "mock_news_sentiment_forex.json"
                else:
                    mock_file = Path(__file__).parent.parent / "_lib" / "mock_news_sentiment_stocks.json"

                logger.info(f"[MOCK MODE] Loading mock data from: {mock_file}")
                if not mock_file.exists():
                    logger.warning(f"[MOCK MODE] Mock file not found: {mock_file}; returning empty feed")
                    mock_data = {"feed": []}
                else:
                    with open(mock_file, "r", encoding="utf-8") as f:
                        mock_data = json.load(f)

                articles = mock_data.get("feed") or mock_data.get("items", [])
                news_items = []
                for article in articles:
                    ticker_sentiments = []
                    raw_sentiments = article.get("ticker_sentiments") or article.get("ticker_sentiment", [])
                    for ts in raw_sentiments:
                        ticker_sentiments.append(
                            {
                                "ticker": ts.get("ticker"),
                                "relevance_score": float(ts.get("relevance_score", 0)),
                                "sentiment_score": float(ts.get("sentiment_score") or ts.get("ticker_sentiment_score", 0)),
                                "sentiment_label": ts.get("sentiment_label") or ts.get("ticker_sentiment_label", "Neutral"),
                            }
                        )

                    topics_list = []
                    for topic in article.get("topics", []):
                        topics_list.append(
                            {
                                "topic": topic.get("topic"),
                                "relevance_score": float(topic.get("relevance_score", 0)),
                            }
                        )

                    news_items.append(
                        {
                            "title": article.get("title"),
                            "url": article.get("url"),
                            "time_published": article.get("time_published"),
                            "authors": article.get("authors", []),
                            "summary": article.get("summary"),
                            "banner_image": article.get("banner_image"),
                            "source": article.get("source"),
                            "category": article.get("category") or article.get("category_within_source"),
                            "source_domain": article.get("source_domain"),
                            "overall_sentiment_score": float(article.get("overall_sentiment_score", 0)),
                            "overall_sentiment_label": article.get("overall_sentiment_label", "Neutral"),
                            "ticker_sentiments": ticker_sentiments,
                            "topics": topics_list,
                        }
                    )

                if tickers:
                    requested_tickers = [ticker.strip().upper() for ticker in tickers.split(",") if ticker.strip()]
                    filtered_items = []
                    for item in news_items:
                        item_tickers = []
                        for ts in item.get("ticker_sentiments", []):
                            ticker_value = ts.get("ticker", "")
                            if market == "forex" and ticker_value.startswith("FOREX:"):
                                item_tickers.append(ticker_value.replace("FOREX:", ""))
                            elif market == "crypto" and ticker_value.startswith("CRYPTO:"):
                                item_tickers.append(ticker_value.replace("CRYPTO:", ""))
                            else:
                                item_tickers.append(ticker_value)
                        if any(requested in item_tickers for requested in requested_tickers):
                            filtered_items.append(item)
                    news_items = filtered_items

                news_items = news_items[: min(limit, 1000)]
                summary = NewsSentimentClient.summarize_general_items(news_items)
                summary.update(
                    {
                        "success": True,
                        "provider": "Mock Data",
                        "count": len(news_items),
                        "time_from": time_from,
                        "time_to": time_to,
                        "market": market,
                        "sentiment_score_definition": mock_data.get("sentiment_score_definition"),
                    }
                )
                return summary

            result = await news_client.analyze_general_sentiment(
                tickers=formatted_tickers,
                topics=topics,
                time_from=time_from,
                time_to=time_to,
                sort=sort,
                limit=effective_limit,
                market=market,
            )

            if result.get("success"):
                result.update(
                    {
                        "time_from": time_from,
                        "time_to": time_to,
                        "market": market,
                        "count": result.get("total_articles", 0),
                        "limit": effective_limit,
                    }
                )
            return result

        _register_refresh(cache_key, "news", _fetch)
        result = await cache_first(cache_key, "news", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result

    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/news/summary", tags=["News"])
async def get_message_news_summary(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. AAPL, BTC, EURUSD, gold, market"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    cache_bust: Optional[str] = Query(None, description="Optional cache buster for forced re-read after async refresh"),
):
    endpoint = "GET /api/messages/news/summary"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
        "cache_bust": cache_bust,
    }
    log_request(logger, endpoint, params)

    try:
        cache_key = _build_param_cache_key("messages_news_summary_v10", params)

        async def _fetch():
            return await asyncio.to_thread(
                message_intelligence_service.get_news_summary,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
            )

        _register_refresh(cache_key, "message_news", _fetch)
        result = await cache_first(cache_key, "message_news", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, {"coverage_status": result.get("coverage_status")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/news/feed", tags=["News"])
async def get_message_news_feed(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. AAPL, BTC, EURUSD, gold, market"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    limit: int = Query(25, ge=1, le=250),
    cache_bust: Optional[str] = Query(None, description="Optional cache buster for forced re-read after async refresh"),
):
    endpoint = "GET /api/messages/news/feed"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
        "limit": limit,
        "cache_bust": cache_bust,
    }
    log_request(logger, endpoint, params)

    try:
        cache_key = _build_param_cache_key("messages_news_feed_v10", params)

        async def _fetch():
            return await asyncio.to_thread(
                message_intelligence_service.get_news_feed,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                limit=limit,
            )

        _register_refresh(cache_key, "message_news", _fetch)
        result = await cache_first(cache_key, "message_news", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, {"count": result.get("count", 0)}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/news/coverage", tags=["News"])
async def get_message_news_coverage(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. AAPL, BTC, EURUSD, gold, market"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    cache_bust: Optional[str] = Query(None, description="Optional cache buster for forced re-read after async refresh"),
):
    endpoint = "GET /api/messages/news/coverage"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
        "cache_bust": cache_bust,
    }
    log_request(logger, endpoint, params)

    try:
        cache_key = _build_param_cache_key("messages_news_coverage_v10", params)

        async def _fetch():
            return await asyncio.to_thread(
                message_intelligence_service.get_news_coverage,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
            )

        _register_refresh(cache_key, "message_news", _fetch)
        result = await cache_first(cache_key, "message_news", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, {"coverage_status": result.get("coverage_status")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/news/page", tags=["News"])
async def get_message_news_page(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. AAPL, BTC, EURUSD, gold, market"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    limit: int = Query(25, ge=1, le=250),
    auto_refresh: bool = Query(True, description="Only for the Message Intelligence page: auto-refresh at most once per day after the configured noon window"),
    cache_bust: Optional[str] = Query(None, description="Optional cache buster for forced re-read after async refresh"),
):
    endpoint = "GET /api/messages/news/page"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
        "limit": limit,
        "auto_refresh": auto_refresh,
        "cache_bust": cache_bust,
    }
    log_request(logger, endpoint, params)

    try:
        cache_key = _build_param_cache_key("messages_news_page_v10", params)

        async def _fetch():
            return await asyncio.to_thread(
                message_intelligence_service.get_news_page,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                limit=limit,
                auto_refresh=auto_refresh,
            )

        _register_refresh(cache_key, "message_news_page", _fetch)
        result = await cache_first(cache_key, "message_news_page", _fetch, refresh_queue=refresh_queue)
        log_response(
            logger,
            endpoint,
            {
                "coverage_status": result.get("coverage_status"),
                "refresh": result.get("refresh"),
                "auto_refresh": result.get("auto_refresh"),
                "count": result.get("count", 0),
            },
            success=result.get("success", True),
        )
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/messages/news/refresh", tags=["News"])
async def refresh_message_news(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. AAPL, BTC, EURUSD, gold, market"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    async_mode: bool = Query(False, description="Queue the refresh instead of blocking for a synchronous fetch"),
):
    endpoint = "POST /api/messages/news/refresh"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
        "async_mode": async_mode,
    }
    log_request(logger, endpoint, params)

    try:
        if async_mode:
            result = await asyncio.to_thread(
                message_intelligence_service.request_news_refresh,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                reason="manual_async_refresh",
            )
        else:
            result = await asyncio.to_thread(
                message_intelligence_service.refresh_news,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
            )
        log_response(
            logger,
            endpoint,
            {
                "coverage_status": result.get("coverage_status"),
                "persisted": result.get("persisted", {}),
                "refresh": result.get("refresh"),
            },
            success=result.get("success", True),
        )
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/news/refresh-status", tags=["News"])
async def get_message_news_refresh_status(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. AAPL, BTC, EURUSD, gold, market"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
):
    endpoint = "GET /api/messages/news/refresh-status"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
    }
    log_request(logger, endpoint, params)

    try:
        result = await asyncio.to_thread(
            message_intelligence_service.get_news_refresh_status,
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
        )
        log_response(logger, endpoint, {"refresh": result.get("refresh")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/news/pipeline-status", tags=["News"])
async def get_message_news_pipeline_status(
    limit: int = Query(40, ge=5, le=100),
):
    endpoint = "GET /api/messages/news/pipeline-status"
    params = {"limit": limit}
    log_request(logger, endpoint, params)

    try:
        result = await asyncio.to_thread(message_intelligence_service.get_pipeline_status, limit=limit)
        log_response(logger, endpoint, result.get("summary", {}), success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/government/summary", tags=["Government"])
async def get_message_government_summary(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. EURUSD, BTC, GOLD, AAPL"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
):
    endpoint = "GET /api/messages/government/summary"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours}
    log_request(logger, endpoint, params)
    try:
        result = await asyncio.to_thread(
            message_intelligence_service.get_government_summary,
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
        )
        log_response(logger, endpoint, {"coverage_status": result.get("coverage_status")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/government/page", tags=["Government"])
async def get_message_government_page(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. EURUSD, BTC, GOLD, AAPL"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    limit: int = Query(25, ge=1, le=250),
    auto_refresh: bool = Query(True),
):
    endpoint = "GET /api/messages/government/page"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours, "limit": limit, "auto_refresh": auto_refresh}
    log_request(logger, endpoint, params)
    try:
        result = await asyncio.to_thread(
            message_intelligence_service.get_government_page,
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
            limit=limit,
            auto_refresh=auto_refresh,
        )
        log_response(logger, endpoint, {"coverage_status": result.get("coverage_status"), "count": result.get("count", 0)}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/messages/government/refresh", tags=["Government"])
async def refresh_message_government(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. EURUSD, BTC, GOLD, AAPL"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    async_mode: bool = Query(False),
):
    endpoint = "POST /api/messages/government/refresh"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours, "async_mode": async_mode}
    log_request(logger, endpoint, params)
    try:
        if async_mode:
            result = await asyncio.to_thread(
                message_intelligence_service.request_government_refresh,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                reason="manual_async_refresh",
            )
        else:
            result = await asyncio.to_thread(
                message_intelligence_service.refresh_government,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
            )
        log_response(logger, endpoint, {"refresh": result.get("refresh"), "coverage_status": result.get("coverage_status")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/government/refresh-status", tags=["Government"])
async def get_message_government_refresh_status(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. EURUSD, BTC, GOLD, AAPL"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
):
    endpoint = "GET /api/messages/government/refresh-status"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours}
    log_request(logger, endpoint, params)
    try:
        result = await asyncio.to_thread(
            message_intelligence_service.get_government_refresh_status,
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
        )
        log_response(logger, endpoint, {"refresh": result.get("refresh")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/social/summary", tags=["News"])
async def get_message_social_summary(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. BTC, NVDA, EURUSD"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
):
    endpoint = "GET /api/messages/social/summary"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours}
    log_request(logger, endpoint, params)
    try:
        result = await asyncio.to_thread(
            message_intelligence_service.get_social_summary,
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
        )
        log_response(logger, endpoint, {"coverage_status": result.get("coverage_status")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/social/feed", tags=["News"])
async def get_message_social_feed(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. BTC, NVDA, EURUSD"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    limit: int = Query(25, ge=1, le=100),
    cache_bust: Optional[str] = Query(None, description="Optional cache buster"),
):
    endpoint = "GET /api/messages/social/feed"
    params = {
        "asset": asset,
        "asset_type": asset_type,
        "display_name": display_name,
        "lookback_hours": lookback_hours,
        "limit": limit,
        "cache_bust": cache_bust,
    }
    log_request(logger, endpoint, params)

    try:
        cache_key = _build_param_cache_key("messages_social_feed_v1", params)

        async def _fetch():
            return await asyncio.to_thread(
                message_intelligence_service.get_social_feed,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                limit=limit,
            )

        _register_refresh(cache_key, "message_social", _fetch)
        result = await cache_first(cache_key, "message_social", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, {"count": result.get("count", 0)}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/social/page", tags=["News"])
async def get_message_social_page(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. BTC, NVDA, EURUSD"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    limit: int = Query(25, ge=1, le=250),
    auto_refresh: bool = Query(True),
):
    endpoint = "GET /api/messages/social/page"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours, "limit": limit, "auto_refresh": auto_refresh}
    log_request(logger, endpoint, params)
    try:
        cache_key = _build_param_cache_key("messages_social_page_v1", params)

        async def _fetch():
            return await asyncio.to_thread(
                message_intelligence_service.get_social_page,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                limit=limit,
                auto_refresh=auto_refresh,
            )

        _register_refresh(cache_key, "message_social_page", _fetch)
        result = await cache_first(cache_key, "message_social_page", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, {"coverage_status": result.get("coverage_status"), "count": result.get("count", 0)}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/messages/social/refresh", tags=["News"])
async def refresh_message_social(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. BTC, NVDA, EURUSD"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
    async_mode: bool = Query(False),
):
    endpoint = "POST /api/messages/social/refresh"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours, "async_mode": async_mode}
    log_request(logger, endpoint, params)
    try:
        if async_mode:
            result = await asyncio.to_thread(
                message_intelligence_service.request_social_refresh,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
                reason="manual_async_refresh",
            )
        else:
            result = await asyncio.to_thread(
                message_intelligence_service.refresh_social,
                asset=asset,
                asset_type=asset_type,
                display_name=display_name,
                lookback_hours=lookback_hours,
            )
        log_response(logger, endpoint, {"refresh": result.get("refresh"), "coverage_status": result.get("coverage_status")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/messages/social/refresh-status", tags=["News"])
async def get_message_social_refresh_status(
    asset: str = Query("MARKET", description="Asset symbol or topic, e.g. BTC, NVDA, EURUSD"),
    asset_type: Optional[str] = Query(None, description="stock | crypto | forex | futures | market"),
    display_name: Optional[str] = Query(None, description="Optional asset display name"),
    lookback_hours: int = Query(240, ge=6, le=720),
):
    endpoint = "GET /api/messages/social/refresh-status"
    params = {"asset": asset, "asset_type": asset_type, "display_name": display_name, "lookback_hours": lookback_hours}
    log_request(logger, endpoint, params)
    try:
        result = await asyncio.to_thread(
            message_intelligence_service.get_social_refresh_status,
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
        )
        log_response(logger, endpoint, {"refresh": result.get("refresh")}, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/social/sentiment/summary", tags=["News"])
async def get_social_sentiment_summary(
    time_from: Optional[str] = None,
    time_to: Optional[str] = None,
    window_hours: int = 24,
    limit: int = 1000
):
    endpoint = "GET /api/social/sentiment/summary"
    log_request(logger, endpoint, {
        "time_from": time_from,
        "time_to": time_to,
        "window_hours": window_hours,
        "limit": limit
    })

    try:
        now = datetime.now(timezone.utc)
        start_dt = _parse_social_time(time_from)
        end_dt = _parse_social_time(time_to)

        if end_dt is None:
            end_dt = now
        if start_dt is None:
            start_dt = end_dt - timedelta(hours=window_hours)

        effective_limit = min(limit, 100)
        cache_params = {
            "time_from": start_dt.isoformat(),
            "time_to": end_dt.isoformat(),
            "window_hours": window_hours,
            "limit": effective_limit,
        }
        cache_key = _build_param_cache_key("social_sentiment_summary", cache_params)

        async def _fetch():
            posts_df = await asyncio.to_thread(
                data_request.get_social_posts,
                start_time=start_dt,
                end_time=end_dt,
                limit=effective_limit,
            )
            if posts_df is None or posts_df.empty:
                return {
                    "success": False,
                    "message": "No social data found for the requested window",
                    "time_from": start_dt.isoformat(),
                    "time_to": end_dt.isoformat(),
                }

            posts = posts_df.to_dict(orient="records")
            summary = await asyncio.to_thread(
                social_sentiment_client.summarize_posts,
                posts,
                cache_key,
            )
            result = {
                "success": True,
                "time_from": start_dt.isoformat(),
                "time_to": end_dt.isoformat(),
                "window_hours": window_hours,
                "limit": effective_limit,
            }
            result.update(summary)
            return result

        _register_refresh(cache_key, "social_sentiment", _fetch)
        result = await cache_first(cache_key, "social_sentiment", _fetch, refresh_queue=refresh_queue)

        log_response(logger, endpoint, result, success=True)
        return result

    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/preference_list")
async def get_preference_list(
    category: Optional[str] = Query(None, description="Filter by category: crypto, stock, forex, futures. If not provided, returns all.")
):
    """
    Get available assets for user preference selection from database.
    """
    endpoint = f"GET /api/preference_list?category={category}"
    log_request(logger, endpoint, {"category": category})

    try:
        valid_categories = ['crypto', 'stock', 'forex', 'futures']
        if category and category not in valid_categories:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid category. Must be one of: {', '.join(valid_categories)}"
            )

        cache_key = _build_param_cache_key("preference_list", {"category": category or "all"})

        async def _fetch():
            conn = None
            cursor = None
            try:
                conn = get_db_conn()
                cursor = conn.cursor(cursor_factory=RealDictCursor)
                if category:
                    cursor.execute(
                        """
                        SELECT crypto_id, name, symbol_binance, category
                        FROM reference.cryptocurrencies
                        WHERE category = %s AND is_active = TRUE
                        ORDER BY name ASC
                        """,
                        (category,),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT crypto_id, name, symbol_binance, category
                        FROM reference.cryptocurrencies
                        WHERE is_active = TRUE
                        ORDER BY category ASC, name ASC
                        """
                    )

                assets = cursor.fetchall()
                grouped = {
                    "cryptocurrencies": [],
                    "us_stocks": [],
                    "forex_pairs": [],
                    "metal_futures": [],
                }
                category_map = {
                    "crypto": "cryptocurrencies",
                    "stock": "us_stocks",
                    "forex": "forex_pairs",
                    "futures": "metal_futures",
                }
                for asset in assets:
                    group_key = category_map.get(asset["category"])
                    if group_key:
                        grouped[group_key].append(
                            {
                                "crypto_id": asset["crypto_id"],
                                "name": asset["name"],
                                "symbol": asset["symbol_binance"],
                                "category": asset["category"],
                            }
                        )
                return {"total_count": len(assets), "assets": grouped}
            finally:
                if cursor:
                    cursor.close()
                if conn:
                    release_conn(conn)

        _register_refresh(cache_key, "asset_catalog", _fetch)
        result = await cache_first(cache_key, "asset_catalog", _fetch, refresh_queue=refresh_queue)

        log_response(logger, endpoint, {"total_count": result.get("total_count", 0)}, success=True)
        return result

    except HTTPException:
        raise
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


# Include presentation routes with /v1 prefix
app.include_router(routes.router, prefix="/v1")
# Compatibility mount for clients that call /api/v1/*
app.include_router(routes.router, prefix="/api/v1")

if comp5703_api_router is not None:
    app.include_router(comp5703_api_router, prefix="/api")
if comp5703_m5_router is not None:
    app.include_router(comp5703_m5_router, prefix="/api")

# Blog / Insights routes
app.include_router(blog_routes.router, prefix="/v1")
app.include_router(blog_routes.router, prefix="/api/v1")
# Render routes (server-rendered HTML for SEO, proxied by Nginx)
app.include_router(blog_routes.router)

def _enrich_reddit_posts(posts: list) -> list:
    """Score each post with sentiment — runs in a thread pool (blocking NLP call)."""
    enriched = []
    for post in posts:
        item = dict(post)
        combined_text = " ".join(
            part.strip()
            for part in [item.get("title"), item.get("content")]
            if isinstance(part, str) and part.strip()
        )
        sentiment_score = round(float(_score_text(combined_text)), 4) if combined_text else 0.0
        item["sentiment_score"] = sentiment_score
        item["sentiment_label"] = classify_social_item_sentiment(sentiment_score)
        enriched.append(item)
    return enriched


# ========== Reddit API Endpoints ==========
@app.get("/api/reddit/subreddit/{subreddit}", tags=["Reddit"])
async def get_reddit_posts(
    subreddit: str,
    sort: str = Query("hot", description="Sort method: hot, new, top, rising"),
    limit: int = Query(25, description="Number of posts to fetch"),
    timeframe: str = Query("day", description="Timeframe: hour, day, week, month, year, all")
):
    """Get posts from a specific subreddit"""
    endpoint = f"GET /api/reddit/subreddit/{subreddit}"
    params = {"subreddit": subreddit, "sort": sort, "limit": limit, "timeframe": timeframe}
    log_request(logger, endpoint, params)

    try:
        cache_key = _build_param_cache_key("reddit_posts", params)

        async def _fetch():
            r = await reddit_client.get_subreddit_posts(
                subreddit=subreddit,
                sort=sort,
                limit=limit,
                timeframe=timeframe,
            )
            if r.get("success") and isinstance(r.get("posts"), list):
                r["posts"] = await asyncio.to_thread(_enrich_reddit_posts, r["posts"])
            return r

        _register_refresh(cache_key, "reddit", _fetch)
        result = await cache_first(cache_key, "reddit", _fetch, refresh_queue=refresh_queue)
        log_response(logger, endpoint, result, success=result.get("success", True))
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))
    
class RecordPurchaseBody(BaseModel):
    provider: str
    provider_payment_id: Optional[str] = None
    amount_cents: int
    currency: str = "USD"
    influencer_code: Optional[str] = None

# @app.post("/api/billing/record-purchase")
# async def record_purchase(
#     body: RecordPurchaseBody,
#     user_id: str = Depends(user_auth.get_current_user_id_from_cookie),
# ):
#     """
#     Call this AFTER payment success.
#     Uses buyer's stored auth.users.influencer_code to decide commission.
#     """
#     buyer_user_id = int(user_id)

#     result = influencer_commission.record_paid_order_and_apply_commission(
#         buyer_user_id=buyer_user_id,
#         provider=body.provider,
#         provider_payment_id=body.provider_payment_id,
#         amount_cents=body.amount_cents,
#         currency=body.currency,
#         commission_rate=0.30,
#         activation_sales_threshold_cents=0,  # set e.g. 10000 for $100 threshold if you want
#     )

#     if not result.get("success"):
#         raise HTTPException(status_code=400, detail=result.get("message", "Failed to record purchase"))

#     return result
@app.post("/api/billing/record-purchase")
async def record_purchase(
    body: RecordPurchaseBody,
    user_id: str = Depends(user_auth.get_current_user_id_from_cookie),
):
    buyer_user_id = int(user_id)

    # ---- OPTION A: FORCE A UNIQUE PAYMENT ID IN MOCK MODE ----
    if USE_STRIPE_MOCK:
        # if frontend didn't send one, generate one
        if not body.provider_payment_id or body.provider_payment_id.strip() == "":
            body.provider_payment_id = f"mock_pi_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    else:
        # in real mode, don't allow blank ids (kills idempotency + tracing)
        if not body.provider_payment_id or body.provider_payment_id.strip() == "":
            raise HTTPException(status_code=400, detail="provider_payment_id is required")

    # OPTIONAL: allow overriding influencer code in mock mode
    # (Only do this if you WANT to test commission without a full auth flow)
    if USE_STRIPE_MOCK and body.influencer_code:
        influencer_commission.set_user_influencer_code_if_missing(
            buyer_user_id=buyer_user_id,
            influencer_code=body.influencer_code
        )

    result = influencer_commission.record_paid_order_and_apply_commission(
        buyer_user_id=buyer_user_id,
        provider=body.provider,
        provider_payment_id=body.provider_payment_id,
        amount_cents=body.amount_cents,
        currency=body.currency,
        commission_rate=0.30,
        activation_sales_threshold_cents=0,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "Failed to record purchase"))

    return result

# ========== Government Module API Endpoints ==========

@app.get("/api/government/global", tags=["Government"])
async def get_government_global_sentiment():
    """Get global government sentiment based on the currently available country set."""
    endpoint = "GET /api/government/global"
    log_request(logger, endpoint, {})
    try:
        try:
            gov_client = get_government_client()
            countries_payload = gov_client.get_all_countries_sentiment()
            if countries_payload.get("countries"):
                countries_payload = _augment_government_countries_payload(countries_payload)
                countries_payload = _government_backfill_country_summaries(
                    countries_payload,
                    prepared_mock=_load_prepared_government_mock_bundle(),
                )
                result = _build_government_global_payload(countries_payload)
                log_response(logger, endpoint, result, success=True)
                return result
        except Exception:
            pass

        prepared_mock = _load_prepared_government_mock_bundle()
        if prepared_mock:
            result = dict(prepared_mock.get("global_sentiment") or {})
            result["is_mock"] = True
            log_response(logger, endpoint, result, success=True)
            return result

        result = _build_government_global_payload({"countries": []})
        log_response(logger, endpoint, result, success=True)
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/government/countries", tags=["Government"])
async def get_government_countries_sentiment():
    """Get sentiment overview for the full government-country target set."""
    endpoint = "GET /api/government/countries"
    log_request(logger, endpoint, {})
    try:
        try:
            gov_client = get_government_client()
            result = gov_client.get_all_countries_sentiment()
            if result.get("countries") and len(result["countries"]) > 0:
                result = _augment_government_countries_payload(result)
                result = _government_backfill_country_summaries(
                    result,
                    prepared_mock=_load_prepared_government_mock_bundle(),
                )
                log_response(logger, endpoint, result, success=True)
                return result
        except Exception:
            pass

        prepared_mock = _load_prepared_government_mock_bundle()
        if prepared_mock:
            result = dict(prepared_mock.get("countries") or {})
            result["is_mock"] = True
            log_response(logger, endpoint, result, success=True)
            return result

        result = _augment_government_countries_payload({"success": True, "countries": [], "count": 0})
        log_response(logger, endpoint, result, success=True)
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/government/country/{country_code}", tags=["Government"])
async def get_government_country_detail(country_code: str):
    """Get detailed metric-level sentiment for a specific country."""
    endpoint = f"GET /api/government/country/{country_code}"
    log_request(logger, endpoint, {"country_code": country_code})
    try:
        try:
            gov_client = get_government_client()
            result = gov_client.get_country_detail(country_code)
            if result.get("success") and result.get("metrics"):
                result = _normalize_government_country_detail_payload(result)
                log_response(logger, endpoint, result, success=True)
                return result
        except Exception:
            pass

        prepared_mock = _load_prepared_government_mock_bundle()
        if prepared_mock:
            country_details = prepared_mock.get("country_details", {})
            detail = country_details.get(country_code.upper())
            if detail:
                detail = dict(detail)
                detail["is_mock"] = True
                log_response(logger, endpoint, detail, success=True)
                return detail
            result = _generate_generic_country_mock(country_code.upper())
            log_response(logger, endpoint, result, success=True)
            return result

        return {"success": False, "error": "Country data not available"}
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


def _generate_generic_country_mock(country_code: str):
    """Return curated official indicator entries when available, otherwise an honest placeholder."""
    country_meta = _government_catalog_country_meta(country_code) or GOVERNMENT_TARGET_FILL_COUNTRIES.get(country_code, {})
    country_name = _government_country_name_for_code(country_code, country_meta.get("country_name"))
    region = _government_region_for_code(country_code, country_meta.get("region"))
    metrics = _government_prepare_metric_candidates(country_code, country_name, region, [])
    overall = _government_overall_from_metrics(metrics)

    return {
        "success": True,
        "is_mock": True,
        "message": (
            "Fallback official economic-indicator sources were loaded for this country."
            if metrics
            else "No validated direct economic-indicator items are available for this country yet."
        ),
        "country": {
            "code": country_code,
            "name": country_name,
            "region": region,
        },
        "overall": overall,
        "metrics": metrics,
    }

# External Safeguard test proxy routes
@app.get("/api/external/kline")
async def external_kline(symbol: str = "AAPL", interval: str = "1d"):
    return await _external_get(
        "/kline",
        {
            "symbol": symbol,
            "interval": interval,
        },
    )


@app.get("/api/external/patterns/summary")
async def external_patterns_summary(
    ticker: str = "AAPL",
    interval: str = "1d",
):
    return await _external_get(
        "/patterns/summary",
        {
            "ticker": ticker,
            "interval": interval,
        },
    )

