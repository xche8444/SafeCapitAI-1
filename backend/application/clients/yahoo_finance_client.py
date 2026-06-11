"""Yahoo Finance chart client — keyless, multi-asset (stock / crypto / forex /
futures) OHLC + current price.

Uses the public v8 chart endpoint that Yahoo Finance's own web app calls. It is
unofficial (can change without notice), so it is wired as the PRIMARY provider
with the existing Polygon/FMP/TwelveData providers kept as fallback. One symbol
namespace covers everything:
    stock   AAPL          -> AAPL
    crypto  BTC           -> BTC-USD
    forex   EUR/USD       -> EURUSD=X
    futures GOLD / XAUUSD  -> GC=F   (commodity/metal/index map below)

Returns the same unified shape the market-data provider service expects:
    {success, ticker, market, count, data:[{timestamp(ms),open,high,low,close,
     volume,vwap,transactions}], current_price?}
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

# Two interchangeable hosts; we fail over query1 -> query2 on 429/5xx.
_HOSTS = (
    "https://query1.finance.yahoo.com/v8/finance/chart",
    "https://query2.finance.yahoo.com/v8/finance/chart",
)
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/123.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

# Common futures / commodity / index symbols -> Yahoo "=F" contract symbols.
_YF_FUTURES = {
    "GOLD": "GC=F", "XAU": "GC=F", "XAUUSD": "GC=F", "GC": "GC=F",
    "SILVER": "SI=F", "XAG": "SI=F", "XAGUSD": "SI=F", "SI": "SI=F",
    "OIL": "CL=F", "CRUDE": "CL=F", "WTI": "CL=F", "CL": "CL=F", "CLUSD": "CL=F",
    "BRENT": "BZ=F", "BZ": "BZ=F",
    "NATGAS": "NG=F", "NATURALGAS": "NG=F", "NG": "NG=F",
    "COPPER": "HG=F", "HG": "HG=F",
    "PLATINUM": "PL=F", "PL": "PL=F",
    "CORN": "ZC=F", "WHEAT": "ZW=F", "SOYBEAN": "ZS=F", "SOYBEANS": "ZS=F",
    "SPX": "ES=F", "SP500": "ES=F", "ES": "ES=F", "SPX500": "ES=F",
    "NASDAQ": "NQ=F", "NDX": "NQ=F", "NQ": "NQ=F", "NAS100": "NQ=F",
    "DOW": "YM=F", "DJI": "YM=F", "YM": "YM=F", "US30": "YM=F",
    "RUSSELL": "RTY=F", "RTY": "RTY=F",
}


def _compact(ticker: str) -> str:
    raw = str(ticker or "").strip().upper()
    for prefix in ("C:", "X:", "FOREX:", "CRYPTO:"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    return raw.replace(" ", "")


def to_yahoo_symbol(ticker: str, market: str) -> str:
    """Map an app (ticker, market) pair to the Yahoo Finance symbol."""
    raw = _compact(ticker)
    normalized_market = (market or "").strip().lower()

    if normalized_market == "crypto":
        base = raw.replace("-USD", "").replace("USDT", "").replace("/", "")
        if base.endswith("USD") and len(base) > 3:
            base = base[:-3]
        return f"{base or raw}-USD"

    if normalized_market in ("forex", "fx"):
        pair = raw.replace("/", "").replace("-", "")
        if pair.endswith("=X"):
            return pair
        return f"{pair}=X"

    if normalized_market in ("futures", "commodity", "commodities"):
        compact = raw.replace("/", "").replace("-", "")
        if compact in _YF_FUTURES:
            return _YF_FUTURES[compact]
        if compact.endswith("=F"):
            return compact
        # XAUUSD-style metal pairs already covered above; otherwise treat as a
        # continuous-contract root.
        return f"{compact}=F"

    # stock / index / default
    return raw


def _to_epoch(date_str: str, *, end: bool = False) -> int:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        dt = datetime.now(timezone.utc)
    epoch = int(dt.timestamp())
    return epoch + 86400 if end else epoch


class YahooFinanceClient:
    def __init__(self, timeout: float = 12.0):
        self.timeout = timeout

    async def get_unified_historical_data(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        market: str,
        timespan: str = "day",
    ) -> Dict[str, Any]:
        symbol = to_yahoo_symbol(ticker, market)
        interval = {"day": "1d", "hour": "1h", "week": "1wk", "month": "1mo"}.get(timespan, "1d")
        params = {
            "period1": _to_epoch(start_date),
            "period2": _to_epoch(end_date, end=True),
            "interval": interval,
            "includePrePost": "false",
            "events": "div,splits",
        }
        payload = None
        last_err = "no response"
        async with httpx.AsyncClient(timeout=self.timeout, headers=_HEADERS) as client:
            for attempt in range(3):
                host = _HOSTS[attempt % len(_HOSTS)]
                try:
                    resp = await client.get(f"{host}/{symbol}", params=params)
                    if resp.status_code == 429 or resp.status_code >= 500:
                        last_err = f"HTTP {resp.status_code}"
                        await asyncio.sleep(0.6 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    payload = resp.json()
                    break
                except Exception as exc:  # noqa: BLE001 — provider fallback handles this
                    last_err = str(exc)[:160]
                    await asyncio.sleep(0.4 * (attempt + 1))
        if payload is None:
            return {"success": False, "ticker": ticker, "market": market, "data": [],
                    "error": f"yahoo fetch failed for {symbol}: {last_err}"}

        chart = (payload or {}).get("chart") or {}
        if chart.get("error"):
            return {"success": False, "ticker": ticker, "market": market, "data": [],
                    "error": f"yahoo error for {symbol}: {chart['error']}"}
        results = chart.get("result") or []
        if not results:
            return {"success": False, "ticker": ticker, "market": market, "data": [],
                    "error": f"yahoo returned no result for {symbol}"}

        result = results[0]
        meta = result.get("meta") or {}
        timestamps = result.get("timestamp") or []
        quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
        opens, highs = quote.get("open") or [], quote.get("high") or []
        lows, closes = quote.get("low") or [], quote.get("close") or []
        volumes = quote.get("volume") or []

        data: List[Dict[str, Any]] = []
        for i, ts in enumerate(timestamps):
            close = closes[i] if i < len(closes) else None
            if close is None:
                continue
            data.append({
                "timestamp": int(ts) * 1000,
                "open": _f(opens[i] if i < len(opens) else None) or _f(close),
                "high": _f(highs[i] if i < len(highs) else None) or _f(close),
                "low": _f(lows[i] if i < len(lows) else None) or _f(close),
                "close": _f(close),
                "volume": _f(volumes[i] if i < len(volumes) else None) or 0.0,
                "vwap": None,
                "transactions": 0,
            })

        if not data:
            return {"success": False, "ticker": ticker, "market": market, "data": [],
                    "error": f"yahoo returned empty series for {symbol}"}

        return {
            "success": True,
            "ticker": ticker,
            "market": market,
            "count": len(data),
            "data": data,
            "yahoo_symbol": symbol,
            "current_price": _f(meta.get("regularMarketPrice")),
        }


def _f(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
