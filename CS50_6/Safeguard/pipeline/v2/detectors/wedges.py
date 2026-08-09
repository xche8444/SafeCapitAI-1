"""Causal Rising and Falling Wedge V2 detectors."""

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


def detect_rising_wedge_v2(df, context, **kwargs):
    return _detect(df, context, rising=True, **kwargs)


def detect_falling_wedge_v2(df, context, **kwargs):
    return _detect(df, context, rising=False, **kwargs)


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    rising: bool,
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
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    points = structure.points
    atr = true_range_atr(candles, structure_cfg.atr_period)
    expected_trend = TrendDirection.UP if rising else TrendDirection.DOWN
    expected_direction = PatternDirection.BEARISH if rising else PatternDirection.BULLISH
    best: dict[int, PatternResultV2] = {}

    for end in range(cfg.minimum_pretrend_points + cfg.minimum_pivots, len(points) + 1):
        for count in range(cfg.minimum_pivots, cfg.maximum_pivots + 1):
            start = end - count
            if start < cfg.minimum_pretrend_points:
                continue
            window = points[start:end]
            highs = tuple(p.pivot for p in window if p.pivot.kind is PivotKind.HIGH)
            lows = tuple(p.pivot for p in window if p.pivot.kind is PivotKind.LOW)
            if len(highs) < cfg.minimum_touches_per_side or len(lows) < cfg.minimum_touches_per_side:
                continue
            pre = points[start - cfg.minimum_pretrend_points:start]
            if not pre or pre[-1].regime_after is not expected_trend:
                continue
            first, last = window[0].pivot, window[-1].pivot
            span = last.occurrence_index - first.occurrence_index
            if not cfg.minimum_pattern_span_bars <= span <= cfg.maximum_pattern_span_bars:
                continue
            legs = [window[i + 1].pivot.occurrence_index - window[i].pivot.occurrence_index
                    for i in range(len(window) - 1)]
            if min(legs) < cfg.minimum_leg_bars:
                continue
            local_atr = max(float(atr.iloc[window[len(window)//2].pivot.occurrence_index]), 1e-12)
            try:
                upper = fit_sloped_boundary(
                    highs, name="wedge_upper", atr_reference=local_atr,
                    config=boundary_cfg,
                )
                lower = fit_sloped_boundary(
                    lows, name="wedge_lower", atr_reference=local_atr,
                    config=boundary_cfg,
                )
            except ValueError:
                continue
            if upper.tolerance_atr > cfg.maximum_boundary_error_atr or lower.tolerance_atr > cfg.maximum_boundary_error_atr:
                continue
            upper_slope, lower_slope = upper.slope / local_atr, lower.slope / local_atr
            if rising:
                if upper_slope < cfg.minimum_slope_atr_per_bar or lower_slope <= upper_slope:
                    continue
            else:
                if lower_slope > -cfg.minimum_slope_atr_per_bar or upper_slope >= lower_slope:
                    continue
            width_start = upper.value_at(first.occurrence_index) - lower.value_at(first.occurrence_index)
            width_end = upper.value_at(last.occurrence_index) - lower.value_at(last.occurrence_index)
            if width_start <= 0 or width_end <= 0:
                continue
            contraction = 1.0 - width_end / width_start
            if contraction < cfg.minimum_contraction:
                continue
            containment = _containment(
                candles, atr, upper, lower, first.occurrence_index,
                last.confirmation_index,
            )
            if containment < cfg.minimum_containment_ratio:
                continue
            search_start = last.confirmation_index + 1
            search_end = min(len(candles) - 1,
                             last.confirmation_index + cfg.maximum_confirmation_bars)
            upward = evaluate_breakthrough(
                df, context, upper, expected_direction=PatternDirection.BULLISH,
                search_start_index=search_start, search_end_index=search_end,
                config=boundary_cfg, structure_config=structure_cfg,
                time_column=time_column,
            )
            downward = evaluate_breakthrough(
                df, context, lower, expected_direction=PatternDirection.BEARISH,
                search_start_index=search_start, search_end_index=search_end,
                config=boundary_cfg, structure_config=structure_cfg,
                time_column=time_column,
            )
            selected = _first(upward, downward)
            direction, status, confirmed = _expected_status(
                selected, expected_direction, len(candles) - 1,
                last.confirmation_index, cfg.maximum_confirmation_bars,
            )
            evidence = selected.breakthrough if selected is not None else None
            labelled = tuple(replace(p.pivot, label=f"W{index + 1}")
                             for index, p in enumerate(window))
            confidence = _confidence(
                upper, lower, contraction, containment, labelled, selected,
                boundary_cfg,
            )
            confirmation_index = evidence.candle_index if confirmed and evidence else None
            confirmation_time = evidence.candle_time if confirmed and evidence else None
            breakout_level = evidence.boundary_value if evidence else (
                upper.value_at(search_start) + lower.value_at(search_start)
            ) / 2
            target = None
            if direction is PatternDirection.BULLISH:
                target = breakout_level + width_start
            elif direction is PatternDirection.BEARISH:
                target = breakout_level - width_start
            result = PatternResultV2(
                context=context,
                pattern_name="Rising Wedge" if rising else "Falling Wedge",
                family=PatternFamily.CHART, pattern_type=PatternType.REVERSAL,
                status=status, direction=direction, structure_detected=True,
                confirmed=confirmed, start_index=first.occurrence_index,
                end_index=last.confirmation_index, start_time=first.occurrence_time,
                structure_end_time=last.confirmation_time, pivots=labelled,
                confidence=confidence, confirmation_index=confirmation_index,
                confirmation_time=confirmation_time, upper_boundary=upper,
                lower_boundary=lower, breakout=evidence,
                trend=TrendContext(
                    expected=expected_trend, observed=pre[-1].regime_after,
                    start_index=pre[0].pivot.occurrence_index,
                    end_index=pre[-1].pivot.confirmation_index,
                    strength=sum(p.regime_after is expected_trend for p in pre) / len(pre),
                    structure_labels=tuple(p.label.value for p in pre),
                ),
                measured_target=target,
                metadata={
                    "expected_direction": expected_direction.value,
                    "actual_direction": direction.value,
                    "contraction": round(contraction, 6),
                    "containment_ratio": round(containment, 6),
                    "upper_slope_atr": round(upper_slope, 6),
                    "lower_slope_atr": round(lower_slope, 6),
                    "upper_evaluation": upward.to_dict(),
                    "lower_evaluation": downward.to_dict(),
                    "detector_parameter_version": cfg.parameter_version,
                },
            )
            prior = best.get(last.occurrence_index)
            if prior is None or result.confidence.total > prior.confidence.total:
                best[last.occurrence_index] = result
    return tuple(best[index] for index in sorted(best))


def _containment(candles, atr, upper, lower, start, end):
    end = min(end, len(candles) - 1)
    total, inside = max(0, end - start + 1), 0
    for index in range(start, end + 1):
        close = float(candles.iloc[index]["close"])
        buffer = 0.10 * max(float(atr.iloc[index]), 1e-12)
        if lower.value_at(index) - buffer <= close <= upper.value_at(index) + buffer:
            inside += 1
    return inside / total if total else 0.0


def _first(upward, downward):
    candidates = [r for r in (upward, downward) if r.breakthrough is not None]
    return min(candidates, key=lambda r: r.breakthrough.candle_index) if candidates else None


def _expected_status(selected, expected, last_index, structure_end, horizon):
    if selected is None:
        status = PatternStatus.EXPIRED if last_index >= structure_end + horizon else PatternStatus.AWAITING_CONFIRMATION
        return PatternDirection.NEUTRAL, status, False
    direction = selected.expected_direction
    if direction is not expected or selected.failed:
        return direction, PatternStatus.FAILED_BREAKOUT, False
    return direction, PatternStatus.CONFIRMED, True


def _confidence(upper, lower, contraction, containment, pivots, selected, boundary_cfg):
    geometry = 0.40 * ((upper.fit_score + lower.fit_score) / 2) + 0.35 * min(1.0, contraction / 0.50) + 0.25 * containment
    pivot_quality = min(1.0, sum(p.strength_atr or 0.0 for p in pivots) / max(len(pivots) * 2.0, 1e-12))
    confirmation = 0.0 if selected is None or selected.breakthrough is None else min(1.0, selected.breakthrough.margin_atr / max(boundary_cfg.strong_breakthrough_atr, 1e-12))
    total = 0.45 * geometry + 0.15 * pivot_quality + 0.20 + 0.20 * confirmation
    return ConfidenceBreakdown(
        geometry=round(geometry, 6), pivot_quality=round(pivot_quality, 6),
        symmetry=round(max(0.0, 1.0 - abs(upper.slope - lower.slope) / max(abs(upper.slope) + abs(lower.slope), 1e-12)), 6),
        trend_alignment=1.0, confirmation=round(confirmation, 6),
        total=round(min(1.0, total), 6),
    )
