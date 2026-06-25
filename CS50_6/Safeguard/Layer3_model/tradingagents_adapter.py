"""Research debate adapter for Safeguard deep reports.

This adapter keeps Safeguard as the source of truth for market evidence, then
runs the vendored TradingAgents bull/bear researcher nodes and research manager.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from dataclasses import dataclass
from typing import Any, Iterator

from openai import OpenAI

from .generator import (
    _fetch_fundamentals_data,
    _fetch_news_data,
    _fetch_pattern_scores,
    _fetch_social_data,
    _fetch_tech_data,
)

logger = logging.getLogger(__name__)


@dataclass
class _LLMResponse:
    content: str


class _StructuredLLM:
    def __init__(self, parent: "_OpenAIInvokeLLM", schema: type[Any]):
        self._parent = parent
        self._schema = schema

    def invoke(self, prompt: str) -> Any:
        schema_json = (
            self._schema.model_json_schema()
            if hasattr(self._schema, "model_json_schema")
            else self._schema.schema()
        )
        response = self._parent._client.chat.completions.create(
            model=self._parent._model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Return only a valid JSON object matching this schema: "
                        f"{json.dumps(schema_json, ensure_ascii=True)}"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.15,
            max_tokens=900,
            response_format={"type": "json_object"},
        )
        raw = (response.choices[0].message.content or "").strip()
        if hasattr(self._schema, "model_validate_json"):
            return self._schema.model_validate_json(raw)
        return self._schema.parse_raw(raw)


class _OpenAIInvokeLLM:
    """Small LangChain-like wrapper expected by TradingAgents nodes."""

    def __init__(self, client: OpenAI, model: str):
        self._client = client
        self._model = model

    def invoke(self, prompt: str) -> _LLMResponse:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.25,
            max_tokens=800,
        )
        return _LLMResponse(content=(response.choices[0].message.content or "").strip())

    def with_structured_output(self, schema: type[Any]) -> _StructuredLLM:
        return _StructuredLLM(self, schema)


def _json_dumps(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=True, default=str)


def _safe_text(value: Any, fallback: str = "No data available.") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    return _json_dumps(value)


class ResearchDebateAdapter:
    """Run a TradingAgents researcher debate over Safeguard evidence."""

    def __init__(self):
        provider = os.getenv("LLM_PROVIDER", "groq").lower()
        if provider == "ollama":
            self._client = OpenAI(
                api_key="ollama",
                base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
                timeout=90.0,
            )
            self._model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
        else:
            api_key = os.getenv("GROQ_API_KEY", "")
            if not api_key:
                raise RuntimeError("GROQ_API_KEY is not set.")
            self._client = OpenAI(
                api_key=api_key,
                base_url="https://api.groq.com/openai/v1",
                timeout=35.0,
            )
            self._model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self._provider = provider
        self._llm = _OpenAIInvokeLLM(self._client, self._model)
        self._load_vendored_tradingagents()

    def _load_vendored_tradingagents(self) -> None:
        vendor_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "vendor")
        )
        if vendor_root not in sys.path:
            sys.path.insert(0, vendor_root)
        from tradingagents.agents.managers.research_manager import create_research_manager
        from tradingagents.agents.researchers.bear_researcher import create_bear_researcher
        from tradingagents.agents.researchers.bull_researcher import create_bull_researcher

        self._bull_node = create_bull_researcher(self._llm)
        self._bear_node = create_bear_researcher(self._llm)
        self._manager_node = create_research_manager(self._llm)

    def build_evidence(self, ticker: str) -> dict[str, Any]:
        tech = _fetch_tech_data(ticker)
        return {
            "ticker": ticker,
            "market_report": tech,
            "news_report": _fetch_news_data(ticker),
            "sentiment_report": _fetch_social_data(ticker),
            "fundamentals_report": _fetch_fundamentals_data(ticker),
            "pattern_quality_report": _fetch_pattern_scores(ticker),
        }

    def stream_debate(self, ticker: str, lang: str = "en") -> Iterator[dict[str, Any]]:
        evidence = self.build_evidence(ticker)
        if not evidence.get("market_report"):
            yield {
                "type": "error",
                "message": "No cached technical evidence is available. Run live analysis first.",
            }
            return

        yield {
            "type": "status",
            "stage": "evidence",
            "message": "Safeguard evidence package prepared.",
            "evidence": self._public_evidence_summary(evidence),
        }

        prior_language = os.environ.get("SAFEGUARD_DEBATE_LANGUAGE")
        os.environ["SAFEGUARD_DEBATE_LANGUAGE"] = self._language_name(lang)
        try:
            state = self._build_tradingagents_state(ticker, evidence)
            state.update(self._bull_node(state))
            bull_case = self._strip_role_prefix(
                state["investment_debate_state"].get("current_response", "")
            )
            yield {
                "type": "message",
                "role": "bull",
                "title": "Bull Researcher",
                "content": bull_case,
            }

            state.update(self._bear_node(state))
            bear_case = self._strip_role_prefix(
                state["investment_debate_state"].get("current_response", "")
            )
            yield {
                "type": "message",
                "role": "bear",
                "title": "Bear Researcher",
                "content": bear_case,
            }

            state.update(self._bull_node(state))
            bull_rebuttal = self._strip_role_prefix(
                state["investment_debate_state"].get("current_response", "")
            )
            yield {
                "type": "message",
                "role": "bull",
                "title": "Bull Researcher Rebuttal",
                "content": bull_rebuttal,
            }

            state.update(self._manager_node(state))
            investment_plan = state.get("investment_plan", "")
            manager = self._normalize_investment_plan(
                investment_plan=investment_plan,
                ticker=ticker,
                evidence=evidence,
                bull_case=bull_case,
                bear_case=bear_case,
                bull_rebuttal=bull_rebuttal,
            )
            yield {
                "type": "final",
                "role": "manager",
                "title": "Research Manager Decision",
                "content": manager.get("analysis", ""),
                "result": {
                    "ticker": ticker,
                    "verdict": manager.get("verdict", "Neutral"),
                    "confidence": manager.get("confidence", 0.0),
                    "analysis": manager.get("analysis", ""),
                    "prediction": manager.get("prediction", ""),
                    "source": f"{self._provider}_debate",
                    "debate": {
                        "bull_case": bull_case,
                        "bear_case": bear_case,
                        "bull_rebuttal": bull_rebuttal,
                        "manager_decision": manager.get("analysis", ""),
                        "key_risks": manager.get("key_risks", []),
                        "key_catalysts": manager.get("key_catalysts", []),
                    },
                },
            }
        finally:
            if prior_language is None:
                os.environ.pop("SAFEGUARD_DEBATE_LANGUAGE", None)
            else:
                os.environ["SAFEGUARD_DEBATE_LANGUAGE"] = prior_language

    def _build_tradingagents_state(self, ticker: str, evidence: dict[str, Any]) -> dict[str, Any]:
        return {
            "company_of_interest": ticker,
            "market_report": self._market_report_text(evidence),
            "sentiment_report": self._sentiment_report_text(evidence),
            "news_report": self._news_report_text(evidence),
            "fundamentals_report": self._fundamentals_report_text(evidence),
            "investment_debate_state": {
                "history": "",
                "bull_history": "",
                "bear_history": "",
                "current_response": "",
                "count": 0,
            },
        }

    def _market_report_text(self, evidence: dict[str, Any]) -> str:
        market = evidence.get("market_report") or {}
        lines = [
            f"Safeguard ensemble verdict: {market.get('final', 'N/A')}",
            f"Ensemble confidence: {market.get('ensemble_confidence', 'N/A')}",
        ]
        for label, key in (
            ("Short-term 1h", "shortTerm"),
            ("Mid-term 1d", "midTerm"),
            ("Long-term 1wk", "longTerm"),
        ):
            data = market.get(key)
            if data:
                lines.append(
                    f"{label}: trend={data.get('trend')} score={data.get('value')} "
                    f"patterns={', '.join(data.get('patterns') or []) or 'none'}"
                )
            else:
                lines.append(f"{label}: no data")
        if evidence.get("pattern_quality_report"):
            lines.append(f"Pattern quality: {_safe_text(evidence.get('pattern_quality_report'))}")
        return "\n".join(lines)

    def _sentiment_report_text(self, evidence: dict[str, Any]) -> str:
        return "\n".join([
            f"News sentiment: {_safe_text(evidence.get('news_report'))}",
            f"Social sentiment: {_safe_text(evidence.get('sentiment_report'))}",
        ])

    def _news_report_text(self, evidence: dict[str, Any]) -> str:
        return _safe_text(evidence.get("news_report"))

    def _fundamentals_report_text(self, evidence: dict[str, Any]) -> str:
        return _safe_text(evidence.get("fundamentals_report"))

    def _public_evidence_summary(self, evidence: dict[str, Any]) -> dict[str, Any]:
        market = evidence.get("market_report") or {}
        return {
            "ticker": evidence["ticker"],
            "final": market.get("final"),
            "confidence": market.get("ensemble_confidence"),
            "shortTerm": market.get("shortTerm"),
            "midTerm": market.get("midTerm"),
            "longTerm": market.get("longTerm"),
            "news": evidence.get("news_report"),
            "social": evidence.get("sentiment_report"),
            "fundamentals": evidence.get("fundamentals_report"),
        }

    def _normalize_investment_plan(
        self,
        investment_plan: str,
        ticker: str,
        evidence: dict[str, Any],
        bull_case: str,
        bear_case: str,
        bull_rebuttal: str,
    ) -> dict[str, Any]:
        rating = self._extract_rating(investment_plan)
        verdict = {
            "Buy": "Positive",
            "Overweight": "Positive",
            "Hold": "Neutral",
            "Underweight": "Negative",
            "Sell": "Negative",
        }.get(rating, "Neutral")
        confidence = {
            "Buy": 0.78,
            "Overweight": 0.66,
            "Hold": 0.52,
            "Underweight": 0.66,
            "Sell": 0.78,
        }.get(rating, 0.5)
        risk_lines = self._extract_section_items(bear_case, fallback=["Timeframe or sentiment divergence may weaken the final view."])
        catalyst_lines = self._extract_section_items(bull_case, fallback=["Constructive ensemble or catalyst evidence may support upside."])
        market = evidence.get("market_report") or {}
        prediction = (
            f"Research Manager rating for {ticker}: {rating}. "
            f"Safeguard ensemble is {market.get('final', 'N/A')} with "
            f"{market.get('ensemble_confidence', 'N/A')} confidence."
        )
        return {
            "verdict": verdict,
            "confidence": confidence,
            "analysis": investment_plan,
            "prediction": prediction,
            "key_risks": risk_lines[:3],
            "key_catalysts": catalyst_lines[:3],
            "bull_rebuttal": bull_rebuttal,
        }

    def _extract_rating(self, text: str) -> str:
        ratings = ("Buy", "Overweight", "Hold", "Underweight", "Sell")
        explicit = re.search(r"Recommendation\**\s*:\s*\**(Buy|Overweight|Hold|Underweight|Sell)", text, re.I)
        if explicit:
            return explicit.group(1).capitalize()
        for rating in ratings:
            if re.search(rf"\b{rating}\b", text, re.I):
                return rating
        return "Hold"

    def _extract_section_items(self, text: str, fallback: list[str]) -> list[str]:
        items = []
        for line in text.splitlines():
            clean = line.strip(" -*\t")
            if len(clean) >= 30:
                items.append(clean)
            if len(items) >= 3:
                break
        return items or fallback

    def _strip_role_prefix(self, text: str) -> str:
        return re.sub(r"^(Bull|Bear) Analyst:\s*", "", text.strip(), flags=re.I)

    def _language_name(self, lang: str) -> str:
        normalized = (lang or "en").split("-")[0].lower()
        if normalized == "zh":
            return "Simplified Chinese, but keep ticker symbols and Bullish/Bearish/Neutral terms in English"
        if normalized == "en":
            return "English"
        return normalized.upper()
