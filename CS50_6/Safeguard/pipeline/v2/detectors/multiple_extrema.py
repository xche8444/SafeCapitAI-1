"""Causal V2 Double and Triple Top/Bottom detectors."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from ..boundaries import evaluate_breakthrough, fit_sloped_boundary
from ..config import BoundaryConfig, MarketStructureConfig, MultipleExtremaConfig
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


def detect_double_top_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    **kwargs: object,
) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, top=True, touches=2, **kwargs)


def detect_double_bottom_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    **kwargs: object,
) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, top=False, touches=2, **kwargs)


def detect_triple_top_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    **kwargs: object,
) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, top=True, touches=3, **kwargs)


def detect_triple_bottom_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    **kwargs: object,
) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, top=False, touches=3, **kwargs)


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    top: bool,
    touches: int,
    pattern_config: MultipleExtremaConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    boundary_config: BoundaryConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    pattern_cfg = pattern_config or MultipleExtremaConfig()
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
    sequence_length = touches * 2 - 1
    if len(points) < sequence_length + pattern_cfg.minimum_pretrend_points:
        return ()

    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    first_kind = PivotKind.HIGH if top else PivotKind.LOW
    middle_kind = PivotKind.LOW if top else PivotKind.HIGH
    expected_kinds = tuple(
        first_kind if index % 2 == 0 else middle_kind
        for index in range(sequence_length)
    )
    expected_pretrend = TrendDirection.UP if top else TrendDirection.DOWN
    direction = PatternDirection.BEARISH if top else PatternDirection.BULLISH
    results: list[PatternResultV2] = []

    for start in range(
        pattern_cfg.minimum_pretrend_points,
        len(points) - sequence_length + 1,
    ):
        sequence = points[start:start + sequence_length]
        pivots = tuple(point.pivot for point in sequence)
        if tuple(p.kind for p in pivots) != expected_kinds:
            continue

        pre_points = points[
            max(0, start - pattern_cfg.minimum_pretrend_points):start
        ]
        observed_pretrend = _pretrend_regime(pre_points)
        if observed_pretrend is not expected_pretrend:
            continue

        extrema = pivots[0::2]
        retracements = pivots[1::2]
        span = extrema[-1].occurrence_index - extrema[0].occurrence_index
        minimum_span = (
            pattern_cfg.minimum_double_span_bars
            if touches == 2
            else pattern_cfg.minimum_triple_span_bars
        )
        if not minimum_span <= span <= pattern_cfg.maximum_pattern_span_bars:
            continue

        leg_widths = tuple(
            pivots[index + 1].occurrence_index - pivots[index].occurrence_index
            for index in range(len(pivots) - 1)
        )
        if min(leg_widths) < pattern_cfg.minimum_leg_bars:
            continue
        time_symmetry = min(leg_widths) / max(leg_widths)
        if time_symmetry < pattern_cfg.minimum_time_symmetry:
            continue

        center_index = pivots[len(pivots) // 2].occurrence_index
        local_atr = max(float(atr[center_index]), 1e-12)
        zone = _fit_extrema_zone(
            extrema,
            name="resistance_zone" if top else "support_zone",
            atr_reference=local_atr,
            maximum_deviation_atr=pattern_cfg.maximum_extrema_deviation_atr,
        )
        if zone is None:
            continue

        retracement_depths = _retracement_depths_atr(
            extrema,
            retracements,
            local_atr,
            top,
        )
        if min(retracement_depths) < pattern_cfg.minimum_retracement_atr:
            continue

        neckline = _fit_neckline(
            retracements,
            local_atr,
            boundary_cfg,
        )
        neckline_slope_atr = abs(neckline.slope) / local_atr
        if (
            neckline_slope_atr
            > pattern_cfg.maximum_neckline_slope_atr_per_bar
        ):
            continue

        final_extreme = extrema[-1]
        search_start = final_extreme.confirmation_index + 1
        search_end = min(
            len(candles) - 1,
            final_extreme.confirmation_index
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

        invalidation_level = (
            max(p.price for p in extrema)
            if top
            else min(p.price for p in extrema)
        )
        invalidation_index = _first_invalidation_index(
            candles,
            atr,
            start_index=search_start,
            end_index=search_end,
            invalidation_level=invalidation_level,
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
            final_extreme.confirmation_index
            + pattern_cfg.maximum_confirmation_bars
        ):
            status = PatternStatus.EXPIRED
            confirmed = False
        else:
            status = PatternStatus.AWAITING_CONFIRMATION
            confirmed = False

        labelled_pivots = _label_pivots(pivots, touches, top)
        confidence = _confidence(
            zone=zone,
            retracement_depths=retracement_depths,
            time_symmetry=time_symmetry,
            pivots=labelled_pivots,
            breakthrough=breakthrough_result.breakthrough,
            pattern_config=pattern_cfg,
            boundary_config=boundary_cfg,
        )
        confirmation_index = (
            breakthrough_result.breakthrough.candle_index if confirmed else None
        )
        confirmation_time = (
            breakthrough_result.breakthrough.candle_time if confirmed else None
        )
        reference_index = retracements[len(retracements) // 2].occurrence_index
        neckline_level = neckline.value_at(reference_index)
        pattern_height = abs(zone.intercept - neckline_level)
        breakout_level = (
            breakthrough_result.breakthrough.boundary_value
            if breakthrough_result.breakthrough is not None
            else neckline.value_at(search_start)
        )
        measured_target = (
            breakout_level - pattern_height
            if top
            else breakout_level + pattern_height
        )
        pattern_name = _pattern_name(top, touches)

        results.append(
            PatternResultV2(
                context=context,
                pattern_name=pattern_name,
                family=PatternFamily.CHART,
                pattern_type=PatternType.REVERSAL,
                status=status,
                direction=direction,
                structure_detected=True,
                confirmed=confirmed,
                start_index=extrema[0].occurrence_index,
                end_index=final_extreme.confirmation_index,
                start_time=extrema[0].occurrence_time,
                structure_end_time=final_extreme.confirmation_time,
                pivots=labelled_pivots,
                confidence=confidence,
                confirmation_index=confirmation_index,
                confirmation_time=confirmation_time,
                upper_boundary=zone if top else neckline,
                lower_boundary=neckline if top else zone,
                breakout=breakthrough_result.breakthrough,
                trend=TrendContext(
                    expected=expected_pretrend,
                    observed=observed_pretrend,
                    start_index=pre_points[0].pivot.occurrence_index,
                    end_index=pre_points[-1].pivot.confirmation_index,
                    strength=_pretrend_strength(pre_points, expected_pretrend),
                    structure_labels=tuple(p.label.value for p in pre_points),
                ),
                invalidation_level=invalidation_level,
                invalidation_reason=(
                    "closed beyond repeated-extrema invalidation level"
                    if invalidated_first
                    else None
                ),
                measured_target=measured_target,
                metadata={
                    "touch_count": touches,
                    "top_pattern": top,
                    "zone_deviation_atr": round(zone.tolerance_atr, 6),
                    "retracement_depths_atr": [
                        round(value, 6) for value in retracement_depths
                    ],
                    "time_symmetry": round(time_symmetry, 6),
                    "neckline_slope_atr_per_bar": round(
                        neckline_slope_atr, 6
                    ),
                    "breakthrough_evaluation": breakthrough_result.to_dict(),
                    "invalidation_index": invalidation_index,
                    "detector_parameter_version": pattern_cfg.parameter_version,
                },
            )
        )

    return tuple(results)


def _fit_extrema_zone(
    extrema: tuple[PivotEvidence, ...],
    *,
    name: str,
    atr_reference: float,
    maximum_deviation_atr: float,
) -> BoundaryEvidence | None:
    prices = np.asarray([pivot.price for pivot in extrema], dtype=float)
    level = float(np.median(prices))
    maximum_deviation = float(
        np.max(np.abs(prices - level)) / atr_reference
    )
    if maximum_deviation > maximum_deviation_atr:
        return None
    fit_score = max(
        0.0,
        1.0 - maximum_deviation / max(maximum_deviation_atr, 1e-12),
    )
    return BoundaryEvidence(
        name=name,
        slope=0.0,
        intercept=level,
        start_index=extrema[0].occurrence_index,
        end_index=extrema[-1].occurrence_index,
        fit_score=fit_score,
        touch_count=len(extrema),
        tolerance_atr=maximum_deviation,
    )


def _fit_neckline(
    retracements: tuple[PivotEvidence, ...],
    atr_reference: float,
    boundary_config: BoundaryConfig,
) -> BoundaryEvidence:
    if len(retracements) == 1:
        pivot = retracements[0]
        return BoundaryEvidence(
            name="neckline",
            slope=0.0,
            intercept=pivot.price,
            start_index=pivot.occurrence_index,
            end_index=pivot.occurrence_index,
            fit_score=1.0,
            touch_count=1,
            tolerance_atr=0.0,
        )
    return fit_sloped_boundary(
        retracements,
        name="neckline",
        atr_reference=atr_reference,
        config=boundary_config,
    )


def _retracement_depths_atr(
    extrema: tuple[PivotEvidence, ...],
    retracements: tuple[PivotEvidence, ...],
    atr_reference: float,
    top: bool,
) -> tuple[float, ...]:
    depths: list[float] = []
    for index, retracement in enumerate(retracements):
        adjacent_level = min(extrema[index].price, extrema[index + 1].price)
        if not top:
            adjacent_level = max(
                extrema[index].price,
                extrema[index + 1].price,
            )
        raw_depth = (
            adjacent_level - retracement.price
            if top
            else retracement.price - adjacent_level
        )
        depths.append(raw_depth / atr_reference)
    return tuple(depths)


def _label_pivots(
    pivots: tuple[PivotEvidence, ...],
    touches: int,
    top: bool,
) -> tuple[PivotEvidence, ...]:
    labels: list[str] = []
    extreme_prefix = "TOP" if top else "BOTTOM"
    retracement_prefix = "TROUGH" if top else "PEAK"
    extreme_number = 0
    retracement_number = 0
    for index in range(len(pivots)):
        if index % 2 == 0:
            extreme_number += 1
            labels.append(f"{extreme_prefix}{extreme_number}")
        else:
            retracement_number += 1
            labels.append(f"{retracement_prefix}{retracement_number}")
    return tuple(
        replace(pivot, label=label)
        for pivot, label in zip(pivots, labels)
    )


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
    return sum(point.regime_after is expected for point in points) / len(points)


def _confidence(
    *,
    zone: BoundaryEvidence,
    retracement_depths: tuple[float, ...],
    time_symmetry: float,
    pivots: tuple[PivotEvidence, ...],
    breakthrough: object | None,
    pattern_config: MultipleExtremaConfig,
    boundary_config: BoundaryConfig,
) -> ConfidenceBreakdown:
    zone_quality = zone.fit_score
    retracement_quality = min(
        1.0,
        min(retracement_depths)
        / max(pattern_config.minimum_retracement_atr * 2.0, 1e-12),
    )
    geometry = 0.60 * zone_quality + 0.40 * retracement_quality
    pivot_quality = min(
        1.0,
        sum(p.strength_atr or 0.0 for p in pivots) / max(len(pivots) * 2.0, 1e-12),
    )
    confirmation = 0.0
    if breakthrough is not None:
        confirmation = min(
            1.0,
            float(getattr(breakthrough, "margin_atr", 0.0))
            / max(boundary_config.strong_breakthrough_atr, 1e-12),
        )
    total = (
        0.35 * geometry
        + 0.15 * pivot_quality
        + 0.15 * time_symmetry
        + 0.20
        + 0.15 * confirmation
    )
    return ConfidenceBreakdown(
        geometry=round(geometry, 6),
        pivot_quality=round(pivot_quality, 6),
        symmetry=round(time_symmetry, 6),
        trend_alignment=1.0,
        confirmation=round(confirmation, 6),
        total=round(min(1.0, total), 6),
    )


def _pattern_name(top: bool, touches: int) -> str:
    return f"{'Double' if touches == 2 else 'Triple'} {'Top' if top else 'Bottom'}"
