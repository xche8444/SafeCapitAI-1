from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from application.clients.fmp_client import FmpClient
from application.clients.polygon_client import PolygonClient
from application.clients.twelvedata_client import TwelveDataClient
from application.clients.binance_price_client import BinancePriceClient
from application.clients.yahoo_finance_client import YahooFinanceClient, to_yahoo_symbol

logger = logging.getLogger(__name__)

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    def get_cursor(cursor_factory=None):  # type: ignore
        raise RuntimeError("Database dependencies are unavailable")

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    RealDictCursor = None  # type: ignore

_PROVIDER_ALIASES = {
    "massive": "polygon",
    "polygon": "polygon",
    "fmp": "fmp",
    "financialmodelingprep": "fmp",
    "financial_modeling_prep": "fmp",
    "twelvedata": "twelvedata",
    "twelve_data": "twelvedata",
    "binance": "binance",
    "yahoo": "yahoo",
    "yfinance": "yahoo",
    "yahoo_finance": "yahoo",
}

_MARKET_ALIASES = {
    "stock": "stock",
    "stocks": "stock",
    "equity": "stock",
    "equities": "stock",
    "crypto": "crypto",
    "forex": "forex",
    "fx": "forex",
    "futures": "futures",
    "commodity": "futures",
    "commodities": "futures",
    "market": "market",
    "index": "market",
    "indices": "market",
}

_POLYGON_FUTURES_ALIASES = {
    "GOLD": "XAUUSD",
    "XAUUSD": "XAUUSD",
    "GC": "XAUUSD",
    "SILVER": "XAGUSD",
    "XAGUSD": "XAGUSD",
    "SI": "XAGUSD",
}


def _safe_float(value: Any) -> Optional[float]:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_iso_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _normalize_error_text(value: Optional[str]) -> str:
    return str(value or "").strip().lower()


_MARKET_DATA_SERVICE_SINGLETON: Optional["MarketDataProviderService"] = None


class MarketDataProviderService:
    def __init__(
        self,
        *,
        using_mock_data: Optional[bool] = None,
        history_providers: Optional[List[str]] = None,
        summary_providers: Optional[List[str]] = None,
        stock_history_providers: Optional[List[str]] = None,
        market_list_providers: Optional[List[str]] = None,
    ):
        self.using_mock_data = (
            using_mock_data
            if using_mock_data is not None
            else os.getenv("USING_MOCK_DATA", "FALSE").upper() == "TRUE"
        )
        self.mock_data_dir = Path(__file__).resolve().parents[2] / "_lib"
        # Binance (crypto, keyless) + TwelveData (stock/forex/futures) lead the
        # chain; Polygon/FMP kept as fallback (Polygon key currently dead).
        self.history_providers = history_providers or self._parse_provider_list(
            os.getenv("MARKET_DATA_HISTORY_PROVIDERS"),
            default=["binance", "twelvedata", "polygon", "fmp"],
        )
        self.summary_providers = summary_providers or self._parse_provider_list(
            os.getenv("MARKET_DATA_SUMMARY_PROVIDERS"),
            default=["binance", "twelvedata", "polygon", "fmp"],
        )
        self.stock_history_providers = stock_history_providers or self._parse_provider_list(
            os.getenv("MARKET_DATA_STOCK_HISTORY_PROVIDERS"),
            default=["twelvedata", "polygon", "fmp"],
        )
        self.market_list_providers = market_list_providers or self._parse_provider_list(
            os.getenv("MARKET_DATA_LIST_PROVIDERS"),
            default=["polygon"],
        )
        self._polygon: Optional[PolygonClient] = None
        self._polygon_error: Optional[str] = None
        self._fmp: Optional[FmpClient] = None
        self._fmp_error: Optional[str] = None
        self._twelvedata: Optional[TwelveDataClient] = None
        self._twelvedata_error: Optional[str] = None
        self._binance: Optional[BinancePriceClient] = None
        self._yahoo: Optional[YahooFinanceClient] = None

    @staticmethod
    def _normalize_provider(provider: Optional[str]) -> str:
        raw = str(provider or "").strip().lower()
        return _PROVIDER_ALIASES.get(raw, raw)

    @staticmethod
    def _normalize_market(market: Optional[str]) -> str:
        raw = str(market or "").strip().lower()
        return _MARKET_ALIASES.get(raw, raw)

    @classmethod
    def _parse_provider_list(cls, raw_value: Optional[str], *, default: List[str]) -> List[str]:
        providers = []
        source = raw_value.split(",") if raw_value else default
        for item in source:
            normalized = cls._normalize_provider(item)
            if normalized and normalized not in providers:
                providers.append(normalized)
        return providers or list(default)

    def _get_polygon_client(self) -> Optional[PolygonClient]:
        if self._polygon is not None or self._polygon_error:
            return self._polygon
        try:
            self._polygon = PolygonClient()
        except Exception as exc:
            self._polygon_error = str(exc)
            logger.warning("Polygon client unavailable for market-data adapter: %s", exc)
        return self._polygon

    def _get_fmp_client(self) -> Optional[FmpClient]:
        if self._fmp is not None or self._fmp_error:
            return self._fmp
        try:
            self._fmp = FmpClient()
        except Exception as exc:
            self._fmp_error = str(exc)
            logger.warning("FMP client unavailable for market-data adapter: %s", exc)
        return self._fmp

    def _get_twelvedata_client(self) -> Optional[TwelveDataClient]:
        if self._twelvedata is not None or self._twelvedata_error:
            return self._twelvedata
        try:
            self._twelvedata = TwelveDataClient()
        except Exception as exc:
            self._twelvedata_error = str(exc)
            logger.warning("TwelveData client unavailable for market-data adapter: %s", exc)
        return self._twelvedata

    def _get_binance_client(self) -> BinancePriceClient:
        if self._binance is None:
            self._binance = BinancePriceClient()
        return self._binance

    def _get_yahoo_client(self) -> YahooFinanceClient:
        if self._yahoo is None:
            self._yahoo = YahooFinanceClient()
        return self._yahoo

    def _provider_supports(self, provider: str, use_case: str, market: str, *, timespan: str = "day") -> bool:
        normalized_provider = self._normalize_provider(provider)
        normalized_market = self._normalize_market(market)

        if normalized_provider == "binance":
            # Keyless crypto OHLC; daily/intraday history + summary only.
            return use_case in {"history", "summary"} and normalized_market == "crypto"

        if normalized_provider == "twelvedata":
            # Time-series history/summary across asset classes (rate-limited),
            # plus the original futures market_list role.
            if use_case in {"history", "summary"}:
                return normalized_market in {"stock", "crypto", "forex", "futures"}
            return use_case == "market_list" and normalized_market == "futures"

        if normalized_provider == "yahoo":
            # Broad keyless coverage; kept as a late fallback (datacenter egress
            # is often rate-limited by Yahoo, so it rarely succeeds server-side).
            return use_case in {"history", "summary"} and normalized_market in {"stock", "crypto", "forex", "futures"}

        if normalized_provider == "polygon":
            if use_case == "stock_history":
                return normalized_market == "stock"
            if use_case in {"history", "summary"}:
                return normalized_market in {"stock", "crypto", "forex", "futures"}
            if use_case == "market_list":
                return normalized_market in {"stock", "crypto", "forex"}
            return False

        if normalized_provider == "fmp":
            if use_case == "market_list":
                return False
            if use_case in {"stock_history", "history"} and timespan != "day":
                return False
            return normalized_market in {"stock", "crypto", "forex", "futures", "market"}

        return False

    def _select_provider_order(self, use_case: str, market: str, *, timespan: str = "day") -> List[str]:
        normalized_market = self._normalize_market(market)
        if use_case == "stock_history":
            base_order = self.stock_history_providers
        elif use_case == "summary":
            base_order = self.summary_providers
        elif use_case == "market_list":
            if normalized_market == "futures":
                return ["polygon"] if self.using_mock_data else ["twelvedata"]
            base_order = self.market_list_providers
        else:
            base_order = self.history_providers

        order = []
        for provider in base_order:
            normalized_provider = self._normalize_provider(provider)
            if normalized_provider in order:
                continue
            if self._provider_supports(normalized_provider, use_case, normalized_market, timespan=timespan):
                order.append(normalized_provider)
        return order

    @staticmethod
    def _error_response(ticker: str, market: str, error: str) -> Dict[str, Any]:
        return {
            "success": False,
            "ticker": ticker,
            "market": market,
            "error": error,
            "data": [],
        }

    @staticmethod
    def _normalize_polygon_futures_symbol(ticker: str) -> str:
        raw = str(ticker or "").strip().upper()
        compact = "".join(ch for ch in raw if ch.isalnum())
        return _POLYGON_FUTURES_ALIASES.get(compact, compact or raw)

    @staticmethod
    def _is_optional_provider_unavailable(error: Optional[str]) -> bool:
        normalized = _normalize_error_text(error)
        if not normalized:
            return False
        return (
            "api key is required" in normalized
            or "client unavailable" in normalized
            or "not configured" in normalized
        )

    def _merge_provider_error(self, current_error: str, next_error: Optional[str]) -> str:
        candidate = str(next_error or "").strip()
        if not candidate:
            return current_error
        if current_error == "No provider is configured for this market/timespan":
            return candidate
        if self._is_optional_provider_unavailable(candidate):
            return current_error
        return candidate

    @staticmethod
    def _sort_unified_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted(rows, key=lambda item: item.get("timestamp") or 0)

    @staticmethod
    def _to_polygon_bar(row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "t": row.get("timestamp"),
            "o": row.get("open"),
            "h": row.get("high"),
            "l": row.get("low"),
            "c": row.get("close"),
            "v": row.get("volume"),
            "vw": row.get("vwap"),
            "n": row.get("transactions", 0),
        }

    @staticmethod
    def _quote_change_percent(row: Dict[str, Any]) -> Optional[float]:
        for key in ("changesPercentage", "changePercentage", "change_percent", "percent_change_24h"):
            value = _safe_float(row.get(key))
            if value is not None:
                return value
        return None

    @staticmethod
    def _quote_market_cap(row: Dict[str, Any]) -> float:
        for key in ("marketCap", "market_cap"):
            value = _safe_float(row.get(key))
            if value is not None:
                return value
        return 0.0

    @staticmethod
    def _empty_legacy_price_history() -> Dict[str, List[Any]]:
        return {
            "7d": [],
            "14d": [],
            "30d": [],
            "6m": [],
            "1y": [],
        }

    def _build_legacy_current_price_item(self, asset_row: Dict[str, Any], quote_row: Dict[str, Any]) -> Dict[str, Any]:
        symbol = str(asset_row.get("canonical_symbol") or asset_row.get("symbol") or "").upper()
        current_price = _safe_float(quote_row.get("price"))
        change_percent = self._quote_change_percent(quote_row)
        return {
            "symbol": symbol,
            "name": asset_row.get("name") or symbol,
            "rank": asset_row.get("rank"),
            "current_price": current_price,
            "market_cap": self._quote_market_cap(quote_row),
            "price_history": self._empty_legacy_price_history(),
            "indicators": {
                "sma_20": None,
                "sma_50": None,
                "rsi": None,
                "volume_color": None,
                "price_change_24h": change_percent,
                "price_change_7d": None,
            },
        }

    def _build_legacy_item_from_top_list(self, row: Dict[str, Any]) -> Dict[str, Any]:
        change_percent = _safe_float(row.get("change_percent") or row.get("percent_change_24h"))
        return {
            "symbol": str(row.get("symbol") or "").replace("USDT", "").replace("USD", "").upper(),
            "name": row.get("name"),
            "rank": row.get("rank"),
            "current_price": _safe_float(row.get("close") or row.get("price")),
            "market_cap": self._quote_market_cap(row),
            "price_history": self._empty_legacy_price_history(),
            "indicators": {
                "sma_20": None,
                "sma_50": None,
                "rsi": None,
                "volume_color": None,
                "price_change_24h": change_percent,
                "price_change_7d": None,
            },
        }

    def _load_active_crypto_quote_assets(self, limit: int) -> List[Dict[str, Any]]:
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT
                        aps.canonical_symbol,
                        aps.provider_symbol,
                        c.name,
                        c.rank
                    FROM reference.asset_provider_symbols aps
                    JOIN reference.cryptocurrencies c ON c.crypto_id = aps.asset_id
                    WHERE aps.provider = 'fmp'
                      AND aps.asset_category = 'crypto'
                      AND aps.is_primary = TRUE
                      AND COALESCE(c.is_active, TRUE) = TRUE
                    ORDER BY c.rank ASC NULLS LAST, aps.canonical_symbol ASC
                    LIMIT %s
                    """,
                    (limit,),
                )
                rows = cursor.fetchall() or []
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed loading active crypto quote assets: %s", exc)
            return []

        return [dict(row) for row in rows]

    def _fmp_records_to_unified(
        self,
        records: List[Dict[str, Any]],
        *,
        ticker: str,
        market: str,
    ) -> Dict[str, Any]:
        transformed = []
        for item in records:
            date_value = item.get("date")
            if not date_value:
                continue
            try:
                timestamp = int(_parse_iso_date(date_value).timestamp() * 1000)
            except ValueError:
                continue
            transformed.append(
                {
                    "timestamp": timestamp,
                    "open": _safe_float(item.get("open")),
                    "high": _safe_float(item.get("high")),
                    "low": _safe_float(item.get("low")),
                    "close": _safe_float(item.get("close")),
                    "volume": _safe_float(item.get("volume")),
                    "vwap": _safe_float(item.get("vwap")),
                    "transactions": item.get("transactions", 0),
                }
            )

        transformed = self._sort_unified_rows(transformed)
        if not transformed:
            return self._error_response(ticker, market, "No data available for the specified date range")

        return {
            "success": True,
            "ticker": ticker,
            "market": market,
            "count": len(transformed),
            "data": transformed,
        }

    async def _fetch_stock_history_from_polygon(self, symbol: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        client = self._get_polygon_client()
        if not client:
            raise RuntimeError(self._polygon_error or "Polygon client unavailable")
        return await client.get_single_stock_data(symbol, start_date, end_date)

    async def _fetch_stock_history_from_fmp(self, symbol: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        client = self._get_fmp_client()
        if not client:
            raise RuntimeError(self._fmp_error or "FMP client unavailable")
        records = await client.get_historical_eod(
            symbol,
            asset_category="stock",
            start_date=start_date,
            end_date=end_date,
        )
        unified = self._fmp_records_to_unified(records, ticker=symbol, market="stock")
        return [self._to_polygon_bar(item) for item in unified.get("data", [])]

    async def _fetch_history_from_polygon(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        market: str,
        timespan: str,
    ) -> Dict[str, Any]:
        client = self._get_polygon_client()
        if not client:
            return self._error_response(ticker, market, self._polygon_error or "Polygon client unavailable")

        normalized_market = self._normalize_market(market)
        polygon_market = {"stock": "stocks", "crypto": "crypto", "forex": "forex", "futures": "forex"}.get(normalized_market, market)
        polygon_ticker = self._normalize_polygon_futures_symbol(ticker) if normalized_market == "futures" else ticker
        result = await client.get_unified_historical_data(polygon_ticker, start_date, end_date, polygon_market, timespan)
        if result.get("success"):
            result["market"] = market
            result["ticker"] = ticker
        return result

    async def _fetch_history_from_fmp(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        market: str,
    ) -> Dict[str, Any]:
        client = self._get_fmp_client()
        if not client:
            return self._error_response(ticker, market, self._fmp_error or "FMP client unavailable")

        records = await client.get_historical_eod(
            ticker,
            asset_category=self._normalize_market(market),
            start_date=start_date,
            end_date=end_date,
        )
        return self._fmp_records_to_unified(records, ticker=ticker, market=market)

    async def _fetch_history_from_binance(
        self, ticker: str, start_date: str, end_date: str, market: str, timespan: str
    ) -> Dict[str, Any]:
        return await self._get_binance_client().get_unified_historical_data(
            ticker, start_date, end_date, market, timespan
        )

    async def _fetch_history_from_yahoo(
        self, ticker: str, start_date: str, end_date: str, market: str, timespan: str
    ) -> Dict[str, Any]:
        return await self._get_yahoo_client().get_unified_historical_data(
            ticker, start_date, end_date, market, timespan
        )

    @staticmethod
    def _to_twelvedata_symbol(ticker: str, market: str) -> str:
        raw = str(ticker or "").strip().upper().replace(" ", "")
        normalized_market = market
        if normalized_market == "forex":
            compact = raw.replace("/", "").replace("-", "").replace("C:", "").replace("FOREX:", "")
            return f"{compact[:3]}/{compact[3:]}" if len(compact) == 6 else raw
        if normalized_market == "futures":
            compact = raw.replace("/", "").replace("-", "")
            # Gold/silver spot pairs are quoted as XXX/USD on TwelveData.
            if compact in ("XAUUSD", "GOLD", "GC"):
                return "XAU/USD"
            if compact in ("XAGUSD", "SILVER", "SI"):
                return "XAG/USD"
            return f"{compact[:3]}/{compact[3:]}" if len(compact) == 6 else raw
        if normalized_market == "crypto":
            compact = raw.replace("/", "")
            if compact.endswith("USDT"):
                compact = compact[:-4] + "USD"
            elif not compact.endswith("USD"):
                compact = compact + "USD"
            return f"{compact[:-3]}/{compact[-3:]}"
        return raw  # stock

    async def _fetch_history_from_twelvedata(
        self, ticker: str, start_date: str, end_date: str, market: str
    ) -> Dict[str, Any]:
        client = self._get_twelvedata_client()
        if not client:
            return self._error_response(ticker, market, self._twelvedata_error or "TwelveData client unavailable")
        symbol = self._to_twelvedata_symbol(ticker, self._normalize_market(market))
        raw = await client.get_time_series(
            symbol=symbol, interval="1day", start_date=start_date, end_date=end_date
        )
        if not isinstance(raw, dict) or raw.get("status") == "error":
            return self._error_response(ticker, market, (raw or {}).get("message", "twelvedata error"))
        records = []
        for v in raw.get("values", []):
            records.append({
                "date": str(v.get("datetime", ""))[:10],
                "open": v.get("open"), "high": v.get("high"),
                "low": v.get("low"), "close": v.get("close"), "volume": v.get("volume"),
            })
        return self._fmp_records_to_unified(records, ticker=ticker, market=market)

    async def get_stock_history(self, symbol: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        last_error = "No market-data provider was able to load stock history"
        for provider in self._select_provider_order("stock_history", "stock"):
            try:
                if provider == "polygon":
                    data = await self._fetch_stock_history_from_polygon(symbol, start_date, end_date)
                elif provider == "fmp":
                    data = await self._fetch_stock_history_from_fmp(symbol, start_date, end_date)
                else:
                    continue
            except Exception as exc:
                last_error = self._merge_provider_error(last_error, str(exc))
                continue

            if data:
                return data
            last_error = self._merge_provider_error(last_error, f"{provider} returned no stock history for {symbol}")

        raise RuntimeError(last_error)

    async def get_unified_historical_data(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        market: str,
        timespan: str = "day",
        *,
        provider_order: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        normalized_market = self._normalize_market(market)
        ordered_providers = provider_order or self._select_provider_order("history", normalized_market, timespan=timespan)
        last_error = "No provider is configured for this market/timespan"

        for provider in ordered_providers:
            try:
                if provider == "binance":
                    result = await self._fetch_history_from_binance(ticker, start_date, end_date, market, timespan)
                elif provider == "twelvedata":
                    result = await self._fetch_history_from_twelvedata(ticker, start_date, end_date, market)
                elif provider == "yahoo":
                    result = await self._fetch_history_from_yahoo(ticker, start_date, end_date, market, timespan)
                elif provider == "polygon":
                    result = await self._fetch_history_from_polygon(ticker, start_date, end_date, market, timespan)
                elif provider == "fmp":
                    result = await self._fetch_history_from_fmp(ticker, start_date, end_date, market)
                else:
                    continue
            except Exception as exc:
                last_error = self._merge_provider_error(last_error, str(exc))
                continue

            if result.get("success"):
                result["provider"] = provider
                return result

            last_error = self._merge_provider_error(last_error, result.get("error"))

        return self._error_response(ticker, market, last_error)

    @staticmethod
    def _calculate_sma(prices: List[float], period: int) -> Optional[float]:
        if len(prices) < period:
            return None
        return round(sum(prices[-period:]) / period, 4)

    @staticmethod
    def _calculate_ema(prices: List[float], period: int) -> Optional[float]:
        if len(prices) < period:
            return None
        multiplier = 2 / (period + 1)
        ema = prices[0]
        for price in prices[1:]:
            ema = (price * multiplier) + (ema * (1 - multiplier))
        return round(ema, 4)

    @staticmethod
    def _calculate_macd(prices: List[float]) -> Optional[Dict[str, float]]:
        if len(prices) < 26:
            return None

        def _ema(values: List[float], period: int) -> float:
            multiplier = 2 / (period + 1)
            ema_value = values[0]
            for value in values[1:]:
                ema_value = (value * multiplier) + (ema_value * (1 - multiplier))
            return ema_value

        macd_value = _ema(prices, 12) - _ema(prices, 26)
        return {
            "macd": round(macd_value, 4),
            "signal": round(macd_value * 0.9, 4),
            "histogram": round(macd_value * 0.1, 4),
        }

    @staticmethod
    def _calculate_rsi(prices: List[float], period: int = 14) -> Optional[float]:
        if len(prices) < period + 1:
            return None
        deltas = [curr - prev for prev, curr in zip(prices[:-1], prices[1:])]
        gains = [delta for delta in deltas if delta > 0]
        losses = [abs(delta) for delta in deltas if delta < 0]
        avg_gain = sum(gains[-period:]) / period if gains else 0.0
        avg_loss = sum(losses[-period:]) / period if losses else 0.0
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return round(100 - (100 / (1 + rs)), 2)

    async def get_market_summary_with_indicators(self, ticker: str, market: str, days: int = 12) -> Dict[str, Any]:
        end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        start_date = (datetime.now(timezone.utc) - timedelta(days=max(days + 20, 35))).strftime("%Y-%m-%d")

        historical_data = await self.get_unified_historical_data(
            ticker=ticker,
            start_date=start_date,
            end_date=end_date,
            market=market,
            timespan="day",
            provider_order=self._select_provider_order("summary", market, timespan="day"),
        )
        if not historical_data.get("success") or not historical_data.get("data"):
            return {
                "success": False,
                "ticker": ticker,
                "market": market,
                "error": historical_data.get("error", "Failed to fetch historical data"),
            }

        data_points = historical_data["data"]
        if len(data_points) < 2:
            return {
                "success": False,
                "ticker": ticker,
                "market": market,
                "error": "Insufficient data points",
            }

        closes = [float(point["close"]) for point in data_points if point.get("close") is not None]
        if len(closes) < 2:
            return {
                "success": False,
                "ticker": ticker,
                "market": market,
                "error": "Insufficient close prices",
            }

        window = data_points[-min(days, len(data_points)) :]
        latest = window[-1]
        previous = window[-2] if len(window) > 1 else data_points[-2]
        first = window[0]

        close_now = float(latest["close"])
        close_prev = float(previous["close"])
        close_first = float(first["close"])
        change_24h = close_now - close_prev
        change_24h_percent = (change_24h / close_prev * 100) if close_prev > 0 else 0
        change_period = close_now - close_first
        change_period_percent = (change_period / close_first * 100) if close_first > 0 else 0
        macd_data = self._calculate_macd(closes)

        # OHLC+volume series for the chat right-rail candlestick chart.
        def _f(v):
            return round(float(v), 4) if v is not None else None

        series = [
            {
                "t": point.get("timestamp"),
                "o": _f(point.get("open")),
                "h": _f(point.get("high")),
                "l": _f(point.get("low")),
                "c": _f(point.get("close")),
                "v": _f(point.get("volume")),
            }
            for point in window
            if point.get("close") is not None
        ]

        return {
            "success": True,
            "ticker": ticker,
            "market": market,
            "provider": historical_data.get("provider"),
            "current_price": round(close_now, 2),
            "series": series,
            "high_24h": round(float(latest["high"]), 2) if latest.get("high") is not None else None,
            "low_24h": round(float(latest["low"]), 2) if latest.get("low") is not None else None,
            "volume_24h": round(float(latest["volume"]), 2) if latest.get("volume") is not None else None,
            "change_24h": round(change_24h, 2),
            "change_24h_percent": round(change_24h_percent, 2),
            "change_period": round(change_period, 2),
            "change_period_percent": round(change_period_percent, 2),
            "period_days": days,
            "indicators": {
                "sma": self._calculate_sma(closes, period=min(20, len(closes))),
                "ema": self._calculate_ema(closes, period=min(12, len(closes))),
                "macd": macd_data.get("macd") if macd_data else None,
                "rsi": self._calculate_rsi(closes, period=min(14, max(len(closes) - 1, 1))),
            },
            "data_points": len(data_points),
        }

    async def _fetch_market_list_from_polygon(self, market: str, limit: int) -> Dict[str, Any]:
        client = self._get_polygon_client()
        if not client:
            return {
                "success": False,
                "market": market,
                "count": 0,
                "data": [],
                "error": self._polygon_error or "Polygon client unavailable",
            }

        api_market = market
        if not self.using_mock_data:
            api_market = {"stock": "stocks", "crypto": "crypto", "forex": "fx"}.get(self._normalize_market(market), market)
        result = await client.get_comprehensive_market_data(api_market, limit=limit)
        if result.get("success"):
            result["market"] = market
        return result

    async def get_stock_previous_close(self, ticker: str) -> Optional[Dict[str, Any]]:
        client = self._get_polygon_client()
        if not client:
            return None
        try:
            return await client.get_previous_close(ticker)
        except Exception as exc:  # pragma: no cover
            logger.warning("Stock previous-close fetch failed for %s: %s", ticker, exc)
            return None

    async def get_grouped_daily_stocks(self, trading_date: str) -> List[Dict[str, Any]]:
        client = self._get_polygon_client()
        if not client:
            return []
        try:
            return await client.get_grouped_daily_stocks(trading_date)
        except Exception as exc:  # pragma: no cover
            logger.warning("Grouped daily stock fetch failed for %s: %s", trading_date, exc)
            return []

    async def _fetch_market_list_from_twelvedata(self, limit: int) -> Dict[str, Any]:
        client = self._get_twelvedata_client()
        if not client:
            return {
                "success": False,
                "market": "futures",
                "count": 0,
                "data": [],
                "error": self._twelvedata_error or "TwelveData client unavailable",
            }

        futures_data_path = self.mock_data_dir / "mock_list_futures.json"
        with futures_data_path.open("r", encoding="utf-8") as handle:
            futures_data = json.load(handle)
        futures_list = (futures_data.get("futures") or [])[:limit]
        items = await client.process_futures_list(futures_list)
        return {
            "success": True,
            "market": "futures",
            "count": len(items),
            "data": items,
        }

    async def _fetch_current_crypto_prices_from_fmp(self, limit: int) -> Dict[str, Any]:
        assets = self._load_active_crypto_quote_assets(limit)
        if not assets:
            return {
                "success": False,
                "provider": "fmp",
                "exchange": "FMP",
                "message": "No active crypto assets are mapped to FMP",
                "data": [],
            }

        client = self._get_fmp_client()
        if not client:
            return {
                "success": False,
                "provider": "fmp",
                "exchange": "FMP",
                "message": self._fmp_error or "FMP client unavailable",
                "data": [],
            }

        provider_symbols = [row["provider_symbol"] for row in assets if row.get("provider_symbol")]
        quotes = await client.get_quotes(provider_symbols, asset_category="crypto")
        quotes_by_symbol = {str(row.get("symbol") or "").upper(): row for row in quotes if isinstance(row, dict)}

        data = []
        for asset_row in assets:
            quote_row = quotes_by_symbol.get(str(asset_row.get("provider_symbol") or "").upper())
            if not quote_row:
                continue
            data.append(self._build_legacy_current_price_item(asset_row, quote_row))

        if data:
            return {
                "success": True,
                "provider": "fmp",
                "exchange": "FMP",
                "data": data,
            }

        return {
            "success": False,
            "provider": "fmp",
            "exchange": "FMP",
            "message": "FMP returned no crypto quotes for the active asset set",
            "data": [],
        }

    async def get_current_prices(
        self,
        *,
        exchange: str = "Binance",
        limit: int = 50,
        db_loader: Optional[Callable[..., Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        if db_loader is not None:
            try:
                result = await asyncio.to_thread(db_loader, exchange=exchange)
            except Exception as exc:
                result = {
                    "success": False,
                    "message": str(exc),
                    "data": [],
                }

            if result and result.get("success") and result.get("data"):
                result.setdefault("provider", "db_snapshot")
                result.setdefault("exchange", exchange)
                return result

        fmp_result = await self._fetch_current_crypto_prices_from_fmp(limit)
        if fmp_result.get("success"):
            return fmp_result

        fallback_result = await self.get_comprehensive_market_data("crypto", limit=limit)
        if fallback_result.get("success"):
            return {
                "success": True,
                "provider": fallback_result.get("provider"),
                "exchange": exchange,
                "data": [self._build_legacy_item_from_top_list(row) for row in (fallback_result.get("data") or [])],
            }

        return {
            "success": False,
            "provider": fallback_result.get("provider") or fmp_result.get("provider"),
            "exchange": exchange,
            "message": fallback_result.get("error") or fmp_result.get("message") or "No current price data found",
            "data": [],
        }

    async def get_price_response_series(
        self,
        *,
        ticker: str,
        market: str,
        start_time: datetime,
        end_time: datetime,
        interval: str = "1h",
    ) -> Dict[str, Any]:
        normalized_market = self._normalize_market(market)

        if normalized_market in {"stock", "crypto", "forex"}:
            timespan = "hour" if interval in {"1h", "hour"} else interval
            return await self.get_unified_historical_data(
                ticker=ticker,
                start_date=start_time.strftime("%Y-%m-%d"),
                end_date=end_time.strftime("%Y-%m-%d"),
                market=market,
                timespan=timespan,
                provider_order=["polygon"],
            )

        if normalized_market == "futures":
            client = self._get_twelvedata_client()
            if not client:
                return {
                    "success": False,
                    "ticker": ticker,
                    "market": market,
                    "provider": "twelvedata",
                    "error": self._twelvedata_error or "TwelveData client unavailable",
                    "data": [],
                }

            result = await client.get_time_series(
                symbol=ticker,
                interval=interval,
                start_date=start_time.strftime("%Y-%m-%d %H:%M:%S"),
                end_date=end_time.strftime("%Y-%m-%d %H:%M:%S"),
            )
            values = result.get("values") or []
            series = []
            for point in values:
                dt_value = point.get("datetime")
                close = _safe_float(point.get("close"))
                if not dt_value or close is None:
                    continue
                try:
                    timestamp = int(
                        datetime.fromisoformat(str(dt_value).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp() * 1000
                    )
                except Exception:
                    continue
                series.append({"timestamp": timestamp, "close": close})
            series.sort(key=lambda item: item["timestamp"])
            if series:
                return {
                    "success": True,
                    "ticker": ticker,
                    "market": market,
                    "provider": "twelvedata",
                    "count": len(series),
                    "data": series,
                }
            return {
                "success": False,
                "ticker": ticker,
                "market": market,
                "provider": "twelvedata",
                "error": result.get("message") or "No futures intraday data available",
                "data": [],
            }

        return self._error_response(ticker, market, f"Unsupported market for price-response series: {market}")

    async def get_comprehensive_market_data(
        self,
        market: str,
        *,
        limit: int = 50,
        stock_loader: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        normalized_market = self._normalize_market(market)

        if normalized_market == "stock" and not self.using_mock_data and stock_loader is not None:
            result = await asyncio.to_thread(stock_loader)
            if isinstance(result, dict):
                result.setdefault("provider", "db_snapshot")
                result["market"] = market
            return result

        ordered_providers = self._select_provider_order("market_list", normalized_market)
        last_error = "No provider is configured for this market"

        for provider in ordered_providers:
            if provider == "polygon":
                result = await self._fetch_market_list_from_polygon(market, limit)
            elif provider == "twelvedata":
                result = await self._fetch_market_list_from_twelvedata(limit)
            else:
                continue

            if result.get("success"):
                result["provider"] = provider
                result["market"] = market
                return result

            last_error = result.get("error") or last_error

        return {
            "success": False,
            "market": market,
            "count": 0,
            "data": [],
            "error": last_error,
        }


def get_market_data_service(*, using_mock_data: Optional[bool] = None) -> MarketDataProviderService:
    global _MARKET_DATA_SERVICE_SINGLETON
    if _MARKET_DATA_SERVICE_SINGLETON is None:
        _MARKET_DATA_SERVICE_SINGLETON = MarketDataProviderService(using_mock_data=using_mock_data)
    return _MARKET_DATA_SERVICE_SINGLETON
