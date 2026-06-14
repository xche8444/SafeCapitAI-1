from fastapi import FastAPI, HTTPException, Query, Body, Depends, Request, Response
from fastapi.middleware.cors import CORSMiddleware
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

@app.on_event("startup")
async def on_startup():
    init_pool()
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
):
    endpoint = "GET /api/chart-pattern/summary"
    params = {"symbol": symbol, "interval": interval}
    log_request(logger, endpoint, params)

    try:
        result = await asyncio.to_thread(
            get_chart_pattern_summary,
            symbol=symbol,
            interval=interval,
        )

        if result is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "message": "no cached chart pattern data",
                    "symbol": symbol,
                    "interval": interval,
                },
            )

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
    """Get global macro sentiment (average of all 22 countries)."""
    endpoint = "GET /api/government/global"
    log_request(logger, endpoint, {})
    try:
        # Try mock data first
        mock_file = Path(__file__).parent.parent / "_lib" / "mock_government_data.json"
        if mock_file.exists():
            try:
                gov_client = get_government_client()
                result = gov_client.get_global_sentiment()
                if result.get("analyzed_at"):
                    log_response(logger, endpoint, result, success=True)
                    return result
            except Exception:
                pass
            # Fallback to mock
            with open(mock_file, "r") as f:
                mock_data = json.load(f)
            result = mock_data.get("global_sentiment", {})
            result["is_mock"] = True
            log_response(logger, endpoint, result, success=True)
            return result
        
        gov_client = get_government_client()
        result = gov_client.get_global_sentiment()
        log_response(logger, endpoint, result, success=True)
        return result
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/government/countries", tags=["Government"])
async def get_government_countries_sentiment():
    """Get sentiment overview for all 22 countries."""
    endpoint = "GET /api/government/countries"
    log_request(logger, endpoint, {})
    try:
        # Try live data first
        try:
            gov_client = get_government_client()
            result = gov_client.get_all_countries_sentiment()
            if result.get("countries") and len(result["countries"]) > 0:
                log_response(logger, endpoint, result, success=True)
                return result
        except Exception:
            pass

        # Fallback to mock data
        mock_file = Path(__file__).parent.parent / "_lib" / "mock_government_data.json"
        if mock_file.exists():
            with open(mock_file, "r") as f:
                mock_data = json.load(f)
            result = mock_data.get("countries", {})
            result["is_mock"] = True
            log_response(logger, endpoint, result, success=True)
            return result
        
        return {"success": True, "countries": [], "count": 0}
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/government/country/{country_code}", tags=["Government"])
async def get_government_country_detail(country_code: str):
    """Get detailed metric-level sentiment for a specific country."""
    endpoint = f"GET /api/government/country/{country_code}"
    log_request(logger, endpoint, {"country_code": country_code})
    try:
        # Try live data first
        try:
            gov_client = get_government_client()
            result = gov_client.get_country_detail(country_code)
            if result.get("success") and result.get("metrics"):
                log_response(logger, endpoint, result, success=True)
                return result
        except Exception:
            pass

        # Fallback to mock data
        mock_file = Path(__file__).parent.parent / "_lib" / "mock_government_data.json"
        if mock_file.exists():
            with open(mock_file, "r") as f:
                mock_data = json.load(f)
            country_details = mock_data.get("country_details", {})
            detail = country_details.get(country_code.upper())
            if detail:
                detail["is_mock"] = True
                log_response(logger, endpoint, detail, success=True)
                return detail
            # If specific country not in mock, generate generic mock
            return _generate_generic_country_mock(country_code.upper())
        
        return {"success": False, "error": "Country data not available"}
    except Exception as e:
        log_error(logger, endpoint, e)
        raise HTTPException(status_code=500, detail=str(e))


def _generate_generic_country_mock(country_code: str):
    """Generate generic mock data for countries not in detailed mock file."""
    import random
    random.seed(hash(country_code))

    metrics = []
    metric_names = ["inflation", "interest_rate", "employment", "gdp", "pmi", "bond_yield_10y"]
    metric_display = {
        "inflation": {"unit": "%", "range": (0.5, 8.0)},
        "interest_rate": {"unit": "%", "range": (0.5, 10.0)},
        "employment": {"unit": "%", "range": (3.0, 12.0)},
        "gdp": {"unit": "%", "range": (-1.0, 6.0)},
        "pmi": {"unit": "index", "range": (45.0, 58.0)},
        "bond_yield_10y": {"unit": "%", "range": (0.5, 7.0)},
    }

    for name in metric_names:
        info = metric_display[name]
        value = round(random.uniform(*info["range"]), 2)
        prev_value = round(value + random.uniform(-1, 1), 2)

        # Simple classification
        if name == "gdp":
            label = "positive" if value > 2 else ("negative" if value < 0 else "neutral")
        elif name == "pmi":
            label = "positive" if value > 50 else ("negative" if value < 45 else "neutral")
        elif name == "employment":
            label = "positive" if value < 5 else ("negative" if value > 8 else "neutral")
        elif name == "inflation":
            label = "positive" if 0.5 < value < 3 else ("negative" if value > 5 else "neutral")
        else:
            label = "positive" if 1 < value < 5 else ("negative" if value > 8 else "neutral")

        score = {"positive": 0.5, "neutral": 0.0, "negative": -0.5}[label]

        metrics.append({
            "metric_name": name,
            "sentiment_label": label,
            "sentiment_score": score,
            "analysis_note": f"{name.replace('_', ' ').title()} at {value}{info['unit']}",
            "metric_value": value,
            "previous_value": prev_value,
            "unit": info["unit"],
            "source": "mock_generated",
            "data_date": "2026-02-22"
        })

    scores = [m["sentiment_score"] for m in metrics]
    avg_score = sum(scores) / len(scores) if scores else 0
    overall_label = "positive" if avg_score > 0.1 else ("negative" if avg_score < -0.1 else "neutral")

    return {
        "success": True,
        "is_mock": True,
        "country": {"code": country_code, "name": country_code, "region": "unknown"},
        "overall": {
            "score": round(avg_score, 4),
            "label": overall_label,
            "positive_count": sum(1 for m in metrics if m["sentiment_label"] == "positive"),
            "neutral_count": sum(1 for m in metrics if m["sentiment_label"] == "neutral"),
            "negative_count": sum(1 for m in metrics if m["sentiment_label"] == "negative"),
            "analyzed_at": "2026-02-22T10:00:00"
        },
        "metrics": metrics
    }
