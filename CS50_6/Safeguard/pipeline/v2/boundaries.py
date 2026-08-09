"""Shared boundary fitting and closed-candle breakthrough evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Sequence

import numpy as np
import pandas as pd

from .config import BoundaryConfig, MarketStructureConfig
from .contracts import (
    BoundaryEvidence,
    BoundaryInteraction,
    BoundaryInteractionType,
    BreakoutEvidence,
    BreakoutStrength,
    DetectionContext,
    PatternDirection,
    PivotEvidence,
)
from .market_structure import closed_candles, true_range_atr


@dataclass(frozen=True)
class BreakthroughResult:
    boundary: BoundaryEvidence
    expected_direction: PatternDirection
    interactions: tuple[BoundaryInteraction, ...]
    breakthrough: BreakoutEvidence | None
    confirmed: bool
    failed: bool
    failure_interaction: BoundaryInteraction | None
    evaluated_through_index: int
    parameter_version: str

    def __post_init__(self) -> None:
        if self.expected_direction is PatternDirection.NEUTRAL:
            raise ValueError("expected breakthrough direction cannot be neutral")
        if self.confirmed and self.breakthrough is None:
            raise ValueError("confirmed breakthrough requires evidence")
        if self.failed and self.failure_interaction is None:
            raise ValueError("failed breakthrough requires failure evidence")
        if self.failure_interaction is not None and self.breakthrough is None:
            raise ValueError("failure evidence requires a prior breakthrough")

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def fit_sloped_boundary(
    pivots: Sequence[PivotEvidence],
    *,
    name: str,
    atr_reference: float,
    config: BoundaryConfig | None = None,
) -> BoundaryEvidence:
    """Fit a regression boundary through confirmed pivot prices."""

    cfg = config or BoundaryConfig()
    if len(pivots) < cfg.minimum_line_touches:
        raise ValueError(
            f"{name} requires at least {cfg.minimum_line_touches} pivots"
        )
    if atr_reference <= 0 or not np.isfinite(atr_reference):
        raise ValueError("atr_reference must be positive and finite")

    x = np.asarray([p.occurrence_index for p in pivots], dtype=float)
    y = np.asarray([p.price for p in pivots], dtype=float)
    if len(np.unique(x)) < 2:
        raise ValueError("boundary pivots must have distinct candle indexes")

    slope, intercept = np.polyfit(x, y, 1)
    fitted = slope * x + intercept
    residual = y - fitted
    total = float(np.sum((y - np.mean(y)) ** 2))
    residual_sum = float(np.sum(residual**2))
    fit_score = 1.0 if total <= 1e-12 else max(0.0, 1.0 - residual_sum / total)
    tolerance_atr = float(np.max(np.abs(residual)) / atr_reference)

    return BoundaryEvidence(
        name=name,
        slope=float(slope),
        intercept=float(intercept),
        start_index=int(np.min(x)),
        end_index=int(np.max(x)),
        fit_score=min(1.0, fit_score),
        touch_count=len(pivots),
        tolerance_atr=tolerance_atr,
    )


def fit_horizontal_boundary(
    pivots: Sequence[PivotEvidence],
    *,
    name: str,
    atr_reference: float,
    config: BoundaryConfig | None = None,
) -> BoundaryEvidence:
    """Fit an ATR-normalized horizontal support, resistance, or neckline zone."""

    cfg = config or BoundaryConfig()
    if len(pivots) < cfg.minimum_zone_touches:
        raise ValueError(
            f"{name} requires at least {cfg.minimum_zone_touches} pivots"
        )
    if atr_reference <= 0 or not np.isfinite(atr_reference):
        raise ValueError("atr_reference must be positive and finite")

    x = np.asarray([p.occurrence_index for p in pivots], dtype=float)
    y = np.asarray([p.price for p in pivots], dtype=float)
    level = float(np.median(y))
    deviations_atr = np.abs(y - level) / atr_reference
    maximum_deviation = float(np.max(deviations_atr))
    if maximum_deviation > cfg.maximum_zone_deviation_atr:
        raise ValueError(
            f"{name} exceeds maximum zone deviation: "
            f"{maximum_deviation:.4f} ATR"
        )

    fit_score = max(
        0.0,
        1.0 - maximum_deviation / cfg.maximum_zone_deviation_atr,
    )
    return BoundaryEvidence(
        name=name,
        slope=0.0,
        intercept=level,
        start_index=int(np.min(x)),
        end_index=int(np.max(x)),
        fit_score=min(1.0, fit_score),
        touch_count=len(pivots),
        tolerance_atr=maximum_deviation,
    )


def evaluate_breakthrough(
    df: pd.DataFrame,
    context: DetectionContext,
    boundary: BoundaryEvidence,
    *,
    expected_direction: PatternDirection,
    search_start_index: int,
    search_end_index: int | None = None,
    config: BoundaryConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    time_column: str = "time",
) -> BreakthroughResult:
    """Evaluate tests, closed-candle breakthrough, and rapid failure.

    A wick beyond a boundary is recorded as a test. A close beyond the boundary by
    less than the weak ATR threshold is recorded but not confirmed. The first close
    meeting the weak threshold becomes the confirmed breakthrough. A close back
    through the boundary plus the configured re-entry buffer within the lookahead
    window marks a failed breakthrough.
    """

    cfg = config or BoundaryConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    if expected_direction is PatternDirection.NEUTRAL:
        raise ValueError("expected_direction cannot be neutral")

    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return BreakthroughResult(
            boundary=boundary,
            expected_direction=expected_direction,
            interactions=(),
            breakthrough=None,
            confirmed=False,
            failed=False,
            failure_interaction=None,
            evaluated_through_index=-1,
            parameter_version=cfg.parameter_version,
        )
    if search_start_index < 0:
        raise ValueError("search_start_index must be non-negative")
    if search_end_index is not None and search_end_index < search_start_index:
        raise ValueError("search_end_index cannot precede search_start_index")

    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    interactions: list[BoundaryInteraction] = []
    breakthrough: BreakoutEvidence | None = None
    breakthrough_index: int | None = None
    failure: BoundaryInteraction | None = None
    final_search_index = min(
        len(candles) - 1,
        search_end_index if search_end_index is not None else len(candles) - 1,
    )
    evaluated_through_index = min(search_start_index - 1, len(candles) - 1)

    for index in range(search_start_index, final_search_index + 1):
        evaluated_through_index = index
        row = candles.iloc[index]
        level = boundary.value_at(index)
        local_atr = max(float(atr[index]), 1e-12)
        close_price = float(row["close"])
        high_price = float(row["high"])
        low_price = float(row["low"])
        candle_time = row[time_column].to_pydatetime()

        if breakthrough is None:
            interaction = _candidate_interaction(
                index=index,
                candle_time=candle_time,
                close_price=close_price,
                high_price=high_price,
                low_price=low_price,
                boundary=boundary,
                boundary_value=level,
                local_atr=local_atr,
                direction=expected_direction,
                config=cfg,
            )
            if interaction is not None:
                interactions.append(interaction)

            close_margin = _close_margin(
                close_price,
                level,
                local_atr,
                expected_direction,
            )
            if close_margin >= cfg.weak_breakthrough_atr:
                strength = _strength(close_margin, cfg)
                breakthrough = BreakoutEvidence(
                    direction=expected_direction,
                    candle_index=index,
                    candle_time=candle_time,
                    close_price=close_price,
                    boundary_name=boundary.name,
                    boundary_value=float(level),
                    margin_atr=close_margin,
                    strength=strength,
                )
                breakthrough_index = index
            continue

        assert breakthrough_index is not None
        if index > breakthrough_index + cfg.failed_breakthrough_lookahead:
            break

        reentry_distance = _reentry_distance(
            close_price,
            level,
            local_atr,
            expected_direction,
        )
        if reentry_distance >= cfg.failure_reentry_buffer_atr:
            failure = BoundaryInteraction(
                interaction_type=BoundaryInteractionType.FAILED_BREAKTHROUGH,
                direction=expected_direction,
                candle_index=index,
                candle_time=candle_time,
                boundary_name=boundary.name,
                boundary_value=float(level),
                close_price=close_price,
                high_price=high_price,
                low_price=low_price,
                distance_atr=reentry_distance,
            )
            interactions.append(failure)
            break

    return BreakthroughResult(
        boundary=boundary,
        expected_direction=expected_direction,
        interactions=tuple(interactions),
        breakthrough=breakthrough,
        confirmed=breakthrough is not None and failure is None,
        failed=failure is not None,
        failure_interaction=failure,
        evaluated_through_index=evaluated_through_index,
        parameter_version=cfg.parameter_version,
    )


def is_invalidated_by_close(
    *,
    close_price: float,
    invalidation_level: float,
    atr: float,
    pattern_direction: PatternDirection,
    buffer_atr: float = 0.05,
) -> bool:
    """Return whether a closed candle crosses the pattern invalidation level."""

    if pattern_direction is PatternDirection.NEUTRAL:
        raise ValueError("pattern_direction cannot be neutral")
    if atr <= 0 or not np.isfinite(atr):
        raise ValueError("atr must be positive and finite")
    if buffer_atr < 0:
        raise ValueError("buffer_atr must be non-negative")
    buffer_value = buffer_atr * atr
    if pattern_direction is PatternDirection.BULLISH:
        return close_price < invalidation_level - buffer_value
    return close_price > invalidation_level + buffer_value


def _candidate_interaction(
    *,
    index: int,
    candle_time: Any,
    close_price: float,
    high_price: float,
    low_price: float,
    boundary: BoundaryEvidence,
    boundary_value: float,
    local_atr: float,
    direction: PatternDirection,
    config: BoundaryConfig,
) -> BoundaryInteraction | None:
    close_margin = _close_margin(
        close_price,
        boundary_value,
        local_atr,
        direction,
    )
    if direction is PatternDirection.BULLISH:
        wick_crossed = high_price > boundary_value and close_price <= boundary_value
        touched = high_price >= boundary_value - boundary.tolerance_atr * local_atr
    else:
        wick_crossed = low_price < boundary_value and close_price >= boundary_value
        touched = low_price <= boundary_value + boundary.tolerance_atr * local_atr

    if close_margin > 0:
        interaction_type = (
            BoundaryInteractionType.WEAK_CLOSE_THROUGH
            if close_margin < config.weak_breakthrough_atr
            else BoundaryInteractionType.CONFIRMED_BREAKTHROUGH
        )
        distance = close_margin
    elif wick_crossed:
        interaction_type = BoundaryInteractionType.WICK_TEST
        distance = abs(close_price - boundary_value) / local_atr
    elif touched:
        interaction_type = BoundaryInteractionType.TOUCH
        distance = abs(close_price - boundary_value) / local_atr
    else:
        return None

    return BoundaryInteraction(
        interaction_type=interaction_type,
        direction=direction,
        candle_index=index,
        candle_time=candle_time,
        boundary_name=boundary.name,
        boundary_value=float(boundary_value),
        close_price=close_price,
        high_price=high_price,
        low_price=low_price,
        distance_atr=max(0.0, float(distance)),
    )


def _close_margin(
    close_price: float,
    level: float,
    atr: float,
    direction: PatternDirection,
) -> float:
    raw = close_price - level
    if direction is PatternDirection.BEARISH:
        raw = -raw
    return max(0.0, raw / atr)


def _reentry_distance(
    close_price: float,
    level: float,
    atr: float,
    direction: PatternDirection,
) -> float:
    raw = level - close_price
    if direction is PatternDirection.BEARISH:
        raw = -raw
    return max(0.0, raw / atr)


def _strength(margin_atr: float, config: BoundaryConfig) -> BreakoutStrength:
    if margin_atr >= config.strong_breakthrough_atr:
        return BreakoutStrength.STRONG
    if margin_atr >= config.weak_breakthrough_atr:
        return BreakoutStrength.VALID
    return BreakoutStrength.WEAK


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value
