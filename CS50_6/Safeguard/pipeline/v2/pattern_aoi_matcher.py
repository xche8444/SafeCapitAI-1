"""Causal, explainable matching between V2 patterns and AOI evidence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd

from .areas_of_interest import AOIStatus, AOIType, AreaOfInterestEvidence
from .config import PatternAOIMatcherConfig
from .contracts import (
    PatternDirection,
    PatternFamily,
    PatternResultV2,
    PatternStatus,
    PatternType,
    PivotKind,
)
from .market_structure import closed_candles, true_range_atr


class InteractionRole(str, Enum):
    REVERSAL_ORIGIN = "reversal_origin"
    BREAKOUT_TRIGGER = "breakout_trigger"
    RETEST_AREA = "retest_area"
    CONTINUATION_BASE = "continuation_base"
    FULL_PATTERN_RANGE = "full_pattern_range"


class SpatialRelation(str, Enum):
    INSIDE = "inside"
    CONTAINS = "contains"
    OVERLAPPING = "overlapping"
    NEAR = "near"
    WEAKLY_NEAR = "weakly_near"
    UNRELATED = "unrelated"


class AOIDirectionRelation(str, Enum):
    ALIGNED = "aligned"
    CONFLICTING = "conflicting"
    NEUTRAL = "neutral"
    NOT_APPLICABLE = "not_applicable"


class EvidenceDependency(str, Enum):
    INDEPENDENT = "independent"
    CONTEMPORANEOUS = "contemporaneous"
    SHARED_PIVOTS = "shared_pivots"
    DERIVED_FROM_PATTERN = "derived_from_pattern"
    FUTURE_EVIDENCE = "future_evidence"


@dataclass(frozen=True)
class PatternInteractionArea:
    role: InteractionRole
    lower_price: float
    upper_price: float
    interaction_index: int
    interaction_time: datetime
    source: str
    direction: PatternDirection
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.interaction_index < 0:
            raise ValueError("interaction_index must be non-negative")
        if not np.isfinite(self.lower_price) or not np.isfinite(self.upper_price):
            raise ValueError("interaction bounds must be finite")
        if self.upper_price < self.lower_price:
            raise ValueError("interaction upper bound cannot be below lower bound")
        if not self.source.strip():
            raise ValueError("interaction source must not be empty")


@dataclass(frozen=True)
class PatternAOIMatchEvidence:
    interaction: PatternInteractionArea
    aoi: AreaOfInterestEvidence
    aoi_status_at_decision: AOIStatus
    spatial_relation: SpatialRelation
    direction_relation: AOIDirectionRelation
    dependency_relation: EvidenceDependency
    distance_atr: float
    pattern_overlap_ratio: float
    aoi_overlap_ratio: float
    aoi_age_bars: int
    causality_passed: bool
    eligible_for_context: bool
    ranking_quality: float
    reason_codes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


@dataclass(frozen=True)
class PatternContextEvidence:
    pattern_name: str
    pattern_direction: PatternDirection
    pattern_status: PatternStatus
    decision_index: int
    decision_time: datetime
    interaction_areas: tuple[PatternInteractionArea, ...]
    eligible_matches: tuple[PatternAOIMatchEvidence, ...]
    rejected_matches: tuple[PatternAOIMatchEvidence, ...]
    best_aligned_match: PatternAOIMatchEvidence | None
    best_conflicting_match: PatternAOIMatchEvidence | None
    aligned_match_count: int
    conflicting_match_count: int
    independent_match_count: int
    shared_evidence_count: int
    has_aoi_context: bool
    has_independent_confluence: bool
    has_directional_conflict: bool
    reason_codes: tuple[str, ...]
    parameter_version: str

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def match_pattern_to_aois_v2(
    pattern: PatternResultV2,
    aois: tuple[AreaOfInterestEvidence, ...],
    df: pd.DataFrame,
    config: PatternAOIMatcherConfig | None = None,
    *,
    time_column: str = "time",
) -> PatternContextEvidence:
    """Match one pattern to AOIs that were knowable at its decision time."""

    cfg = config or PatternAOIMatcherConfig()
    candles = closed_candles(df, pattern.context, time_column=time_column)
    if candles.empty:
        raise ValueError("cannot match a pattern without closed candles")
    atr = true_range_atr(candles).to_numpy(dtype=float)
    decision_index = (
        pattern.confirmation_index
        if pattern.confirmation_index is not None
        else pattern.end_index
    )
    if decision_index >= len(candles):
        raise ValueError("pattern decision_index is outside the closed-candle frame")
    decision_time = (
        pattern.confirmation_time
        if pattern.confirmation_time is not None
        else pattern.structure_end_time
    )
    interaction_areas = _interaction_areas(
        pattern, candles, atr, cfg, time_column, decision_index
    )
    matches = [
        _evaluate_match(pattern, area, aoi, candles, atr, cfg, decision_index)
        for area in interaction_areas
        for aoi in aois
    ]
    eligible = _limit_by_role(
        [match for match in matches if match.eligible_for_context], cfg
    )
    selected_ids = {id(match) for match in eligible}
    rejected = [
        match
        for match in matches
        if not match.eligible_for_context or id(match) not in selected_ids
    ]
    aligned = [
        match
        for match in eligible
        if match.direction_relation is AOIDirectionRelation.ALIGNED
    ]
    conflicting = [
        match
        for match in eligible
        if match.direction_relation is AOIDirectionRelation.CONFLICTING
    ]
    independent = [
        match
        for match in eligible
        if match.dependency_relation is EvidenceDependency.INDEPENDENT
    ]
    shared = [
        match
        for match in eligible
        if match.dependency_relation in {
            EvidenceDependency.SHARED_PIVOTS,
            EvidenceDependency.DERIVED_FROM_PATTERN,
            EvidenceDependency.CONTEMPORANEOUS,
        }
    ]
    context_reasons: list[str] = []
    if not eligible:
        context_reasons.append("NO_ELIGIBLE_AOI")
    if aligned:
        context_reasons.append("DIRECTION_ALIGNED")
    if conflicting:
        context_reasons.append("DIRECTION_CONFLICTING")
    if any(
        match.aoi.aoi_type is AOIType.CONFLUENCE
        and match.dependency_relation is EvidenceDependency.INDEPENDENT
        for match in eligible
    ):
        context_reasons.append("MULTIPLE_AOI_CONFLUENCE")
    if pattern.status is not PatternStatus.CONFIRMED:
        context_reasons.append("PATTERN_NOT_CONFIRMED")

    return PatternContextEvidence(
        pattern_name=pattern.pattern_name,
        pattern_direction=pattern.direction,
        pattern_status=pattern.status,
        decision_index=decision_index,
        decision_time=decision_time,
        interaction_areas=tuple(interaction_areas),
        eligible_matches=tuple(eligible),
        rejected_matches=tuple(rejected),
        best_aligned_match=_best(aligned),
        best_conflicting_match=_best(conflicting),
        aligned_match_count=len(aligned),
        conflicting_match_count=len(conflicting),
        independent_match_count=len(independent),
        shared_evidence_count=len(shared),
        has_aoi_context=bool(eligible),
        has_independent_confluence=any(
            match.aoi.aoi_type is AOIType.CONFLUENCE
            and match.dependency_relation is EvidenceDependency.INDEPENDENT
            for match in eligible
        ),
        has_directional_conflict=bool(conflicting),
        reason_codes=tuple(context_reasons),
        parameter_version=cfg.parameter_version,
    )


def _interaction_areas(
    pattern: PatternResultV2,
    candles: pd.DataFrame,
    atr: np.ndarray,
    cfg: PatternAOIMatcherConfig,
    time_column: str,
    decision_index: int,
) -> list[PatternInteractionArea]:
    areas: list[PatternInteractionArea] = []
    padding = cfg.interaction_padding_atr * max(float(atr[decision_index]), 1e-12)

    if pattern.completion_zone is not None:
        areas.append(_area(
            InteractionRole.REVERSAL_ORIGIN,
            pattern.completion_zone.lower_price,
            pattern.completion_zone.upper_price,
            pattern.end_index,
            candles,
            time_column,
            "completion_zone",
            pattern.direction,
        ))
    elif pattern.family is PatternFamily.CANDLESTICK:
        areas.append(_candlestick_area(
            pattern, candles, time_column, padding
        ))
    elif pattern.pattern_type is PatternType.REVERSAL and pattern.pivots:
        relevant_kind = (
            PivotKind.LOW
            if pattern.direction is PatternDirection.BULLISH
            else PivotKind.HIGH
        )
        relevant = [pivot for pivot in pattern.pivots if pivot.kind is relevant_kind]
        if relevant:
            prices = [pivot.price for pivot in relevant]
            areas.append(_area(
                InteractionRole.REVERSAL_ORIGIN,
                min(prices) - padding,
                max(prices) + padding,
                relevant[-1].occurrence_index,
                candles,
                time_column,
                "directional_reversal_pivots",
                pattern.direction,
                {"pivot_labels": tuple(pivot.label for pivot in relevant)},
            ))
    elif pattern.pattern_type is PatternType.CONTINUATION and pattern.pivots:
        base = pattern.pivots[-min(3, len(pattern.pivots)):]
        prices = [pivot.price for pivot in base]
        areas.append(_area(
            InteractionRole.CONTINUATION_BASE,
            min(prices) - padding,
            max(prices) + padding,
            base[-1].occurrence_index,
            candles,
            time_column,
            "terminal_continuation_pivots",
            pattern.direction,
        ))

    if pattern.breakout is not None:
        trigger_padding = cfg.interaction_padding_atr * max(
            float(atr[pattern.breakout.candle_index]), 1e-12
        )
        areas.append(_area(
            InteractionRole.BREAKOUT_TRIGGER,
            pattern.breakout.boundary_value - trigger_padding,
            pattern.breakout.boundary_value + trigger_padding,
            pattern.breakout.candle_index,
            candles,
            time_column,
            "confirmed_breakout_boundary",
            pattern.breakout.direction,
        ))
    return areas


def _candlestick_area(
    pattern: PatternResultV2,
    candles: pd.DataFrame,
    time_column: str,
    padding: float,
) -> PatternInteractionArea:
    frame = candles.iloc[pattern.start_index:pattern.end_index + 1]
    low = float(frame["low"].min())
    high = float(frame["high"].max())
    opens = (
        pd.to_numeric(frame["open"], errors="coerce")
        if "open" in frame.columns
        else frame["close"]
    )
    body_low = float(pd.concat([opens, frame["close"]], axis=1).min(axis=1).min())
    body_high = float(pd.concat([opens, frame["close"]], axis=1).max(axis=1).max())
    if pattern.direction is PatternDirection.BULLISH:
        area_low, area_high = low - padding, body_low + padding
    elif pattern.direction is PatternDirection.BEARISH:
        area_low, area_high = body_high - padding, high + padding
    else:
        area_low, area_high = low - padding, high + padding
    return _area(
        InteractionRole.REVERSAL_ORIGIN,
        area_low,
        area_high,
        pattern.end_index,
        candles,
        time_column,
        "candlestick_reaction_range",
        pattern.direction,
    )


def _evaluate_match(
    pattern: PatternResultV2,
    interaction: PatternInteractionArea,
    aoi: AreaOfInterestEvidence,
    candles: pd.DataFrame,
    atr: np.ndarray,
    cfg: PatternAOIMatcherConfig,
    decision_index: int,
) -> PatternAOIMatchEvidence:
    reasons: list[str] = []
    dependency = _dependency(pattern, interaction, aoi, decision_index)
    causality_passed = dependency is not EvidenceDependency.FUTURE_EVIDENCE
    if not causality_passed:
        reasons.append("AOI_CREATED_AFTER_DECISION")
        if aoi.aoi_type is AOIType.BREAKOUT_RETEST:
            reasons.append("BREAKOUT_RETEST_NOT_YET_KNOWN")
    status_at_decision = _status_at_decision(aoi, decision_index)
    if status_at_decision is AOIStatus.INVALIDATED:
        reasons.append("AOI_INVALIDATED_BEFORE_DECISION")

    relation, distance_atr, pattern_overlap, aoi_overlap = _spatial_relation(
        interaction, aoi, max(float(atr[interaction.interaction_index]), 1e-12), cfg
    )
    if relation in {SpatialRelation.INSIDE, SpatialRelation.CONTAINS, SpatialRelation.OVERLAPPING}:
        reasons.append("AOI_OVERLAPS_PATTERN")
    elif relation in {SpatialRelation.NEAR, SpatialRelation.WEAKLY_NEAR}:
        reasons.append("AOI_NEAR_PATTERN")
    else:
        reasons.append("AOI_TOO_FAR")

    direction_relation = _direction_relation(interaction.direction, aoi.direction)
    if direction_relation is AOIDirectionRelation.ALIGNED:
        reasons.append("DIRECTION_ALIGNED")
    elif direction_relation is AOIDirectionRelation.CONFLICTING:
        reasons.append("DIRECTION_CONFLICTING")
    else:
        reasons.append("AOI_DIRECTION_NEUTRAL")
    dependency_reason = {
        EvidenceDependency.INDEPENDENT: "INDEPENDENT_EVIDENCE",
        EvidenceDependency.CONTEMPORANEOUS: "CONTEMPORANEOUS_EVIDENCE",
        EvidenceDependency.SHARED_PIVOTS: "SHARED_PATTERN_PIVOTS",
        EvidenceDependency.DERIVED_FROM_PATTERN: "AOI_DERIVED_FROM_PATTERN",
        EvidenceDependency.FUTURE_EVIDENCE: "FUTURE_EVIDENCE",
    }[dependency]
    reasons.append(dependency_reason)

    spatially_related = relation is not SpatialRelation.UNRELATED
    overlap_qualified = (
        relation not in {
            SpatialRelation.INSIDE,
            SpatialRelation.CONTAINS,
            SpatialRelation.OVERLAPPING,
        }
        or max(pattern_overlap, aoi_overlap) >= cfg.minimum_overlap_ratio
    )
    lifecycle_eligible = pattern.status in {
        PatternStatus.STRUCTURE_DETECTED,
        PatternStatus.CONFIRMED,
        PatternStatus.FAILED_BREAKOUT,
    } or (
        cfg.include_awaiting_confirmation
        and pattern.status is PatternStatus.AWAITING_CONFIRMATION
    )
    eligible = (
        causality_passed
        and status_at_decision is not AOIStatus.INVALIDATED
        and spatially_related
        and overlap_qualified
        and lifecycle_eligible
        and dependency is not EvidenceDependency.DERIVED_FROM_PATTERN
    )
    if not lifecycle_eligible:
        reasons.append("PATTERN_NOT_ACTIONABLE")
    quality = _ranking_quality(
        relation, distance_atr, pattern_overlap, aoi_overlap, aoi, dependency, cfg
    )
    return PatternAOIMatchEvidence(
        interaction=interaction,
        aoi=aoi,
        aoi_status_at_decision=status_at_decision,
        spatial_relation=relation,
        direction_relation=direction_relation,
        dependency_relation=dependency,
        distance_atr=distance_atr,
        pattern_overlap_ratio=pattern_overlap,
        aoi_overlap_ratio=aoi_overlap,
        aoi_age_bars=max(0, decision_index - aoi.created_index),
        causality_passed=causality_passed,
        eligible_for_context=eligible,
        ranking_quality=quality,
        reason_codes=tuple(reasons),
    )


def _dependency(
    pattern: PatternResultV2,
    interaction: PatternInteractionArea,
    aoi: AreaOfInterestEvidence,
    decision_index: int,
) -> EvidenceDependency:
    if aoi.created_index > decision_index:
        return EvidenceDependency.FUTURE_EVIDENCE
    pattern_indices = {pivot.occurrence_index for pivot in pattern.pivots}
    aoi_indices = {pivot.occurrence_index for pivot in aoi.pivots}
    shared = pattern_indices.intersection(aoi_indices)
    if aoi_indices and len(shared) == len(aoi_indices) and len(shared) >= 2:
        return EvidenceDependency.DERIVED_FROM_PATTERN
    if shared:
        return EvidenceDependency.SHARED_PIVOTS
    if aoi.created_index >= interaction.interaction_index:
        return EvidenceDependency.CONTEMPORANEOUS
    return EvidenceDependency.INDEPENDENT


def _status_at_decision(
    aoi: AreaOfInterestEvidence, decision_index: int
) -> AOIStatus:
    if aoi.invalidation_index is not None and aoi.invalidation_index <= decision_index:
        return AOIStatus.INVALIDATED
    if (
        aoi.status is AOIStatus.RETEST_CONFIRMED
        and aoi.retest_index is not None
        and aoi.retest_index <= decision_index
    ):
        return AOIStatus.RETEST_CONFIRMED
    return AOIStatus.ACTIVE


def _spatial_relation(
    interaction: PatternInteractionArea,
    aoi: AreaOfInterestEvidence,
    local_atr: float,
    cfg: PatternAOIMatcherConfig,
) -> tuple[SpatialRelation, float, float, float]:
    low = max(interaction.lower_price, aoi.lower_price)
    high = min(interaction.upper_price, aoi.upper_price)
    intersection = max(0.0, high - low)
    pattern_width = max(interaction.upper_price - interaction.lower_price, 1e-12)
    aoi_width = max(aoi.upper_price - aoi.lower_price, 1e-12)
    pattern_overlap = min(1.0, intersection / pattern_width)
    aoi_overlap = min(1.0, intersection / aoi_width)
    if intersection > 0:
        if interaction.lower_price >= aoi.lower_price and interaction.upper_price <= aoi.upper_price:
            relation = SpatialRelation.INSIDE
        elif aoi.lower_price >= interaction.lower_price and aoi.upper_price <= interaction.upper_price:
            relation = SpatialRelation.CONTAINS
        else:
            relation = SpatialRelation.OVERLAPPING
        return relation, 0.0, pattern_overlap, aoi_overlap
    gap = max(
        aoi.lower_price - interaction.upper_price,
        interaction.lower_price - aoi.upper_price,
        0.0,
    )
    distance = gap / local_atr
    if distance <= cfg.strong_proximity_atr:
        relation = SpatialRelation.NEAR
    elif distance <= cfg.maximum_match_distance_atr:
        relation = SpatialRelation.WEAKLY_NEAR
    else:
        relation = SpatialRelation.UNRELATED
    return relation, distance, 0.0, 0.0


def _direction_relation(
    pattern_direction: PatternDirection, aoi_direction: PatternDirection
) -> AOIDirectionRelation:
    if pattern_direction is PatternDirection.NEUTRAL:
        return AOIDirectionRelation.NOT_APPLICABLE
    if aoi_direction is PatternDirection.NEUTRAL:
        return AOIDirectionRelation.NEUTRAL
    if pattern_direction is aoi_direction:
        return AOIDirectionRelation.ALIGNED
    return AOIDirectionRelation.CONFLICTING


def _ranking_quality(
    relation: SpatialRelation,
    distance: float,
    pattern_overlap: float,
    aoi_overlap: float,
    aoi: AreaOfInterestEvidence,
    dependency: EvidenceDependency,
    cfg: PatternAOIMatcherConfig,
) -> float:
    proximity = (
        1.0
        if distance == 0.0
        else max(0.0, 1.0 - distance / max(cfg.maximum_match_distance_atr, 1e-12))
    )
    overlap = max(pattern_overlap, aoi_overlap)
    independence = {
        EvidenceDependency.INDEPENDENT: 1.0,
        EvidenceDependency.CONTEMPORANEOUS: 0.6,
        EvidenceDependency.SHARED_PIVOTS: 0.4,
        EvidenceDependency.DERIVED_FROM_PATTERN: 0.0,
        EvidenceDependency.FUTURE_EVIDENCE: 0.0,
    }[dependency]
    if relation is SpatialRelation.UNRELATED:
        proximity = 0.0
    return min(
        1.0,
        0.35 * proximity + 0.25 * overlap + 0.25 * aoi.strength + 0.15 * independence,
    )


def _limit_by_role(
    matches: list[PatternAOIMatchEvidence], cfg: PatternAOIMatcherConfig
) -> list[PatternAOIMatchEvidence]:
    selected: list[PatternAOIMatchEvidence] = []
    for role in InteractionRole:
        role_matches = [match for match in matches if match.interaction.role is role]
        role_matches.sort(key=lambda item: item.ranking_quality, reverse=True)
        selected.extend(role_matches[:cfg.maximum_matches_per_role])
    return selected


def _best(
    matches: list[PatternAOIMatchEvidence],
) -> PatternAOIMatchEvidence | None:
    return max(matches, key=lambda item: item.ranking_quality, default=None)


def _area(
    role: InteractionRole,
    low: float,
    high: float,
    index: int,
    candles: pd.DataFrame,
    time_column: str,
    source: str,
    direction: PatternDirection,
    metadata: dict[str, Any] | None = None,
) -> PatternInteractionArea:
    return PatternInteractionArea(
        role=role,
        lower_price=min(low, high),
        upper_price=max(low, high),
        interaction_index=index,
        interaction_time=candles.iloc[index][time_column].to_pydatetime(),
        source=source,
        direction=direction,
        metadata=metadata or {},
    )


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
