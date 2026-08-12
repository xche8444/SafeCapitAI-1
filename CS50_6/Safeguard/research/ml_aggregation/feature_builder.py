"""Convert variable-length V2 candidates into a fixed ML feature vector."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, is_dataclass
from enum import Enum
from math import isfinite
from typing import Any, Iterable

import numpy as np

from .contracts import AggregationFeatureSchema


_GROUP_METRICS = (
    "count",
    "eligible_count",
    "bullish_count",
    "bearish_count",
    "confidence_sum",
    "confidence_max",
    "signed_confidence_sum",
    "aoi_strength_sum",
    "breakout_count",
    "conflict_count",
    "freshness_sum",
)


def _value(candidate: Any, name: str, default: Any = None) -> Any:
    if isinstance(candidate, dict):
        return candidate.get(name, default)
    return getattr(candidate, name, default)


def _text(value: Any) -> str:
    if isinstance(value, Enum):
        value = value.value
    return "" if value is None else str(value).strip().lower()


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if isfinite(result) else default


def _boolean(value: Any) -> float:
    return 1.0 if bool(value) else 0.0


def _direction_sign(candidate: Any) -> float:
    direction = _text(_value(candidate, "direction"))
    if direction in {"bullish", "long", "up", "positive", "1"}:
        return 1.0
    if direction in {"bearish", "short", "down", "negative", "-1"}:
        return -1.0
    return 0.0


def _safe_mean(values: list[float]) -> float:
    return float(np.mean(values)) if values else 0.0


def _safe_max(values: list[float]) -> float:
    return float(np.max(values)) if values else 0.0


def _safe_min(values: list[float]) -> float:
    return float(np.min(values)) if values else 0.0


def _safe_std(values: list[float]) -> float:
    return float(np.std(values)) if values else 0.0


class PatternAggregationFeatureBuilder:
    """Build deterministic features without fitting on target information."""

    def __init__(self, schema: AggregationFeatureSchema):
        self.schema = schema
        self._known_names = set(schema.pattern_names)
        self._known_families = set(schema.pattern_families)

    @staticmethod
    def infer_schema(candidates: Iterable[Any]) -> AggregationFeatureSchema:
        materialized = list(candidates)
        names = sorted({_text(_value(item, "pattern_name")) for item in materialized} - {""})
        families = sorted({_text(_value(item, "pattern_family")) for item in materialized} - {""})
        return AggregationFeatureSchema(tuple(names), tuple(families))

    def feature_names(self) -> tuple[str, ...]:
        probe = self.transform([])
        return tuple(sorted(probe))

    def transform(self, candidates: Iterable[Any]) -> dict[str, float]:
        all_candidates = list(candidates)
        eligible = [item for item in all_candidates if bool(_value(item, "eligible_for_aggregation", False))]
        features: dict[str, float] = {
            "candidate_count": float(len(all_candidates)),
            "eligible_candidate_count": float(len(eligible)),
            "ineligible_candidate_count": float(len(all_candidates) - len(eligible)),
            "eligible_ratio": float(len(eligible) / len(all_candidates)) if all_candidates else 0.0,
        }

        confidence = [_number(_value(item, "confidence")) for item in eligible]
        signs = [_direction_sign(item) for item in eligible]
        signed_confidence = [sign * score for sign, score in zip(signs, confidence)]
        ages = [_number(_value(item, "age_bars")) for item in eligible]
        freshness = [_number(_value(item, "freshness")) for item in eligible]
        formation_span = [_number(_value(item, "formation_span_bars")) for item in eligible]
        aoi_strength = [_number(_value(item, "primary_aoi_strength")) for item in eligible]
        aoi_distance = [_number(_value(item, "primary_aoi_distance_atr")) for item in eligible]
        overlap = [_number(_value(item, "primary_overlap_ratio")) for item in eligible]
        reward_risk = [_number(_value(item, "reward_risk_ratio")) for item in eligible]
        breakout_strength = [_number(_value(item, "breakout_strength")) for item in eligible]
        remaining_life = [
            max(0.0, _number(_value(item, "expected_expiry_index")) - _number(_value(item, "decision_index")))
            for item in eligible
        ]

        features.update({
            "bullish_count": float(sum(sign > 0 for sign in signs)),
            "bearish_count": float(sum(sign < 0 for sign in signs)),
            "neutral_count": float(sum(sign == 0 for sign in signs)),
            "direction_count_imbalance": float(sum(signs)),
            "confidence_sum": float(sum(confidence)),
            "confidence_mean": _safe_mean(confidence),
            "confidence_max": _safe_max(confidence),
            "confidence_std": _safe_std(confidence),
            "signed_confidence_sum": float(sum(signed_confidence)),
            "signed_confidence_mean": _safe_mean(signed_confidence),
            "age_bars_mean": _safe_mean(ages),
            "age_bars_max": _safe_max(ages),
            "freshness_mean": _safe_mean(freshness),
            "freshness_min": _safe_min(freshness),
            "formation_span_mean": _safe_mean(formation_span),
            "formation_span_max": _safe_max(formation_span),
            "remaining_life_mean": _safe_mean(remaining_life),
            "remaining_life_min": _safe_min(remaining_life),
            "aoi_strength_mean": _safe_mean(aoi_strength),
            "aoi_strength_max": _safe_max(aoi_strength),
            "aoi_distance_mean": _safe_mean(aoi_distance),
            "aoi_distance_min": _safe_min(aoi_distance),
            "aoi_overlap_mean": _safe_mean(overlap),
            "aoi_overlap_max": _safe_max(overlap),
            "reward_risk_mean": _safe_mean(reward_risk),
            "reward_risk_max": _safe_max(reward_risk),
            "breakout_strength_mean": _safe_mean(breakout_strength),
            "breakout_strength_max": _safe_max(breakout_strength),
            "confirmed_ratio": _safe_mean([_boolean(_value(item, "is_confirmed")) for item in eligible]),
            "aoi_gate_pass_ratio": _safe_mean([_boolean(_value(item, "passes_client_aoi_gate")) for item in eligible]),
            "eligible_aoi_ratio": _safe_mean([_boolean(_value(item, "has_eligible_aoi")) for item in eligible]),
            "independent_confluence_ratio": _safe_mean([_boolean(_value(item, "has_independent_confluence")) for item in eligible]),
            "directional_conflict_ratio": _safe_mean([_boolean(_value(item, "has_directional_conflict")) for item in eligible]),
            "breakout_retest_ratio": _safe_mean([_boolean(_value(item, "breakout_retest_confirmed")) for item in eligible]),
            "failed_breakout_ratio": _safe_mean([_boolean(_value(item, "failed_breakout")) for item in eligible]),
            "aligned_aoi_count_sum": float(sum(_number(_value(item, "aligned_aoi_count")) for item in eligible)),
            "conflicting_aoi_count_sum": float(sum(_number(_value(item, "conflicting_aoi_count")) for item in eligible)),
        })

        ranked_confidence = sorted(confidence, reverse=True)
        ranked_signed = sorted(signed_confidence, key=abs, reverse=True)
        for k in self.schema.top_k_confidences:
            features[f"top_{k}_confidence_mean"] = _safe_mean(ranked_confidence[:k])
            features[f"top_{k}_signed_confidence_sum"] = float(sum(ranked_signed[:k]))

        grouped: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for item in all_candidates:
            name = _text(_value(item, "pattern_name"))
            family = _text(_value(item, "pattern_family"))
            eligible_flag = bool(_value(item, "eligible_for_aggregation", False))
            confidence_value = _number(_value(item, "confidence")) if eligible_flag else 0.0
            sign = _direction_sign(item) if eligible_flag else 0.0
            for group_type, group_value, vocabulary in (
                ("pattern", name, self._known_names),
                ("family", family, self._known_families),
            ):
                key_value = group_value if group_value in vocabulary else "__other__"
                bucket = grouped[(group_type, key_value)]
                bucket["count"] += 1.0
                bucket["eligible_count"] += float(eligible_flag)
                bucket["bullish_count"] += float(sign > 0)
                bucket["bearish_count"] += float(sign < 0)
                bucket["confidence_sum"] += confidence_value
                bucket["confidence_max"] = max(bucket["confidence_max"], confidence_value)
                bucket["signed_confidence_sum"] += sign * confidence_value
                bucket["aoi_strength_sum"] += _number(_value(item, "primary_aoi_strength")) if eligible_flag else 0.0
                bucket["breakout_count"] += _boolean(_value(item, "breakout_retest_confirmed")) if eligible_flag else 0.0
                bucket["conflict_count"] += _boolean(_value(item, "has_directional_conflict")) if eligible_flag else 0.0
                bucket["freshness_sum"] += _number(_value(item, "freshness")) if eligible_flag else 0.0

        for group_type, vocabulary in (
            ("pattern", (*self.schema.pattern_names, "__other__")),
            ("family", (*self.schema.pattern_families, "__other__")),
        ):
            for group_value in vocabulary:
                bucket = grouped[(group_type, group_value)]
                safe_group = group_value.replace(" ", "_").replace("-", "_")
                for metric in _GROUP_METRICS:
                    features[f"{group_type}__{safe_group}__{metric}"] = float(bucket[metric])

        return features

    def metadata(self) -> dict[str, Any]:
        payload = asdict(self.schema) if is_dataclass(self.schema) else dict(self.schema)
        payload["feature_names"] = self.feature_names()
        return payload
