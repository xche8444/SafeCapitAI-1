"""Causal bullish and bearish Flag/Pennant V2 detectors."""

from __future__ import annotations

from dataclasses import replace
from enum import Enum

import numpy as np
import pandas as pd

from ..boundaries import evaluate_breakthrough, fit_sloped_boundary
from ..config import BoundaryConfig, MarketStructureConfig, PoleContinuationConfig
from ..contracts import (
    ConfidenceBreakdown, DetectionContext, PatternDirection, PatternFamily,
    PatternResultV2, PatternStatus, PatternType, PivotKind, TrendContext,
    TrendDirection,
)
from ..market_structure import classify_market_structure, closed_candles, true_range_atr


class _Shape(str, Enum):
    FLAG = "Flag"
    PENNANT = "Pennant"


def detect_flag_v2(df, context, **kwargs):
    return _detect(df, context, _Shape.FLAG, **kwargs)


def detect_pennant_v2(df, context, **kwargs):
    return _detect(df, context, _Shape.PENNANT, **kwargs)


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    shape: _Shape,
    *,
    pattern_config: PoleContinuationConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = pattern_config or PoleContinuationConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return ()
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    points = structure.points
    if len(points) < cfg.minimum_pretrend_points + 2 + cfg.minimum_consolidation_pivots:
        return ()
    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    best_by_end: dict[tuple[PatternDirection, int], PatternResultV2] = {}

    for pole_start_pos in range(cfg.minimum_pretrend_points, len(points) - 1):
        pole_start = points[pole_start_pos].pivot
        pole_end = points[pole_start_pos + 1].pivot
        if pole_start.kind is pole_end.kind:
            continue
        expected_direction = (
            PatternDirection.BULLISH
            if pole_start.kind is PivotKind.LOW and pole_end.kind is PivotKind.HIGH
            else PatternDirection.BEARISH
        )
        expected_trend = (
            TrendDirection.UP
            if expected_direction is PatternDirection.BULLISH
            else TrendDirection.DOWN
        )
        pre_points = points[pole_start_pos - cfg.minimum_pretrend_points:pole_start_pos]
        if not pre_points or pre_points[-1].regime_after is not expected_trend:
            continue
        local_atr = max(float(atr[pole_end.occurrence_index]), 1e-12)
        pole_height = abs(pole_end.price - pole_start.price)
        pole_atr = pole_height / local_atr
        if pole_atr < cfg.minimum_pole_atr:
            continue

        consolidation_start = pole_start_pos + 2
        for count in range(cfg.minimum_consolidation_pivots,
                           cfg.maximum_consolidation_pivots + 1):
            consolidation_end = consolidation_start + count
            if consolidation_end > len(points):
                break
            consolidation = points[consolidation_start:consolidation_end]
            final_pivot = consolidation[-1].pivot
            consolidation_bars = final_pivot.occurrence_index - pole_end.occurrence_index
            if not (cfg.minimum_consolidation_bars <= consolidation_bars
                    <= cfg.maximum_consolidation_bars):
                continue
            highs = tuple(p.pivot for p in consolidation
                          if p.pivot.kind is PivotKind.HIGH)
            lows = tuple(p.pivot for p in consolidation
                         if p.pivot.kind is PivotKind.LOW)
            if len(highs) < 2 or len(lows) < 2:
                continue
            try:
                upper = fit_sloped_boundary(
                    highs, name="continuation_upper", atr_reference=local_atr,
                    config=boundary_cfg,
                )
                lower = fit_sloped_boundary(
                    lows, name="continuation_lower", atr_reference=local_atr,
                    config=boundary_cfg,
                )
            except ValueError:
                continue
            if (upper.tolerance_atr > cfg.maximum_boundary_error_atr
                    or lower.tolerance_atr > cfg.maximum_boundary_error_atr):
                continue
            start_index = consolidation[0].pivot.occurrence_index
            end_index = final_pivot.occurrence_index
            width_start = upper.value_at(start_index) - lower.value_at(start_index)
            width_end = upper.value_at(end_index) - lower.value_at(end_index)
            if width_start <= 0 or width_end <= 0:
                continue
            if max(width_start, width_end) / pole_height > cfg.maximum_consolidation_to_pole:
                continue
            upper_slope = upper.slope / local_atr
            lower_slope = lower.slope / local_atr
            contraction = max(0.0, 1.0 - width_end / width_start)
            if not _shape_valid(
                shape, expected_direction, upper_slope, lower_slope,
                contraction, cfg,
            ):
                continue
            containment = _containment(
                candles, atr, upper, lower, start_index,
                final_pivot.confirmation_index,
            )
            if containment < cfg.minimum_containment_ratio:
                continue

            search_start = final_pivot.confirmation_index + 1
            search_end = min(
                len(candles) - 1,
                final_pivot.confirmation_index + cfg.maximum_confirmation_bars,
            )
            upward = evaluate_breakthrough(
                df, context, upper,
                expected_direction=PatternDirection.BULLISH,
                search_start_index=search_start, search_end_index=search_end,
                config=boundary_cfg, structure_config=structure_cfg,
                time_column=time_column,
            )
            downward = evaluate_breakthrough(
                df, context, lower,
                expected_direction=PatternDirection.BEARISH,
                search_start_index=search_start, search_end_index=search_end,
                config=boundary_cfg, structure_config=structure_cfg,
                time_column=time_column,
            )
            selected = _first(upward, downward)
            direction, status, confirmed = _continuation_status(
                selected, expected_direction, len(candles) - 1,
                final_pivot.confirmation_index, cfg.maximum_confirmation_bars,
            )
            breakout = selected.breakthrough if selected is not None else None
            labelled = (
                replace(pole_start, label="POLE_START"),
                replace(pole_end, label="POLE_END"),
                *(replace(point.pivot, label=f"C{index + 1}")
                  for index, point in enumerate(consolidation)),
            )
            confidence = _confidence(
                upper, lower, contraction, containment, labelled,
                pole_atr, selected, expected_direction, boundary_cfg,
            )
            confirmation_index = breakout.candle_index if confirmed and breakout else None
            confirmation_time = breakout.candle_time if confirmed and breakout else None
            breakout_level = (
                breakout.boundary_value if breakout is not None
                else (upper.value_at(search_start) + lower.value_at(search_start)) / 2
            )
            measured_target = (
                breakout_level + pole_height
                if direction is PatternDirection.BULLISH
                else breakout_level - pole_height
                if direction is PatternDirection.BEARISH
                else None
            )
            result = PatternResultV2(
                context=context,
                pattern_name=(
                    f"{'Bullish' if expected_direction is PatternDirection.BULLISH else 'Bearish'} "
                    f"{shape.value}"
                ),
                family=PatternFamily.CHART,
                pattern_type=PatternType.CONTINUATION,
                status=status,
                direction=direction,
                structure_detected=True,
                confirmed=confirmed,
                start_index=pole_start.occurrence_index,
                end_index=final_pivot.confirmation_index,
                start_time=pole_start.occurrence_time,
                structure_end_time=final_pivot.confirmation_time,
                pivots=tuple(labelled),
                confidence=confidence,
                confirmation_index=confirmation_index,
                confirmation_time=confirmation_time,
                upper_boundary=upper,
                lower_boundary=lower,
                breakout=breakout,
                trend=TrendContext(
                    expected=expected_trend,
                    observed=pre_points[-1].regime_after,
                    start_index=pre_points[0].pivot.occurrence_index,
                    end_index=pre_points[-1].pivot.confirmation_index,
                    strength=sum(p.regime_after is expected_trend for p in pre_points)
                    / len(pre_points),
                    structure_labels=tuple(p.label.value for p in pre_points),
                ),
                measured_target=measured_target,
                metadata={
                    "pole_atr": round(pole_atr, 6),
                    "consolidation_to_pole": round(max(width_start, width_end) / pole_height, 6),
                    "contraction": round(contraction, 6),
                    "containment_ratio": round(containment, 6),
                    "expected_direction": expected_direction.value,
                    "actual_direction": direction.value,
                    "upper_evaluation": upward.to_dict(),
                    "lower_evaluation": downward.to_dict(),
                    "detector_parameter_version": cfg.parameter_version,
                },
            )
            key = (expected_direction, final_pivot.occurrence_index)
            prior = best_by_end.get(key)
            if prior is None or result.confidence.total > prior.confidence.total:
                best_by_end[key] = result

    return tuple(best_by_end[key] for key in sorted(
        best_by_end, key=lambda item: (item[1], item[0].value)
    ))


def _shape_valid(shape, direction, upper_slope, lower_slope, contraction, cfg):
    if shape is _Shape.PENNANT:
        return (upper_slope <= -cfg.minimum_pennant_slope_atr
                and lower_slope >= cfg.minimum_pennant_slope_atr
                and contraction >= cfg.minimum_pennant_contraction)
    if abs(upper_slope - lower_slope) > cfg.maximum_parallel_slope_gap_atr:
        return False
    if direction is PatternDirection.BULLISH:
        return (upper_slope <= cfg.maximum_with_pole_slope_atr
                and lower_slope <= cfg.maximum_with_pole_slope_atr)
    return (upper_slope >= -cfg.maximum_with_pole_slope_atr
            and lower_slope >= -cfg.maximum_with_pole_slope_atr)


def _containment(candles, atr, upper, lower, start, end):
    end = min(end, len(candles) - 1)
    total = max(0, end - start + 1)
    if total == 0:
        return 0.0
    inside = 0
    for index in range(start, end + 1):
        close = float(candles.iloc[index]["close"])
        buffer = 0.10 * max(float(atr[index]), 1e-12)
        if lower.value_at(index) - buffer <= close <= upper.value_at(index) + buffer:
            inside += 1
    return inside / total


def _first(upward, downward):
    candidates = [result for result in (upward, downward)
                  if result.breakthrough is not None]
    return min(candidates, key=lambda r: r.breakthrough.candle_index) if candidates else None


def _continuation_status(selected, expected, last_index, structure_end, horizon):
    if selected is None:
        if last_index >= structure_end + horizon:
            return PatternDirection.NEUTRAL, PatternStatus.EXPIRED, False
        return PatternDirection.NEUTRAL, PatternStatus.AWAITING_CONFIRMATION, False
    direction = selected.expected_direction
    if direction is not expected or selected.failed:
        return direction, PatternStatus.FAILED_BREAKOUT, False
    if selected.confirmed:
        return direction, PatternStatus.CONFIRMED, True
    return PatternDirection.NEUTRAL, PatternStatus.AWAITING_CONFIRMATION, False


def _confidence(upper, lower, contraction, containment, pivots, pole_atr,
                selected, expected, boundary_cfg):
    geometry = min(1.0, 0.35 * ((upper.fit_score + lower.fit_score) / 2)
                   + 0.25 * min(1.0, contraction / 0.50)
                   + 0.20 * containment + 0.20 * min(1.0, pole_atr / 4.0))
    pivot_quality = min(1.0, sum(p.strength_atr or 0.0 for p in pivots)
                        / max(len(pivots) * 2.0, 1e-12))
    confirmation = 0.0
    if selected is not None and selected.breakthrough is not None:
        confirmation = min(1.0, selected.breakthrough.margin_atr
                           / max(boundary_cfg.strong_breakthrough_atr, 1e-12))
    total = 0.45 * geometry + 0.15 * pivot_quality + 0.20 + 0.20 * confirmation
    return ConfidenceBreakdown(
        geometry=round(geometry, 6), pivot_quality=round(pivot_quality, 6),
        symmetry=round(max(0.0, 1.0 - abs(upper.slope - lower.slope)
                           / max(abs(upper.slope) + abs(lower.slope), 1e-12)), 6),
        trend_alignment=1.0, confirmation=round(confirmation, 6),
        total=round(min(1.0, total), 6),
    )
