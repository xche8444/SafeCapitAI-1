import os
import re
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv

from database.scripts.asset_provider_symbols import default_fmp_provider_symbol, resolve_provider_symbol


load_dotenv()


_SUPPORTED_ASSET_CATEGORIES = {"stock", "crypto", "forex", "futures", "market"}


class FmpClient:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key or os.getenv("FMP_API_KEY")
        self.base_url = (base_url or os.getenv("FMP_BASE_URL") or "https://financialmodelingprep.com/stable").rstrip("/")

        if not self.api_key:
            raise ValueError("FMP API key is required. Set FMP_API_KEY in the environment or pass api_key explicitly.")

    def _normalize_asset_category(self, asset_category: Optional[str]) -> str:
        normalized = (asset_category or "stock").strip().lower()
        if normalized not in _SUPPORTED_ASSET_CATEGORIES:
            raise ValueError(f"Unsupported FMP asset category: {asset_category}")
        return normalized

    def _quote_endpoint(self, asset_category: str, *, batch: bool) -> str:
        category = self._normalize_asset_category(asset_category)
        if batch:
            return {
                "stock": "batch-quote",
                "crypto": "batch-crypto-quotes",
                "forex": "batch-forex-quotes",
                "futures": "batch-commodity-quotes",
                "market": "batch-index-quotes",
            }[category]
        return {
            "stock": "quote",
            "crypto": "quote-short",
            "forex": "quote-short",
            "futures": "quote-short",
            "market": "quote-short",
        }[category]

    async def _get_json(self, path: str, *, params: Optional[Dict[str, Any]] = None, timeout: int = 30) -> Any:
        query = dict(params or {})
        query["apikey"] = self.api_key
        url = f"{self.base_url}/{path.lstrip('/')}"

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, params=query)
            response.raise_for_status()
            return response.json()

    @staticmethod
    def _normalize_provider_symbol(value: Optional[str]) -> str:
        raw = str(value or "").strip().upper()
        if not raw:
            return ""
        return re.sub(r"[^A-Z0-9^.\-]", "", raw)

    def _filter_quotes(self, payload: Any, symbols: List[str]) -> List[Dict[str, Any]]:
        records = payload if isinstance(payload, list) else [payload]
        requested = {self._normalize_provider_symbol(symbol) for symbol in symbols if symbol}
        if not requested:
            return [record for record in records if isinstance(record, dict)]

        matches: List[Dict[str, Any]] = []
        for record in records:
            if not isinstance(record, dict):
                continue
            record_symbol = self._normalize_provider_symbol(record.get("symbol"))
            if record_symbol in requested:
                matches.append(record)
        return matches

    def resolve_symbol(
        self,
        canonical_symbol: str,
        *,
        asset_category: str,
        provider_symbol: Optional[str] = None,
    ) -> str:
        if provider_symbol:
            return provider_symbol

        resolved = resolve_provider_symbol(canonical_symbol, asset_category=asset_category, provider="fmp")
        if resolved:
            return resolved
        return default_fmp_provider_symbol(canonical_symbol, asset_category=asset_category)

    async def get_quote(
        self,
        canonical_symbol: str,
        *,
        asset_category: str = "stock",
        provider_symbol: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        category = self._normalize_asset_category(asset_category)
        symbol = self.resolve_symbol(canonical_symbol, asset_category=category, provider_symbol=provider_symbol)

        if category == "stock":
            payload = await self._get_json(self._quote_endpoint(category, batch=False), params={"symbol": symbol})
            quotes = self._filter_quotes(payload, [symbol])
            return quotes[0] if quotes else None

        quotes = await self.get_quotes([symbol], asset_category=category)
        return quotes[0] if quotes else None

    async def get_quotes(self, symbols: List[str], *, asset_category: str = "stock") -> List[Dict[str, Any]]:
        category = self._normalize_asset_category(asset_category)
        if not symbols:
            return []

        resolved_symbols = [
            self.resolve_symbol(symbol, asset_category=category)
            for symbol in symbols
        ]
        endpoint = self._quote_endpoint(category, batch=True)
        params: Dict[str, Any] = {}
        if category == "stock":
            params["symbols"] = ",".join(resolved_symbols)
        payload = await self._get_json(endpoint, params=params)
        return self._filter_quotes(payload, resolved_symbols)

    async def get_historical_eod(
        self,
        canonical_symbol: str,
        *,
        asset_category: str = "stock",
        provider_symbol: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        full: bool = True,
    ) -> List[Dict[str, Any]]:
        category = self._normalize_asset_category(asset_category)
        symbol = self.resolve_symbol(canonical_symbol, asset_category=category, provider_symbol=provider_symbol)
        path = "historical-price-eod/full" if full else "historical-price-eod/light"
        params: Dict[str, Any] = {"symbol": symbol}
        if start_date:
            params["from"] = start_date
        if end_date:
            params["to"] = end_date
        payload = await self._get_json(path, params=params)
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            if isinstance(payload.get("historical"), list):
                return payload["historical"]
            if all(key in payload for key in ("date", "close")):
                return [payload]
        return []

    async def search_name(self, query: str, *, limit: int = 10) -> List[Dict[str, Any]]:
        payload = await self._get_json("search-name", params={"query": query, "limit": limit})
        if isinstance(payload, list):
            return [record for record in payload if isinstance(record, dict)]
        return []

    async def list_commodities(self) -> List[Dict[str, Any]]:
        payload = await self._get_json("commodities-list")
        if isinstance(payload, list):
            return [record for record in payload if isinstance(record, dict)]
        return []
