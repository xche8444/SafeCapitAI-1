"""Causal Ascending and Descending Channel market-state detectors."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from ..boundaries import evaluate_breakthrough, fit_sloped_boundary
from ..config import BoundaryConfig, ChannelConfig, MarketStructureConfig
from ..contracts import (
    ConfidenceBreakdown, DetectionContext, PatternDirection, PatternFamily,
    PatternResultV2, PatternStatus, PatternType, PivotKind, TrendContext,
    TrendDirection,
)
from ..market_structure import classify_market_structure, closed_candles, true_range_atr


def detect_ascending_channel_v2(df, context, **kwargs):
    return _detect(df, context, ascending=True, **kwargs)


def detect_descending_channel_v2(df, context, **kwargs):
    return _detect(df, context, ascending=False, **kwargs)


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    ascending: bool,
    pattern_config: ChannelConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = pattern_config or ChannelConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    boundary_cfg = boundary_config or BoundaryConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return ()
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    points = structure.points
    if len(points) < cfg.minimum_pretrend_points + cfg.minimum_pivots:
        return ()
    atr = true_range_atr(candles, structure_cfg.atr_period)
    expected_trend = TrendDirection.UP if ascending else TrendDirection.DOWN
    channel_direction = (
        PatternDirection.BULLISH if ascending else PatternDirection.BEARISH
    )
    best: dict[int, PatternResultV2] = {}

    for end in range(cfg.minimum_pretrend_points + cfg.minimum_pivots, len(points) + 1):
        for count in range(cfg.minimum_pivots, cfg.maximum_pivots + 1):
            start = end - count
            if start < cfg.minimum_pretrend_points:
                continue
            window = points[start:end]
            pre = points[start - cfg.minimum_pretrend_points:start]
            if not pre or pre[-1].regime_after is not expected_trend:
                continue
            highs = tuple(p.pivot for p in window if p.pivot.kind is PivotKind.HIGH)
            lows = tuple(p.pivot for p in window if p.pivot.kind is PivotKind.LOW)
            if (len(highs) < cfg.minimum_touches_per_side
                    or len(lows) < cfg.minimum_touches_per_side):
                continue
            first, last = window[0].pivot, window[-1].pivot
            span = last.occurrence_index - first.occurrence_index
            if not cfg.minimum_pattern_span_bars <= span <= cfg.maximum_pattern_span_bars:
                continue
            legs = [
                window[index + 1].pivot.occurrence_index
                - window[index].pivot.occurrence_index
                for index in range(len(window) - 1)
            ]
            if min(legs) < cfg.minimum_leg_bars:
                continue
            local_atr = max(
                float(atr.iloc[window[len(window) // 2].pivot.occurrence_index]),
                1e-12,
            )
            try:
                upper = fit_sloped_boundary(
                    highs, name="channel_upper", atr_reference=local_atr,
                    config=boundary_cfg,
                )
                lower = fit_sloped_boundary(
                    lows, name="channel_lower", atr_reference=local_atr,
                    config=boundary_cfg,
                )
            except ValueError:
                continue
            if (upper.tolerance_atr > cfg.maximum_boundary_error_atr
                    or lower.tolerance_atr > cfg.maximum_boundary_error_atr):
                continue
            upper_slope = upper.slope / local_atr
            lower_slope = lower.slope / local_atr
            if ascending:
                if (upper_slope < cfg.minimum_slope_atr_per_bar
                        or lower_slope < cfg.minimum_slope_atr_per_bar):
                    continue
            elif (upper_slope > -cfg.minimum_slope_atr_per_bar
                  or lower_slope > -cfg.minimum_slope_atr_per_bar):
                continue
            slope_gap = abs(upper_slope - lower_slope)
            if slope_gap > cfg.maximum_parallel_slope_gap_atr:
                continue
            width_start = upper.value_at(first.occurrence_index) - lower.value_at(first.occurrence_index)
            width_end = upper.value_at(last.occurrence_index) - lower.value_at(last.occurrence_index)
            if width_start <= 0 or width_end <= 0:
                continue
            width_change = abs(width_end - width_start) / width_start
            if width_change > cfg.maximum_width_change_ratio:
                continue
            containment = _containment(
                candles, atr, upper, lower, first.occurrence_index,
                last.confirmation_index, cfg.containment_buffer_atr,
            )
            if containment < cfg.minimum_containment_ratio:
                continue

            search_start = last.confirmation_index + 1
            search_end = min(
                len(candles) - 1,
                last.confirmation_index + cfg.maximum_event_lookahead_bars,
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
            terminal = _first_terminal_break(upward, downward)
            invalidated = terminal is not None
            status = PatternStatus.INVALIDATED if invalidated else PatternStatus.CONFIRMED
            event = _latest_event(upward, downward, ascending)
            labelled = tuple(
                replace(point.pivot, label=f"CH{index + 1}")
                for index, point in enumerate(window)
            )
            geometry = 0.35 * ((upper.fit_score + lower.fit_score) / 2)
            geometry += 0.30 * (1.0 - min(1.0, slope_gap / max(cfg.maximum_parallel_slope_gap_atr, 1e-12)))
            geometry += 0.20 * (1.0 - min(1.0, width_change / max(cfg.maximum_width_change_ratio, 1e-12)))
            geometry += 0.15 * containment
            pivot_quality = min(
                1.0,
                sum(p.strength_atr or 0.0 for p in labelled)
                / max(len(labelled) * 2.0, 1e-12),
            )
            confidence = ConfidenceBreakdown(
                geometry=round(geometry, 6),
                pivot_quality=round(pivot_quality, 6),
                symmetry=round(1.0 - min(1.0, slope_gap / max(cfg.maximum_parallel_slope_gap_atr, 1e-12)), 6),
                trend_alignment=1.0,
                confirmation=1.0,
                total=round(min(1.0, 0.55 * geometry + 0.15 * pivot_quality + 0.15 + 0.15), 6),
            )
            result = PatternResultV2(
                context=context,
                pattern_name="Ascending Channel" if ascending else "Descending Channel",
                family=PatternFamily.CHART,
                pattern_type=PatternType.MARKET_STATE,
                status=status,
                direction=channel_direction,
                structure_detected=True,
                confirmed=not invalidated,
                start_index=first.occurrence_index,
                end_index=last.confirmation_index,
                start_time=first.occurrence_time,
                structure_end_time=last.confirmation_time,
                pivots=labelled,
                confidence=confidence,
                confirmation_index=(last.confirmation_index if not invalidated else None),
                confirmation_time=(last.confirmation_time if not invalidated else None),
                upper_boundary=upper,
                lower_boundary=lower,
                trend=TrendContext(
                    expected=expected_trend,
                    observed=pre[-1].regime_after,
                    start_index=pre[0].pivot.occurrence_index,
                    end_index=pre[-1].pivot.confirmation_index,
                    strength=sum(p.regime_after is expected_trend for p in pre) / len(pre),
                    structure_labels=tuple(p.label.value for p in pre),
                ),
                invalidation_level=(
                    terminal.breakthrough.boundary_value
                    if terminal is not None and terminal.breakthrough is not None
                    else None
                ),
                invalidation_reason=(
                    "closed-candle boundary break ended channel state"
                    if invalidated else None
                ),
                metadata={
                    "channel_event": event,
                    "upper_slope_atr": round(upper_slope, 6),
                    "lower_slope_atr": round(lower_slope, 6),
                    "parallel_slope_gap_atr": round(slope_gap, 6),
                    "width_change_ratio": round(width_change, 6),
                    "containment_ratio": round(containment, 6),
                    "upper_evaluation": upward.to_dict(),
                    "lower_evaluation": downward.to_dict(),
                    "detector_parameter_version": cfg.parameter_version,
                },
            )
            prior = best.get(last.occurrence_index)
            if prior is None or result.confidence.total > prior.confidence.total:
                best[last.occurrence_index] = result
    return tuple(best[index] for index in sorted(best))


def _containment(candles, atr, upper, lower, start, end, buffer_atr):
    end = min(end, len(candles) - 1)
    total, inside = max(0, end - start + 1), 0
    for index in range(start, end + 1):
        close = float(candles.iloc[index]["close"])
        buffer = buffer_atr * max(float(atr.iloc[index]), 1e-12)
        if lower.value_at(index) - buffer <= close <= upper.value_at(index) + buffer:
            inside += 1
    return inside / total if total else 0.0


def _first_terminal_break(upward, downward):
    candidates = [
        result for result in (upward, downward)
        if result.confirmed and result.breakthrough is not None
    ]
    return min(candidates, key=lambda r: r.breakthrough.candle_index) if candidates else None


def _latest_event(upward, downward, ascending):
    terminal = _first_terminal_break(upward, downward)
    if terminal is not None:
        if terminal.expected_direction is PatternDirection.BULLISH:
            return "upside_breakout"
        return "downside_breakdown"
    interactions = [
        interaction
        for result in (upward, downward)
        for interaction in result.interactions
    ]
    if not interactions:
        return "inside_channel"
    latest = max(interactions, key=lambda item: item.candle_index)
    if latest.interaction_type.value == "failed_breakthrough":
        return "failed_breakthrough_reentry"
    if latest.interaction_type.value in {"wick_test", "touch"}:
        side = "upper" if latest.direction is PatternDirection.BULLISH else "lower"
        return f"{side}_boundary_test"
    return latest.interaction_type.value
