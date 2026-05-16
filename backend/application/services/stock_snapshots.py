from __future__ import annotations

import asyncio
import logging
import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from application.services.market_data_provider import get_market_data_service
from database.db_pool import get_cursor
from database.scripts.data_ingestion import ingest_stock_market_data

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    RealDictCursor = None  # type: ignore


logger = logging.getLogger(__name__)

STOCK_SNAPSHOT_SOURCE = "Massive Stocks"
US_MARKET_TZ = ZoneInfo("America/New_York")
MARKET_CLOSE_TIME = time(hour=16, minute=15)


def _normalize_ticker(value: Any) -> str:
    return str(value or "").strip().upper()


def _alternate_ticker_keys(ticker: str) -> list[str]:
    normalized = _normalize_ticker(ticker)
    candidates = [
        normalized,
        normalized.replace(".", "-"),
        normalized.replace(".", "/"),
        normalized.replace("-", "."),
        normalized.replace("/", "."),
    ]
    deduped: list[str] = []
    for candidate in candidates:
        if candidate and candidate not in deduped:
            deduped.append(candidate)
    return deduped


def get_latest_completed_stock_market_day(now: datetime | None = None) -> date:
    """
    Return the latest fully completed US stock market day.
    This avoids treating a Friday close as "stale" on the weekend and keeps the
    freshness rule aligned with trading reality rather than raw wall-clock age.
    """
    local_now = (now or datetime.now(timezone.utc)).astimezone(US_MARKET_TZ)
    candidate = local_now.date()

    market_closed_today = local_now.weekday() < 5 and local_now.time() >= MARKET_CLOSE_TIME
    if not market_closed_today:
        candidate = candidate - timedelta(days=1)

    while candidate.weekday() >= 5:
        candidate = candidate - timedelta(days=1)

    return candidate


def should_use_grouped_daily_snapshot(target_market_date: date, now: datetime | None = None) -> bool:
    """
    Free Massive/Polygon plans often reject grouped-daily access for the current
    US market day even after the closing print. Only use grouped daily once the
    local market date has advanced past that trading day.
    """
    local_now = (now or datetime.now(timezone.utc)).astimezone(US_MARKET_TZ)
    return local_now.date() > target_market_date


def load_stock_assets(include_inactive: bool = True) -> list[dict[str, Any]]:
    where_clause = "WHERE category = 'stock'"
    if not include_inactive:
        where_clause += " AND COALESCE(is_active, TRUE) = TRUE"

    with get_cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            f"""
            SELECT
                crypto_id,
                symbol_binance,
                symbol_coingecko,
                name,
                category,
                is_active
            FROM reference.cryptocurrencies
            {where_clause}
            ORDER BY symbol_binance ASC
            """
        )
        return list(cursor.fetchall() or [])


def get_stock_snapshot_state() -> dict[str, Any]:
    with get_cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT MAX(time_key) AS latest_time
            FROM clean_data.stock_market_data
            """
        )
        latest_time_row = cursor.fetchone() or {}
        latest_time = latest_time_row.get("latest_time")

        snapshot_count = 0
        if latest_time is not None:
            cursor.execute(
                """
                SELECT COUNT(DISTINCT ticker) AS snapshot_count
                FROM clean_data.stock_market_data
                WHERE time_key = %s
                """,
                (latest_time,),
            )
            snapshot_count = int((cursor.fetchone() or {}).get("snapshot_count") or 0)

        cursor.execute(
            """
            SELECT COUNT(*) AS asset_count
            FROM reference.cryptocurrencies
            WHERE category = 'stock'
            """
        )
        asset_count = int((cursor.fetchone() or {}).get("asset_count") or 0)

    target_market_date = get_latest_completed_stock_market_day()
    latest_market_date = latest_time.date() if latest_time is not None else None
    required_snapshot_count = max(1, math.ceil(asset_count * 0.85)) if asset_count else 1
    is_fresh = (
        latest_market_date == target_market_date
        and snapshot_count >= required_snapshot_count
    )

    age_hours = None
    if latest_time is not None:
        age_hours = (datetime.now(timezone.utc) - latest_time.astimezone(timezone.utc)).total_seconds() / 3600

    return {
        "latest_time": latest_time,
        "latest_market_date": latest_market_date,
        "target_market_date": target_market_date,
        "snapshot_count": snapshot_count,
        "asset_count": asset_count,
        "required_snapshot_count": required_snapshot_count,
        "age_hours": age_hours,
        "is_fresh": is_fresh,
    }


def load_latest_stock_snapshots() -> list[dict[str, Any]]:
    with get_cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            WITH stock_reference AS (
                SELECT
                    UPPER(COALESCE(symbol_binance, symbol_coingecko)) AS ticker,
                    name
                FROM reference.cryptocurrencies
                WHERE category = 'stock'
            ),
            latest AS (
                SELECT DISTINCT ON (ticker)
                    ticker,
                    name,
                    time_key,
                    price,
                    change_percent,
                    volume,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    vwap,
                    trade_count,
                    last_updated_at
                FROM clean_data.stock_market_data
                WHERE UPPER(ticker) IN (SELECT ticker FROM stock_reference)
                ORDER BY ticker, time_key DESC
            )
            SELECT
                latest.ticker,
                COALESCE(stock_reference.name, latest.name) AS name,
                latest.time_key,
                latest.price,
                latest.change_percent,
                latest.volume,
                latest.open_price,
                latest.high_price,
                latest.low_price,
                latest.close_price,
                latest.vwap,
                latest.trade_count,
                latest.last_updated_at
            FROM latest
            LEFT JOIN stock_reference
              ON stock_reference.ticker = UPPER(latest.ticker)
            ORDER BY COALESCE(change_percent, 0) DESC, ticker ASC
            """
        )
        return list(cursor.fetchall() or [])


def _format_price(value: Any) -> Any:
    if value is None:
        return "N/A"
    try:
        return round(float(value), 2)
    except Exception:
        return "N/A"


def _format_change_amount(open_price: Any, close_price: Any) -> Any:
    if open_price is None or close_price is None:
        return "N/A"
    try:
        return round(float(close_price) - float(open_price), 2)
    except Exception:
        return "N/A"


def _format_change_percent(value: Any) -> str:
    if value is None:
        return "N/A"
    try:
        numeric = float(value)
    except Exception:
        return "N/A"
    return f"{numeric:+.2f}%"


def _coerce_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def build_stock_top_list_response() -> dict[str, Any]:
    rows = load_latest_stock_snapshots()
    data = []
    for index, row in enumerate(rows, start=1):
        open_price = row.get("open_price")
        close_price = row.get("close_price") if row.get("close_price") is not None else row.get("price")
        data.append(
            {
                "rank": index,
                "symbol": row.get("ticker"),
                "name": row.get("name") or row.get("ticker"),
                "vwap": _format_price(row.get("vwap") if row.get("vwap") is not None else close_price),
                "volume": int(row.get("volume")) if row.get("volume") is not None else "N/A",
                "change_24h": _format_change_amount(open_price, close_price),
                "change_percent": _format_change_percent(row.get("change_percent")),
                "open": _format_price(open_price),
                "close": _format_price(close_price),
                "high": _format_price(row.get("high_price")),
                "low": _format_price(row.get("low_price")),
                "data_date": row.get("time_key").date().isoformat() if row.get("time_key") else None,
                "cached": True,
            }
        )

    snapshot_state = get_stock_snapshot_state()
    return {
        "success": bool(data),
        "market": "stocks",
        "count": len(data),
        "data": data,
        "snapshot_state": {
            "latest_time": snapshot_state["latest_time"].isoformat() if snapshot_state["latest_time"] else None,
            "latest_market_date": snapshot_state["latest_market_date"].isoformat() if snapshot_state["latest_market_date"] else None,
            "target_market_date": snapshot_state["target_market_date"].isoformat() if snapshot_state["target_market_date"] else None,
            "snapshot_count": snapshot_state["snapshot_count"],
            "asset_count": snapshot_state["asset_count"],
            "required_snapshot_count": snapshot_state["required_snapshot_count"],
            "age_hours": round(float(snapshot_state["age_hours"]), 4) if snapshot_state["age_hours"] is not None else None,
            "is_fresh": bool(snapshot_state["is_fresh"]),
        },
    }


def load_stock_top_list_db_first() -> dict[str, Any]:
    response = build_stock_top_list_response()
    snapshot_state = response.get("snapshot_state") or {}

    if response.get("count"):
        if snapshot_state.get("is_fresh"):
            response["refresh"] = {
                "status": "skipped",
                "reason": "fresh_snapshot",
                "source_fetch_allowed": False,
            }
        else:
            response["refresh"] = {
                "status": "stale_cached",
                "reason": "awaiting_scheduled_refresh",
                "source_fetch_allowed": False,
            }
        response["success"] = True
        return response

    response["refresh"] = {
        "status": "missing_snapshot",
        "reason": "no_cached_stock_snapshot",
        "source_fetch_allowed": False,
    }
    response["error"] = "No stock snapshot is cached yet."
    return response


async def _fetch_previous_close_with_retry(market_data_service: Any, ticker: str, retries: int = 3) -> dict[str, Any] | None:
    delay_seconds = 1.0
    for attempt in range(1, retries + 1):
        result = await market_data_service.get_stock_previous_close(ticker)
        if result:
            return result
        if attempt < retries:
            await asyncio.sleep(delay_seconds)
            delay_seconds *= 2
    return None


def _build_snapshot_record(asset: dict[str, Any], grouped_row: dict[str, Any] | None, trading_date: date) -> dict[str, Any] | None:
    ticker = _normalize_ticker(asset.get("symbol_binance") or asset.get("symbol_coingecko"))
    if not ticker:
        return None

    if not grouped_row:
        return None

    open_price = grouped_row.get("o")
    close_price = grouped_row.get("c")
    change_percent = None
    if open_price not in (None, 0) and close_price is not None:
        try:
            change_percent = ((float(close_price) - float(open_price)) / float(open_price)) * 100.0
        except Exception:
            change_percent = None

    time_key = f"{trading_date.isoformat()}T00:00:00+00:00"
    return {
        "time_key": time_key,
        "ticker": ticker,
        "name": asset.get("name") or ticker,
        "price": close_price,
        "change_percent": change_percent,
        "volume": _coerce_int(grouped_row.get("v")),
        "open_price": open_price,
        "high_price": grouped_row.get("h"),
        "low_price": grouped_row.get("l"),
        "close_price": close_price,
        "vwap": grouped_row.get("vw"),
        "trade_count": _coerce_int(grouped_row.get("n")),
    }


async def _fetch_grouped_snapshot_records(market_data_service: Any, assets: list[dict[str, Any]], trading_date: date) -> list[dict[str, Any]]:
    grouped_results = await market_data_service.get_grouped_daily_stocks(trading_date.isoformat())
    if not grouped_results:
        return []

    grouped_by_ticker = {
        _normalize_ticker(row.get("T")): row
        for row in grouped_results
        if row.get("T")
    }

    records: list[dict[str, Any]] = []
    missing_tickers: list[str] = []
    for asset in assets:
        ticker = _normalize_ticker(asset.get("symbol_binance") or asset.get("symbol_coingecko"))
        if not ticker:
            continue

        row = None
        for candidate in _alternate_ticker_keys(ticker):
            row = grouped_by_ticker.get(candidate)
            if row:
                break

        record = _build_snapshot_record(asset, row, trading_date)
        if record:
            records.append(record)
        else:
            missing_tickers.append(ticker)

    if missing_tickers:
        logger.warning(
            "Grouped stock snapshot for %s missed %d tickers: %s",
            trading_date.isoformat(),
            len(missing_tickers),
            ", ".join(missing_tickers[:8]),
        )

    return records


async def _fetch_fallback_records(market_data_service: Any, assets: list[dict[str, Any]], trading_date: date) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for asset in assets:
        ticker = _normalize_ticker(asset.get("symbol_binance") or asset.get("symbol_coingecko"))
        if not ticker:
            continue

        result = await _fetch_previous_close_with_retry(market_data_service, ticker)
        if not result:
            logger.warning("Stock snapshot fallback fetch failed for %s", ticker)
            continue

        record = _build_snapshot_record(asset, result, trading_date)
        if record:
            records.append(record)
        await asyncio.sleep(1.0)

    return records


async def refresh_stock_snapshots(force: bool = False) -> dict[str, Any]:
    snapshot_state = get_stock_snapshot_state()
    existing = build_stock_top_list_response()
    if existing["count"] and snapshot_state["is_fresh"] and not force:
        existing["refresh"] = {
            "status": "skipped",
            "reason": "fresh_snapshot",
            "source_fetch_allowed": False,
        }
        return existing

    assets = load_stock_assets(include_inactive=True)
    if not assets:
        return {
            "success": False,
            "market": "stocks",
            "count": 0,
            "data": [],
            "error": "No stock assets are registered in reference.cryptocurrencies",
        }

    target_market_date = get_latest_completed_stock_market_day()
    market_data_service = get_market_data_service()

    records: list[dict[str, Any]] = []
    if should_use_grouped_daily_snapshot(target_market_date):
        records = await _fetch_grouped_snapshot_records(market_data_service, assets, target_market_date)
        if len(records) < max(1, math.ceil(len(assets) * 0.85)):
            logger.warning(
                "Grouped stock snapshot coverage was too low for %s (%d/%d). Falling back to per-ticker fetch.",
                target_market_date.isoformat(),
                len(records),
                len(assets),
            )
            records = await _fetch_fallback_records(market_data_service, assets, target_market_date)
    else:
        logger.info(
            "Skipping grouped stock snapshot for %s because the source plan does not provide same-day grouped access yet.",
            target_market_date.isoformat(),
        )
        records = await _fetch_fallback_records(market_data_service, assets, target_market_date)

    if not records:
        existing["refresh"] = {
            "status": "failed",
            "reason": "no_records_fetched",
            "source_fetch_allowed": False,
        }
        existing["success"] = False
        existing["error"] = "No stock snapshot records were fetched from Massive"
        return existing

    ingest_result = ingest_stock_market_data(records, source=STOCK_SNAPSHOT_SOURCE)
    latest = build_stock_top_list_response()
    latest["refresh"] = {
        "status": "updated" if ingest_result.get("success") else "failed",
        "fetched_records": len(records),
        "stored_rows": latest.get("count", 0),
        "target_market_date": target_market_date.isoformat(),
        "source_fetch_allowed": False,
    }
    if not ingest_result.get("success"):
        latest["success"] = False
        latest["error"] = ingest_result.get("message") or "Failed to persist stock snapshots"
    return latest
