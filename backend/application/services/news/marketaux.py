from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import os
import re
import threading
import time
from typing import TYPE_CHECKING, Any, Iterable, Optional

import requests

if TYPE_CHECKING:
    from application.services.messages.assets import CanonicalAsset


logger = logging.getLogger(__name__)

_MARKETAUX_ENDPOINT = "https://api.marketaux.com/v1/news/all"
_MARKETAUX_TIMEOUT_SECONDS = max(5, int(os.getenv("MARKETAUX_TIMEOUT_SECONDS", "12")))
_MARKETAUX_SHORT_COOLDOWN_SECONDS = max(30, int(os.getenv("MARKETAUX_KEY_COOLDOWN_SECONDS", "75")))
_MARKETAUX_LONG_COOLDOWN_SECONDS = max(300, int(os.getenv("MARKETAUX_KEY_LONG_COOLDOWN_SECONDS", "21600")))
_MARKETAUX_MAX_KEYS = max(1, int(os.getenv("MARKETAUX_MAX_KEYS", "16")))
_API_KEY_INDEX_PATTERN = re.compile(r"^MARKETAUX_API_KEY_(\d+)$")
_USER_AGENT = "SafeCapitAI/1.0 (MarketAux supplemental provider)"


def _split_api_keys(value: Optional[str]) -> list[str]:
    if not value:
        return []
    parts = re.split(r"[\s,;]+", str(value).strip())
    return [part.strip() for part in parts if part.strip()]


def _dedupe_preserve_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in values:
        value = str(raw or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


def _collect_marketaux_api_keys() -> list[str]:
    keys: list[str] = []
    keys.extend(_split_api_keys(os.getenv("MARKETAUX_API_KEYS")))
    keys.extend(_split_api_keys(os.getenv("MARKETAUX_API_KEY")))

    indexed_keys: list[tuple[int, str]] = []
    for env_name, env_value in os.environ.items():
        match = _API_KEY_INDEX_PATTERN.match(env_name)
        if not match:
            continue
        for candidate in _split_api_keys(env_value):
            indexed_keys.append((int(match.group(1)), candidate))

    for _index, key in sorted(indexed_keys, key=lambda row: row[0]):
        keys.append(key)

    return _dedupe_preserve_order(keys)[:_MARKETAUX_MAX_KEYS]


def parse_marketaux_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    raw = str(value).strip()
    for candidate in (
        raw,
        raw.replace("Z", "+00:00"),
        raw.replace(".000000Z", "+00:00"),
    ):
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def _format_marketaux_datetime(value: datetime) -> str:
    utc_value = value.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    return utc_value.isoformat()


def _escape_marketaux_term(value: str) -> str:
    escaped = str(value or "").replace("\\", "\\\\").replace('"', '\\"').strip()
    return escaped


def _entity_type_for_asset(asset_type: str) -> Optional[str]:
    normalized = (asset_type or "").strip().lower()
    mapping = {
        "stock": "equity",
        "crypto": "cryptocurrency",
        "forex": "currency",
        "market": "index",
    }
    return mapping.get(normalized)


def _query_context_terms(asset_type: str) -> tuple[str, ...]:
    normalized = (asset_type or "").strip().lower()
    if normalized == "stock":
        return ("stock", "shares", "earnings", "guidance", "analyst")
    if normalized == "crypto":
        return ("crypto", "token", "blockchain", "etf", "price")
    if normalized == "forex":
        return ("forex", "fx", "currency", "central bank")
    if normalized == "futures":
        return ("commodity", "futures", "metals", "price")
    return ("markets", "equities", "wall street", "risk sentiment")


def _non_generic_terms(asset: CanonicalAsset, limit: int = 4) -> list[str]:
    generic = {
        "stock",
        "shares",
        "earnings",
        "guidance",
        "crypto",
        "token",
        "coin",
        "forex",
        "fx",
        "currency",
        "futures",
        "commodity",
        "markets",
        "market",
        "equities",
        "price",
    }
    ordered: list[str] = []
    seen_lower: set[str] = set()
    for candidate in (asset.display_name, asset.symbol, *asset.aliases, *asset.query_terms):
        cleaned = str(candidate or "").strip()
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in generic:
            continue
        if lowered in seen_lower:
            continue
        seen_lower.add(lowered)
        ordered.append(cleaned)
        if len(ordered) >= limit:
            break
    return ordered


def build_marketaux_search_query(
    assets: Iterable[CanonicalAsset],
    *,
    extra_terms: Iterable[str] = (),
) -> Optional[str]:
    asset_groups: list[str] = []
    seen_group_keys: set[str] = set()
    asset_types: list[str] = []

    for asset in assets:
        if asset is None:
            continue
        asset_types.append(asset.asset_type)
        terms = _non_generic_terms(asset, limit=4)
        if not terms:
            continue
        group = " | ".join(f'"{_escape_marketaux_term(term)}"' for term in terms)
        if not group:
            continue
        group_key = group.lower()
        if group_key in seen_group_keys:
            continue
        seen_group_keys.add(group_key)
        asset_groups.append(f"({group})")

    extra_group_terms = _dedupe_preserve_order([str(term or "").strip() for term in extra_terms if str(term or "").strip()])
    if extra_group_terms:
        joined = " | ".join(f'"{_escape_marketaux_term(term)}"' for term in extra_group_terms[:4])
        if joined:
            asset_groups.append(f"({joined})")

    if not asset_groups:
        return None

    context: list[str] = []
    for asset_type in asset_types:
        for term in _query_context_terms(asset_type):
            if term not in context:
                context.append(term)

    if not context:
        return " | ".join(asset_groups)

    context_expr = " | ".join(context[:5])
    return f"({' | '.join(asset_groups)}) + ({context_expr})"


@dataclass
class MarketAuxFetchResult:
    success: bool
    items: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    key_slot: Optional[int] = None


class MarketAuxClient:
    def __init__(self) -> None:
        self._api_keys = _collect_marketaux_api_keys()
        self._cursor = 0
        self._cooldowns: dict[int, float] = {}
        self._lock = threading.Lock()

    @property
    def configured_key_count(self) -> int:
        return len(self._api_keys)

    def is_enabled(self) -> bool:
        return bool(self._api_keys)

    def _ordered_indices(self) -> list[int]:
        if not self._api_keys:
            return []
        with self._lock:
            cursor = self._cursor % len(self._api_keys)
            cooldowns = dict(self._cooldowns)

        ordered = list(range(cursor, len(self._api_keys))) + list(range(0, cursor))
        now = time.time()
        ready = [index for index in ordered if cooldowns.get(index, 0.0) <= now]
        return ready or ordered

    def _advance_cursor(self, index: int) -> None:
        if not self._api_keys:
            return
        with self._lock:
            self._cursor = (index + 1) % len(self._api_keys)

    def _set_cooldown(self, index: int, seconds: int) -> None:
        if seconds <= 0:
            return
        with self._lock:
            self._cooldowns[index] = max(time.time(), self._cooldowns.get(index, 0.0)) + seconds

    @staticmethod
    def _retry_after_seconds(response: requests.Response) -> int:
        raw = response.headers.get("Retry-After")
        if raw and str(raw).isdigit():
            return max(5, int(raw))
        return _MARKETAUX_SHORT_COOLDOWN_SECONDS

    @staticmethod
    def _extract_error_message(payload: Any, fallback: str) -> str:
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                message = error.get("message") or error.get("code")
                if message:
                    return str(message)
            for key in ("message", "detail", "error"):
                value = payload.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        return fallback

    @staticmethod
    def _is_retryable(status_code: int, payload: Any, message: str) -> bool:
        if status_code in {429, 500, 502, 503, 504}:
            return True
        payload_error = None
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                payload_error = str(error.get("code") or "").strip().lower()
        normalized_message = str(message or "").lower()
        return (
            payload_error == "rate_limit_reached"
            or "rate limit" in normalized_message
            or "quota" in normalized_message
            or "invalid api token" in normalized_message
            or "invalid token" in normalized_message
        )

    @staticmethod
    def _long_cooldown_required(message: str) -> bool:
        normalized = str(message or "").lower()
        return (
            "quota" in normalized
            or "plan" in normalized
            or "billing" in normalized
            or "invalid api token" in normalized
            or "invalid token" in normalized
        )

    def request(self, params: dict[str, Any]) -> MarketAuxFetchResult:
        if not self._api_keys:
            return MarketAuxFetchResult(success=False, errors=["MARKETAUX API keys are not configured"])

        errors: list[str] = []
        for index in self._ordered_indices():
            token = self._api_keys[index]
            request_params = {key: value for key, value in params.items() if value not in (None, "", [], ())}
            request_params["api_token"] = token
            try:
                response = requests.get(
                    _MARKETAUX_ENDPOINT,
                    params=request_params,
                    timeout=_MARKETAUX_TIMEOUT_SECONDS,
                    headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
                )
            except requests.RequestException as exc:
                self._set_cooldown(index, 15)
                errors.append(f"slot {index + 1}: {exc}")
                continue

            payload: Any
            try:
                payload = response.json()
            except ValueError:
                payload = {}

            message = self._extract_error_message(payload, f"HTTP {response.status_code}")

            if response.ok and isinstance(payload, dict) and isinstance(payload.get("data"), list):
                self._advance_cursor(index)
                remaining = response.headers.get("X-RateLimit-Remaining")
                if str(remaining).isdigit() and int(remaining) <= 0:
                    self._set_cooldown(index, self._retry_after_seconds(response))
                return MarketAuxFetchResult(
                    success=True,
                    items=payload.get("data", []),
                    meta=payload.get("meta", {}) if isinstance(payload.get("meta"), dict) else {},
                    key_slot=index + 1,
                )

            errors.append(f"slot {index + 1}: {message}")

            if not self._is_retryable(response.status_code, payload, message):
                break

            cooldown_seconds = self._retry_after_seconds(response)
            if self._long_cooldown_required(message):
                cooldown_seconds = _MARKETAUX_LONG_COOLDOWN_SECONDS
            self._set_cooldown(index, cooldown_seconds)
            self._advance_cursor(index)

        return MarketAuxFetchResult(success=False, errors=errors)

    def fetch_assets_news(
        self,
        assets: Iterable[CanonicalAsset],
        *,
        limit: int = 10,
        published_after: Optional[datetime] = None,
        published_before: Optional[datetime] = None,
        extra_search_terms: Iterable[str] = (),
    ) -> MarketAuxFetchResult:
        asset_list = [asset for asset in assets if asset is not None]
        if not asset_list:
            return MarketAuxFetchResult(success=False, errors=["No assets were provided to MarketAux"])

        params: dict[str, Any] = {
            "language": "en",
            "limit": max(1, min(int(limit), 50)),
            "page": 1,
            "group_similar": "true",
            "sort": "published_at",
            "sort_order": "desc",
        }

        search_query = build_marketaux_search_query(asset_list, extra_terms=extra_search_terms)
        if search_query:
            params["search"] = search_query

        symbols: list[str] = []
        entity_types: list[str] = []
        for asset in asset_list:
            if asset.asset_type in {"stock", "forex"} and asset.symbol:
                if asset.symbol not in symbols:
                    symbols.append(asset.symbol)
            entity_type = _entity_type_for_asset(asset.asset_type)
            if entity_type and entity_type not in entity_types:
                entity_types.append(entity_type)

        if symbols:
            params["symbols"] = ",".join(symbols[:8])
            params["filter_entities"] = "true"
            params["must_have_entities"] = "true"
        elif entity_types:
            params["must_have_entities"] = "true"
        else:
            params["must_have_entities"] = "false"

        if entity_types:
            params["entity_types"] = ",".join(entity_types)

        if published_after is not None:
            params["published_after"] = _format_marketaux_datetime(published_after)
        if published_before is not None:
            params["published_before"] = _format_marketaux_datetime(published_before)

        return self.request(params)
