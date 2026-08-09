"""Causal V2 Head and Shoulders family detectors."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from ..boundaries import evaluate_breakthrough, fit_sloped_boundary
from ..config import (
    BoundaryConfig,
    HeadShouldersConfig,
    MarketStructureConfig,
)
from ..contracts import (
    ConfidenceBreakdown,
    DetectionContext,
    PatternDirection,
    PatternFamily,
    PatternResultV2,
    PatternStatus,
    PatternType,
    PivotEvidence,
    PivotKind,
    TrendContext,
    TrendDirection,
)
from ..market_structure import (
    MarketStructurePoint,
    StructureLabel,
    classify_market_structure,
    closed_candles,
    true_range_atr,
)


def detect_head_and_shoulders_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    pattern_config: HeadShouldersConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    """Detect bearish H&S structures and closed-candle neckline breakdowns."""

    return _detect(
        df,
        context,
        inverse=False,
        pattern_config=pattern_config,
        structure_config=structure_config,
        boundary_config=boundary_config,
        time_column=time_column,
    )


def detect_inverse_head_and_shoulders_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    pattern_config: HeadShouldersConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    """Detect bullish inverse H&S structures and neckline breakthroughs."""

    return _detect(
        df,
        context,
        inverse=True,
        pattern_config=pattern_config,
        structure_config=structure_config,
        boundary_config=boundary_config,
        time_column=time_column,
    )


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    inverse: bool,
    pattern_config: HeadShouldersConfig | None,
    structure_config: MarketStructureConfig | None,
    boundary_config: BoundaryConfig | None,
    time_column: str,
) -> tuple[PatternResultV2, ...]:
    pattern_cfg = pattern_config or HeadShouldersConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return ()

    structure = classify_market_structure(
        df,
        context,
        structure_cfg,
        time_column=time_column,
    )
    points = structure.points
    if len(points) < 5 + pattern_cfg.minimum_pretrend_points:
        return ()

    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    expected_kinds = (
        (PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW)
        if inverse
        else (PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH)
    )
    results: list[PatternResultV2] = []

    for start in range(pattern_cfg.minimum_pretrend_points, len(points) - 4):
        sequence = points[start:start + 5]
        pivots = tuple(point.pivot for point in sequence)
        if tuple(p.kind for p in pivots) != expected_kinds:
            continue

        left_shoulder, neckline_1, head, neckline_2, right_shoulder = pivots
        pre_points = points[max(0, start - pattern_cfg.minimum_pretrend_points):start]
        expected_pretrend = TrendDirection.DOWN if inverse else TrendDirection.UP
        observed_pretrend = _pretrend_regime(pre_points)
        if observed_pretrend is not expected_pretrend:
            continue

        span = right_shoulder.occurrence_index - left_shoulder.occurrence_index
        if not (
            pattern_cfg.minimum_pattern_span_bars
            <= span
            <= pattern_cfg.maximum_pattern_span_bars
        ):
            continue

        leg_widths = (
            neckline_1.occurrence_index - left_shoulder.occurrence_index,
            head.occurrence_index - neckline_1.occurrence_index,
            neckline_2.occurrence_index - head.occurrence_index,
            right_shoulder.occurrence_index - neckline_2.occurrence_index,
        )
        if min(leg_widths) < pattern_cfg.minimum_leg_bars:
            continue

        local_atr = max(float(atr[head.occurrence_index]), 1e-12)
        head_prominence = _head_prominence_atr(
            left_shoulder,
            head,
            right_shoulder,
            local_atr,
            inverse,
        )
        if head_prominence < pattern_cfg.minimum_head_prominence_atr:
            continue

        shoulder_difference = abs(
            left_shoulder.price - right_shoulder.price
        ) / local_atr
        if shoulder_difference > pattern_cfg.maximum_shoulder_difference_atr:
            continue

        left_span = head.occurrence_index - left_shoulder.occurrence_index
        right_span = right_shoulder.occurrence_index - head.occurrence_index
        time_symmetry = min(left_span, right_span) / max(left_span, right_span)
        if time_symmetry < pattern_cfg.minimum_time_symmetry:
            continue

        neckline = fit_sloped_boundary(
            (neckline_1, neckline_2),
            name="neckline",
            atr_reference=local_atr,
            config=boundary_cfg,
        )
        neckline_slope_atr = abs(neckline.slope) / local_atr
        if neckline_slope_atr > pattern_cfg.maximum_neckline_slope_atr_per_bar:
            continue

        direction = (
            PatternDirection.BULLISH if inverse else PatternDirection.BEARISH
        )
        search_start = right_shoulder.confirmation_index + 1
        search_end = min(
            len(candles) - 1,
            right_shoulder.confirmation_index
            + pattern_cfg.maximum_confirmation_bars,
        )
        breakthrough_result = evaluate_breakthrough(
            df,
            context,
            neckline,
            expected_direction=direction,
            search_start_index=search_start,
            search_end_index=search_end,
            config=boundary_cfg,
            structure_config=structure_cfg,
            time_column=time_column,
        )

        invalidation_index = _first_invalidation_index(
            candles,
            atr,
            start_index=search_start,
            end_index=search_end,
            invalidation_level=head.price,
            direction=direction,
            buffer_atr=pattern_cfg.invalidation_buffer_atr,
        )
        breakout_index = (
            breakthrough_result.breakthrough.candle_index
            if breakthrough_result.breakthrough is not None
            else None
        )
        invalidated_first = invalidation_index is not None and (
            breakout_index is None or invalidation_index < breakout_index
        )

        if invalidated_first:
            status = PatternStatus.INVALIDATED
            confirmed = False
        elif breakthrough_result.failed:
            status = PatternStatus.FAILED_BREAKOUT
            confirmed = False
        elif breakthrough_result.confirmed:
            status = PatternStatus.CONFIRMED
            confirmed = True
        elif len(candles) - 1 >= (
            right_shoulder.confirmation_index
            + pattern_cfg.maximum_confirmation_bars
        ):
            status = PatternStatus.EXPIRED
            confirmed = False
        else:
            status = PatternStatus.AWAITING_CONFIRMATION
            confirmed = False

        labels = (
            ("LS", "NL1", "HEAD", "NL2", "RS")
            if not inverse
            else ("LS", "NL1", "HEAD", "NL2", "RS")
        )
        labelled_pivots = tuple(
            replace(pivot, label=label)
            for pivot, label in zip(pivots, labels)
        )
        confidence = _confidence(
            head_prominence=head_prominence,
            shoulder_difference=shoulder_difference,
            time_symmetry=time_symmetry,
            pivots=labelled_pivots,
            breakthrough=breakthrough_result.breakthrough,
            trend_aligned=True,
            pattern_config=pattern_cfg,
            boundary_config=boundary_cfg,
        )
        confirmation_index = (
            breakthrough_result.breakthrough.candle_index if confirmed else None
        )
        confirmation_time = (
            breakthrough_result.breakthrough.candle_time if confirmed else None
        )
        head_neckline = neckline.value_at(head.occurrence_index)
        pattern_height = abs(head.price - head_neckline)
        breakout_level = (
            breakthrough_result.breakthrough.boundary_value
            if breakthrough_result.breakthrough is not None
            else neckline.value_at(search_start)
        )
        measured_target = (
            breakout_level + pattern_height
            if inverse
            else breakout_level - pattern_height
        )

        results.append(
            PatternResultV2(
                context=context,
                pattern_name=(
                    "Inverse Head and Shoulders"
                    if inverse
                    else "Head and Shoulders"
                ),
                family=PatternFamily.CHART,
                pattern_type=PatternType.REVERSAL,
                status=status,
                direction=direction,
                structure_detected=True,
                confirmed=confirmed,
                start_index=left_shoulder.occurrence_index,
                end_index=right_shoulder.confirmation_index,
                start_time=left_shoulder.occurrence_time,
                structure_end_time=right_shoulder.confirmation_time,
                pivots=labelled_pivots,
                confidence=confidence,
                confirmation_index=confirmation_index,
                confirmation_time=confirmation_time,
                upper_boundary=neckline if inverse else None,
                lower_boundary=neckline if not inverse else None,
                breakout=breakthrough_result.breakthrough,
                trend=TrendContext(
                    expected=expected_pretrend,
                    observed=observed_pretrend,
                    start_index=pre_points[0].pivot.occurrence_index,
                    end_index=pre_points[-1].pivot.confirmation_index,
                    strength=_pretrend_strength(pre_points, expected_pretrend),
                    structure_labels=tuple(p.label.value for p in pre_points),
                ),
                invalidation_level=head.price,
                invalidation_reason=(
                    "closed beyond head invalidation level"
                    if invalidated_first
                    else None
                ),
                measured_target=measured_target,
                metadata={
                    "inverse": inverse,
                    "head_prominence_atr": round(head_prominence, 6),
                    "shoulder_difference_atr": round(shoulder_difference, 6),
                    "time_symmetry": round(time_symmetry, 6),
                    "neckline_slope_atr_per_bar": round(neckline_slope_atr, 6),
                    "breakthrough_evaluation": breakthrough_result.to_dict(),
                    "invalidation_index": invalidation_index,
                    "detector_parameter_version": pattern_cfg.parameter_version,
                },
            )
        )

    return tuple(results)


def _pretrend_regime(
    points: tuple[MarketStructurePoint, ...],
) -> TrendDirection:
    if not points:
        return TrendDirection.UNKNOWN
    return points[-1].regime_after


def _pretrend_strength(
    points: tuple[MarketStructurePoint, ...],
    expected: TrendDirection,
) -> float:
    if not points:
        return 0.0
    aligned = sum(point.regime_after is expected for point in points)
    return aligned / len(points)


def _head_prominence_atr(
    left_shoulder: PivotEvidence,
    head: PivotEvidence,
    right_shoulder: PivotEvidence,
    atr: float,
    inverse: bool,
) -> float:
    if inverse:
        return min(
            left_shoulder.price - head.price,
            right_shoulder.price - head.price,
        ) / atr
    return min(
        head.price - left_shoulder.price,
        head.price - right_shoulder.price,
    ) / atr


def _first_invalidation_index(
    candles: pd.DataFrame,
    atr: np.ndarray,
    *,
    start_index: int,
    end_index: int,
    invalidation_level: float,
    direction: PatternDirection,
    buffer_atr: float,
) -> int | None:
    for index in range(start_index, end_index + 1):
        close_price = float(candles.iloc[index]["close"])
        buffer = buffer_atr * max(float(atr[index]), 1e-12)
        if direction is PatternDirection.BEARISH:
            if close_price > invalidation_level + buffer:
                return index
        elif close_price < invalidation_level - buffer:
            return index
    return None


def _confidence(
    *,
    head_prominence: float,
    shoulder_difference: float,
    time_symmetry: float,
    pivots: tuple[PivotEvidence, ...],
    breakthrough: object | None,
    trend_aligned: bool,
    pattern_config: HeadShouldersConfig,
    boundary_config: BoundaryConfig,
) -> ConfidenceBreakdown:
    geometry = min(
        1.0,
        head_prominence / max(pattern_config.minimum_head_prominence_atr * 2, 1e-12),
    )
    geometry *= max(
        0.0,
        1.0
        - shoulder_difference
        / max(pattern_config.maximum_shoulder_difference_atr, 1e-12),
    )
    pivot_quality = min(
        1.0,
        sum(p.strength_atr or 0.0 for p in pivots) / max(len(pivots) * 2.0, 1e-12),
    )
    symmetry = time_symmetry
    trend_alignment = 1.0 if trend_aligned else 0.0
    confirmation = 0.0
    if breakthrough is not None:
        margin = float(getattr(breakthrough, "margin_atr", 0.0))
        confirmation = min(
            1.0,
            margin / max(boundary_config.strong_breakthrough_atr, 1e-12),
        )
    total = (
        0.35 * geometry
        + 0.15 * pivot_quality
        + 0.15 * symmetry
        + 0.20 * trend_alignment
        + 0.15 * confirmation
    )
    return ConfidenceBreakdown(
        geometry=round(geometry, 6),
        pivot_quality=round(pivot_quality, 6),
        symmetry=round(symmetry, 6),
        trend_alignment=round(trend_alignment, 6),
        confirmation=round(confirmation, 6),
        total=round(min(1.0, total), 6),
    )
