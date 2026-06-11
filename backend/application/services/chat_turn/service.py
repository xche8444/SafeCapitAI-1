"""ChatTurnService — orchestrates one chat turn.

quota -> resolve (asset/macro/disambiguation/clarify) -> evidence fan-out
      -> conclusion (Tier 0/1) -> follow-ups + deep-link actions.

All upstream access goes through ChatTurnDeps (injected async callables), so
this module imports none of the heavy app stack and is fully unit-testable.

Response contract (kind: answer):
{
  "success": true, "turn_id": "...", "kind": "answer",
  "intent": {"type", "topics", "confidence"},
  "asset": {"symbol","name","market"} | null,
  "conclusion": {"mode": "template"|"llm", "headline", "body_markdown", "model", "generated_at"},
  "evidence": [EvidenceBlock.to_dict(), ...],
  "choices": [],                # populated when kind == "disambiguation"
  "follow_ups": ["...", ...],
  "actions": [{"label","route"}, ...],
  "quota": {"authenticated": bool, "remaining": int|null, "limit": int|null, "reset_at": iso|null}
}
Other kinds: disambiguation | clarify | limit_reached (HTTP always 200).
"""

import uuid
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional

from . import assets as asset_resolver
from . import intent as intent_classifier
from . import semantic
from .conclusion import LlmFn, compose
from .evidence import gather_evidence, plan_sources
from .quota import AnonQuota
from .schemas import ChatTurnRequest

Fetcher = Callable[[], Awaitable[Optional[Dict[str, Any]]]]


@dataclass
class ChatTurnDeps:
    """Injected upstream access. Each is an async callable."""

    # (ticker, market) -> technical indicators payload
    fetch_price: Callable[[str, str], Awaitable[Dict[str, Any]]]
    # (asset, asset_type) -> message-intelligence summaries
    fetch_news_summary: Callable[[str, str], Awaitable[Dict[str, Any]]]
    fetch_social_summary: Callable[[str, str], Awaitable[Dict[str, Any]]]
    fetch_government_summary: Callable[[str, str], Awaitable[Dict[str, Any]]]
    # () -> whale / market-shake payloads
    fetch_whale: Callable[[], Awaitable[Dict[str, Any]]]
    fetch_shake_summary: Callable[[], Awaitable[Dict[str, Any]]]
    # (query, market_hint, limit) -> asset registry search
    search_assets: Callable[[str, Optional[str], int], Awaitable[Dict[str, Any]]]
    # evidence payload -> {"headline","body","model"} (Tier-1; optional)
    llm_conclusion: Optional[LlmFn] = None
    # (openai-style messages) -> assistant content str (Tier-2 semantic parse; optional)
    semantic_parse: Optional[semantic.LlmChat] = None


_FOLLOW_UPS_BY_MARKET = {
    "crypto": [
        "How is {name} social sentiment trending?",
        "Show recent whale activity",
        "What news is driving {name} today?",
    ],
    "stock": [
        "What does the news say about {name}?",
        "How are people talking about {name} on social media?",
        "Show {name} technical indicators",
    ],
    "forex": [
        "Which central-bank decisions affect {name}?",
        "Show {name} price history",
        "What's the macro picture for {name}?",
    ],
    "futures": [
        "What macro news affects {name}?",
        "Show {name} price trend",
        "Is volatility elevated for {name}?",
    ],
}
_MACRO_FOLLOW_UPS = [
    "Which countries look most fragile right now?",
    "What are the biggest market-shake events this month?",
    "How is overall news sentiment today?",
]
_CLARIFY_SUGGESTIONS = [
    "How is Bitcoin doing today?",
    "Why did AAPL move this week?",
    "What's the macro picture for EUR/USD?",
]


def _module_routes(asset: Optional[Dict[str, str]]) -> Dict[str, str]:
    if not asset:
        return {
            "news": "/message-intel?focus=news",
            "social": "/message-intel?focus=social",
            "government": "/government",
            "shake": "/analysis/market-shake",
        }
    symbol = asset.get("symbol", "")
    market = asset.get("market", "stock")
    ticker_q = symbol.replace("/", "")
    return {
        "price": f"/analysis/ticker?ticker={ticker_q}&market={market}",
        "news": f"/message-intel?asset={ticker_q}&focus=news",
        "social": f"/message-intel?asset={ticker_q}&focus=social",
        "government": f"/message-intel?asset={ticker_q}&focus=government",
        "whale": "/dashboard",
        "shake": "/analysis/market-shake",
    }


def _actions(asset: Optional[Dict[str, str]], sources: List[str]) -> List[Dict[str, str]]:
    routes = _module_routes(asset)
    labels = {
        "price": "Open full analysis",
        "news": "Open News Intelligence",
        "social": "Open Social Intelligence",
        "government": "Open Government Macro",
        "shake": "Open Market Shake",
    }
    actions = []
    for source_id in sources:
        if source_id in routes and source_id in labels:
            actions.append({"label": labels[source_id], "route": routes[source_id]})
    return actions[:3]


def _follow_ups(asset: Optional[Dict[str, str]], intent: Dict[str, Any]) -> List[str]:
    if not asset:
        return list(_MACRO_FOLLOW_UPS)
    name = asset.get("name") or asset.get("symbol") or "this asset"
    templates = _FOLLOW_UPS_BY_MARKET.get(asset.get("market", "stock"), _FOLLOW_UPS_BY_MARKET["stock"])
    return [t.format(name=name) for t in templates]


class ChatTurnService:
    def __init__(self, deps: ChatTurnDeps, quota: Optional[AnonQuota] = None):
        self._deps = deps
        self._quota = quota or AnonQuota()

    def _quota_payload(self, authenticated: bool, anon_id: Optional[str]) -> Dict[str, Any]:
        if authenticated:
            return {"authenticated": True, "remaining": None, "limit": None, "reset_at": None}
        remaining, reset_at = self._quota.peek(anon_id or "unknown")
        return {
            "authenticated": False,
            "remaining": remaining,
            "limit": self._quota.limit,
            "reset_at": reset_at,
        }

    def _base_response(self, kind: str, intent: Dict[str, Any], quota: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": True,
            "turn_id": str(uuid.uuid4()),
            "kind": kind,
            "intent": intent,
            "asset": None,
            "conclusion": None,
            "evidence": [],
            "choices": [],
            "follow_ups": [],
            "actions": [],
            "quota": quota,
        }

    def _fetchers(self, asset: Optional[Dict[str, str]]) -> Dict[str, Fetcher]:
        deps = self._deps
        if asset:
            symbol = asset.get("symbol", "")
            market = asset.get("market", "stock")
            asset_q = symbol.replace("/", "")
            return {
                "price": lambda: deps.fetch_price(symbol, market),
                "news": lambda: deps.fetch_news_summary(asset_q, market),
                "social": lambda: deps.fetch_social_summary(asset_q, market),
                "government": lambda: deps.fetch_government_summary(asset_q, market),
                "whale": deps.fetch_whale,
                "shake": deps.fetch_shake_summary,
            }
        return {
            "news": lambda: deps.fetch_news_summary("MARKET", "market"),
            "social": lambda: deps.fetch_social_summary("MARKET", "market"),
            "government": lambda: deps.fetch_government_summary("MARKET", "market"),
            "shake": deps.fetch_shake_summary,
        }

    async def run_turn(
        self,
        request: ChatTurnRequest,
        *,
        authenticated: bool,
        anon_id: Optional[str],
    ) -> Dict[str, Any]:
        message = request.message.strip()
        intent = intent_classifier.classify(message)
        quota_payload = self._quota_payload(authenticated, anon_id)

        # ---- Free turns: noise guard + resolution (clarify/disambiguation
        # never consume the anonymous quota — only evidence turns do). ----
        if intent_classifier.is_empty_or_noise(message):
            response = self._base_response("clarify", intent, quota_payload)
            response["follow_ups"] = list(_CLARIFY_SUGGESTIONS)
            return response

        # Greetings / chit-chat → a warm conversational reply (deterministic,
        # no LLM call, multilingual), not a cold "tell me an asset" card.
        if intent_classifier.is_greeting(message):
            response = self._base_response("conversational", intent, quota_payload)
            response["conclusion"] = {
                "mode": "template",
                "headline": "",
                "body_markdown": intent_classifier.greeting_reply(message),
                "model": None,
                "generated_at": None,
            }
            response["follow_ups"] = intent_classifier.greeting_suggestions(message)
            return response

        history = request.compact_history()
        resolution = await asset_resolver.resolve(
            message,
            request.context.model_dump(),
            history,
            self._deps.search_assets,
        )

        # ---- Tier-2 semantic escalation (cost-aware: only when the cheap path
        # fails, or a multi-asset comparison is detected). Handles compound,
        # comparison and conversational queries the keyword router can't. ----
        if self._should_escalate(message, resolution):
            sem = await semantic.parse_semantic(message, history, self._deps.semantic_parse)
            if sem:
                resolution, intent, conversational = self._apply_semantic(sem, intent)
                if conversational is not None:
                    response = self._base_response("conversational", intent, quota_payload)
                    response["conclusion"] = {
                        "mode": "llm",
                        "headline": "",
                        "body_markdown": conversational,
                        "model": "chatgpt",
                        "generated_at": None,
                    }
                    response["follow_ups"] = list(_CLARIFY_SUGGESTIONS)
                    return response

        if resolution["kind"] == "clarify":
            response = self._base_response("clarify", intent, quota_payload)
            response["follow_ups"] = list(_CLARIFY_SUGGESTIONS)
            return response

        if resolution["kind"] == "disambiguation":
            response = self._base_response("disambiguation", intent, quota_payload)
            response["choices"] = resolution["choices"]
            return response

        # ---- Quota gate: charge only turns that produce evidence ----
        if not authenticated:
            allowed, remaining, reset_at = self._quota.check_and_increment(anon_id or "unknown")
            if not allowed:
                response = self._base_response(
                    "limit_reached",
                    intent,
                    {
                        "authenticated": False,
                        "remaining": 0,
                        "limit": self._quota.limit,
                        "reset_at": reset_at,
                    },
                )
                response["conclusion"] = {
                    "mode": "template",
                    "headline": "Free preview limit reached",
                    "body_markdown": "Sign in to keep asking — unlimited questions, full evidence cards, and saved sessions.",
                    "model": None,
                    "generated_at": None,
                }
                return response
            quota_payload = {
                "authenticated": False,
                "remaining": remaining,
                "limit": self._quota.limit,
                "reset_at": reset_at,
            }

        # ---- Comparison turn (Tier-2): fan out per asset, LLM compares ----
        if resolution["kind"] == "compare":
            return await self._compare_turn(message, intent, resolution["assets"], quota_payload)

        asset = resolution.get("asset") if resolution["kind"] == "asset" else None

        # ---- Evidence fan-out ----
        market = asset.get("market") if asset else None
        sources = plan_sources(market, intent["topics"])
        if asset and asset.get("symbol", "").upper() != "BTC" and "whale" in sources:
            sources = [s for s in sources if s != "whale"]
        blocks = await gather_evidence(sources, self._fetchers(asset), _module_routes(asset))

        # ---- Conclusion (Tier 0/1) ----
        conclusion = await compose(message, intent, asset, blocks, self._deps.llm_conclusion)

        response = self._base_response("answer", intent, quota_payload)
        response["asset"] = asset
        response["conclusion"] = conclusion
        response["evidence"] = [b.to_dict() for b in blocks]
        response["follow_ups"] = _follow_ups(asset, intent)
        response["actions"] = _actions(asset, sources)
        return response

    # ── Tier-2 helpers ────────────────────────────────────────────────────
    def _should_escalate(self, message: str, resolution: Dict[str, Any]) -> bool:
        if not (semantic.tier2_enabled() and self._deps.semantic_parse is not None):
            return False
        # Comparison: two or more distinct tickers, OR an explicit comparison
        # cue ("compare X and Y", "BTC vs ETH") — the deterministic path would
        # otherwise resolve only the first asset and fake a comparison.
        if len(asset_resolver.extract_ticker_candidates(message)) >= 2:
            return True
        if asset_resolver.has_comparison_cue(message):
            return True
        # The cheap path gave up, but the message has real content → let the
        # LLM try (conversational / company-name / compound intent).
        if resolution["kind"] == "clarify" and len(message.split()) >= 2:
            return True
        return False

    def _apply_semantic(self, sem: Dict[str, Any], intent: Dict[str, Any]):
        """Map a semantic-parse result onto (resolution, intent, conversational_reply)."""
        kind = sem["kind"]
        topics = sem.get("topics") or intent.get("topics") or ["overview"]
        if kind == "conversational" and sem.get("reply"):
            return {"kind": "clarify"}, intent, sem["reply"]
        if kind == "compare" and len(sem.get("assets") or []) >= 2:
            intent = {**intent, "type": "compare", "topics": topics}
            return {"kind": "compare", "assets": sem["assets"][:2]}, intent, None
        if kind == "asset" and sem.get("assets"):
            intent = {**intent, "topics": topics}
            return {"kind": "asset", "asset": sem["assets"][0]}, intent, None
        if kind == "macro":
            intent = {**intent, "type": "macro_overview", "topics": topics}
            return {"kind": "macro"}, intent, None
        return {"kind": "clarify"}, intent, None

    async def _compare_turn(
        self,
        message: str,
        intent: Dict[str, Any],
        assets: List[Dict[str, str]],
        quota_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        all_blocks = []
        for asset in assets:
            sources = plan_sources(asset.get("market"), ["price", "news", "social"])
            if asset.get("symbol", "").upper() != "BTC" and "whale" in sources:
                sources = [s for s in sources if s != "whale"]
            blocks = await gather_evidence(sources, self._fetchers(asset), _module_routes(asset))
            symbol = asset.get("symbol", "?")
            for block in blocks:
                # Namespace ids + labels so two assets' cards stay distinct.
                block.id = f"{symbol}:{block.id}"
                block.source = {**block.source, "label": f"{symbol} · {block.source.get('label', '')}"}
            all_blocks.extend(blocks)

        pseudo_asset = {"name": " vs ".join(a.get("symbol", "?") for a in assets), "symbol": "", "market": ""}
        conclusion = await compose(message, intent, pseudo_asset, all_blocks, self._deps.llm_conclusion)

        response = self._base_response("answer", intent, quota_payload)
        response["asset"] = None
        response["conclusion"] = conclusion
        response["evidence"] = [b.to_dict() for b in all_blocks]
        response["follow_ups"] = [
            f"How is {assets[0].get('symbol')} doing on its own?",
            f"What's the latest news on {assets[1].get('symbol')}?",
        ]
        response["actions"] = []
        return response
