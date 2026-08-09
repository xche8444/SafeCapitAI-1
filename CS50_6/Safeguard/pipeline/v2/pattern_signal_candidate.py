"""Rule-based projection from one pattern occurrence to one signal candidate."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
import hashlib
from math import ceil, floor, isfinite
from pathlib import Path
from typing import Any

import pandas as pd

from .areas_of_interest import AOIType
from .contracts import (
    BreakoutStrength,
    PatternDirection,
    PatternFamily,
    PatternResultV2,
    PatternStatus,
    PatternType,
)
from .market_structure import closed_candles
from .pattern_aoi_matcher import (
    AOIDirectionRelation,
    EvidenceDependency,
    InteractionRole,
    PatternAOIMatchEvidence,
    PatternContextEvidence,
)
from .pattern_knowledge import (
    PatternKnowledgeProfile,
    load_pattern_knowledge_registry,
)


class CandidateMode(str, Enum):
    REVERSAL = "reversal"
    CONTINUATION = "continuation"
    BREAKOUT = "breakout"
    MARKET_STATE = "market_state"
    INDECISION = "indecision"


class CandidateState(str, Enum):
    PROVISIONAL = "provisional"
    ACTIVE = "active"
    INVALIDATED = "invalidated"
    EXPIRED = "expired"
    SUPPRESSED = "suppressed"


class DurationBasis(str, Enum):
    FIXED_BARS = "fixed_bars"
    FORMATION_MULTIPLIER = "formation_multiplier"
    UNTIL_INVALIDATION_OR_BREAKOUT = "until_invalidation_or_breakout"


@dataclass(frozen=True)
class CandidateConfidenceBreakdown:
    structure: float
    confirmation: float
    aoi_context: float
    trend: float
    weighted_base: float
    bonuses: float
    penalties: float
    rule_confidence: float
    notes: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in (
            "structure", "confirmation", "aoi_context", "trend",
            "weighted_base", "bonuses", "penalties", "rule_confidence",
        ):
            value = getattr(self, name)
            if not isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be finite and in [0, 1]")


@dataclass(frozen=True)
class PatternSignalCandidateV2:
    candidate_id: str
    ticker: str
    timeframe: str
    pattern_name: str
    pattern_family: PatternFamily
    pattern_type: PatternType
    candidate_mode: CandidateMode
    priority: str
    direction: PatternDirection
    pattern_status: PatternStatus
    candidate_state: CandidateState
    is_confirmed: bool
    eligible_for_aggregation: bool
    passes_client_aoi_gate: bool
    pattern_start_time: datetime
    structure_known_at: datetime
    confirmation_time: datetime | None
    decision_time: datetime
    decision_index: int
    formation_span_bars: int
    age_bars: int
    expected_effect_min_bars: int
    expected_effect_max_bars: int
    expected_expiry_index: int
    expected_expiry_time: datetime | None
    duration_basis: DurationBasis
    freshness: float
    confidence: CandidateConfidenceBreakdown
    has_eligible_aoi: bool
    primary_aoi_type: AOIType | None
    primary_aoi_relation: AOIDirectionRelation | None
    primary_aoi_strength: float | None
    primary_aoi_distance_atr: float | None
    primary_overlap_ratio: float | None
    primary_dependency_relation: EvidenceDependency | None
    aligned_aoi_count: int
    conflicting_aoi_count: int
    has_independent_confluence: bool
    has_directional_conflict: bool
    breakout_retest_confirmed: bool
    reference_price: float
    invalidation_price: float | None
    target_price: float | None
    reward_risk_ratio: float | None
    breakout_strength: BreakoutStrength | None
    failed_breakout: bool
    reason_codes: tuple[str, ...]
    detector_version: str
    detector_parameter_version: str
    matcher_parameter_version: str
    knowledge_version: str
    projection_version: str = "pattern-signal-candidate-v2.0.0"

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def build_pattern_signal_candidate_v2(
    pattern: PatternResultV2,
    context: PatternContextEvidence,
    df: pd.DataFrame,
    *,
    registry_path: str | Path | None = None,
    evaluation_index: int | None = None,
    time_column: str = "time",
) -> PatternSignalCandidateV2:
    registry = load_pattern_knowledge_registry(registry_path)
    profile = registry.resolve(pattern)
    candles = closed_candles(df, pattern.context, time_column=time_column)
    if candles.empty:
        raise ValueError("cannot build a candidate without closed candles")
    decision_index = context.decision_index
    if decision_index >= len(candles):
        raise ValueError("candidate decision index is outside closed candles")
    current_index = len(candles) - 1 if evaluation_index is None else evaluation_index
    if not decision_index <= current_index < len(candles):
        raise ValueError("evaluation_index must be within the knowable candle range")
    formation_span = pattern.end_index - pattern.start_index + 1
    duration_min, duration_max = _duration(profile, formation_span)
    age = current_index - decision_index
    expiry_index = decision_index + duration_max
    expiry_time = (
        candles.iloc[expiry_index][time_column].to_pydatetime()
        if expiry_index < len(candles)
        else None
    )
    primary = _primary_match(context, profile)
    confidence = _confidence(pattern, context, primary, profile)
    state = _candidate_state(pattern, profile, age, duration_max)
    directional = pattern.direction is not PatternDirection.NEUTRAL
    eligible = state is CandidateState.ACTIVE and directional and profile.standalone_directional
    aligned_aoi = primary is not None and primary.direction_relation is AOIDirectionRelation.ALIGNED
    passes_aoi_gate = eligible and aligned_aoi
    freshness = max(0.0, 1.0 - age / max(duration_max, 1))
    reference = float(candles.iloc[decision_index]["close"])
    reward_risk = _reward_risk(
        pattern.direction, reference, pattern.invalidation_level, pattern.measured_target
    )
    reasons = list(context.reason_codes)
    reasons.extend(_candidate_reasons(pattern, state, primary, passes_aoi_gate))
    return PatternSignalCandidateV2(
        candidate_id=_candidate_id(pattern, decision_index),
        ticker=pattern.context.ticker,
        timeframe=pattern.context.timeframe,
        pattern_name=pattern.pattern_name,
        pattern_family=pattern.family,
        pattern_type=pattern.pattern_type,
        candidate_mode=CandidateMode(profile.candidate_mode),
        priority=profile.priority,
        direction=pattern.direction,
        pattern_status=pattern.status,
        candidate_state=state,
        is_confirmed=pattern.confirmed,
        eligible_for_aggregation=eligible,
        passes_client_aoi_gate=passes_aoi_gate,
        pattern_start_time=pattern.start_time,
        structure_known_at=pattern.structure_end_time,
        confirmation_time=pattern.confirmation_time,
        decision_time=context.decision_time,
        decision_index=decision_index,
        formation_span_bars=formation_span,
        age_bars=age,
        expected_effect_min_bars=duration_min,
        expected_effect_max_bars=duration_max,
        expected_expiry_index=expiry_index,
        expected_expiry_time=expiry_time,
        duration_basis=DurationBasis(profile.duration_model),
        freshness=freshness,
        confidence=confidence,
        has_eligible_aoi=context.has_aoi_context,
        primary_aoi_type=primary.aoi.aoi_type if primary else None,
        primary_aoi_relation=primary.direction_relation if primary else None,
        primary_aoi_strength=primary.aoi.strength if primary else None,
        primary_aoi_distance_atr=primary.distance_atr if primary else None,
        primary_overlap_ratio=(
            max(primary.pattern_overlap_ratio, primary.aoi_overlap_ratio)
            if primary else None
        ),
        primary_dependency_relation=primary.dependency_relation if primary else None,
        aligned_aoi_count=context.aligned_match_count,
        conflicting_aoi_count=context.conflicting_match_count,
        has_independent_confluence=context.has_independent_confluence,
        has_directional_conflict=context.has_directional_conflict,
        breakout_retest_confirmed=any(
            match.aoi.aoi_type is AOIType.BREAKOUT_RETEST
            for match in context.eligible_matches
        ),
        reference_price=reference,
        invalidation_price=pattern.invalidation_level,
        target_price=pattern.measured_target,
        reward_risk_ratio=reward_risk,
        breakout_strength=pattern.breakout.strength if pattern.breakout else None,
        failed_breakout=pattern.status is PatternStatus.FAILED_BREAKOUT,
        reason_codes=tuple(dict.fromkeys(reasons)),
        detector_version=pattern.context.detector_version,
        detector_parameter_version=pattern.context.parameter_version,
        matcher_parameter_version=context.parameter_version,
        knowledge_version=registry.version,
    )


def _duration(
    profile: PatternKnowledgeProfile, formation_span: int
) -> tuple[int, int]:
    if profile.duration_model == DurationBasis.FIXED_BARS.value:
        raw_min, raw_max = profile.duration_min, profile.duration_max
    elif profile.duration_model == DurationBasis.FORMATION_MULTIPLIER.value:
        raw_min = formation_span * profile.duration_min
        raw_max = formation_span * profile.duration_max
    else:
        raw_min, raw_max = profile.duration_min, profile.duration_max
    minimum = max(profile.minimum_duration_bars, floor(raw_min))
    maximum = min(profile.maximum_duration_bars, ceil(raw_max))
    return minimum, max(minimum, maximum)


def _primary_match(
    context: PatternContextEvidence, profile: PatternKnowledgeProfile
) -> PatternAOIMatchEvidence | None:
    try:
        primary_role = InteractionRole(profile.primary_interaction_role)
    except ValueError:
        primary_role = None
    candidates = [
        match for match in context.eligible_matches
        if primary_role is None or match.interaction.role is primary_role
    ]
    if not candidates:
        candidates = list(context.eligible_matches)
    aligned = [
        match for match in candidates
        if match.direction_relation is AOIDirectionRelation.ALIGNED
    ]
    pool = aligned or candidates
    return max(pool, key=lambda item: item.ranking_quality, default=None)


def _confidence(
    pattern: PatternResultV2,
    context: PatternContextEvidence,
    primary: PatternAOIMatchEvidence | None,
    profile: PatternKnowledgeProfile,
) -> CandidateConfidenceBreakdown:
    structure = pattern.confidence.total
    confirmation = pattern.confidence.confirmation
    trend = pattern.confidence.trend_alignment
    aoi_score = 0.5
    notes: list[str] = ["0.5 AOI score is neutral when no eligible AOI exists"]
    if primary is not None:
        overlap = max(primary.pattern_overlap_ratio, primary.aoi_overlap_ratio)
        proximity = 1.0 if primary.distance_atr == 0 else max(0.0, 1.0 - primary.distance_atr / 0.5)
        dependency = {
            EvidenceDependency.INDEPENDENT: 1.0,
            EvidenceDependency.CONTEMPORANEOUS: 0.6,
            EvidenceDependency.SHARED_PIVOTS: 0.4,
            EvidenceDependency.DERIVED_FROM_PATTERN: 0.0,
            EvidenceDependency.FUTURE_EVIDENCE: 0.0,
        }[primary.dependency_relation]
        evidence = primary.aoi.strength * max(overlap, proximity) * dependency
        if primary.direction_relation is AOIDirectionRelation.ALIGNED:
            aoi_score = min(1.0, 0.5 + 0.5 * evidence)
        elif primary.direction_relation is AOIDirectionRelation.CONFLICTING:
            aoi_score = max(0.0, 0.5 - 0.5 * evidence)
    weights = profile.confidence_weights
    base = (
        weights["structure"] * structure
        + weights["confirmation"] * confirmation
        + weights["aoi"] * aoi_score
        + weights["trend"] * trend
    )
    bonuses = 0.0
    if context.has_independent_confluence:
        bonuses += profile.adjustments["independent_confluence_bonus"]
        notes.append("independent AOI confluence bonus applied")
    if any(match.aoi.aoi_type is AOIType.BREAKOUT_RETEST for match in context.eligible_matches):
        bonuses += profile.adjustments["retest_bonus"]
        notes.append("breakout-retest bonus applied")
    penalties = 0.0
    if context.has_directional_conflict:
        penalties += profile.adjustments["directional_conflict_penalty"]
        notes.append("directional AOI conflict penalty applied")
    bonuses = min(1.0, bonuses)
    penalties = min(1.0, penalties)
    total = min(1.0, max(0.0, base + bonuses - penalties))
    return CandidateConfidenceBreakdown(
        structure=structure,
        confirmation=confirmation,
        aoi_context=aoi_score,
        trend=trend,
        weighted_base=base,
        bonuses=bonuses,
        penalties=penalties,
        rule_confidence=total,
        notes=tuple(notes),
    )


def _candidate_state(
    pattern: PatternResultV2,
    profile: PatternKnowledgeProfile,
    age: int,
    maximum_duration: int,
) -> CandidateState:
    if pattern.status is PatternStatus.INVALIDATED:
        return CandidateState.INVALIDATED
    if pattern.status is PatternStatus.EXPIRED or age >= maximum_duration:
        return CandidateState.EXPIRED
    if pattern.status is PatternStatus.FAILED_BREAKOUT:
        return CandidateState.SUPPRESSED
    if pattern.direction is PatternDirection.NEUTRAL or not profile.standalone_directional:
        return CandidateState.PROVISIONAL
    if profile.confirmation_required and not pattern.confirmed:
        return CandidateState.PROVISIONAL
    if pattern.status in {PatternStatus.CONFIRMED, PatternStatus.STRUCTURE_DETECTED}:
        return CandidateState.ACTIVE
    return CandidateState.PROVISIONAL


def _reward_risk(
    direction: PatternDirection,
    reference: float,
    invalidation: float | None,
    target: float | None,
) -> float | None:
    if invalidation is None or target is None:
        return None
    if direction is PatternDirection.BULLISH:
        reward, risk = target - reference, reference - invalidation
    elif direction is PatternDirection.BEARISH:
        reward, risk = reference - target, invalidation - reference
    else:
        return None
    if reward <= 0 or risk <= 0:
        return None
    return reward / risk


def _candidate_reasons(
    pattern: PatternResultV2,
    state: CandidateState,
    primary: PatternAOIMatchEvidence | None,
    passes_aoi_gate: bool,
) -> list[str]:
    reasons = [f"CANDIDATE_{state.value.upper()}"]
    if pattern.confirmed:
        reasons.append("PATTERN_CONFIRMED")
    if primary is None:
        reasons.append("NO_PRIMARY_AOI")
    elif primary.direction_relation is AOIDirectionRelation.ALIGNED:
        reasons.append("PRIMARY_AOI_ALIGNED")
    elif primary.direction_relation is AOIDirectionRelation.CONFLICTING:
        reasons.append("PRIMARY_AOI_CONFLICTING")
    reasons.append(
        "CLIENT_AOI_GATE_PASSED" if passes_aoi_gate else "CLIENT_AOI_GATE_NOT_PASSED"
    )
    return reasons


def _candidate_id(pattern: PatternResultV2, decision_index: int) -> str:
    raw = "|".join((
        pattern.context.ticker,
        pattern.context.timeframe,
        pattern.pattern_name,
        str(pattern.start_index),
        str(decision_index),
        pattern.context.detector_version,
    ))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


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
