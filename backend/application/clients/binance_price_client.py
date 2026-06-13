"""Binance public price client — keyless, reliable crypto OHLC + current price.

Binance's public REST API has no key requirement and is reachable from
datacenter/container egress (unlike Yahoo/Stooq which flag such IPs), so it is
the primary crypto price provider. Returns the unified shape the market-data
provider service expects.

Symbol mapping: app crypto ticker -> Binance USDT pair
    BTC / BTC-USD / BTCUSD -> BTCUSDT
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

# query host + a backup; klines is the OHLC endpoint.
_HOSTS = ("https://api.binance.com", "https://api.binance.us", "https://data-api.binance.vision")
_INTERVAL = {"day": "1d", "hour": "1h", "week": "1w", "month": "1M"}

# Stablecoins / quote currencies to strip so we land on the base asset.
_QUOTES = ("USDT", "USDC", "BUSD", "USD", "-USD", "/USD")


def to_binance_symbol(ticker: str) -> str:
    raw = str(ticker or "").strip().upper().replace("X:", "").replace("/", "").replace("-", "")
    base = raw
    for q in ("USDT", "USDC", "BUSD", "USD"):
        if base.endswith(q) and len(base) > len(q):
            base = base[: -len(q)]
            break
    # Common alias
    if base in ("XBT",):
        base = "BTC"
    return f"{base}USDT"


def _to_ms(date_str: str) -> Optional[int]:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except (TypeError, ValueError):
        return None


class BinancePriceClient:
    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout

    async def get_unified_historical_data(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        market: str = "crypto",
        timespan: str = "day",
    ) -> Dict[str, Any]:
        symbol = to_binance_symbol(ticker)
        params = {"symbol": symbol, "interval": _INTERVAL.get(timespan, "1d"), "limit": 1000}
        start_ms, end_ms = _to_ms(start_date), _to_ms(end_date)
        if start_ms:
            params["startTime"] = start_ms
        if end_ms:
            params["endTime"] = end_ms + 86_400_000

        rows = None
        last_err = "no response"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for host in _HOSTS:
                try:
                    resp = await client.get(f"{host}/api/v3/klines", params=params)
                    if resp.status_code == 200:
                        rows = resp.json()
                        break
                    last_err = f"HTTP {resp.status_code}"
                except Exception as exc:  # noqa: BLE001 — provider fallback handles this
                    last_err = str(exc)[:120]
        if rows is None:
            return {"success": False, "ticker": ticker, "market": market, "data": [],
                    "error": f"binance fetch failed for {symbol}: {last_err}"}

        data: List[Dict[str, Any]] = []
        for k in rows:
            # [openTime, open, high, low, close, volume, closeTime, ...]
            try:
                data.append({
                    "timestamp": int(k[0]),
                    "open": float(k[1]), "high": float(k[2]),
                    "low": float(k[3]), "close": float(k[4]),
                    "volume": float(k[5]), "vwap": None, "transactions": 0,
                })
            except (ValueError, IndexError, TypeError):
                continue
        if not data:
            return {"success": False, "ticker": ticker, "market": market, "data": [],
                    "error": f"binance returned empty series for {symbol}"}

        return {
            "success": True,
            "ticker": ticker,
            "market": market,
            "count": len(data),
            "data": data,
            "binance_symbol": symbol,
            "current_price": data[-1]["close"],
        }
