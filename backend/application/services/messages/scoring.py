from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import math
import os
import re
import threading
from typing import Iterable, Optional

try:
    import torch
except Exception:  # pragma: no cover
    torch = None  # type: ignore

try:
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
except Exception:  # pragma: no cover
    AutoModelForSequenceClassification = None  # type: ignore
    AutoTokenizer = None  # type: ignore

from application.services.messages.assets import CanonicalAsset
from application.services.messages.cache import get_domain


logger = logging.getLogger(__name__)

FINBERT_MODEL_NAME = os.getenv("MESSAGE_FINBERT_MODEL", "ProsusAI/finbert")
FINBERT_DEVICE_PREFERENCE = (os.getenv("MESSAGE_FINBERT_DEVICE", "auto") or "auto").strip().lower()
FINBERT_BATCH_SIZE = max(1, int(os.getenv("MESSAGE_FINBERT_BATCH_SIZE", "16")))
FINBERT_GPU_BATCH_SIZE = max(1, int(os.getenv("MESSAGE_FINBERT_GPU_BATCH_SIZE", str(FINBERT_BATCH_SIZE))))
FINBERT_CPU_BATCH_SIZE = max(1, int(os.getenv("MESSAGE_FINBERT_CPU_BATCH_SIZE", "8")))
FINBERT_MAX_LENGTH = max(64, int(os.getenv("MESSAGE_FINBERT_MAX_LENGTH", "256")))
FRESHNESS_HALF_LIFE_HOURS = float(os.getenv("MESSAGE_FRESHNESS_HALF_LIFE_HOURS", "18"))
MISSING_PUBLISHED_FRESHNESS = 0.35
UNKNOWN_SOURCE_CREDIBILITY = 0.45
MIN_RELEVANCE_THRESHOLD = 0.18


POSITIVE_EVENT_LEXICON = {
    "beats estimates": 0.85,
    "beat estimates": 0.85,
    "earnings beat": 0.9,
    "guidance raised": 0.95,
    "raises guidance": 0.95,
    "upgraded": 0.7,
    "upgrade": 0.65,
    "approval": 0.75,
    "approved": 0.75,
    "etf approval": 1.0,
    "contract win": 0.75,
    "partnership": 0.55,
    "strategic partnership": 0.7,
    "buyback": 0.6,
    "record revenue": 0.75,
    "profit jumps": 0.8,
    "wins contract": 0.8,
}

NEGATIVE_EVENT_LEXICON = {
    "misses estimates": 0.85,
    "missed estimates": 0.85,
    "earnings miss": 0.9,
    "guidance cut": 0.95,
    "cuts guidance": 0.95,
    "downgraded": 0.7,
    "downgrade": 0.65,
    "lawsuit": 0.8,
    "fraud": 1.0,
    "investigation": 0.75,
    "bankruptcy": 1.0,
    "default": 0.95,
    "recall": 0.7,
    "hack": 0.95,
    "exploit": 0.95,
    "data breach": 0.9,
    "profit warning": 0.9,
    "job cuts": 0.55,
}

POSITIVE_WORDS = {
    "beat", "beats", "surge", "rally", "gain", "gains", "record", "approval",
    "approved", "upgrade", "upgraded", "partnership", "win", "wins", "bullish",
    "strong", "growth", "optimism", "jump", "jumps", "soar", "soars", "rebound",
}

NEGATIVE_WORDS = {
    "miss", "misses", "drop", "drops", "fall", "falls", "lawsuit", "fraud",
    "investigation", "downgrade", "downgraded", "default", "bankruptcy", "hack",
    "breach", "warning", "cuts", "cut", "bearish", "weak", "recall", "slump",
    "crash", "plunge", "plunges",
}

SOURCE_CREDIBILITY = {
    "reuters.com": 0.95,
    "federalreserve.gov": 0.98,
    "marketwatch.com": 0.86,
    "finance.yahoo.com": 0.84,
    "cnbc.com": 0.88,
    "nasdaq.com": 0.84,
    "fxstreet.com": 0.84,
    "coindesk.com": 0.86,
    "cointelegraph.com": 0.8,
    "cryptoslate.com": 0.78,
    "decrypt.co": 0.78,
    "theblock.co": 0.82,
    "kitco.com": 0.84,
}


@dataclass(frozen=True)
class RelevanceComponents:
    title_component: float
    lead_component: float
    body_component: float
    mention_density_component: float
    mention_count: int
    matched_aliases: list[str]
    relevance: float


@dataclass(frozen=True)
class SentimentResult:
    positive: Optional[float]
    negative: Optional[float]
    neutral: Optional[float]
    signed_sentiment: Optional[float]
    confidence: Optional[float]
    backend: str
    label: Optional[str]


@dataclass(frozen=True)
class EventResult:
    positive_event_score: float
    negative_event_score: float
    event_strength: float
    event_direction: int
    matched_positive_events: list[str]
    matched_negative_events: list[str]


@dataclass(frozen=True)
class ImpactResult:
    impact_magnitude_raw: Optional[float]
    signed_impact_raw: Optional[float]
    classification_raw: Optional[str]
    freshness_score: float
    source_credibility: float
    signed_direction_raw: Optional[float]


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _contains_term(text: str, term: str) -> bool:
    normalized_text = f" {text.lower()} "
    normalized_term = term.lower().strip()
    if not normalized_term:
        return False
    if len(normalized_term) <= 4 and normalized_term.isalnum():
        return f" {normalized_term} " in normalized_text
    return normalized_term in normalized_text


def _count_term_occurrences(text: str, term: str) -> int:
    if not text or not term:
        return 0
    if len(term) <= 4 and term.isalnum():
        pattern = rf"(?<!\w){re.escape(term.lower())}(?!\w)"
    else:
        pattern = re.escape(term.lower())
    return len(re.findall(pattern, text.lower()))


def _text_word_count(text: str) -> int:
    return max(1, len(re.findall(r"\b\w+\b", text or "")))


def _label_from_signed_sentiment(score: Optional[float]) -> Optional[str]:
    if score is None:
        return None
    if score > 0.15:
        return "positive"
    if score < -0.15:
        return "negative"
    return "neutral"


def compute_relevance(asset: CanonicalAsset, title: str, body: str, summary: str = "") -> RelevanceComponents:
    title_text = (title or "").lower()
    body_text = (body or "").lower()
    lead_text = (body or summary or "")[:700].lower()
    full_text = f"{title_text} {body_text}".strip()

    matched_aliases: list[str] = []
    title_hits = 0
    lead_hits = 0
    body_hits = 0
    mention_count = 0

    for alias in asset.aliases:
        alias_key = (alias or "").strip().lower()
        if not alias_key:
            continue

        title_match = _contains_term(title_text, alias_key)
        lead_match = _contains_term(lead_text, alias_key)
        body_match = _contains_term(body_text, alias_key)
        alias_mentions = _count_term_occurrences(full_text, alias_key)

        if alias_key in asset.ambiguous_aliases and (title_match or lead_match or body_match):
            combined_text = f"{title_text} {lead_text} {body_text}"
            has_context = any(_contains_term(combined_text, term) for term in asset.context_terms)
            if not has_context:
                continue

        if title_match:
            title_hits += 1
        if lead_match:
            lead_hits += 1
        if body_match:
            body_hits += 1
        if alias_mentions:
            mention_count += alias_mentions
            if alias_key not in matched_aliases:
                matched_aliases.append(alias_key)

    context_bonus = 0.0
    if matched_aliases and asset.context_terms:
        context_hits = sum(1 for term in asset.context_terms if _contains_term(full_text, term))
        context_bonus = min(0.15, context_hits * 0.03)

    title_component = _clip(title_hits / 2.0)
    lead_component = _clip(lead_hits / 3.0)
    body_component = _clip(body_hits / 4.0)
    density = mention_count / _text_word_count(full_text)
    mention_density_component = _clip(density * 120.0)

    relevance = (
        0.40 * title_component
        + 0.25 * lead_component
        + 0.20 * body_component
        + 0.15 * mention_density_component
        + context_bonus
    )

    return RelevanceComponents(
        title_component=round(title_component, 4),
        lead_component=round(lead_component, 4),
        body_component=round(body_component, 4),
        mention_density_component=round(mention_density_component, 4),
        mention_count=mention_count,
        matched_aliases=matched_aliases,
        relevance=round(_clip(relevance), 4),
    )


def fallback_sentiment(text: str) -> SentimentResult:
    tokens = re.findall(r"\b[a-zA-Z][a-zA-Z\-]+\b", (text or "").lower())
    if not tokens:
        return SentimentResult(
            positive=None,
            negative=None,
            neutral=None,
            signed_sentiment=None,
            confidence=None,
            backend="heuristic_unavailable",
            label=None,
        )

    positive_hits = sum(1 for token in tokens if token in POSITIVE_WORDS)
    negative_hits = sum(1 for token in tokens if token in NEGATIVE_WORDS)
    total_hits = positive_hits + negative_hits
    if total_hits == 0:
        return SentimentResult(
            positive=0.2,
            negative=0.2,
            neutral=0.6,
            signed_sentiment=0.0,
            confidence=0.6,
            backend="heuristic",
            label="neutral",
        )

    score = (positive_hits - negative_hits) / max(total_hits, 1)
    signed = _clip((score + 1.0) / 2.0) * 2.0 - 1.0
    positive = _clip((signed + 1.0) / 2.0)
    negative = _clip((1.0 - signed) / 2.0)
    neutral = _clip(1.0 - max(positive, negative))
    confidence = max(positive, negative, neutral)
    return SentimentResult(
        positive=round(positive, 4),
        negative=round(negative, 4),
        neutral=round(neutral, 4),
        signed_sentiment=round(float(signed), 4),
        confidence=round(float(confidence), 4),
        backend="heuristic",
        label=_label_from_signed_sentiment(signed),
    )


class FinBERTScorer:
    def __init__(self) -> None:
        self._tokenizer = None
        self._model = None
        self._device = "cpu"
        self._load_error: Optional[str] = None
        self._load_lock = threading.Lock()

    @property
    def backend_name(self) -> str:
        if self._model is not None:
            return f"finbert:{self._device}"
        return "heuristic"

    def _ensure_loaded(self) -> bool:
        if self._model is not None and self._tokenizer is not None:
            return True
        if self._load_error:
            return False
        with self._load_lock:
            if self._model is not None and self._tokenizer is not None:
                return True
            if self._load_error:
                return False
            if not (torch and AutoTokenizer and AutoModelForSequenceClassification):
                self._load_error = "transformers_or_torch_unavailable"
                logger.warning("FinBERT unavailable: transformers/torch import failed")
                return False
            try:
                self._device = self._select_device()
                logger.info(
                    "Loading FinBERT model %s on %s (torch=%s cuda_available=%s)",
                    FINBERT_MODEL_NAME,
                    self._device,
                    getattr(torch, "__version__", "unknown"),
                    torch.cuda.is_available(),
                )
                self._tokenizer = AutoTokenizer.from_pretrained(FINBERT_MODEL_NAME)
                self._model = AutoModelForSequenceClassification.from_pretrained(FINBERT_MODEL_NAME)
                self._model.to(self._device)
                self._model.eval()
                return True
            except Exception as exc:  # pragma: no cover - network/model dependent
                self._load_error = str(exc)
                logger.warning("FinBERT load failed; falling back to heuristic scoring: %s", exc)
                self._tokenizer = None
                self._model = None
                self._device = "cpu"
                return False

    def predict(self, texts: Iterable[str]) -> list[SentimentResult]:
        texts_list = [self._truncate_text(text) for text in texts]
        if not texts_list:
            return []
        if not self._ensure_loaded():
            return [fallback_sentiment(text) for text in texts_list]

        assert torch is not None and self._tokenizer is not None and self._model is not None
        results: list[SentimentResult] = []
        batch_size = self._effective_batch_size()
        for start in range(0, len(texts_list), batch_size):
            batch = texts_list[start : start + batch_size]
            try:
                encoded = self._tokenizer(
                    batch,
                    padding=True,
                    truncation=True,
                    max_length=FINBERT_MAX_LENGTH,
                    return_tensors="pt",
                )
                encoded = {key: value.to(self._device) for key, value in encoded.items()}
                with torch.no_grad():
                    logits = self._model(**encoded).logits
                    probabilities = torch.softmax(logits, dim=1).detach().cpu().tolist()
            except RuntimeError as exc:  # pragma: no cover - device dependent
                if "out of memory" in str(exc).lower() and self._device == "cuda":
                    logger.warning("FinBERT CUDA OOM, retrying current batch on CPU")
                    torch.cuda.empty_cache()
                    self._model.to("cpu")
                    self._device = "cpu"
                    encoded = self._tokenizer(
                        batch,
                        padding=True,
                        truncation=True,
                        max_length=FINBERT_MAX_LENGTH,
                        return_tensors="pt",
                    )
                    with torch.no_grad():
                        logits = self._model(**encoded).logits
                        probabilities = torch.softmax(logits, dim=1).detach().cpu().tolist()
                else:
                    logger.warning("FinBERT inference failed, using heuristic fallback: %s", exc)
                    results.extend(fallback_sentiment(text) for text in batch)
                    continue
            except Exception as exc:  # pragma: no cover
                logger.warning("FinBERT inference failed, using heuristic fallback: %s", exc)
                results.extend(fallback_sentiment(text) for text in batch)
                continue

            labels = self._resolve_labels()
            for probs in probabilities:
                labeled = {labels[index]: float(probs[index]) for index in range(len(probs))}
                positive = labeled.get("positive", 0.0)
                negative = labeled.get("negative", 0.0)
                neutral = labeled.get("neutral", 0.0)
                signed = positive - negative
                confidence = max(positive, negative, neutral)
                results.append(
                    SentimentResult(
                        positive=round(positive, 4),
                        negative=round(negative, 4),
                        neutral=round(neutral, 4),
                        signed_sentiment=round(float(signed), 4),
                        confidence=round(float(confidence), 4),
                        backend=f"finbert:{self._device}",
                        label=_label_from_signed_sentiment(signed),
                    )
                )
        return results

    def _effective_batch_size(self) -> int:
        return FINBERT_GPU_BATCH_SIZE if self._device == "cuda" else FINBERT_CPU_BATCH_SIZE

    def _select_device(self) -> str:
        assert torch is not None
        if FINBERT_DEVICE_PREFERENCE == "cpu":
            return "cpu"
        if FINBERT_DEVICE_PREFERENCE == "cuda":
            if torch.cuda.is_available():
                return "cuda"
            logger.warning("MESSAGE_FINBERT_DEVICE=cuda requested but CUDA is unavailable; falling back to CPU")
            return "cpu"
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _resolve_labels(self) -> dict[int, str]:
        config = getattr(self._model, "config", None)
        id2label = getattr(config, "id2label", None) or {}
        normalized = {int(key): str(value).lower() for key, value in id2label.items()}
        if set(normalized.values()) >= {"positive", "negative", "neutral"}:
            return normalized
        return {0: "positive", 1: "negative", 2: "neutral"}

    def _truncate_text(self, text: str) -> str:
        cleaned = re.sub(r"\s+", " ", (text or "")).strip()
        if len(cleaned) <= 4000:
            return cleaned
        return cleaned[:4000]


_FINBERT_SINGLETON: Optional[FinBERTScorer] = None


def get_finbert_scorer() -> FinBERTScorer:
    global _FINBERT_SINGLETON
    if _FINBERT_SINGLETON is None:
        _FINBERT_SINGLETON = FinBERTScorer()
    return _FINBERT_SINGLETON


def detect_event_features(title: str, body: str) -> EventResult:
    title_text = (title or "").lower()
    body_text = (body or "").lower()
    positive_score = 0.0
    negative_score = 0.0
    matched_positive: list[str] = []
    matched_negative: list[str] = []

    for phrase, weight in POSITIVE_EVENT_LEXICON.items():
        in_title = phrase in title_text
        in_body = phrase in body_text
        if in_title or in_body:
            multiplier = 1.2 if in_title else 1.0
            positive_score += weight * multiplier
            matched_positive.append(phrase)

    for phrase, weight in NEGATIVE_EVENT_LEXICON.items():
        in_title = phrase in title_text
        in_body = phrase in body_text
        if in_title or in_body:
            multiplier = 1.2 if in_title else 1.0
            negative_score += weight * multiplier
            matched_negative.append(phrase)

    positive_event_score = _clip(positive_score)
    negative_event_score = _clip(negative_score)
    if positive_event_score > negative_event_score + 0.05:
        event_direction = 1
    elif negative_event_score > positive_event_score + 0.05:
        event_direction = -1
    else:
        event_direction = 0

    return EventResult(
        positive_event_score=round(positive_event_score, 4),
        negative_event_score=round(negative_event_score, 4),
        event_strength=round(max(positive_event_score, negative_event_score), 4),
        event_direction=event_direction,
        matched_positive_events=matched_positive,
        matched_negative_events=matched_negative,
    )


def compute_freshness_score(published_at: Optional[datetime], *, now: Optional[datetime] = None) -> float:
    if published_at is None:
        return MISSING_PUBLISHED_FRESHNESS
    now = now or datetime.now(timezone.utc)
    age_hours = max(0.0, (now - published_at.astimezone(timezone.utc)).total_seconds() / 3600.0)
    if age_hours <= 0:
        return 1.0
    return round(_clip(math.exp(-math.log(2) * age_hours / max(FRESHNESS_HALF_LIFE_HOURS, 1.0))), 4)


def score_source_credibility(url: str, source_name: str = "") -> float:
    domain = get_domain(url)
    for known_domain, score in SOURCE_CREDIBILITY.items():
        if domain == known_domain or domain.endswith(f".{known_domain}"):
            return score
    source_name_lower = (source_name or "").lower()
    for known_domain, score in SOURCE_CREDIBILITY.items():
        if known_domain.split(".")[0] in source_name_lower:
            return score
    return UNKNOWN_SOURCE_CREDIBILITY


def compute_raw_impact(
    *,
    relevance: Optional[float],
    signed_sentiment: Optional[float],
    event_strength: Optional[float],
    event_direction: int,
    freshness: float,
    source_credibility: float,
) -> ImpactResult:
    if relevance is None or signed_sentiment is None:
        return ImpactResult(
            impact_magnitude_raw=None,
            signed_impact_raw=None,
            classification_raw=None,
            freshness_score=round(freshness, 4),
            source_credibility=round(source_credibility, 4),
            signed_direction_raw=None,
        )

    magnitude = 100.0 * relevance * (
        0.50 * abs(signed_sentiment)
        + 0.25 * (event_strength or 0.0)
        + 0.15 * freshness
        + 0.10 * source_credibility
    )
    signed_direction_raw = 0.70 * signed_sentiment + 0.30 * (event_direction * (event_strength or 0.0))
    signed_impact_raw = magnitude * _clip(signed_direction_raw, -1.0, 1.0)
    if signed_impact_raw >= 12:
        classification = "bullish"
    elif signed_impact_raw <= -12:
        classification = "bearish"
    else:
        classification = "neutral"

    return ImpactResult(
        impact_magnitude_raw=round(magnitude, 4),
        signed_impact_raw=round(signed_impact_raw, 4),
        classification_raw=classification,
        freshness_score=round(freshness, 4),
        source_credibility=round(source_credibility, 4),
        signed_direction_raw=round(signed_direction_raw, 4),
    )
