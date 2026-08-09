"""Causal V2 Triangle and Rectangle consolidation detectors."""

from __future__ import annotations

from dataclasses import replace
from enum import Enum

import numpy as np
import pandas as pd

from ..boundaries import (
    BreakthroughResult,
    evaluate_breakthrough,
    fit_horizontal_boundary,
    fit_sloped_boundary,
)
from ..config import BoundaryConfig, ConsolidationConfig, MarketStructureConfig
from ..contracts import (
    BoundaryEvidence,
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
    classify_market_structure,
    closed_candles,
    true_range_atr,
)


class _Shape(str, Enum):
    ASCENDING_TRIANGLE = "Ascending Triangle"
    DESCENDING_TRIANGLE = "Descending Triangle"
    SYMMETRICAL_TRIANGLE = "Symmetrical Triangle"
    RECTANGLE = "Rectangle"


def detect_ascending_triangle_v2(df, context, **kwargs):
    return _detect(df, context, _Shape.ASCENDING_TRIANGLE, **kwargs)


def detect_descending_triangle_v2(df, context, **kwargs):
    return _detect(df, context, _Shape.DESCENDING_TRIANGLE, **kwargs)


def detect_symmetrical_triangle_v2(df, context, **kwargs):
    return _detect(df, context, _Shape.SYMMETRICAL_TRIANGLE, **kwargs)


def detect_rectangle_v2(df, context, **kwargs):
    return _detect(df, context, _Shape.RECTANGLE, **kwargs)


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    shape: _Shape,
    *,
    pattern_config: ConsolidationConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    pattern_cfg = pattern_config or ConsolidationConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return ()
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    points = structure.points
    if len(points) < pattern_cfg.minimum_pivots + pattern_cfg.minimum_pretrend_points:
        return ()
    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    expected_pretrend = _expected_pretrend(shape)
    best_by_end: dict[int, PatternResultV2] = {}

    for end in range(pattern_cfg.minimum_pretrend_points + pattern_cfg.minimum_pivots,
                     len(points) + 1):
        for count in range(pattern_cfg.minimum_pivots,
                           pattern_cfg.maximum_pivots + 1):
            start = end - count
            if start < pattern_cfg.minimum_pretrend_points:
                continue
            window = points[start:end]
            highs = tuple(point.pivot for point in window
                          if point.pivot.kind is PivotKind.HIGH)
            lows = tuple(point.pivot for point in window
                         if point.pivot.kind is PivotKind.LOW)
            if (len(highs) < pattern_cfg.minimum_touches_per_side
                    or len(lows) < pattern_cfg.minimum_touches_per_side):
                continue
            pre_points = points[max(0, start - pattern_cfg.minimum_pretrend_points):start]
            observed_pretrend = _observed_pretrend(pre_points)
            if expected_pretrend is not None and observed_pretrend is not expected_pretrend:
                continue

            first = window[0].pivot
            last = window[-1].pivot
            span = last.occurrence_index - first.occurrence_index
            if not (pattern_cfg.minimum_pattern_span_bars <= span
                    <= pattern_cfg.maximum_pattern_span_bars):
                continue
            leg_widths = tuple(
                window[index + 1].pivot.occurrence_index
                - window[index].pivot.occurrence_index
                for index in range(len(window) - 1)
            )
            if min(leg_widths) < pattern_cfg.minimum_leg_bars:
                continue

            center_index = window[len(window) // 2].pivot.occurrence_index
            local_atr = max(float(atr[center_index]), 1e-12)
            boundaries = _fit_shape_boundaries(
                shape, highs, lows, local_atr, pattern_cfg, boundary_cfg
            )
            if boundaries is None:
                continue
            upper, lower = boundaries
            metrics = _shape_metrics(
                shape, upper, lower, first.occurrence_index,
                last.occurrence_index, local_atr, pattern_cfg
            )
            if metrics is None:
                continue
            contraction, height_atr = metrics
            containment = _containment_ratio(
                candles, atr, upper, lower,
                first.occurrence_index, last.confirmation_index,
                pattern_cfg.containment_buffer_atr,
            )
            if containment < pattern_cfg.minimum_containment_ratio:
                continue

            search_start = last.confirmation_index + 1
            search_end = min(
                len(candles) - 1,
                last.confirmation_index + pattern_cfg.maximum_confirmation_bars,
            )
            upward = evaluate_breakthrough(
                df, context, upper,
                expected_direction=PatternDirection.BULLISH,
                search_start_index=search_start,
                search_end_index=search_end,
                config=boundary_cfg,
                structure_config=structure_cfg,
                time_column=time_column,
            )
            downward = evaluate_breakthrough(
                df, context, lower,
                expected_direction=PatternDirection.BEARISH,
                search_start_index=search_start,
                search_end_index=search_end,
                config=boundary_cfg,
                structure_config=structure_cfg,
                time_column=time_column,
            )
            selected = _first_breakthrough(upward, downward)
            direction, status, confirmed = _status(
                selected,
                len(candles) - 1,
                last.confirmation_index,
                pattern_cfg.maximum_confirmation_bars,
            )
            labelled_pivots = _label_pivots(window)
            confidence = _confidence(
                upper=upper,
                lower=lower,
                contraction=contraction,
                containment=containment,
                points=labelled_pivots,
                pretrend_required=expected_pretrend is not None,
                pretrend_aligned=(
                    expected_pretrend is None or observed_pretrend is expected_pretrend
                ),
                selected=selected,
                boundary_config=boundary_cfg,
            )
            breakout = selected.breakthrough if selected is not None else None
            confirmation_index = breakout.candle_index if confirmed and breakout else None
            confirmation_time = breakout.candle_time if confirmed and breakout else None
            breakout_level = (
                breakout.boundary_value if breakout is not None
                else (upper.value_at(search_start) + lower.value_at(search_start)) / 2
            )
            pattern_height = height_atr * local_atr
            measured_target = None
            if direction is PatternDirection.BULLISH:
                measured_target = breakout_level + pattern_height
            elif direction is PatternDirection.BEARISH:
                measured_target = breakout_level - pattern_height

            result = PatternResultV2(
                context=context,
                pattern_name=shape.value,
                family=PatternFamily.CHART,
                pattern_type=PatternType.CONSOLIDATION,
                status=status,
                direction=direction,
                structure_detected=True,
                confirmed=confirmed,
                start_index=first.occurrence_index,
                end_index=last.confirmation_index,
                start_time=first.occurrence_time,
                structure_end_time=last.confirmation_time,
                pivots=labelled_pivots,
                confidence=confidence,
                confirmation_index=confirmation_index,
                confirmation_time=confirmation_time,
                upper_boundary=upper,
                lower_boundary=lower,
                breakout=breakout,
                trend=TrendContext(
                    expected=expected_pretrend,
                    observed=observed_pretrend,
                    start_index=(pre_points[0].pivot.occurrence_index if pre_points else None),
                    end_index=(pre_points[-1].pivot.confirmation_index if pre_points else None),
                    strength=_pretrend_strength(pre_points, expected_pretrend),
                    structure_labels=tuple(point.label.value for point in pre_points),
                ),
                measured_target=measured_target,
                metadata={
                    "expected_breakout_direction": _expected_direction(shape).value,
                    "actual_breakout_direction": direction.value,
                    "contraction": round(contraction, 6),
                    "height_atr": round(height_atr, 6),
                    "containment_ratio": round(containment, 6),
                    "upper_evaluation": upward.to_dict(),
                    "lower_evaluation": downward.to_dict(),
                    "detector_parameter_version": pattern_cfg.parameter_version,
                },
            )
            prior = best_by_end.get(last.occurrence_index)
            if prior is None or result.confidence.total > prior.confidence.total:
                best_by_end[last.occurrence_index] = result

    return tuple(best_by_end[index] for index in sorted(best_by_end))


def _fit_shape_boundaries(shape, highs, lows, atr, pattern_cfg, boundary_cfg):
    try:
        if shape is _Shape.ASCENDING_TRIANGLE:
            upper = fit_horizontal_boundary(
                highs, name="resistance", atr_reference=atr, config=boundary_cfg
            )
            lower = fit_sloped_boundary(
                lows, name="rising_support", atr_reference=atr, config=boundary_cfg
            )
        elif shape is _Shape.DESCENDING_TRIANGLE:
            upper = fit_sloped_boundary(
                highs, name="falling_resistance", atr_reference=atr, config=boundary_cfg
            )
            lower = fit_horizontal_boundary(
                lows, name="support", atr_reference=atr, config=boundary_cfg
            )
        elif shape is _Shape.SYMMETRICAL_TRIANGLE:
            upper = fit_sloped_boundary(
                highs, name="falling_resistance", atr_reference=atr, config=boundary_cfg
            )
            lower = fit_sloped_boundary(
                lows, name="rising_support", atr_reference=atr, config=boundary_cfg
            )
        else:
            upper = fit_horizontal_boundary(
                highs, name="resistance", atr_reference=atr, config=boundary_cfg
            )
            lower = fit_horizontal_boundary(
                lows, name="support", atr_reference=atr, config=boundary_cfg
            )
    except ValueError:
        return None
    if (upper.tolerance_atr > pattern_cfg.maximum_boundary_error_atr
            or lower.tolerance_atr > pattern_cfg.maximum_boundary_error_atr):
        return None
    return upper, lower


def _shape_metrics(shape, upper, lower, start, end, atr, cfg):
    upper_slope = upper.slope / atr
    lower_slope = lower.slope / atr
    if shape is _Shape.ASCENDING_TRIANGLE:
        if abs(upper_slope) > cfg.flat_slope_atr_per_bar:
            return None
        if lower_slope < cfg.minimum_trending_slope_atr_per_bar:
            return None
    elif shape is _Shape.DESCENDING_TRIANGLE:
        if upper_slope > -cfg.minimum_trending_slope_atr_per_bar:
            return None
        if abs(lower_slope) > cfg.flat_slope_atr_per_bar:
            return None
    elif shape is _Shape.SYMMETRICAL_TRIANGLE:
        if upper_slope > -cfg.minimum_trending_slope_atr_per_bar:
            return None
        if lower_slope < cfg.minimum_trending_slope_atr_per_bar:
            return None
    else:
        if (abs(upper_slope) > cfg.flat_slope_atr_per_bar
                or abs(lower_slope) > cfg.flat_slope_atr_per_bar):
            return None

    width_start = upper.value_at(start) - lower.value_at(start)
    width_end = upper.value_at(end) - lower.value_at(end)
    if width_start <= 0 or width_end <= 0:
        return None
    contraction = max(0.0, 1.0 - width_end / width_start)
    height_atr = width_start / atr
    if shape is _Shape.RECTANGLE:
        if not (cfg.minimum_rectangle_height_atr <= height_atr
                <= cfg.maximum_rectangle_height_atr):
            return None
        contraction = 0.0
    elif contraction < cfg.minimum_contraction:
        return None
    return contraction, height_atr


def _containment_ratio(candles, atr, upper, lower, start, end, buffer_atr):
    end = min(end, len(candles) - 1)
    inside = 0
    total = max(0, end - start + 1)
    if total == 0:
        return 0.0
    for index in range(start, end + 1):
        close_price = float(candles.iloc[index]["close"])
        buffer = buffer_atr * max(float(atr[index]), 1e-12)
        if lower.value_at(index) - buffer <= close_price <= upper.value_at(index) + buffer:
            inside += 1
    return inside / total


def _first_breakthrough(upward, downward):
    candidates = [result for result in (upward, downward)
                  if result.breakthrough is not None]
    if not candidates:
        return None
    return min(candidates, key=lambda result: result.breakthrough.candle_index)


def _status(selected, last_index, structure_confirmation_index, horizon):
    if selected is None:
        if last_index >= structure_confirmation_index + horizon:
            return PatternDirection.NEUTRAL, PatternStatus.EXPIRED, False
        return PatternDirection.NEUTRAL, PatternStatus.AWAITING_CONFIRMATION, False
    direction = selected.expected_direction
    if selected.failed:
        return direction, PatternStatus.FAILED_BREAKOUT, False
    if selected.confirmed:
        return direction, PatternStatus.CONFIRMED, True
    return PatternDirection.NEUTRAL, PatternStatus.AWAITING_CONFIRMATION, False


def _label_pivots(points):
    high_number = 0
    low_number = 0
    labelled: list[PivotEvidence] = []
    for point in points:
        if point.pivot.kind is PivotKind.HIGH:
            high_number += 1
            label = f"H{high_number}"
        else:
            low_number += 1
            label = f"L{low_number}"
        labelled.append(replace(point.pivot, label=label))
    return tuple(labelled)


def _expected_pretrend(shape):
    if shape is _Shape.ASCENDING_TRIANGLE:
        return TrendDirection.UP
    if shape is _Shape.DESCENDING_TRIANGLE:
        return TrendDirection.DOWN
    return None


def _expected_direction(shape):
    if shape is _Shape.ASCENDING_TRIANGLE:
        return PatternDirection.BULLISH
    if shape is _Shape.DESCENDING_TRIANGLE:
        return PatternDirection.BEARISH
    return PatternDirection.NEUTRAL


def _observed_pretrend(points):
    return points[-1].regime_after if points else TrendDirection.UNKNOWN


def _pretrend_strength(points, expected):
    if not points or expected is None:
        return 0.0
    return sum(point.regime_after is expected for point in points) / len(points)


def _confidence(*, upper, lower, contraction, containment, points,
                pretrend_required, pretrend_aligned, selected, boundary_config):
    boundary_fit = (upper.fit_score + lower.fit_score) / 2
    contraction_quality = min(1.0, contraction / 0.50) if contraction > 0 else 1.0
    geometry = 0.50 * boundary_fit + 0.25 * contraction_quality + 0.25 * containment
    pivot_quality = min(
        1.0,
        sum(point.strength_atr or 0.0 for point in points)
        / max(len(points) * 2.0, 1e-12),
    )
    high_count = sum(point.kind is PivotKind.HIGH for point in points)
    low_count = len(points) - high_count
    symmetry = min(high_count, low_count) / max(high_count, low_count)
    trend_alignment = 1.0 if pretrend_aligned else 0.0
    if not pretrend_required:
        trend_alignment = 0.5
    confirmation = 0.0
    if selected is not None and selected.breakthrough is not None:
        confirmation = min(
            1.0,
            selected.breakthrough.margin_atr
            / max(boundary_config.strong_breakthrough_atr, 1e-12),
        )
    total = (0.40 * geometry + 0.15 * pivot_quality + 0.10 * symmetry
             + 0.15 * trend_alignment + 0.20 * confirmation)
    return ConfidenceBreakdown(
        geometry=round(geometry, 6),
        pivot_quality=round(pivot_quality, 6),
        symmetry=round(symmetry, 6),
        trend_alignment=round(trend_alignment, 6),
        confirmation=round(confirmation, 6),
        total=round(min(1.0, total), 6),
    )
