"""Closed-candle V2 candlestick pattern detectors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

import pandas as pd

from ..config import CandlestickConfig, MarketStructureConfig
from ..contracts import (
    ConfidenceBreakdown,
    DetectionContext,
    PatternDirection,
    PatternFamily,
    PatternResultV2,
    PatternStatus,
    PatternType,
    TrendContext,
    TrendDirection,
)
from ..market_structure import (
    MarketStructurePoint,
    classify_market_structure,
    closed_candles,
    true_range_atr,
)


@dataclass(frozen=True)
class InteractionZone:
    name: str
    lower: float
    upper: float
    side: str
    timeframe: str
    touch_count: int = 0

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("zone name must not be empty")
        if self.upper <= self.lower:
            raise ValueError("zone upper bound must exceed lower bound")
        if self.side not in {"support", "resistance"}:
            raise ValueError("zone side must be support or resistance")
        if not self.timeframe.strip():
            raise ValueError("zone timeframe must not be empty")
        if self.touch_count < 0:
            raise ValueError("touch_count must be non-negative")


@dataclass(frozen=True)
class _Candle:
    open: float
    high: float
    low: float
    close: float
    atr: float

    @property
    def range(self) -> float:
        return self.high - self.low

    @property
    def body(self) -> float:
        return abs(self.close - self.open)

    @property
    def body_ratio(self) -> float:
        return self.body / max(self.range, 1e-12)

    @property
    def upper_shadow(self) -> float:
        return self.high - max(self.open, self.close)

    @property
    def lower_shadow(self) -> float:
        return min(self.open, self.close) - self.low

    @property
    def bullish(self) -> bool:
        return self.close > self.open

    @property
    def bearish(self) -> bool:
        return self.close < self.open


@dataclass(frozen=True)
class _Match:
    direction: PatternDirection
    geometry: float
    metadata: dict[str, object]
    invalidation_level: float | None


_Rule = Callable[[Sequence[_Candle], CandlestickConfig], _Match | None]


def detect_bullish_engulfing_v2(df, context, **kwargs):
    return _scan(df, context, "Bullish Engulfing", 2, _bullish_engulfing,
                 TrendDirection.DOWN, PatternType.REVERSAL, **kwargs)


def detect_bearish_engulfing_v2(df, context, **kwargs):
    return _scan(df, context, "Bearish Engulfing", 2, _bearish_engulfing,
                 TrendDirection.UP, PatternType.REVERSAL, **kwargs)


def detect_doji_v2(df, context, **kwargs):
    return _scan(df, context, "Doji", 1, _doji, None,
                 PatternType.INDECISION, **kwargs)


def detect_hammer_v2(df, context, **kwargs):
    return _scan(df, context, "Hammer", 1, _hammer,
                 TrendDirection.DOWN, PatternType.REVERSAL, **kwargs)


def detect_inverted_hammer_v2(df, context, **kwargs):
    return _scan(df, context, "Inverted Hammer", 1, _inverted_hammer,
                 TrendDirection.DOWN, PatternType.REVERSAL, **kwargs)


def detect_shooting_star_v2(df, context, **kwargs):
    return _scan(df, context, "Shooting Star", 1, _shooting_star,
                 TrendDirection.UP, PatternType.REVERSAL, **kwargs)


def detect_spinning_top_v2(df, context, **kwargs):
    return _scan(df, context, "Spinning Top", 1, _spinning_top, None,
                 PatternType.INDECISION, **kwargs)


def detect_morning_star_v2(df, context, **kwargs):
    return _scan(df, context, "Morning Star", 3, _morning_star,
                 TrendDirection.DOWN, PatternType.REVERSAL, **kwargs)


def detect_evening_star_v2(df, context, **kwargs):
    return _scan(df, context, "Evening Star", 3, _evening_star,
                 TrendDirection.UP, PatternType.REVERSAL, **kwargs)


def detect_bullish_harami_v2(df, context, **kwargs):
    return _scan(df, context, "Bullish Harami", 2, _bullish_harami,
                 TrendDirection.DOWN, PatternType.REVERSAL, **kwargs)


def detect_bearish_harami_v2(df, context, **kwargs):
    return _scan(df, context, "Bearish Harami", 2, _bearish_harami,
                 TrendDirection.UP, PatternType.REVERSAL, **kwargs)


def detect_all_core_candlesticks_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    **kwargs: object,
) -> tuple[PatternResultV2, ...]:
    detectors = (
        detect_bullish_engulfing_v2,
        detect_bearish_engulfing_v2,
        detect_doji_v2,
        detect_hammer_v2,
        detect_inverted_hammer_v2,
        detect_shooting_star_v2,
        detect_spinning_top_v2,
        detect_morning_star_v2,
        detect_evening_star_v2,
        detect_bullish_harami_v2,
        detect_bearish_harami_v2,
    )
    results = [result for detector in detectors for result in detector(
        df, context, **kwargs
    )]
    return tuple(sorted(
        results,
        key=lambda result: (
            result.end_index,
            result.pattern_name,
        ),
    ))


def detect_rejection_candles_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    zones: Sequence[InteractionZone],
    *,
    candlestick_config: CandlestickConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = candlestick_config or CandlestickConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    candles = _prepare_candles(df, context, structure_cfg, time_column)
    if not candles:
        return ()
    frame = closed_candles(df, context, time_column=time_column)
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    results: list[PatternResultV2] = []

    for index, candle in enumerate(candles):
        if candle.range / max(candle.atr, 1e-12) < cfg.minimum_range_atr:
            continue
        for zone in zones:
            match = _rejection_match(candle, zone, cfg)
            if match is None:
                continue
            trend_points = _points_before(
                structure.points,
                index,
                cfg.minimum_pretrend_points,
            )
            observed = _observed_trend(trend_points)
            metadata = dict(match.metadata)
            metadata["interaction_zone"] = {
                "name": zone.name,
                "lower": zone.lower,
                "upper": zone.upper,
                "side": zone.side,
                "timeframe": zone.timeframe,
                "touch_count": zone.touch_count,
            }
            results.append(_result(
                context=context,
                frame=frame,
                pattern_name=(
                    "Bullish Rejection Candle"
                    if match.direction is PatternDirection.BULLISH
                    else "Bearish Rejection Candle"
                ),
                pattern_type=PatternType.REVERSAL,
                start_index=index,
                end_index=index,
                match=_Match(
                    direction=match.direction,
                    geometry=match.geometry,
                    metadata=metadata,
                    invalidation_level=match.invalidation_level,
                ),
                expected=None,
                observed=observed,
                trend_points=trend_points,
                parameter_version=cfg.parameter_version,
                time_column=time_column,
            ))
    return tuple(results)


def _scan(
    df: pd.DataFrame,
    context: DetectionContext,
    pattern_name: str,
    bar_count: int,
    rule: _Rule,
    expected_trend: TrendDirection | None,
    pattern_type: PatternType,
    *,
    candlestick_config: CandlestickConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    time_column: str = "time",
) -> tuple[PatternResultV2, ...]:
    cfg = candlestick_config or CandlestickConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    frame = closed_candles(df, context, time_column=time_column)
    candles = _prepare_candles(df, context, structure_cfg, time_column)
    if len(candles) < bar_count:
        return ()
    structure = classify_market_structure(
        df, context, structure_cfg, time_column=time_column
    )
    results: list[PatternResultV2] = []

    for end_index in range(bar_count - 1, len(candles)):
        start_index = end_index - bar_count + 1
        window = candles[start_index:end_index + 1]
        match = rule(window, cfg)
        if match is None:
            continue
        if any(
            candle.range / max(candle.atr, 1e-12) < cfg.minimum_range_atr
            for candle in window
        ):
            continue
        trend_points = _points_before(
            structure.points,
            start_index,
            cfg.minimum_pretrend_points,
        )
        observed = _observed_trend(trend_points)
        if expected_trend is not None and observed is not expected_trend:
            continue
        results.append(_result(
            context=context,
            frame=frame,
            pattern_name=pattern_name,
            pattern_type=pattern_type,
            start_index=start_index,
            end_index=end_index,
            match=match,
            expected=expected_trend,
            observed=observed,
            trend_points=trend_points,
            parameter_version=cfg.parameter_version,
            time_column=time_column,
        ))
    return tuple(results)


def _prepare_candles(
    df: pd.DataFrame,
    context: DetectionContext,
    config: MarketStructureConfig,
    time_column: str,
) -> list[_Candle]:
    if "open" not in df.columns:
        raise KeyError("missing OHLC column: open")
    frame = closed_candles(df, context, time_column=time_column)
    frame["open"] = pd.to_numeric(frame["open"], errors="coerce")
    if frame["open"].isna().any():
        raise ValueError("open column contains non-numeric or missing values")
    atr = true_range_atr(frame, config.atr_period)
    return [
        _Candle(
            open=float(row["open"]),
            high=float(row["high"]),
            low=float(row["low"]),
            close=float(row["close"]),
            atr=max(float(atr.iloc[index]), 1e-12),
        )
        for index, (_, row) in enumerate(frame.iterrows())
    ]


def _result(
    *,
    context: DetectionContext,
    frame: pd.DataFrame,
    pattern_name: str,
    pattern_type: PatternType,
    start_index: int,
    end_index: int,
    match: _Match,
    expected: TrendDirection | None,
    observed: TrendDirection,
    trend_points: tuple[MarketStructurePoint, ...],
    parameter_version: str,
    time_column: str,
) -> PatternResultV2:
    trend_alignment = (
        1.0 if expected is None or observed is expected else 0.0
    )
    total = 0.55 * match.geometry + 0.30 * trend_alignment + 0.15
    confidence = ConfidenceBreakdown(
        geometry=round(match.geometry, 6),
        pivot_quality=0.0,
        symmetry=0.0,
        trend_alignment=trend_alignment,
        confirmation=1.0,
        total=round(min(1.0, total), 6),
        notes=("closed-candle confirmation",),
    )
    candle_time = frame.iloc[end_index][time_column].to_pydatetime()
    return PatternResultV2(
        context=context,
        pattern_name=pattern_name,
        family=PatternFamily.CANDLESTICK,
        pattern_type=pattern_type,
        status=PatternStatus.CONFIRMED,
        direction=match.direction,
        structure_detected=True,
        confirmed=True,
        start_index=start_index,
        end_index=end_index,
        start_time=frame.iloc[start_index][time_column].to_pydatetime(),
        structure_end_time=candle_time,
        pivots=(),
        confidence=confidence,
        confirmation_index=end_index,
        confirmation_time=candle_time,
        trend=TrendContext(
            expected=expected,
            observed=observed,
            start_index=(
                trend_points[0].pivot.occurrence_index if trend_points else None
            ),
            end_index=(
                trend_points[-1].pivot.confirmation_index if trend_points else None
            ),
            strength=_trend_strength(trend_points, expected),
            structure_labels=tuple(point.label.value for point in trend_points),
        ),
        invalidation_level=match.invalidation_level,
        metadata={
            **match.metadata,
            "detector_parameter_version": parameter_version,
        },
    )


def _points_before(
    points: tuple[MarketStructurePoint, ...],
    candle_index: int,
    count: int,
) -> tuple[MarketStructurePoint, ...]:
    eligible = tuple(
        point for point in points
        if point.pivot.confirmation_index < candle_index
    )
    return eligible[-count:]


def _observed_trend(
    points: tuple[MarketStructurePoint, ...],
) -> TrendDirection:
    return points[-1].regime_after if points else TrendDirection.UNKNOWN


def _trend_strength(
    points: tuple[MarketStructurePoint, ...],
    expected: TrendDirection | None,
) -> float:
    if not points or expected is None:
        return 0.0
    return sum(point.regime_after is expected for point in points) / len(points)


def _bullish_engulfing(candles, cfg):
    first, second = candles
    if not first.bearish or not second.bullish:
        return None
    if not (second.open <= first.close and second.close >= first.open):
        return None
    multiple = second.body / max(first.body, 1e-12)
    if multiple < cfg.engulfing_minimum_body_multiple:
        return None
    if second.body / second.atr < cfg.minimum_directional_body_atr:
        return None
    return _Match(PatternDirection.BULLISH, min(1.0, multiple / 2.0),
                  {"body_multiple": multiple}, second.low)


def _bearish_engulfing(candles, cfg):
    first, second = candles
    if not first.bullish or not second.bearish:
        return None
    if not (second.open >= first.close and second.close <= first.open):
        return None
    multiple = second.body / max(first.body, 1e-12)
    if multiple < cfg.engulfing_minimum_body_multiple:
        return None
    if second.body / second.atr < cfg.minimum_directional_body_atr:
        return None
    return _Match(PatternDirection.BEARISH, min(1.0, multiple / 2.0),
                  {"body_multiple": multiple}, second.high)


def _doji(candles, cfg):
    candle = candles[0]
    if candle.body_ratio > cfg.doji_body_ratio:
        return None
    quality = 1.0 - candle.body_ratio / max(cfg.doji_body_ratio, 1e-12)
    return _Match(PatternDirection.NEUTRAL, quality,
                  {"body_ratio": candle.body_ratio}, None)


def _hammer(candles, cfg):
    candle = candles[0]
    if candle.body_ratio > cfg.small_body_ratio:
        return None
    if candle.lower_shadow < cfg.long_shadow_body_multiple * candle.body:
        return None
    if candle.upper_shadow / candle.range > cfg.opposite_shadow_maximum_range_ratio:
        return None
    return _shadow_match(candle, PatternDirection.BULLISH, candle.lower_shadow)


def _inverted_hammer(candles, cfg):
    candle = candles[0]
    if candle.body_ratio > cfg.small_body_ratio:
        return None
    if candle.upper_shadow < cfg.long_shadow_body_multiple * candle.body:
        return None
    if candle.lower_shadow / candle.range > cfg.opposite_shadow_maximum_range_ratio:
        return None
    return _shadow_match(candle, PatternDirection.BULLISH, candle.upper_shadow)


def _shooting_star(candles, cfg):
    candle = candles[0]
    match = _inverted_hammer(candles, cfg)
    if match is None:
        return None
    return _Match(PatternDirection.BEARISH, match.geometry,
                  match.metadata, candle.high)


def _spinning_top(candles, cfg):
    candle = candles[0]
    if candle.body_ratio > cfg.small_body_ratio:
        return None
    if candle.upper_shadow / candle.range < cfg.spinning_shadow_minimum_range_ratio:
        return None
    if candle.lower_shadow / candle.range < cfg.spinning_shadow_minimum_range_ratio:
        return None
    balance = min(candle.upper_shadow, candle.lower_shadow) / max(
        candle.upper_shadow, candle.lower_shadow, 1e-12
    )
    return _Match(PatternDirection.NEUTRAL, balance,
                  {"body_ratio": candle.body_ratio, "shadow_balance": balance}, None)


def _morning_star(candles, cfg):
    first, middle, third = candles
    if not first.bearish or first.body_ratio < cfg.strong_body_ratio:
        return None
    if middle.body_ratio > cfg.small_body_ratio:
        return None
    if not third.bullish or third.body_ratio < cfg.strong_body_ratio:
        return None
    penetration = (third.close - first.close) / max(first.body, 1e-12)
    if penetration < cfg.star_minimum_penetration:
        return None
    geometry = min(1.0, 0.5 * penetration + 0.5 * (1.0 - middle.body_ratio))
    return _Match(PatternDirection.BULLISH, geometry,
                  {"penetration": penetration, "middle_body_ratio": middle.body_ratio},
                  min(c.low for c in candles))


def _evening_star(candles, cfg):
    first, middle, third = candles
    if not first.bullish or first.body_ratio < cfg.strong_body_ratio:
        return None
    if middle.body_ratio > cfg.small_body_ratio:
        return None
    if not third.bearish or third.body_ratio < cfg.strong_body_ratio:
        return None
    penetration = (first.close - third.close) / max(first.body, 1e-12)
    if penetration < cfg.star_minimum_penetration:
        return None
    geometry = min(1.0, 0.5 * penetration + 0.5 * (1.0 - middle.body_ratio))
    return _Match(PatternDirection.BEARISH, geometry,
                  {"penetration": penetration, "middle_body_ratio": middle.body_ratio},
                  max(c.high for c in candles))


def _bullish_harami(candles, cfg):
    first, second = candles
    if not first.bearish or first.body_ratio < cfg.strong_body_ratio:
        return None
    if not second.bullish:
        return None
    return _harami_match(first, second, cfg, PatternDirection.BULLISH)


def _bearish_harami(candles, cfg):
    first, second = candles
    if not first.bullish or first.body_ratio < cfg.strong_body_ratio:
        return None
    if not second.bearish:
        return None
    return _harami_match(first, second, cfg, PatternDirection.BEARISH)


def _harami_match(first, second, cfg, direction):
    first_low, first_high = sorted((first.open, first.close))
    second_low, second_high = sorted((second.open, second.close))
    if second_low < first_low or second_high > first_high:
        return None
    multiple = second.body / max(first.body, 1e-12)
    if multiple > cfg.harami_maximum_body_multiple:
        return None
    geometry = 1.0 - multiple / cfg.harami_maximum_body_multiple
    invalidation = second.low if direction is PatternDirection.BULLISH else second.high
    return _Match(direction, geometry, {"inside_body_multiple": multiple}, invalidation)


def _shadow_match(candle, direction, dominant_shadow):
    shadow_multiple = dominant_shadow / max(candle.body, 1e-12)
    geometry = min(1.0, shadow_multiple / 4.0)
    invalidation = candle.low if direction is PatternDirection.BULLISH else candle.high
    return _Match(direction, geometry,
                  {"shadow_body_multiple": shadow_multiple,
                   "body_ratio": candle.body_ratio}, invalidation)


def _rejection_match(candle, zone, cfg):
    if zone.side == "support":
        touched = candle.low <= zone.upper and candle.high >= zone.lower
        reclaimed = candle.close > zone.upper
        if not touched or not reclaimed:
            return None
        if candle.lower_shadow < cfg.long_shadow_body_multiple * candle.body:
            return None
        return _shadow_match(candle, PatternDirection.BULLISH, candle.lower_shadow)
    touched = candle.high >= zone.lower and candle.low <= zone.upper
    reclaimed = candle.close < zone.lower
    if not touched or not reclaimed:
        return None
    if candle.upper_shadow < cfg.long_shadow_body_multiple * candle.body:
        return None
    return _shadow_match(candle, PatternDirection.BEARISH, candle.upper_shadow)
