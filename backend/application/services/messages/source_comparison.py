from __future__ import annotations

from itertools import combinations
from typing import Any, Optional

try:
    from application.services.messages.module_intelligence import normalize_message_module
except Exception:  # pragma: no cover - keeps the pure helper usable in minimal test environments.
    def normalize_message_module(module: Optional[str]) -> str:
        normalized = (module or "news").strip().lower() or "news"
        if normalized not in {"news", "government", "social"}:
            raise ValueError(f"Unsupported message module: {module}")
        return normalized


SUPPORTED_SOURCE_CATEGORIES = ("government", "news", "social")

DEFAULT_SOURCE_WEIGHTS = {
    "government": 0.45,
    "news": 0.35,
    "social": 0.20,
}


def _coerce_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_float(record: dict[str, Any], *keys: str) -> Optional[float]:
    for key in keys:
        value = _coerce_float(record.get(key))
        if value is not None:
            return value
    return None


def _safe_module(record: dict[str, Any]) -> Optional[str]:
    if record.get("message_module") is None:
        return None
    try:
        module = normalize_message_module(record.get("message_module"))
    except ValueError:
        return None
    if module not in SUPPORTED_SOURCE_CATEGORIES:
        return None
    return module


def _sentiment_value(record: dict[str, Any]) -> Optional[float]:
    return _first_float(record, "signed_sentiment", "sentiment_score")


def _record_weight(record: dict[str, Any]) -> float:
    relevance = _first_float(record, "relevance_score", "relevance")
    credibility = _first_float(record, "source_credibility")
    confidence = _first_float(record, "sentiment_confidence", "confidence")
    return max(relevance if relevance is not None else 0.15, 0.15) * max(
        credibility if credibility is not None else 0.30,
        0.30,
    ) * max(confidence if confidence is not None else 0.50, 0.50)


def _label_sentiment(score: Optional[float], neutral_epsilon: float) -> str:
    if score is None:
        return "unknown"
    if score > neutral_epsilon:
        return "positive"
    if score < -neutral_epsilon:
        return "negative"
    return "neutral"


def _normalize_weights(
    source_weights: Optional[dict[str, float]],
) -> dict[str, float]:
    weights = dict(DEFAULT_SOURCE_WEIGHTS)
    if source_weights:
        for category, weight in source_weights.items():
            if category not in SUPPORTED_SOURCE_CATEGORIES:
                continue
            coerced = _coerce_float(weight)
            if coerced is not None and coerced >= 0:
                weights[category] = coerced
    return weights


def _first_asset(records: list[dict[str, Any]]) -> dict[str, Optional[str]]:
    for record in records:
        canonical_asset = record.get("canonical_asset")
        asset_type = record.get("asset_type")
        if canonical_asset is not None or asset_type is not None:
            return {
                "canonical_asset": canonical_asset,
                "asset_type": asset_type,
            }
    return {"canonical_asset": None, "asset_type": None}


def _category_summary(
    records: list[dict[str, Any]],
    *,
    source_weights: dict[str, float],
    min_category_records: int,
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[tuple[float, float]]] = {category: [] for category in SUPPORTED_SOURCE_CATEGORIES}
    for record in records:
        module = _safe_module(record)
        if module is None:
            continue
        sentiment = _sentiment_value(record)
        if sentiment is None:
            continue
        grouped[module].append((sentiment, _record_weight(record)))

    summaries: dict[str, dict[str, Any]] = {}
    for category in SUPPORTED_SOURCE_CATEGORIES:
        values = grouped[category]
        if len(values) < min_category_records:
            summaries[category] = {
                "record_count": len(values),
                "average_sentiment": None,
                "weight": source_weights[category],
                "coverage": "missing",
            }
            continue

        denominator = sum(weight for _sentiment, weight in values)
        average = sum(sentiment * weight for sentiment, weight in values) / denominator if denominator else 0.0
        summaries[category] = {
            "record_count": len(values),
            "average_sentiment": round(average, 4),
            "weight": source_weights[category],
            "coverage": "present",
        }
    return summaries


def _pairwise_disagreement(
    present_sentiments: dict[str, float],
    *,
    neutral_epsilon: float,
) -> tuple[list[dict[str, Any]], float, bool]:
    pairs: list[dict[str, Any]] = []
    max_delta = 0.0
    direction_conflict = False
    for left, right in combinations(present_sentiments.keys(), 2):
        left_value = present_sentiments[left]
        right_value = present_sentiments[right]
        delta = abs(left_value - right_value)
        pair_conflict = (left_value > neutral_epsilon and right_value < -neutral_epsilon) or (
            right_value > neutral_epsilon and left_value < -neutral_epsilon
        )
        max_delta = max(max_delta, delta)
        direction_conflict = direction_conflict or pair_conflict
        pairs.append(
            {
                "categories": [left, right],
                "sentiment_delta": round(delta, 4),
                "direction_conflict": pair_conflict,
            }
        )
    return pairs, round(max_delta, 4), direction_conflict


def _disagreement_level(max_delta: float, direction_conflict: bool) -> str:
    if max_delta >= 0.40 or (direction_conflict and max_delta >= 0.30):
        return "high"
    if max_delta >= 0.20 or direction_conflict:
        return "medium"
    return "low"


def compare_source_sentiment(
    records,
    *,
    source_weights=None,
    min_category_records=1,
    neutral_epsilon=0.05,
) -> dict:
    """Compare already-scored Message Intelligence feed items across source categories."""
    input_records = [record for record in records or [] if isinstance(record, dict)]
    weights = _normalize_weights(source_weights)
    categories = _category_summary(
        input_records,
        source_weights=weights,
        min_category_records=max(int(min_category_records or 1), 1),
    )
    present_sentiments = {
        category: summary["average_sentiment"]
        for category, summary in categories.items()
        if summary["coverage"] == "present" and summary["average_sentiment"] is not None
    }

    limitations: list[str] = []
    missing_categories = [
        category for category, summary in categories.items() if summary["coverage"] != "present"
    ]
    if missing_categories:
        limitations.append("partial source coverage: missing " + ", ".join(missing_categories))

    if present_sentiments:
        present_weight_total = sum(weights[category] for category in present_sentiments) or 1.0
        weights_used = {
            category: round(weights[category] / present_weight_total, 4)
            for category in present_sentiments
        }
        consensus_score = sum(
            present_sentiments[category] * weights_used[category] for category in present_sentiments
        )
        consensus_sentiment = round(consensus_score, 4)
    else:
        weights_used = {}
        consensus_sentiment = None

    if len(present_sentiments) < 2:
        pairs: list[dict[str, Any]] = []
        max_delta: Optional[float] = None
        direction_conflict = False
        level = "unknown"
        review_signal = "partial source coverage"
        if not limitations:
            limitations.append("partial source coverage: fewer than two source categories present")
    else:
        pairs, max_delta, direction_conflict = _pairwise_disagreement(
            present_sentiments,
            neutral_epsilon=float(neutral_epsilon),
        )
        level = _disagreement_level(max_delta, direction_conflict)
        review_signal = (
            "cross-source sentiment disagreement"
            if direction_conflict or level in {"medium", "high"}
            else "source sentiment aligned"
        )

    return {
        "schema_version": "source_comparison.v1",
        "asset": _first_asset(input_records),
        "source_categories": categories,
        "consensus": {
            "sentiment_score": consensus_sentiment,
            "sentiment_label": _label_sentiment(consensus_sentiment, float(neutral_epsilon)),
            "weights_used": weights_used,
        },
        "disagreement": {
            "max_pairwise_sentiment_delta": max_delta,
            "direction_conflict": direction_conflict,
            "level": level,
            "pairs": pairs,
        },
        "limitations": limitations,
        "review_signal": review_signal,
    }
