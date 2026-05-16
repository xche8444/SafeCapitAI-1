from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Optional

from application.clients.fmp_client import FmpClient
from application.services.messages.assets import CanonicalAsset, is_curated_asset_query, normalize_asset_query


logger = logging.getLogger(__name__)

_CORPORATE_SUFFIX_PATTERN = re.compile(
    r"(?:,?\s+\b(?:incorporated|inc|corp|corporation|company|co|holdings?|class a|class b|plc|limited|ltd)\b\.?)+$",
    re.IGNORECASE,
)


def _normalize_text(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def _normalize_key(value: Optional[str]) -> str:
    return re.sub(r"[^A-Z0-9]+", "", _normalize_text(value).upper())


def _strip_corporate_suffixes(value: Optional[str]) -> str:
    cleaned = _normalize_text(value)
    while cleaned:
        updated = _CORPORATE_SUFFIX_PATTERN.sub("", cleaned).strip(" ,.-")
        if updated == cleaned:
            return cleaned
        cleaned = updated
    return cleaned


def _run_async(coro):
    try:
        return asyncio.run(coro)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


class MessageAssetResolver:
    def __init__(self, fmp_client: Optional[FmpClient] = None) -> None:
        self._fmp_client = fmp_client
        self._fmp_error: Optional[str] = None

    def _get_fmp_client(self) -> Optional[FmpClient]:
        if self._fmp_client is not None or self._fmp_error:
            return self._fmp_client
        try:
            self._fmp_client = FmpClient()
        except Exception as exc:
            self._fmp_error = str(exc)
            logger.debug("Message asset resolver could not initialize FMP client: %s", exc)
        return self._fmp_client

    def _search_queries(self, asset: Optional[str], display_name: Optional[str], asset_type: str) -> list[str]:
        base_query = _normalize_text(display_name or asset)
        if not base_query:
            return []

        queries = [base_query]
        stripped = _strip_corporate_suffixes(base_query)
        if stripped and stripped.lower() != base_query.lower():
            queries.append(stripped)

        if asset_type == "crypto" and "crypto" not in base_query.lower():
            queries.append(f"{base_query} crypto")

        seen: set[str] = set()
        ordered: list[str] = []
        for query in queries:
            normalized = query.lower()
            if normalized in seen:
                continue
            seen.add(normalized)
            ordered.append(query)
        return ordered

    def _candidate_asset_type(self, record: dict[str, Any], fallback_type: str) -> str:
        raw_type = _normalize_text(record.get("type") or record.get("instrumentType")).lower()
        exchange = _normalize_text(
            record.get("exchangeShortName") or record.get("exchange") or record.get("stockExchange")
        ).lower()
        symbol = _normalize_key(record.get("symbol"))

        if "crypto" in raw_type or "crypto" in exchange or exchange in {"ccc", "cc"}:
            return "crypto"
        if "forex" in raw_type or "currency" in raw_type or "/" in str(record.get("symbol") or ""):
            return "forex"
        if "commodity" in raw_type or "future" in raw_type:
            return "futures"
        if "index" in raw_type:
            return "market"
        if fallback_type in {"crypto", "forex", "futures", "market"}:
            return fallback_type
        if symbol.endswith(("USD", "USDT", "USDC")) and len(symbol) > 4:
            return "crypto"
        return "stock"

    def _pick_best_candidate(
        self,
        *,
        asset: Optional[str],
        display_name: Optional[str],
        asset_type: str,
        candidates: list[dict[str, Any]],
    ) -> Optional[dict[str, Any]]:
        raw_query = _normalize_text(display_name or asset)
        query_key = _normalize_key(asset)
        display_key = _normalize_key(display_name)
        raw_key = _normalize_key(raw_query)
        stripped_key = _normalize_key(_strip_corporate_suffixes(raw_query))
        query_words = set(re.findall(r"[a-z0-9]+", raw_query.lower()))

        best_candidate: Optional[dict[str, Any]] = None
        best_score = 0.0
        for candidate in candidates:
            symbol = _normalize_key(candidate.get("symbol"))
            name = _normalize_text(candidate.get("name") or candidate.get("companyName"))
            name_key = _normalize_key(name)
            if not symbol:
                continue

            candidate_type = self._candidate_asset_type(candidate, asset_type)
            if asset_type in {"stock", "crypto", "forex", "futures", "market"} and candidate_type != asset_type:
                continue

            score = 0.0
            if query_key and symbol == query_key:
                score += 12.0
            if display_key and symbol == display_key:
                score += 10.0
            if raw_key and symbol == raw_key:
                score += 10.0
            if raw_key and name_key == raw_key:
                score += 10.0
            if display_key and name_key == display_key:
                score += 9.0
            if stripped_key and name_key == stripped_key:
                score += 8.0
            if raw_key and raw_key in name_key:
                score += 5.0
            if stripped_key and stripped_key in name_key:
                score += 4.0

            candidate_words = set(re.findall(r"[a-z0-9]+", name.lower()))
            if query_words and candidate_words:
                score += min(3.0, 0.8 * len(query_words & candidate_words))

            if candidate_type == asset_type:
                score += 2.0
            if candidate.get("exchangeShortName") or candidate.get("stockExchange"):
                score += 0.5

            if score > best_score:
                best_score = score
                best_candidate = {
                    **candidate,
                    "_resolved_asset_type": candidate_type,
                }

        if best_score < 6.0:
            return None
        return best_candidate

    def resolve(
        self,
        *,
        asset: Optional[str],
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
    ) -> CanonicalAsset:
        canonical = normalize_asset_query(asset, asset_type=asset_type, display_name=display_name)
        if is_curated_asset_query(asset, display_name):
            return canonical

        if canonical.asset_type in {"forex", "futures", "market"}:
            return canonical

        client = self._get_fmp_client()
        if client is None:
            return canonical

        search_results: list[dict[str, Any]] = []
        seen_symbols: set[str] = set()
        for query in self._search_queries(asset, display_name, canonical.asset_type):
            try:
                records = _run_async(client.search_name(query, limit=8))
            except Exception as exc:
                logger.debug("Message asset resolver search failed for '%s': %s", query, exc)
                continue
            for record in records or []:
                symbol = _normalize_key(record.get("symbol"))
                if not symbol or symbol in seen_symbols:
                    continue
                seen_symbols.add(symbol)
                search_results.append(record)

        best_candidate = self._pick_best_candidate(
            asset=asset,
            display_name=display_name,
            asset_type=canonical.asset_type,
            candidates=search_results,
        )
        if not best_candidate:
            return canonical

        resolved_symbol = _normalize_text(best_candidate.get("symbol"))
        resolved_name = _normalize_text(best_candidate.get("name") or best_candidate.get("companyName")) or display_name
        resolved_type = best_candidate.get("_resolved_asset_type") or canonical.asset_type
        return normalize_asset_query(resolved_symbol, asset_type=resolved_type, display_name=resolved_name)
