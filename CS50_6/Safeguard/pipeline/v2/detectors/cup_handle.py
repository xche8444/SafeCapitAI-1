"""Causal bullish Cup and Handle V2 detector."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from ..boundaries import evaluate_breakthrough
from ..config import BoundaryConfig, CupHandleConfig, MarketStructureConfig
from ..contracts import (
    BoundaryEvidence, ConfidenceBreakdown, DetectionContext, PatternDirection,
    PatternFamily, PatternResultV2, PatternStatus, PatternType, PivotKind,
    TrendContext, TrendDirection,
)
from ..market_structure import classify_market_structure, closed_candles, true_range_atr


def detect_cup_and_handle_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    pattern_config: CupHandleConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = pattern_config or CupHandleConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return ()
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    points = structure.points
    if len(points) < cfg.minimum_pretrend_points + 4:
        return ()
    atr = true_range_atr(candles, structure_cfg.atr_period)
    results: list[PatternResultV2] = []

    for start in range(cfg.minimum_pretrend_points, len(points) - 3):
        sequence = points[start:start + 4]
        pivots = tuple(point.pivot for point in sequence)
        if tuple(p.kind for p in pivots) != (
            PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW
        ):
            continue
        left_rim, cup_bottom, right_rim, handle_low = pivots
        pre_points = points[start - cfg.minimum_pretrend_points:start]
        if not pre_points or pre_points[-1].regime_after is not TrendDirection.UP:
            continue
        cup_span = right_rim.occurrence_index - left_rim.occurrence_index
        if not cfg.minimum_cup_span_bars <= cup_span <= cfg.maximum_cup_span_bars:
            continue
        local_atr = max(float(atr.iloc[cup_bottom.occurrence_index]), 1e-12)
        rim_level = (left_rim.price + right_rim.price) / 2
        rim_difference = abs(left_rim.price - right_rim.price) / local_atr
        if rim_difference > cfg.maximum_rim_difference_atr:
            continue
        cup_depth = rim_level - cup_bottom.price
        cup_depth_atr = cup_depth / local_atr
        if not cfg.minimum_cup_depth_atr <= cup_depth_atr <= cfg.maximum_cup_depth_atr:
            continue
        handle_depth = right_rim.price - handle_low.price
        handle_ratio = handle_depth / max(cup_depth, 1e-12)
        if not 0 < handle_ratio <= cfg.maximum_handle_depth_ratio:
            continue
        left_width = cup_bottom.occurrence_index - left_rim.occurrence_index
        right_width = right_rim.occurrence_index - cup_bottom.occurrence_index
        time_symmetry = min(left_width, right_width) / max(left_width, right_width)
        if time_symmetry < cfg.minimum_time_symmetry:
            continue
        rim = BoundaryEvidence(
            name="rim_resistance", slope=0.0, intercept=rim_level,
            start_index=left_rim.occurrence_index,
            end_index=right_rim.occurrence_index,
            fit_score=max(0.0, 1.0 - rim_difference
                          / max(cfg.maximum_rim_difference_atr, 1e-12)),
            touch_count=2, tolerance_atr=rim_difference / 2,
        )
        search_start = handle_low.confirmation_index + 1
        search_end = min(len(candles) - 1,
                         handle_low.confirmation_index + cfg.maximum_confirmation_bars)
        breakthrough = evaluate_breakthrough(
            df, context, rim, expected_direction=PatternDirection.BULLISH,
            search_start_index=search_start, search_end_index=search_end,
            config=boundary_cfg, structure_config=structure_cfg,
            time_column=time_column,
        )
        invalidation_index = _handle_invalidation(
            candles, atr, search_start, search_end, handle_low.price,
            cfg.invalidation_buffer_atr,
        )
        breakout_index = (breakthrough.breakthrough.candle_index
                          if breakthrough.breakthrough is not None else None)
        invalidated_first = invalidation_index is not None and (
            breakout_index is None or invalidation_index < breakout_index
        )
        if invalidated_first:
            status, confirmed = PatternStatus.INVALIDATED, False
        elif breakthrough.failed:
            status, confirmed = PatternStatus.FAILED_BREAKOUT, False
        elif breakthrough.confirmed:
            status, confirmed = PatternStatus.CONFIRMED, True
        elif len(candles) - 1 >= handle_low.confirmation_index + cfg.maximum_confirmation_bars:
            status, confirmed = PatternStatus.EXPIRED, False
        else:
            status, confirmed = PatternStatus.AWAITING_CONFIRMATION, False
        evidence = breakthrough.breakthrough
        confirmation_index = evidence.candle_index if confirmed and evidence else None
        confirmation_time = evidence.candle_time if confirmed and evidence else None
        confirmation_score = min(
            1.0,
            evidence.margin_atr / max(boundary_cfg.strong_breakthrough_atr, 1e-12)
        ) if evidence else 0.0
        geometry = 0.35 * rim.fit_score + 0.35 * (1.0 - handle_ratio) + 0.30 * time_symmetry
        pivot_quality = min(1.0, sum(p.strength_atr or 0.0 for p in pivots) / 8.0)
        confidence = ConfidenceBreakdown(
            geometry=round(geometry, 6), pivot_quality=round(pivot_quality, 6),
            symmetry=round(time_symmetry, 6), trend_alignment=1.0,
            confirmation=round(confirmation_score, 6),
            total=round(min(1.0, 0.40 * geometry + 0.15 * pivot_quality
                            + 0.15 * time_symmetry + 0.15 + 0.15 * confirmation_score), 6),
        )
        labelled = tuple(replace(pivot, label=label) for pivot, label in zip(
            pivots, ("LEFT_RIM", "CUP_BOTTOM", "RIGHT_RIM", "HANDLE_LOW")
        ))
        results.append(PatternResultV2(
            context=context, pattern_name="Cup and Handle",
            family=PatternFamily.CHART, pattern_type=PatternType.CONTINUATION,
            status=status, direction=PatternDirection.BULLISH,
            structure_detected=True, confirmed=confirmed,
            start_index=left_rim.occurrence_index,
            end_index=handle_low.confirmation_index,
            start_time=left_rim.occurrence_time,
            structure_end_time=handle_low.confirmation_time,
            pivots=labelled, confidence=confidence,
            confirmation_index=confirmation_index,
            confirmation_time=confirmation_time,
            upper_boundary=rim, breakout=evidence,
            trend=TrendContext(
                expected=TrendDirection.UP, observed=pre_points[-1].regime_after,
                start_index=pre_points[0].pivot.occurrence_index,
                end_index=pre_points[-1].pivot.confirmation_index,
                strength=sum(p.regime_after is TrendDirection.UP for p in pre_points)
                / len(pre_points),
                structure_labels=tuple(p.label.value for p in pre_points),
            ),
            invalidation_level=handle_low.price,
            invalidation_reason=("closed below handle low" if invalidated_first else None),
            measured_target=rim_level + cup_depth,
            metadata={
                "cup_depth_atr": round(cup_depth_atr, 6),
                "rim_difference_atr": round(rim_difference, 6),
                "handle_depth_ratio": round(handle_ratio, 6),
                "time_symmetry": round(time_symmetry, 6),
                "breakthrough_evaluation": breakthrough.to_dict(),
                "invalidation_index": invalidation_index,
                "detector_parameter_version": cfg.parameter_version,
            },
        ))
    return tuple(results)


def _handle_invalidation(candles, atr, start, end, level, buffer_atr):
    for index in range(start, end + 1):
        close = float(candles.iloc[index]["close"])
        buffer = buffer_atr * max(float(atr.iloc[index]), 1e-12)
        if close < level - buffer:
            return index
    return None
