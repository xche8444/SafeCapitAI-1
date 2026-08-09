"""Horizon-aware human-like linear aggregation of active V2 candidates."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
import json
from math import isfinite
from pathlib import Path
from typing import Any, Iterable

from .contracts import PatternDirection
from .pattern_signal_candidate import (
    CandidateMode,
    CandidateState,
    PatternSignalCandidateV2,
)


class AggregatedDirection(str, Enum):
    STRONG_BULLISH = "strong_bullish"
    BULLISH = "bullish"
    NEUTRAL = "neutral"
    BEARISH = "bearish"
    STRONG_BEARISH = "strong_bearish"


@dataclass(frozen=True)
class CandidateContribution:
    candidate_id: str
    pattern_name: str
    direction: PatternDirection
    rule_confidence: float
    freshness: float
    horizon_affinity: float
    signed_contribution: float
    passes_client_aoi_gate: bool

    def __post_init__(self) -> None:
        for name in ("rule_confidence", "freshness", "horizon_affinity"):
            value = getattr(self, name)
            if not isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be finite and in [0, 1]")
        if not isfinite(self.signed_contribution):
            raise ValueError("signed_contribution must be finite")


@dataclass(frozen=True)
class RuleBasedAggregationResultV2:
    ticker: str
    source_timeframe: str
    horizon: str
    horizon_source_bars: int
    as_of_time: datetime
    direction: AggregatedDirection
    direction_score: float
    final_confidence: float
    bullish_support: float
    bearish_support: float
    gross_evidence: float
    conflict_ratio: float
    indecision_strength: float
    evidence_strength: float
    actionable: bool
    abstain: bool
    contributions: tuple[CandidateContribution, ...]
    active_candidate_ids: tuple[str, ...]
    indecision_candidate_ids: tuple[str, ...]
    excluded_candidate_ids: tuple[str, ...]
    duplicate_candidate_ids: tuple[str, ...]
    reason_codes: tuple[str, ...]
    parameter_version: str

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def aggregate_candidates_v2(
    candidates: Iterable[PatternSignalCandidateV2],
    *,
    horizon: str,
    as_of_time: datetime,
    rules_path: str | Path | None = None,
    horizon_source_bars: int | None = None,
) -> RuleBasedAggregationResultV2:
    """Aggregate every distinct active candidate without financial clustering."""

    rules = _load_rules(rules_path)
    if horizon not in rules["horizons"]:
        raise KeyError(f"unknown aggregation horizon: {horizon}")
    target_bars = (
        horizon_source_bars
        if horizon_source_bars is not None
        else int(rules["horizons"][horizon]["target_source_bars"])
    )
    if target_bars < 1:
        raise ValueError("horizon_source_bars must be positive")
    unique, duplicate_ids = _deduplicate_exact(candidates)
    if not unique:
        return _empty_result(
            horizon, target_bars, as_of_time, rules, duplicate_ids
        )
    tickers = {candidate.ticker for candidate in unique}
    timeframes = {candidate.timeframe for candidate in unique}
    if len(tickers) != 1 or len(timeframes) != 1:
        raise ValueError("one aggregation run requires one ticker and source timeframe")

    contributions: list[CandidateContribution] = []
    indecision_ids: list[str] = []
    excluded_ids: list[str] = []
    indecision_evidence = 0.0

    for candidate in unique:
        if candidate.decision_time > as_of_time:
            excluded_ids.append(candidate.candidate_id)
            continue
        affinity = _horizon_affinity(candidate, target_bars)
        if _is_directional_active(candidate) and affinity > 0.0:
            sign = 1.0 if candidate.direction is PatternDirection.BULLISH else -1.0
            contribution = (
                sign
                * candidate.confidence.rule_confidence
                * candidate.freshness
                * affinity
            )
            contributions.append(CandidateContribution(
                candidate_id=candidate.candidate_id,
                pattern_name=candidate.pattern_name,
                direction=candidate.direction,
                rule_confidence=candidate.confidence.rule_confidence,
                freshness=candidate.freshness,
                horizon_affinity=affinity,
                signed_contribution=contribution,
                passes_client_aoi_gate=candidate.passes_client_aoi_gate,
            ))
        elif _is_live_indecision(candidate) and affinity > 0.0:
            indecision_ids.append(candidate.candidate_id)
            indecision_evidence += (
                candidate.confidence.rule_confidence
                * candidate.freshness
                * affinity
            )
        else:
            excluded_ids.append(candidate.candidate_id)

    bullish = sum(
        item.signed_contribution
        for item in contributions
        if item.signed_contribution > 0
    )
    bearish = sum(
        -item.signed_contribution
        for item in contributions
        if item.signed_contribution < 0
    )
    gross = bullish + bearish
    thresholds = rules["thresholds"]
    direction_score = (bullish - bearish) / gross if gross > 0 else 0.0
    conflict = 2.0 * min(bullish, bearish) / gross if gross > 0 else 0.0
    indecision_strength = min(
        1.0,
        indecision_evidence / float(thresholds["evidence_saturation"]),
    )
    evidence_strength = min(
        1.0,
        gross / float(thresholds["evidence_saturation"]),
    )
    consensus = 1.0 - conflict
    final_confidence = (
        evidence_strength
        * consensus
        * (1.0 - float(thresholds["indecision_penalty"]) * indecision_strength)
    )
    direction = _direction(direction_score, thresholds)
    dominant_sign = (
        PatternDirection.BULLISH
        if direction_score > 0
        else PatternDirection.BEARISH
        if direction_score < 0
        else PatternDirection.NEUTRAL
    )
    dominant_aoi_gate = any(
        item.direction is dominant_sign and item.passes_client_aoi_gate
        for item in contributions
    )
    enough_evidence = gross >= float(thresholds["minimum_gross_evidence"])
    acceptable_conflict = conflict <= float(
        thresholds["maximum_actionable_conflict"]
    )
    enough_confidence = final_confidence >= float(
        thresholds["minimum_actionable_confidence"]
    )
    directional = direction is not AggregatedDirection.NEUTRAL
    actionable = (
        directional
        and enough_evidence
        and acceptable_conflict
        and enough_confidence
        and dominant_aoi_gate
    )
    reasons = _reason_codes(
        contributions=contributions,
        direction=direction,
        enough_evidence=enough_evidence,
        acceptable_conflict=acceptable_conflict,
        enough_confidence=enough_confidence,
        dominant_aoi_gate=dominant_aoi_gate,
        indecision_strength=indecision_strength,
    )
    return RuleBasedAggregationResultV2(
        ticker=next(iter(tickers)),
        source_timeframe=next(iter(timeframes)),
        horizon=horizon,
        horizon_source_bars=target_bars,
        as_of_time=as_of_time,
        direction=direction,
        direction_score=direction_score,
        final_confidence=final_confidence,
        bullish_support=bullish,
        bearish_support=bearish,
        gross_evidence=gross,
        conflict_ratio=conflict,
        indecision_strength=indecision_strength,
        evidence_strength=evidence_strength,
        actionable=actionable,
        abstain=not actionable,
        contributions=tuple(contributions),
        active_candidate_ids=tuple(item.candidate_id for item in contributions),
        indecision_candidate_ids=tuple(indecision_ids),
        excluded_candidate_ids=tuple(excluded_ids),
        duplicate_candidate_ids=tuple(duplicate_ids),
        reason_codes=tuple(reasons),
        parameter_version=rules["version"],
    )


def _horizon_affinity(
    candidate: PatternSignalCandidateV2, target_bars: int
) -> float:
    remaining_min = max(0, candidate.expected_effect_min_bars - candidate.age_bars)
    remaining_max = max(0, candidate.expected_effect_max_bars - candidate.age_bars)
    if remaining_max <= 0:
        return 0.0
    if remaining_min <= target_bars <= remaining_max:
        return 1.0
    if target_bars < remaining_min:
        return target_bars / max(remaining_min, 1)
    return remaining_max / target_bars


def _is_directional_active(candidate: PatternSignalCandidateV2) -> bool:
    return (
        candidate.candidate_state is CandidateState.ACTIVE
        and candidate.eligible_for_aggregation
        and candidate.direction is not PatternDirection.NEUTRAL
    )


def _is_live_indecision(candidate: PatternSignalCandidateV2) -> bool:
    return (
        candidate.candidate_state is CandidateState.PROVISIONAL
        and candidate.candidate_mode is CandidateMode.INDECISION
    )


def _direction(score: float, thresholds: dict[str, float]) -> AggregatedDirection:
    strong = float(thresholds["strong_direction"])
    directional = float(thresholds["direction"])
    if score >= strong:
        return AggregatedDirection.STRONG_BULLISH
    if score >= directional:
        return AggregatedDirection.BULLISH
    if score <= -strong:
        return AggregatedDirection.STRONG_BEARISH
    if score <= -directional:
        return AggregatedDirection.BEARISH
    return AggregatedDirection.NEUTRAL


def _deduplicate_exact(
    candidates: Iterable[PatternSignalCandidateV2],
) -> tuple[list[PatternSignalCandidateV2], list[str]]:
    unique: dict[str, PatternSignalCandidateV2] = {}
    duplicates: list[str] = []
    for candidate in candidates:
        if candidate.candidate_id in unique:
            duplicates.append(candidate.candidate_id)
            continue
        unique[candidate.candidate_id] = candidate
    return list(unique.values()), duplicates


def _reason_codes(
    *,
    contributions: list[CandidateContribution],
    direction: AggregatedDirection,
    enough_evidence: bool,
    acceptable_conflict: bool,
    enough_confidence: bool,
    dominant_aoi_gate: bool,
    indecision_strength: float,
) -> list[str]:
    reasons = ["ALL_DISTINCT_ACTIVE_CANDIDATES_COUNTED"]
    if not contributions:
        reasons.append("NO_ACTIVE_DIRECTIONAL_CANDIDATES")
    if direction is AggregatedDirection.NEUTRAL:
        reasons.append("NO_DOMINANT_DIRECTION")
    if not enough_evidence:
        reasons.append("INSUFFICIENT_GROSS_EVIDENCE")
    if not acceptable_conflict:
        reasons.append("HIGH_DIRECTIONAL_CONFLICT")
    if not enough_confidence:
        reasons.append("LOW_FINAL_CONFIDENCE")
    if not dominant_aoi_gate:
        reasons.append("NO_DOMINANT_AOI_GATED_CANDIDATE")
    if indecision_strength > 0:
        reasons.append("INDECISION_EVIDENCE_PRESENT")
    return reasons


def _empty_result(
    horizon: str,
    target_bars: int,
    as_of_time: datetime,
    rules: dict[str, Any],
    duplicate_ids: list[str],
) -> RuleBasedAggregationResultV2:
    return RuleBasedAggregationResultV2(
        ticker="unknown",
        source_timeframe=rules["horizons"][horizon]["recommended_source_timeframe"],
        horizon=horizon,
        horizon_source_bars=target_bars,
        as_of_time=as_of_time,
        direction=AggregatedDirection.NEUTRAL,
        direction_score=0.0,
        final_confidence=0.0,
        bullish_support=0.0,
        bearish_support=0.0,
        gross_evidence=0.0,
        conflict_ratio=0.0,
        indecision_strength=0.0,
        evidence_strength=0.0,
        actionable=False,
        abstain=True,
        contributions=(),
        active_candidate_ids=(),
        indecision_candidate_ids=(),
        excluded_candidate_ids=(),
        duplicate_candidate_ids=tuple(duplicate_ids),
        reason_codes=("NO_CANDIDATES",),
        parameter_version=rules["version"],
    )


def _load_rules(path: str | Path | None) -> dict[str, Any]:
    rules_path = Path(path) if path is not None else Path(__file__).with_name(
        "aggregation_rules_v2.json"
    )
    return json.loads(rules_path.read_text(encoding="utf-8"))


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value
