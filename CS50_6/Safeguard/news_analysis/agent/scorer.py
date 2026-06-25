"""AgentScorer — LLM-based replacement for VADER/FinBERT scoring.

Provides three methods:
  - score_news(ticker, articles)        -> AgentScore
  - score_social(ticker, posts)         -> AgentScore
  - score_fundamentals(ticker, metrics) -> AgentScore

Each method returns an AgentScore dataclass with:
  score:        float in [-1, 1]
  confidence:   float in [0, 1]
  key_drivers:  list[str]
  reasoning:    str
  raw_response: str   (the unparsed LLM output, for debugging)
  ok:           bool  (False if call/parse failed and we fell back to neutral)

Failure mode: any error (network, JSON parse, schema mismatch) yields
a neutral score (0.0, conf 0.0) with ok=False rather than raising.
This keeps batch jobs robust.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Optional

from .client import build_scoring_client, get_light_model_name
try:
    from openai import RateLimitError
    from Layer3_model.llm_breaker import (
        extract_retry_after_from_exc,
        is_blocked,
        mark_rate_limited,
    )
    _BREAKER_AVAILABLE = True
except ImportError:
    _BREAKER_AVAILABLE = False
from .prompts import (
    PROMPT_VERSION,
    NEWS_SYSTEM_PROMPT,
    SOCIAL_SYSTEM_PROMPT,
    FUNDAMENTALS_SYSTEM_PROMPT,
    build_news_user_prompt,
    build_social_user_prompt,
    build_fundamentals_user_prompt,
)

logger = logging.getLogger(__name__)

# Model identifiers stored in DB (news_scores.model_name).
MODEL_NAME_NEWS = f"claude_agent_news_{PROMPT_VERSION}"
MODEL_NAME_SOCIAL = f"claude_agent_social_{PROMPT_VERSION}"
MODEL_NAME_FUNDAMENTALS = f"claude_agent_fund_{PROMPT_VERSION}"


@dataclass
class AgentScore:
    score: float = 0.0
    confidence: float = 0.0
    key_drivers: list[str] = field(default_factory=list)
    reasoning: str = ""
    raw_response: str = ""
    ok: bool = True

    @classmethod
    def neutral(cls, reason: str = "") -> "AgentScore":
        return cls(score=0.0, confidence=0.0, key_drivers=[], reasoning=reason, ok=False)


_NEUTRAL_NO_DATA = AgentScore.neutral("no input data")


def _extract_json(text: str) -> Optional[dict]:
    """Parse JSON from an LLM response. Tolerant to markdown fences and stray text."""
    if not text:
        return None
    s = text.strip()
    # Strip ```json ... ``` fences if present
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    # Find the first {...} block
    m = re.search(r"\{[\s\S]*\}", s)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def _coerce_score(parsed: dict, raw: str) -> AgentScore:
    """Validate parsed JSON against the contract and clamp to safe ranges."""
    try:
        score = float(parsed.get("score", 0.0))
    except (TypeError, ValueError):
        score = 0.0
    try:
        confidence = float(parsed.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    drivers_raw = parsed.get("key_drivers") or []
    if not isinstance(drivers_raw, list):
        drivers_raw = [str(drivers_raw)]
    drivers = [str(d).strip() for d in drivers_raw if str(d).strip()][:3]
    reasoning = str(parsed.get("reasoning") or "").strip()

    # Clamp to documented ranges
    score = max(-1.0, min(1.0, score))
    confidence = max(0.0, min(1.0, confidence))

    return AgentScore(
        score=score,
        confidence=confidence,
        key_drivers=drivers,
        reasoning=reasoning,
        raw_response=raw,
        ok=True,
    )


class AgentScorer:
    """LLM-backed sentiment/fundamentals scorer."""

    def __init__(
        self,
        model: Optional[str] = None,
        max_retries: int = 2,
        retry_sleep: float = 1.0,
    ):
        # Default scoring to the light model — its TPD is separate from the 70B
        # used by Layer 3 commentary, so heavy scoring batches don't starve commentary.
        effective_model = model or get_light_model_name()
        self._client, self._model = build_scoring_client(model=effective_model)
        self._max_retries = max_retries
        self._retry_sleep = retry_sleep
        logger.info("AgentScorer initialized: model=%s", self._model)

    # ── public ────────────────────────────────────────────────────────────

    def score_news(self, ticker: str, articles: list[dict]) -> AgentScore:
        if not articles:
            return _NEUTRAL_NO_DATA
        user_prompt = build_news_user_prompt(ticker, articles)
        return self._call(NEWS_SYSTEM_PROMPT, user_prompt)

    def score_social(self, ticker: str, posts: list[dict]) -> AgentScore:
        if not posts:
            return _NEUTRAL_NO_DATA
        user_prompt = build_social_user_prompt(ticker, posts)
        return self._call(SOCIAL_SYSTEM_PROMPT, user_prompt)

    def score_fundamentals(
        self,
        ticker: str,
        metrics: dict,
        summary: str | None = None,
    ) -> AgentScore:
        if not metrics and not summary:
            return _NEUTRAL_NO_DATA
        user_prompt = build_fundamentals_user_prompt(ticker, metrics or {}, summary)
        return self._call(FUNDAMENTALS_SYSTEM_PROMPT, user_prompt)

    # ── internal ──────────────────────────────────────────────────────────

    def _call(self, system_prompt: str, user_prompt: str) -> AgentScore:
        """Make the LLM call with retries; return AgentScore."""
        if _BREAKER_AVAILABLE and is_blocked():
            return AgentScore.neutral("LLM breaker open")
        last_err: Optional[Exception] = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.0,
                    max_tokens=600,
                    response_format={"type": "json_object"},
                )
                raw = (response.choices[0].message.content or "").strip()
                parsed = _extract_json(raw)
                if parsed is None:
                    logger.warning("agent returned unparseable JSON (attempt %d): %s", attempt, raw[:200])
                    last_err = ValueError("unparseable JSON")
                    if attempt < self._max_retries:
                        time.sleep(self._retry_sleep)
                        continue
                    return AgentScore.neutral("unparseable JSON")
                return _coerce_score(parsed, raw)
            except Exception as exc:
                last_err = exc
                # Rate-limit: trip the breaker and bail immediately — retrying would just
                # burn more of the shared TPD budget and push the recovery time out.
                if _BREAKER_AVAILABLE and isinstance(exc, RateLimitError):
                    mark_rate_limited(extract_retry_after_from_exc(exc), source="agent_scorer")
                    logger.warning("agent call rate-limited; tripping breaker")
                    return AgentScore.neutral("rate limited")
                logger.warning("agent call failed (attempt %d): %s", attempt, exc)
                if attempt < self._max_retries:
                    time.sleep(self._retry_sleep * (attempt + 1))
                    continue
        logger.error("agent call exhausted retries: %s", last_err)
        return AgentScore.neutral(f"call failed: {last_err}")


# ── convenience singleton (lazy) ─────────────────────────────────────────
_singleton: Optional[AgentScorer] = None


def get_scorer() -> AgentScorer:
    global _singleton
    if _singleton is None:
        _singleton = AgentScorer()
    return _singleton
