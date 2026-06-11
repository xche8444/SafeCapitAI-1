"""Conclusion composer.

Tier 0 (always available): deterministic template prose built from whichever
evidence blocks returned ok — short factual sentences with numbers, no
speculation, no advice.

Tier 1 (CHAT_TIER1_LLM=true): an injected async llm callable writes the
conclusion from the evidence payload; ANY failure degrades silently to the
Tier-0 template. The response's conclusion.mode is the honesty badge the UI
shows ("AI summary" vs "Data summary").
"""

import os
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from .evidence import EvidenceBlock

LlmFn = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


def tier1_enabled() -> bool:
    return os.getenv("CHAT_TIER1_LLM", "false").strip().lower() in {"1", "true", "yes", "on"}


def _fmt_pct(value: Any) -> Optional[str]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    sign = "+" if number > 0 else ""
    return f"{sign}{number:.2f}%"


def _fmt_price(value: Any) -> Optional[str]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number >= 1000:
        return f"${number:,.0f}"
    if number >= 1:
        return f"${number:,.2f}"
    return f"${number:.4f}"


def _sentiment_word(data: Dict[str, Any]) -> Optional[str]:
    label = data.get("sentiment_label") or data.get("sentiment") or data.get("label")
    if isinstance(label, str) and label.strip():
        return label.strip().lower()
    score = data.get("sentiment_score") or data.get("average_score") or data.get("score")
    try:
        score_f = float(score)
    except (TypeError, ValueError):
        return None
    if score_f > 0.05:
        return "positive"
    if score_f < -0.05:
        return "negative"
    return "neutral"


def _price_sentence(asset_name: str, data: Dict[str, Any]) -> Optional[str]:
    price = _fmt_price(data.get("price") or data.get("current_price") or data.get("last_price"))
    change = _fmt_pct(data.get("change_24h_percent") or data.get("change_24h") or data.get("percent_change"))
    rsi = data.get("rsi")
    bits: List[str] = []
    if price:
        bits.append(f"{asset_name} is trading at {price}")
    if change:
        bits.append(f"{change} over 24h")
    if rsi is not None:
        try:
            bits.append(f"RSI {float(rsi):.0f}")
        except (TypeError, ValueError):
            pass
    return ", ".join(bits) + "." if bits else None


def _count_of(data: Dict[str, Any]) -> Optional[int]:
    for key in ("article_count", "count"):
        value = data.get(key)
        if isinstance(value, (int, float)):
            return int(value)
    return None


def compose_template(
    asset: Optional[Dict[str, str]],
    blocks: List[EvidenceBlock],
) -> Dict[str, Any]:
    name = (asset or {}).get("name") or (asset or {}).get("symbol") or "The market"
    ok = {b.id: b.data or {} for b in blocks if b.status == "ok"}

    lines: List[str] = []
    headline = f"{name} — data snapshot"

    if "price" in ok:
        sentence = _price_sentence(name, ok["price"])
        if sentence:
            lines.append(sentence)
            change = _fmt_pct(
                ok["price"].get("change_24h_percent")
                or ok["price"].get("change_24h")
                or ok["price"].get("percent_change")
            )
            headline = f"{name} {change} over 24h" if change else f"{name} latest data"

    for source_id, label in (("news", "News sentiment"), ("social", "Social sentiment")):
        if source_id in ok:
            word = _sentiment_word(ok[source_id])
            count = _count_of(ok[source_id])
            if word:
                suffix = f" across {count} items" if count else ""
                lines.append(f"{label} reads {word}{suffix}.")

    if "government" in ok:
        word = _sentiment_word(ok["government"])
        if word:
            lines.append(f"Government/macro signals read {word}.")

    if "whale" in ok:
        events = ok["whale"].get("transactions") or ok["whale"].get("items") or ok["whale"].get("events") or []
        if isinstance(events, list) and events:
            lines.append(f"{len(events)} large BTC transactions detected recently.")

    if "shake" in ok:
        assets = ok["shake"].get("assets") or []
        if isinstance(assets, list) and assets:
            lines.append(f"Market-shake monitor is tracking {len(assets)} assets for volatility events.")

    degraded = [b.id for b in blocks if b.status in ("error", "timeout")]
    if degraded:
        lines.append(f"({', '.join(degraded)} unavailable right now — cards show retry.)")

    if not lines:
        if blocks and all(b.status in ("error", "timeout") for b in blocks):
            headline = "Data sources are unavailable"
            lines.append("All upstream sources failed for this turn. Try again shortly or retry individual cards.")
        else:
            lines.append("No fresh data points were available for this question.")

    return {
        "mode": "template",
        "headline": headline,
        "body_markdown": "\n\n".join(f"- {line}" for line in lines),
        "model": None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _build_llm_payload(
    message: str,
    intent: Dict[str, Any],
    asset: Optional[Dict[str, str]],
    blocks: List[EvidenceBlock],
) -> Dict[str, Any]:
    return {
        "task": (
            "You are a financial data summarizer. Using ONLY the evidence below, write a 1-sentence "
            "headline and a 2-4 sentence factual summary of the current situation. Cite numbers from "
            "the evidence. Do NOT give buy/sell advice. Do NOT invent data."
        ),
        "user_question": message,
        "intent": intent,
        "asset": asset,
        "evidence": [b.to_dict() for b in blocks if b.status == "ok"],
    }


async def compose(
    message: str,
    intent: Dict[str, Any],
    asset: Optional[Dict[str, str]],
    blocks: List[EvidenceBlock],
    llm_fn: Optional[LlmFn] = None,
) -> Dict[str, Any]:
    template = compose_template(asset, blocks)
    if not tier1_enabled() or llm_fn is None:
        return template
    has_ok_evidence = any(b.status == "ok" for b in blocks)
    if not has_ok_evidence:
        return template
    try:
        result = await llm_fn(_build_llm_payload(message, intent, asset, blocks))
        headline = (result or {}).get("headline") or (result or {}).get("title") or ""
        body = (result or {}).get("body") or (result or {}).get("summary") or ""
        suggestion = (result or {}).get("suggestion") or ""
        if not body.strip():
            return template
        body_markdown = body.strip()
        if suggestion.strip():
            body_markdown += f"\n\n{suggestion.strip()}"
        return {
            "mode": "llm",
            "headline": headline.strip() or template["headline"],
            "body_markdown": body_markdown,
            "model": (result or {}).get("model") or "deepseek-proxy",
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception:  # noqa: BLE001 — degrade silently to template by design
        return template
