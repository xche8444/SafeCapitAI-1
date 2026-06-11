"""Tier-2 semantic parsing — an LLM understands the compound / comparison /
conversational queries the deterministic resolver can't.

Escalation-only by design (cost-aware): the orchestrator calls this ONLY when
the cheap keyword/ticker path fails (clarify) or a multi-asset comparison is
detected. Simple questions like "how is bitcoin" never reach here.

Returns a normalized dict or None (None → caller keeps the deterministic
result). Any LLM/parse failure degrades silently to the deterministic path.
"""

import json
import os
import re
from typing import Any, Awaitable, Callable, List, Optional

# (openai-style messages) -> assistant content string (or None)
LlmChat = Callable[[List[dict]], Awaitable[Optional[str]]]

_VALID_KINDS = {"asset", "compare", "conversational", "macro", "clarify"}
_VALID_MARKETS = {"crypto", "stock", "forex", "futures"}


def tier2_enabled() -> bool:
    return os.getenv("CHAT_TIER2_PARSE", "false").strip().lower() in {"1", "true", "yes", "on"}


_SYSTEM_PROMPT = (
    "You are the query router for a financial copilot. Read the user's message "
    "(and recent conversation) and output STRICT JSON ONLY — no prose, no code fences:\n"
    '{"kind":"asset|compare|conversational|macro|clarify",'
    '"assets":[{"symbol":"BTC","market":"crypto|stock|forex|futures","name":"Bitcoin"}],'
    '"topics":["price","news","social","whale","macro","shake"],'
    '"reply":""}\n'
    "Rules:\n"
    "- asset: ONE specific tradable asset. Resolve names to tickers "
    "(Apple->AAPL stock, Bitcoin->BTC crypto, gold->XAU/USD futures, euro dollar->EUR/USD forex). "
    "Put it as assets[0].\n"
    "- IMPORTANT: if the message names a specific asset, ALWAYS use kind='asset' "
    "(or 'compare' for 2+), even for risk / 'should I buy' / opinion / outlook "
    "questions. Only use 'macro' when NO specific asset is named. For a risk or "
    "'how is X' question about one asset, set topics=[] (show everything).\n"
    "- compare: user wants to compare 2+ assets (e.g. 'compare my tech holdings', 'BTC vs ETH'). "
    "List each in assets.\n"
    "- conversational: greetings, 'what can you do', chit-chat, meta questions. Put a short, "
    "helpful reply (<=2 sentences) in reply that steers them to ask about an asset or the market. assets=[].\n"
    "- macro: about the overall economy/market with no specific asset.\n"
    "- clarify: genuinely unclear. assets=[].\n"
    "- topics: which data matters; [] means everything.\n"
    "Output JSON only."
)


def _extract_json(text: Optional[str]) -> Optional[dict]:
    if not text:
        return None
    cleaned = text.strip()
    # Strip ``` / ```json fences if present.
    cleaned = re.sub(r"```(?:json)?", "", cleaned).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except (json.JSONDecodeError, ValueError):
        return None


def _normalize_assets(raw: Any) -> List[dict]:
    assets: List[dict] = []
    seen = set()
    for item in (raw or [])[:3]:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        market = str(item.get("market") or "stock").strip().lower()
        if market not in _VALID_MARKETS:
            market = "stock"
        if symbol in seen:
            continue
        seen.add(symbol)
        assets.append({"symbol": symbol, "market": market, "name": item.get("name") or symbol})
    return assets


async def parse_semantic(
    message: str,
    history: List[dict],
    llm_chat: LlmChat,
) -> Optional[dict]:
    convo: List[dict] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    for item in (history or [])[-4:]:
        role = "user" if item.get("role") == "user" else "assistant"
        content = (item.get("content") or "")[:300]
        if content:
            convo.append({"role": role, "content": content})
    convo.append({"role": "user", "content": message})

    try:
        content = await llm_chat(convo)
    except Exception:  # noqa: BLE001 — degrade to deterministic path
        return None

    parsed = _extract_json(content)
    if not isinstance(parsed, dict):
        return None
    kind = str(parsed.get("kind") or "").strip().lower()
    if kind not in _VALID_KINDS:
        return None

    topics = [t for t in (parsed.get("topics") or []) if isinstance(t, str)]
    return {
        "kind": kind,
        "assets": _normalize_assets(parsed.get("assets")),
        "topics": topics,
        "reply": str(parsed.get("reply") or "").strip(),
    }
