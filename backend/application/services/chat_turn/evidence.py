"""Evidence fan-out: run the relevant source adapters in parallel.

Every adapter is wrapped so that failures NEVER kill the turn — a failed source
ships as an EvidenceBlock with status error/timeout and the UI renders a
degraded card. Dev env var CHAT_TURN_FAIL_SOURCES=news,social force-fails
sources for testing the degradation path.
"""

import asyncio
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

ADAPTER_TIMEOUT_SECONDS = 6.0

# market -> sources relevant for the "overview" topic
_FANOUT_MATRIX = {
    "crypto": ["price", "news", "social", "whale", "shake"],
    "stock": ["price", "news", "social", "shake"],
    "forex": ["price", "government", "shake"],
    "futures": ["price", "news", "government", "shake"],
}
_MACRO_SOURCES = ["news", "social", "government", "shake"]

# topic -> sources (used when intent has specific topics instead of overview)
_TOPIC_SOURCES = {
    "price": ["price"],
    "news": ["news"],
    "social": ["social"],
    "whale": ["whale"],
    "macro": ["government"],
    "shake": ["shake"],
}

_SOURCE_TYPE = {
    "price": "price_tape",
    "news": "news_sentiment",
    "social": "social_sentiment",
    "whale": "whale_events",
    "government": "government_macro",
    "shake": "market_shake",
}

_SOURCE_META = {
    "price": {"label": "Technical Indicators", "endpoint": "/api/market-summary/technical-indicators"},
    "news": {"label": "News Sentiment (FinBERT)", "endpoint": "/api/messages/news/summary"},
    "social": {"label": "Social Sentiment", "endpoint": "/api/messages/social/summary"},
    "whale": {"label": "BTC Whale Tracker", "endpoint": "/api/whale/btc"},
    "government": {"label": "Government Macro", "endpoint": "/api/messages/government/summary"},
    "shake": {"label": "Market Shake", "endpoint": "/api/market-shake/summary"},
}


@dataclass
class EvidenceBlock:
    id: str
    type: str
    status: str  # ok | error | timeout | empty
    source: Dict[str, Any] = field(default_factory=dict)
    as_of: Optional[str] = None
    latency_ms: Optional[int] = None
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "status": self.status,
            "source": self.source,
            "as_of": self.as_of,
            "latency_ms": self.latency_ms,
            "data": self.data,
            "error": self.error,
        }


def plan_sources(market: Optional[str], topics: List[str]) -> List[str]:
    """Which sources to query for this turn."""
    if market is None:
        base = list(_MACRO_SOURCES)
    elif "overview" in topics:
        base = list(_FANOUT_MATRIX.get(market, ["price", "news", "shake"]))
    else:
        base = []
        for topic in topics:
            for source in _TOPIC_SOURCES.get(topic, []):
                if source not in base:
                    base.append(source)
        if not base:
            base = list(_FANOUT_MATRIX.get(market, ["price"]))
        # A specific question still deserves the price anchor when an asset is set.
        if market and "price" not in base:
            base.insert(0, "price")
    # whale only exists for BTC
    return base


def _forced_failures() -> set:
    raw = os.getenv("CHAT_TURN_FAIL_SOURCES", "")
    return {item.strip() for item in raw.split(",") if item.strip()}


def _cap_list(value: Any, limit: int = 5) -> Any:
    if isinstance(value, list):
        return value[:limit]
    return value


def _trim_payload(source_id: str, raw: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Card-sized subsets of upstream payloads; defensive against shape drift."""
    if not isinstance(raw, dict):
        return None
    if source_id == "price":
        data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
        keep = {}
        for key in (
            "ticker", "symbol", "market", "price", "current_price", "last_price",
            "change_24h", "change_24h_percent", "percent_change", "high_24h",
            "low_24h", "volume", "rsi", "sma", "ema", "macd", "n_day_change",
            "days", "history", "closes", "timestamps", "series",
        ):
            if key in data:
                keep[key] = _cap_list(data[key], 60)
        # indicators is nested in the market-summary payload
        if isinstance(data.get("indicators"), dict):
            keep["rsi"] = keep.get("rsi") or data["indicators"].get("rsi")
        return keep or data
    if source_id in ("news", "social", "government"):
        # Sentiment lives nested under summary.{asset_sentiment|general_*}.
        summary = raw.get("summary") if isinstance(raw.get("summary"), dict) else {}
        block_priority = {
            "news": ("asset_sentiment", "general_news_sentiment"),
            "social": ("general_social_sentiment", "asset_sentiment"),
            "government": ("asset_sentiment", "general_news_sentiment"),
        }[source_id]
        chosen = {}
        for block_name in block_priority:
            block = summary.get(block_name)
            if isinstance(block, dict) and (
                block.get("sentiment_label") or block.get("average_sentiment") is not None
            ):
                chosen = block
                break
        keep = {"coverage_status": raw.get("coverage_status")}
        if chosen:
            keep["sentiment_label"] = chosen.get("sentiment_label")
            keep["sentiment_score"] = chosen.get("average_sentiment")
            keep["article_count"] = chosen.get("article_count") or chosen.get("scored_articles")
        # Headlines for the card list (summary endpoint exposes feed_preview).
        for key in ("feed_preview", "items", "articles", "headlines", "top_items"):
            if isinstance(raw.get(key), list) and raw[key]:
                keep["items"] = _cap_list(raw[key], 4)
                break
        return keep
    if source_id == "whale":
        keep = {}
        for key in ("count", "total_value", "summary"):
            if key in raw:
                keep[key] = raw[key]
        for key in ("transactions", "items", "events"):
            if key in raw:
                keep[key] = _cap_list(raw[key], 5)
        return keep or raw
    if source_id == "shake":
        keep = {}
        for key in ("summary", "as_of", "updated_at"):
            if key in raw:
                keep[key] = raw[key]
        for key in ("assets", "events", "series"):
            if key in raw:
                keep[key] = _cap_list(raw[key], 6)
        return keep or raw
    return raw


def _is_empty(source_id: str, data: Optional[Dict[str, Any]]) -> bool:
    if not data:
        return True
    if source_id == "whale":
        events = data.get("transactions") or data.get("items") or data.get("events")
        return isinstance(events, list) and len(events) == 0
    if source_id in ("news", "social", "government"):
        has_sentiment = data.get("sentiment_label") or data.get("sentiment_score") is not None
        has_items = isinstance(data.get("items"), list) and len(data["items"]) > 0
        return not has_sentiment and not has_items
    return False


async def _run_adapter(
    source_id: str,
    fetch: Callable[[], Awaitable[Optional[Dict[str, Any]]]],
    module_route: Optional[str],
) -> EvidenceBlock:
    meta = dict(_SOURCE_META.get(source_id, {"label": source_id, "endpoint": ""}))
    if module_route:
        meta["module_route"] = module_route
    block = EvidenceBlock(id=source_id, type=_SOURCE_TYPE.get(source_id, source_id), status="error", source=meta)
    started = time.monotonic()
    try:
        if source_id in _forced_failures():
            raise RuntimeError(f"forced failure ({source_id}) via CHAT_TURN_FAIL_SOURCES")
        raw = await asyncio.wait_for(fetch(), timeout=ADAPTER_TIMEOUT_SECONDS)
        data = _trim_payload(source_id, raw)
        block.status = "empty" if _is_empty(source_id, data) else "ok"
        block.data = data
    except asyncio.TimeoutError:
        block.status = "timeout"
        block.error = f"source timed out after {ADAPTER_TIMEOUT_SECONDS:.0f}s"
    except Exception as exc:  # noqa: BLE001 — degradation by design
        block.status = "error"
        block.error = str(exc)[:300]
    block.latency_ms = int((time.monotonic() - started) * 1000)
    block.as_of = datetime.now(timezone.utc).isoformat()
    return block


async def gather_evidence(
    sources: List[str],
    fetchers: Dict[str, Callable[[], Awaitable[Optional[Dict[str, Any]]]]],
    module_routes: Optional[Dict[str, str]] = None,
) -> List[EvidenceBlock]:
    routes = module_routes or {}
    tasks = [
        _run_adapter(source_id, fetchers[source_id], routes.get(source_id))
        for source_id in sources
        if source_id in fetchers
    ]
    if not tasks:
        return []
    return list(await asyncio.gather(*tasks))
