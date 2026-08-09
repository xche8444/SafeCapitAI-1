"""Causal Diamond Top/Bottom and Megaphone V2 detectors."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from ..boundaries import evaluate_breakthrough, fit_sloped_boundary
from ..config import BoundaryConfig, ComplexShapeConfig, MarketStructureConfig
from ..contracts import (
    ConfidenceBreakdown, DetectionContext, PatternDirection, PatternFamily,
    PatternResultV2, PatternStatus, PatternType, PivotKind, TrendContext,
    TrendDirection,
)
from ..market_structure import classify_market_structure, closed_candles, true_range_atr


def detect_diamond_top_v2(df, context, **kwargs):
    return _detect_diamond(df, context, top=True, **kwargs)


def detect_diamond_bottom_v2(df, context, **kwargs):
    return _detect_diamond(df, context, top=False, **kwargs)


def detect_megaphone_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    pattern_config: ComplexShapeConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = pattern_config or ComplexShapeConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    structure = classify_market_structure(df, context, structure_cfg, time_column=time_column)
    points = structure.points
    atr = true_range_atr(candles, structure_cfg.atr_period) if not candles.empty else None
    best: dict[int, PatternResultV2] = {}
    if candles.empty or atr is None:
        return ()
    for end in range(cfg.minimum_pivots, len(points) + 1):
        for count in range(cfg.minimum_pivots, cfg.maximum_pivots + 1):
            start = end - count
            if start < 0:
                continue
            window = points[start:end]
            highs = tuple(p.pivot for p in window if p.pivot.kind is PivotKind.HIGH)
            lows = tuple(p.pivot for p in window if p.pivot.kind is PivotKind.LOW)
            if len(highs) < 3 or len(lows) < 3:
                continue
            first, last = window[0].pivot, window[-1].pivot
            span = last.occurrence_index - first.occurrence_index
            if not cfg.minimum_pattern_span_bars <= span <= cfg.maximum_pattern_span_bars:
                continue
            local_atr = max(float(atr.iloc[window[len(window)//2].pivot.occurrence_index]), 1e-12)
            try:
                upper = fit_sloped_boundary(highs, name="megaphone_upper", atr_reference=local_atr, config=boundary_cfg)
                lower = fit_sloped_boundary(lows, name="megaphone_lower", atr_reference=local_atr, config=boundary_cfg)
            except ValueError:
                continue
            if (upper.tolerance_atr > cfg.maximum_boundary_error_atr
                    or lower.tolerance_atr > cfg.maximum_boundary_error_atr):
                continue
            upper_slope, lower_slope = upper.slope / local_atr, lower.slope / local_atr
            if upper_slope < cfg.minimum_slope_atr_per_bar or lower_slope > -cfg.minimum_slope_atr_per_bar:
                continue
            width_start = upper.value_at(first.occurrence_index) - lower.value_at(first.occurrence_index)
            width_end = upper.value_at(last.occurrence_index) - lower.value_at(last.occurrence_index)
            if width_start <= 0 or width_end <= 0:
                continue
            expansion = width_end / width_start - 1.0
            if expansion < cfg.minimum_expansion:
                continue
            result = _breakout_result(
                df, context, candles, structure_cfg, boundary_cfg, cfg,
                window, upper, lower, PatternDirection.NEUTRAL,
                "Megaphone", PatternType.CONSOLIDATION, None,
                {"expansion": round(expansion, 6)}, time_column,
            )
            prior = best.get(last.occurrence_index)
            if prior is None or result.confidence.total > prior.confidence.total:
                best[last.occurrence_index] = result
    return tuple(best[index] for index in sorted(best))


def _detect_diamond(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    top: bool,
    pattern_config: ComplexShapeConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = pattern_config or ComplexShapeConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return ()
    structure = classify_market_structure(df, context, structure_cfg, time_column=time_column)
    points = structure.points
    atr = true_range_atr(candles, structure_cfg.atr_period)
    expected_trend = TrendDirection.UP if top else TrendDirection.DOWN
    expected_direction = PatternDirection.BEARISH if top else PatternDirection.BULLISH
    expected_kinds = (
        (PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH)
        if top else
        (PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW, PivotKind.HIGH, PivotKind.LOW)
    )
    results: list[PatternResultV2] = []
    for start in range(cfg.minimum_pretrend_points, len(points) - 6):
        window = points[start:start + 7]
        if tuple(p.pivot.kind for p in window) != expected_kinds:
            continue
        pre = points[start - cfg.minimum_pretrend_points:start]
        if not pre or pre[-1].regime_after is not expected_trend:
            continue
        pivots = tuple(p.pivot for p in window)
        span = pivots[-1].occurrence_index - pivots[0].occurrence_index
        if not cfg.minimum_pattern_span_bars <= span <= cfg.maximum_pattern_span_bars:
            continue
        legs = [abs(pivots[i + 1].price - pivots[i].price) for i in range(6)]
        middle_width = max(legs[2], legs[3])
        edge_width = max(legs[0], legs[-1])
        if middle_width <= edge_width * (1.0 + cfg.minimum_diamond_expansion):
            continue
        highs = tuple(p for p in pivots if p.kind is PivotKind.HIGH)
        lows = tuple(p for p in pivots if p.kind is PivotKind.LOW)
        local_atr = max(float(atr.iloc[pivots[3].occurrence_index]), 1e-12)
        try:
            right_upper = fit_sloped_boundary(highs[-2:], name="diamond_right_upper", atr_reference=local_atr, config=boundary_cfg)
            right_lower = fit_sloped_boundary(lows[-2:], name="diamond_right_lower", atr_reference=local_atr, config=boundary_cfg)
        except ValueError:
            continue
        if right_upper.slope >= 0 or right_lower.slope <= 0:
            continue
        result = _breakout_result(
            df, context, candles, structure_cfg, boundary_cfg, cfg,
            window, right_upper, right_lower, expected_direction,
            "Diamond Top" if top else "Diamond Bottom", PatternType.REVERSAL,
            (expected_trend, pre),
            {"middle_to_edge_expansion": round(middle_width / max(edge_width, 1e-12) - 1.0, 6)},
            time_column,
        )
        results.append(result)
    return tuple(results)


def _breakout_result(df, context, candles, structure_cfg, boundary_cfg, cfg,
                     window, upper, lower, expected_direction, name, pattern_type,
                     trend_data, extra_metadata, time_column):
    first, last = window[0].pivot, window[-1].pivot
    search_start = last.confirmation_index + 1
    search_end = min(len(candles) - 1, last.confirmation_index + cfg.maximum_confirmation_bars)
    upward = evaluate_breakthrough(
        df, context, upper, expected_direction=PatternDirection.BULLISH,
        search_start_index=search_start, search_end_index=search_end,
        config=boundary_cfg, structure_config=structure_cfg, time_column=time_column,
    )
    downward = evaluate_breakthrough(
        df, context, lower, expected_direction=PatternDirection.BEARISH,
        search_start_index=search_start, search_end_index=search_end,
        config=boundary_cfg, structure_config=structure_cfg, time_column=time_column,
    )
    candidates = [r for r in (upward, downward) if r.breakthrough is not None]
    selected = min(candidates, key=lambda r: r.breakthrough.candle_index) if candidates else None
    if selected is None:
        status = PatternStatus.EXPIRED if len(candles) - 1 >= last.confirmation_index + cfg.maximum_confirmation_bars else PatternStatus.AWAITING_CONFIRMATION
        direction, confirmed = PatternDirection.NEUTRAL, False
    else:
        direction = selected.expected_direction
        expected_ok = expected_direction is PatternDirection.NEUTRAL or direction is expected_direction
        if selected.failed or not expected_ok:
            status, confirmed = PatternStatus.FAILED_BREAKOUT, False
        else:
            status, confirmed = PatternStatus.CONFIRMED, True
    evidence = selected.breakthrough if selected is not None else None
    labelled = tuple(replace(p.pivot, label=f"P{index + 1}") for index, p in enumerate(window))
    confirmation = 0.0 if evidence is None else min(1.0, evidence.margin_atr / max(boundary_cfg.strong_breakthrough_atr, 1e-12))
    geometry = min(1.0, (upper.fit_score + lower.fit_score) / 2)
    pivot_quality = min(1.0, sum(p.strength_atr or 0.0 for p in labelled) / max(len(labelled) * 2.0, 1e-12))
    trend_alignment = 1.0 if trend_data is not None else 0.5
    confidence = ConfidenceBreakdown(
        geometry=geometry, pivot_quality=pivot_quality, symmetry=0.75,
        trend_alignment=trend_alignment, confirmation=confirmation,
        total=min(1.0, 0.40 * geometry + 0.15 * pivot_quality + 0.10 * 0.75 + 0.15 * trend_alignment + 0.20 * confirmation),
    )
    trend = None
    if trend_data is not None:
        expected_trend, pre = trend_data
        trend = TrendContext(
            expected=expected_trend, observed=pre[-1].regime_after,
            start_index=pre[0].pivot.occurrence_index,
            end_index=pre[-1].pivot.confirmation_index,
            strength=sum(p.regime_after is expected_trend for p in pre) / len(pre),
            structure_labels=tuple(p.label.value for p in pre),
        )
    width = upper.value_at(first.occurrence_index) - lower.value_at(first.occurrence_index)
    target = None
    if evidence is not None:
        target = evidence.boundary_value + abs(width) if direction is PatternDirection.BULLISH else evidence.boundary_value - abs(width)
    return PatternResultV2(
        context=context, pattern_name=name, family=PatternFamily.CHART,
        pattern_type=pattern_type, status=status, direction=direction,
        structure_detected=True, confirmed=confirmed,
        start_index=first.occurrence_index, end_index=last.confirmation_index,
        start_time=first.occurrence_time, structure_end_time=last.confirmation_time,
        pivots=labelled, confidence=confidence,
        confirmation_index=(evidence.candle_index if confirmed and evidence else None),
        confirmation_time=(evidence.candle_time if confirmed and evidence else None),
        upper_boundary=upper, lower_boundary=lower, breakout=evidence,
        trend=trend, measured_target=target,
        metadata={
            **extra_metadata,
            "expected_direction": expected_direction.value,
            "actual_direction": direction.value,
            "upper_evaluation": upward.to_dict(),
            "lower_evaluation": downward.to_dict(),
            "detector_parameter_version": cfg.parameter_version,
        },
    )
