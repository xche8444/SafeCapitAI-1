"""Causal five-pivot harmonic detectors with explicit PRZ confirmation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

import numpy as np
import pandas as pd

from ..config import HarmonicConfig, MarketStructureConfig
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
    PriceZoneEvidence,
)
from ..market_structure import extract_causal_pivots, true_range_atr


RatioMap = dict[str, float]
RatioCalculator = Callable[[tuple[PivotEvidence, ...]], RatioMap]
ZoneCalculator = Callable[
    [tuple[PivotEvidence, ...], PatternDirection, tuple[float, float]],
    tuple[float, float],
]


@dataclass(frozen=True)
class _HarmonicRule:
    name: str
    labels: tuple[str, ...]
    ranges: dict[str, tuple[float, float]]
    terminal_ratio: str
    ratios: RatioCalculator
    zone: ZoneCalculator


def _safe_ratio(numerator: float, denominator: float) -> float:
    return abs(numerator) / max(abs(denominator), 1e-12)


def _standard_ratios(pivots: tuple[PivotEvidence, ...]) -> RatioMap:
    x, a, b, c, d = (pivot.price for pivot in pivots)
    return {
        "AB/XA": _safe_ratio(b - a, a - x),
        "BC/AB": _safe_ratio(c - b, b - a),
        "CD/BC": _safe_ratio(d - c, c - b),
        "AD/XA": _safe_ratio(d - a, a - x),
    }


def _cypher_ratios(pivots: tuple[PivotEvidence, ...]) -> RatioMap:
    x, a, b, c, d = (pivot.price for pivot in pivots)
    return {
        "AB/XA": _safe_ratio(b - a, a - x),
        "XC/XA": _safe_ratio(c - x, a - x),
        "CD/XC": _safe_ratio(d - c, c - x),
    }


def _shark_ratios(pivots: tuple[PivotEvidence, ...]) -> RatioMap:
    o, x, a, b, c = (pivot.price for pivot in pivots)
    return {
        "XB/XA": _safe_ratio(b - x, a - x),
        "OC/OX": _safe_ratio(c - o, x - o),
    }


def _ad_zone(
    pivots: tuple[PivotEvidence, ...],
    direction: PatternDirection,
    bounds: tuple[float, float],
) -> tuple[float, float]:
    x, a = pivots[0].price, pivots[1].price
    xa = abs(a - x)
    sign = -1.0 if direction is PatternDirection.BULLISH else 1.0
    values = (a + sign * bounds[0] * xa, a + sign * bounds[1] * xa)
    return min(values), max(values)


def _cypher_zone(
    pivots: tuple[PivotEvidence, ...],
    direction: PatternDirection,
    bounds: tuple[float, float],
) -> tuple[float, float]:
    x, c = pivots[0].price, pivots[3].price
    sign = -1.0 if direction is PatternDirection.BULLISH else 1.0
    values = (
        c + sign * bounds[0] * abs(c - x),
        c + sign * bounds[1] * abs(c - x),
    )
    return min(values), max(values)


def _shark_zone(
    pivots: tuple[PivotEvidence, ...],
    direction: PatternDirection,
    bounds: tuple[float, float],
) -> tuple[float, float]:
    o, x = pivots[0].price, pivots[1].price
    sign = 1.0 if direction is PatternDirection.BULLISH else -1.0
    values = (o + sign * bounds[0] * abs(x - o), o + sign * bounds[1] * abs(x - o))
    return min(values), max(values)


_RULES = {
    "gartley": _HarmonicRule(
        "Gartley", ("X", "A", "B", "C", "D"),
        {"AB/XA": (0.568, 0.668), "BC/AB": (0.382, 0.886),
         "CD/BC": (1.272, 1.618), "AD/XA": (0.736, 0.836)},
        "AD/XA", _standard_ratios, _ad_zone,
    ),
    "bat": _HarmonicRule(
        "Bat", ("X", "A", "B", "C", "D"),
        {"AB/XA": (0.382, 0.500), "BC/AB": (0.382, 0.886),
         "CD/BC": (1.618, 2.618), "AD/XA": (0.836, 0.936)},
        "AD/XA", _standard_ratios, _ad_zone,
    ),
    "butterfly": _HarmonicRule(
        "Butterfly", ("X", "A", "B", "C", "D"),
        {"AB/XA": (0.706, 0.866), "BC/AB": (0.382, 0.886),
         "CD/BC": (1.618, 2.240), "AD/XA": (1.270, 1.618)},
        "AD/XA", _standard_ratios, _ad_zone,
    ),
    "crab": _HarmonicRule(
        "Crab", ("X", "A", "B", "C", "D"),
        {"AB/XA": (0.382, 0.618), "BC/AB": (0.382, 0.886),
         "CD/BC": (2.240, 3.618), "AD/XA": (1.518, 1.718)},
        "AD/XA", _standard_ratios, _ad_zone,
    ),
    "cypher": _HarmonicRule(
        "Cypher", ("X", "A", "B", "C", "D"),
        {"AB/XA": (0.382, 0.618), "XC/XA": (1.272, 1.414),
         "CD/XC": (0.736, 0.836)},
        "CD/XC", _cypher_ratios, _cypher_zone,
    ),
    "shark": _HarmonicRule(
        "Shark", ("O", "X", "A", "B", "C"),
        {"XB/XA": (1.130, 1.618), "OC/OX": (0.826, 0.946)},
        "OC/OX", _shark_ratios, _shark_zone,
    ),
}


def detect_gartley_v2(df: pd.DataFrame, context: DetectionContext, **kwargs) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, _RULES["gartley"], **kwargs)


def detect_bat_v2(df: pd.DataFrame, context: DetectionContext, **kwargs) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, _RULES["bat"], **kwargs)


def detect_butterfly_v2(df: pd.DataFrame, context: DetectionContext, **kwargs) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, _RULES["butterfly"], **kwargs)


def detect_crab_v2(df: pd.DataFrame, context: DetectionContext, **kwargs) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, _RULES["crab"], **kwargs)


def detect_cypher_v2(df: pd.DataFrame, context: DetectionContext, **kwargs) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, _RULES["cypher"], **kwargs)


def detect_shark_v2(df: pd.DataFrame, context: DetectionContext, **kwargs) -> tuple[PatternResultV2, ...]:
    return _detect(df, context, _RULES["shark"], **kwargs)


def _detect(
    df: pd.DataFrame,
    context: DetectionContext,
    rule: _HarmonicRule,
    *,
    pattern_config: HarmonicConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    pattern_cfg = pattern_config or HarmonicConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    candles, all_pivots = extract_causal_pivots(
        df, context, structure_cfg, time_column=time_column
    )
    if len(all_pivots) < 5:
        return ()
    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    results: list[PatternResultV2] = []

    for offset in range(len(all_pivots) - 4):
        pivots = all_pivots[offset:offset + 5]
        span = pivots[-1].occurrence_index - pivots[0].occurrence_index
        if not pattern_cfg.minimum_pattern_span_bars <= span <= pattern_cfg.maximum_pattern_span_bars:
            continue
        if not _alternates(pivots):
            continue
        ratios = rule.ratios(pivots)
        if any(not low <= ratios[name] <= high for name, (low, high) in rule.ranges.items()):
            continue

        direction = (
            PatternDirection.BULLISH
            if pivots[-1].kind is PivotKind.LOW
            else PatternDirection.BEARISH
        )
        terminal_bounds = rule.ranges[rule.terminal_ratio]
        zone_low, zone_high = rule.zone(pivots, direction, terminal_bounds)
        local_atr = max(float(atr[pivots[-1].occurrence_index]), 1e-12)
        padding = pattern_cfg.prz_padding_atr * local_atr
        zone = PriceZoneEvidence(
            name="Potential Reversal Zone",
            lower_price=zone_low - padding,
            upper_price=zone_high + padding,
            source_ratios=tuple(rule.ranges),
        )
        status, confirmation_index, invalidation_reason = _confirm_reversal(
            candles, pivots[-1], direction, zone, atr, pattern_cfg, time_column
        )
        confirmed = status is PatternStatus.CONFIRMED
        confirmation_time = (
            candles.iloc[confirmation_index][time_column].to_pydatetime()
            if confirmation_index is not None
            else None
        )
        labelled = tuple(replace(pivot, label=label) for pivot, label in zip(pivots, rule.labels))
        ratio_quality = _ratio_quality(ratios, rule.ranges)
        confirmation_score = 1.0 if confirmed else 0.0
        total = 0.75 * ratio_quality + 0.25 * confirmation_score
        invalidation_level = zone.lower_price if direction is PatternDirection.BULLISH else zone.upper_price

        results.append(PatternResultV2(
            context=context,
            pattern_name=rule.name,
            family=PatternFamily.HARMONIC,
            pattern_type=PatternType.REVERSAL,
            status=status,
            direction=direction,
            structure_detected=True,
            confirmed=confirmed,
            start_index=pivots[0].occurrence_index,
            end_index=pivots[-1].confirmation_index,
            start_time=pivots[0].occurrence_time,
            structure_end_time=pivots[-1].confirmation_time,
            pivots=labelled,
            confidence=ConfidenceBreakdown(
                geometry=ratio_quality,
                pivot_quality=_pivot_quality(pivots),
                symmetry=0.0,
                trend_alignment=0.0,
                confirmation=confirmation_score,
                total=total,
                notes=("ratio-qualified structure; reversal confirmation is separate",),
            ),
            confirmation_index=confirmation_index,
            confirmation_time=confirmation_time,
            completion_zone=zone,
            invalidation_level=invalidation_level,
            invalidation_reason=invalidation_reason,
            measured_target=pivots[-2].price,
            metadata={
                "ratios": {name: round(value, 6) for name, value in ratios.items()},
                "ratio_ranges": rule.ranges,
                "terminal_ratio": rule.terminal_ratio,
                "detector_parameter_version": pattern_cfg.parameter_version,
            },
        ))

    return tuple(results)


def _alternates(pivots: tuple[PivotEvidence, ...]) -> bool:
    return all(left.kind is not right.kind for left, right in zip(pivots, pivots[1:]))


def _confirm_reversal(
    candles: pd.DataFrame,
    terminal: PivotEvidence,
    direction: PatternDirection,
    zone: PriceZoneEvidence,
    atr: np.ndarray,
    config: HarmonicConfig,
    time_column: str,
) -> tuple[PatternStatus, int | None, str | None]:
    del time_column
    start = terminal.confirmation_index + 1
    end = min(len(candles) - 1, terminal.confirmation_index + config.maximum_confirmation_bars)
    terminal_candle = candles.iloc[terminal.occurrence_index]
    for index in range(start, end + 1):
        close = float(candles.iloc[index]["close"])
        buffer = max(float(atr[index]), 1e-12)
        invalidation_buffer = config.invalidation_buffer_atr * buffer
        confirmation_buffer = config.confirmation_buffer_atr * buffer
        invalidated = (
            close < zone.lower_price - invalidation_buffer
            if direction is PatternDirection.BULLISH
            else close > zone.upper_price + invalidation_buffer
        )
        if invalidated:
            return PatternStatus.INVALIDATED, None, "closed beyond PRZ invalidation buffer"
        confirmed = (
            close > float(terminal_candle["high"]) + confirmation_buffer
            if direction is PatternDirection.BULLISH
            else close < float(terminal_candle["low"]) - confirmation_buffer
        )
        if confirmed:
            return PatternStatus.CONFIRMED, index, None
    if end < terminal.confirmation_index + config.maximum_confirmation_bars:
        return PatternStatus.AWAITING_CONFIRMATION, None, None
    return PatternStatus.EXPIRED, None, "no reversal confirmation within finite horizon"


def _ratio_quality(values: RatioMap, ranges: dict[str, tuple[float, float]]) -> float:
    scores = []
    for name, value in values.items():
        low, high = ranges[name]
        midpoint = (low + high) / 2.0
        half_width = max((high - low) / 2.0, 1e-12)
        scores.append(max(0.0, 1.0 - abs(value - midpoint) / half_width))
    return float(np.mean(scores))


def _pivot_quality(pivots: tuple[PivotEvidence, ...]) -> float:
    values = [pivot.strength_atr for pivot in pivots if pivot.strength_atr is not None]
    if not values:
        return 0.5
    return min(1.0, float(np.mean(values)) / 2.0)
