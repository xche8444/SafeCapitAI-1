from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Optional
from zoneinfo import ZoneInfo

from application.services.market_data_provider import get_market_data_service
from application.services.messages.assets import CanonicalAsset

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    def get_cursor(cursor_factory=None):  # type: ignore
        raise RuntimeError("Database dependencies are unavailable")

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    RealDictCursor = None  # type: ignore


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PriceResponseLabel:
    market_timestamp: Optional[datetime]
    timing_confidence: str
    market_session: str
    start_price: Optional[float]
    end_price_24h: Optional[float]
    ret_24h: Optional[float]
    abs_ret_24h: Optional[float]
    dir_24h: Optional[int]
    label_status: str
    sample_source: Optional[str]
    target_timestamp: Optional[datetime] = None
    horizon_label: str = "rolling_24h"


class PriceResponseService:
    def __init__(self, market_data_service: Optional[Any] = None) -> None:
        self._market_data_service = market_data_service or get_market_data_service()

    @staticmethod
    def _run_async(coro):
        try:
            import asyncio

            return asyncio.run(coro)
        except RuntimeError:
            loop = __import__("asyncio").new_event_loop()
            try:
                return loop.run_until_complete(coro)
            finally:
                loop.close()

    def compute_24h_response(
        self,
        asset: CanonicalAsset,
        published_at: Optional[datetime],
        fallback_time: Optional[datetime] = None,
    ) -> PriceResponseLabel:
        event_time = published_at or fallback_time or datetime.now(timezone.utc)
        timing_confidence = "high" if published_at else "low"

        db_label = self._compute_database_response(asset, event_time, timing_confidence)
        if db_label is not None and db_label.label_status != "unavailable":
            return db_label

        if asset.asset_type == "stock":
            return self._compute_polygon_response(asset, event_time, timing_confidence, timespan="hour")
        if asset.asset_type in {"crypto", "forex"}:
            return self._compute_polygon_response(asset, event_time, timing_confidence, timespan="hour")
        if asset.asset_type == "futures":
            return self._compute_futures_response(asset, event_time, timing_confidence)
        return PriceResponseLabel(
            market_timestamp=event_time,
            timing_confidence=timing_confidence,
            market_session="continuous_market",
            start_price=None,
            end_price_24h=None,
            ret_24h=None,
            abs_ret_24h=None,
            dir_24h=None,
            label_status="unavailable",
            sample_source=None,
        )

    def _compute_database_response(
        self,
        asset: CanonicalAsset,
        event_time: datetime,
        timing_confidence: str,
    ) -> Optional[PriceResponseLabel]:
        if asset.asset_type == "stock":
            series = self._load_stock_series_from_db(asset, event_time)
            if series:
                return self._label_series_for_asset(
                    asset,
                    series,
                    event_time,
                    timing_confidence=timing_confidence,
                    market_session=self._market_session(asset, event_time),
                    sample_source="db:stock_market_data",
                )
            return None

        if asset.asset_type == "crypto":
            series = self._load_crypto_series_from_db(asset, event_time)
            if series:
                return self._label_from_series(
                    series,
                    event_time,
                    timing_confidence=timing_confidence,
                    market_session="continuous_market",
                    sample_source="db:clean_prices",
                )
            return None

        return None

    def _load_stock_series_from_db(
        self,
        asset: CanonicalAsset,
        event_time: datetime,
    ) -> list[tuple[datetime, float]]:
        start = event_time - timedelta(days=3)
        end = event_time + timedelta(days=3)
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT time_key, price
                    FROM clean_data.stock_market_data
                    WHERE ticker = %s
                      AND time_key BETWEEN %s AND %s
                      AND price IS NOT NULL
                    ORDER BY time_key ASC
                    """,
                    (asset.symbol.upper(), start, end),
                )
                rows = cursor.fetchall()
        except Exception as exc:  # pragma: no cover
            logger.warning("Stock DB price lookup failed for %s: %s", asset.symbol, exc)
            return []

        series: list[tuple[datetime, float]] = []
        for row in rows or []:
            timestamp = row.get("time_key")
            price = row.get("price")
            if timestamp is None or price is None:
                continue
            try:
                series.append((timestamp.astimezone(timezone.utc), float(price)))
            except Exception:
                continue
        return series

    def _load_crypto_series_from_db(
        self,
        asset: CanonicalAsset,
        event_time: datetime,
    ) -> list[tuple[datetime, float]]:
        start = event_time - timedelta(days=3)
        end = event_time + timedelta(days=3)
        symbol_candidates = {asset.symbol.upper(), f"{asset.symbol.upper()}USDT"}
        name_candidates = {(asset.display_name or "").strip().lower()}
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT h.recorded_at, h.price
                    FROM clean_data.clean_prices_historic h
                    JOIN reference.cryptocurrencies c ON c.crypto_id = h.crypto_id
                    WHERE (
                        UPPER(COALESCE(c.symbol_binance, '')) = ANY(%s)
                        OR UPPER(COALESCE(c.symbol_coingecko, '')) = ANY(%s)
                        OR LOWER(COALESCE(c.name, '')) = ANY(%s)
                    )
                      AND h.recorded_at BETWEEN %s AND %s
                      AND h.price IS NOT NULL
                    ORDER BY h.recorded_at ASC
                    """,
                    (
                        list(symbol_candidates),
                        list(symbol_candidates),
                        [value for value in name_candidates if value],
                        start,
                        end,
                    ),
                )
                rows = cursor.fetchall()
        except Exception as exc:  # pragma: no cover
            logger.warning("Crypto DB price lookup failed for %s: %s", asset.symbol, exc)
            return []

        series: list[tuple[datetime, float]] = []
        for row in rows or []:
            timestamp = row.get("recorded_at")
            price = row.get("price")
            if timestamp is None or price is None:
                continue
            try:
                series.append((timestamp.astimezone(timezone.utc), float(price)))
            except Exception:
                continue
        return series

    def _compute_polygon_response(
        self,
        asset: CanonicalAsset,
        event_time: datetime,
        timing_confidence: str,
        *,
        timespan: str,
    ) -> PriceResponseLabel:
        try:
            result = self._run_async(
                self._market_data_service.get_price_response_series(
                    ticker=self._market_symbol(asset),
                    market="stocks" if asset.asset_type == "stock" else asset.asset_type,
                    start_time=event_time - timedelta(days=2),
                    end_time=event_time + timedelta(days=3),
                    interval="1h" if timespan == "hour" else timespan,
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Price response fetch failed for %s: %s", asset.symbol, exc)
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session=self._market_session(asset, event_time),
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source="polygon_error",
            )

        if not result.get("success"):
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session=self._market_session(asset, event_time),
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source="polygon_unavailable",
            )

        points = result.get("data") or []
        series = []
        for point in points:
            timestamp = point.get("timestamp")
            close = point.get("close")
            if timestamp is None or close is None:
                continue
            try:
                series.append((datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc), float(close)))
            except Exception:
                continue

        return self._label_series_for_asset(
            asset,
            series,
            event_time,
            timing_confidence=timing_confidence,
            market_session=self._market_session(asset, event_time),
            sample_source=str(result.get("provider") or "polygon"),
        )

    def _compute_futures_response(
        self,
        asset: CanonicalAsset,
        event_time: datetime,
        timing_confidence: str,
    ) -> PriceResponseLabel:
        try:
            result = self._run_async(
                self._market_data_service.get_price_response_series(
                    ticker=self._price_response_symbol(asset),
                    market="futures",
                    start_time=event_time - timedelta(days=3),
                    end_time=event_time + timedelta(days=3),
                    interval="1h",
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Futures price response fetch failed for %s: %s", asset.symbol, exc)
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session="continuous_market",
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source="twelvedata_error",
            )

        if not result.get("success"):
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session="continuous_market",
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source="twelvedata_unavailable",
            )

        values = result.get("data") or []
        series = []
        for point in values:
            dt_value = point.get("timestamp")
            close = point.get("close")
            if not dt_value or close is None:
                continue
            try:
                series.append((datetime.fromtimestamp(dt_value / 1000, tz=timezone.utc), float(close)))
            except Exception:
                continue
        series.sort(key=lambda item: item[0])
        return self._label_from_series(
            series,
            event_time,
            timing_confidence=timing_confidence,
            market_session="continuous_market",
            sample_source=str(result.get("provider") or "twelvedata"),
        )

    def _label_series_for_asset(
        self,
        asset: CanonicalAsset,
        series: list[tuple[datetime, float]],
        event_time: datetime,
        *,
        timing_confidence: str,
        market_session: str,
        sample_source: str,
    ) -> PriceResponseLabel:
        if asset.asset_type == "stock":
            return self._label_stock_series_to_next_close(
                series,
                event_time,
                timing_confidence=timing_confidence,
                market_session=market_session,
                sample_source=sample_source,
            )
        return self._label_from_series(
            series,
            event_time,
            timing_confidence=timing_confidence,
            market_session=market_session,
            sample_source=sample_source,
        )

    def _label_stock_series_to_next_close(
        self,
        series: list[tuple[datetime, float]],
        event_time: datetime,
        *,
        timing_confidence: str,
        market_session: str,
        sample_source: str,
    ) -> PriceResponseLabel:
        regular_session_points = [point for point in series if self._is_regular_stock_session_point(point[0])]
        if not regular_session_points:
            return self._label_from_series(
                series,
                event_time,
                timing_confidence=timing_confidence,
                market_session=market_session,
                sample_source=f"{sample_source}:rolling_fallback",
            )

        now = datetime.now(timezone.utc)
        start_anchor = event_time if market_session in {"pre_market", "in_market"} else self._next_regular_open(event_time)
        start_point = next((point for point in regular_session_points if point[0] >= start_anchor), None)
        if start_point is None:
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="pending" if start_anchor > now else "unavailable",
                sample_source=f"{sample_source}:next_trading_day_close",
                target_timestamp=None,
                horizon_label="next_trading_day_close",
            )

        target_time = self._next_regular_close_after(start_point[0], trading_days_ahead=1)
        end_point = next((point for point in regular_session_points if point[0] >= target_time), None)
        if end_point is None:
            return PriceResponseLabel(
                market_timestamp=start_point[0],
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=float(start_point[1]),
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="pending" if target_time > now else "unavailable",
                sample_source=f"{sample_source}:next_trading_day_close",
                target_timestamp=target_time,
                horizon_label="next_trading_day_close",
            )

        start_price = float(start_point[1])
        end_price = float(end_point[1])
        if start_price <= 0:
            return PriceResponseLabel(
                market_timestamp=start_point[0],
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=start_price,
                end_price_24h=end_price,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source=f"{sample_source}:next_trading_day_close",
                target_timestamp=target_time,
                horizon_label="next_trading_day_close",
            )

        ret_24h = (end_price / start_price) - 1.0
        direction = 0
        if ret_24h > 0.0001:
            direction = 1
        elif ret_24h < -0.0001:
            direction = -1

        return PriceResponseLabel(
            market_timestamp=start_point[0],
            timing_confidence=timing_confidence,
            market_session=market_session,
            start_price=round(start_price, 6),
            end_price_24h=round(end_price, 6),
            ret_24h=round(ret_24h, 6),
            abs_ret_24h=round(abs(ret_24h), 6),
            dir_24h=direction,
            label_status="complete",
            sample_source=f"{sample_source}:next_trading_day_close",
            target_timestamp=target_time,
            horizon_label="next_trading_day_close",
        )

    def _label_from_series(
        self,
        series: list[tuple[datetime, float]],
        event_time: datetime,
        *,
        timing_confidence: str,
        market_session: str,
        sample_source: str,
    ) -> PriceResponseLabel:
        now = datetime.now(timezone.utc)
        if not series:
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source=sample_source,
            )

        start_point = next((point for point in series if point[0] >= event_time), None)
        if start_point is None:
            return PriceResponseLabel(
                market_timestamp=event_time,
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=None,
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="pending" if event_time > now else "unavailable",
                sample_source=sample_source,
            )

        target_time = start_point[0] + timedelta(hours=24)
        end_point = next((point for point in series if point[0] >= target_time), None)
        if end_point is None:
            return PriceResponseLabel(
                market_timestamp=start_point[0],
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=float(start_point[1]),
                end_price_24h=None,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="pending" if target_time > now else "unavailable",
                sample_source=sample_source,
            )

        start_price = float(start_point[1])
        end_price = float(end_point[1])
        if start_price <= 0:
            return PriceResponseLabel(
                market_timestamp=start_point[0],
                timing_confidence=timing_confidence,
                market_session=market_session,
                start_price=start_price,
                end_price_24h=end_price,
                ret_24h=None,
                abs_ret_24h=None,
                dir_24h=None,
                label_status="unavailable",
                sample_source=sample_source,
            )

        ret_24h = (end_price / start_price) - 1.0
        direction = 0
        if ret_24h > 0.0001:
            direction = 1
        elif ret_24h < -0.0001:
            direction = -1

        return PriceResponseLabel(
            market_timestamp=start_point[0],
            timing_confidence=timing_confidence,
            market_session=market_session,
            start_price=round(start_price, 6),
            end_price_24h=round(end_price, 6),
            ret_24h=round(ret_24h, 6),
            abs_ret_24h=round(abs(ret_24h), 6),
            dir_24h=direction,
            label_status="complete",
            sample_source=sample_source,
            target_timestamp=target_time,
            horizon_label="rolling_24h",
        )

    def _market_symbol(self, asset: CanonicalAsset) -> str:
        if asset.asset_type == "crypto":
            symbol = asset.symbol.upper()
            return symbol if symbol.endswith("USD") else f"{symbol}USD"
        if asset.asset_type == "forex":
            return asset.symbol.replace("/", "")
        return asset.symbol

    def _price_response_symbol(self, asset: CanonicalAsset) -> str:
        if asset.asset_type == "futures":
            if asset.symbol == "GOLD":
                return "XAU/USD"
            if asset.symbol == "SILVER":
                return "XAG/USD"
            return asset.display_name or asset.symbol
        return self._market_symbol(asset)

    def _market_session(self, asset: CanonicalAsset, event_time: datetime) -> str:
        if asset.asset_type != "stock":
            return "continuous_market"
        eastern = ZoneInfo("America/New_York")
        local_time = event_time.astimezone(eastern)
        if local_time.weekday() >= 5:
            return "non_trading"
        minutes = local_time.hour * 60 + local_time.minute
        market_open = 9 * 60 + 30
        market_close = 16 * 60
        if minutes < market_open:
            return "pre_market"
        if minutes >= market_close:
            return "after_hours"
        return "in_market"

    def _is_regular_stock_session_point(self, value: datetime) -> bool:
        eastern = ZoneInfo("America/New_York")
        local_time = value.astimezone(eastern)
        if local_time.weekday() >= 5:
            return False
        minutes = local_time.hour * 60 + local_time.minute
        market_open = 9 * 60 + 30
        market_close = 16 * 60
        return market_open <= minutes <= market_close

    def _next_regular_open(self, value: datetime) -> datetime:
        eastern = ZoneInfo("America/New_York")
        local_time = value.astimezone(eastern)
        candidate_date = local_time.date()
        minutes = local_time.hour * 60 + local_time.minute
        market_close = 16 * 60
        if local_time.weekday() >= 5 or minutes >= market_close:
            candidate_date += timedelta(days=1)
        while candidate_date.weekday() >= 5:
            candidate_date += timedelta(days=1)
        return datetime(candidate_date.year, candidate_date.month, candidate_date.day, 9, 30, tzinfo=eastern).astimezone(timezone.utc)

    def _next_regular_close_after(self, value: datetime, *, trading_days_ahead: int) -> datetime:
        eastern = ZoneInfo("America/New_York")
        candidate_date = value.astimezone(eastern).date()
        advanced = 0
        while advanced < max(trading_days_ahead, 1):
            candidate_date += timedelta(days=1)
            if candidate_date.weekday() < 5:
                advanced += 1
        return datetime(candidate_date.year, candidate_date.month, candidate_date.day, 16, 0, tzinfo=eastern).astimezone(timezone.utc)
