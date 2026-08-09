"""Closed-candle, causal swing and HH-HL-LH-LL market structure."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd

from .config import MarketStructureConfig
from .contracts import (
    DetectionContext,
    PivotEvidence,
    PivotKind,
    TrendDirection,
)


class StructureLabel(str, Enum):
    INITIAL_HIGH = "H"
    INITIAL_LOW = "L"
    HIGHER_HIGH = "HH"
    LOWER_HIGH = "LH"
    EQUAL_HIGH = "EH"
    HIGHER_LOW = "HL"
    LOWER_LOW = "LL"
    EQUAL_LOW = "EL"


@dataclass(frozen=True)
class MarketStructurePoint:
    pivot: PivotEvidence
    label: StructureLabel
    change_atr: float | None
    regime_after: TrendDirection

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


@dataclass(frozen=True)
class MarketStructureResult:
    context: DetectionContext
    points: tuple[MarketStructurePoint, ...]
    current_regime: TrendDirection
    last_high_label: StructureLabel | None
    last_low_label: StructureLabel | None
    closed_candle_count: int
    parameter_version: str

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def closed_candles(
    df: pd.DataFrame,
    context: DetectionContext,
    *,
    time_column: str = "time",
) -> pd.DataFrame:
    """Return sorted candles knowable at the context's closed-candle cutoff.

    Naive timestamps are interpreted as UTC. The original row index is retained in
    `_source_index`, while V2 occurrence and confirmation indexes refer to the
    returned closed-candle frame.
    """

    required = {time_column, "high", "low", "close"}
    missing = required.difference(df.columns)
    if missing:
        raise KeyError(f"missing OHLC columns: {sorted(missing)}")

    data = df.copy()
    data[time_column] = pd.to_datetime(data[time_column], errors="coerce", utc=True)
    if data[time_column].isna().any():
        raise ValueError("time column contains invalid timestamps")

    cutoff = pd.Timestamp(context.last_closed_candle_time)
    if cutoff.tzinfo is None:
        cutoff = cutoff.tz_localize("UTC")
    else:
        cutoff = cutoff.tz_convert("UTC")

    data = data.loc[data[time_column] <= cutoff].copy()
    data = data.sort_values(time_column, kind="stable")
    data.insert(0, "_source_index", data.index)
    data = data.reset_index(drop=True)

    if data.empty:
        return data

    numeric = data[["high", "low", "close"]].apply(
        pd.to_numeric, errors="coerce"
    )
    if numeric.isna().any().any():
        raise ValueError("OHLC columns contain non-numeric or missing values")
    if (numeric["high"] < numeric["low"]).any():
        raise ValueError("candle high cannot be below candle low")
    data[["high", "low", "close"]] = numeric
    return data


def true_range_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Return Wilder-style ATR with an expanding warm-up period."""

    previous_close = df["close"].shift(1)
    true_range = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - previous_close).abs(),
            (df["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(alpha=1.0 / period, adjust=False, min_periods=1).mean()


def extract_causal_pivots(
    df: pd.DataFrame,
    context: DetectionContext,
    config: MarketStructureConfig | None = None,
    *,
    time_column: str = "time",
) -> tuple[pd.DataFrame, tuple[PivotEvidence, ...]]:
    """Extract alternating pivots using only confirmed, closed candles.

    A pivot occurs at candle `i` but becomes knowable only at
    `i + pivot_right_bars`. Consecutive candidates of the same kind are collapsed
    to the more extreme candidate. Opposite candidates must exceed the configured
    ATR-normalized minimum swing.
    """

    cfg = config or MarketStructureConfig()
    candles = closed_candles(df, context, time_column=time_column)
    if candles.empty:
        return candles, ()

    atr = true_range_atr(candles, cfg.atr_period).to_numpy(dtype=float)
    highs = candles["high"].to_numpy(dtype=float)
    lows = candles["low"].to_numpy(dtype=float)
    times = candles[time_column]
    left = cfg.pivot_left_bars
    right = cfg.pivot_right_bars
    candidates: list[PivotEvidence] = []

    for index in range(left, len(candles) - right):
        high_value = highs[index]
        low_value = lows[index]
        is_high = (
            high_value > float(np.max(highs[index - left:index]))
            and high_value >= float(np.max(highs[index + 1:index + right + 1]))
        )
        is_low = (
            low_value < float(np.min(lows[index - left:index]))
            and low_value <= float(np.min(lows[index + 1:index + right + 1]))
        )
        confirmation_index = index + right

        local_atr = max(float(atr[index]), 1e-12)
        high_prominence = min(
            high_value - float(np.min(lows[index - left:index + 1])),
            high_value - float(np.min(lows[index:index + right + 1])),
        ) / local_atr
        low_prominence = min(
            float(np.max(highs[index - left:index + 1])) - low_value,
            float(np.max(highs[index:index + right + 1])) - low_value,
        ) / local_atr

        if is_high and is_low:
            is_high = high_prominence >= low_prominence
            is_low = not is_high

        if is_high:
            candidates.append(
                _pivot(
                    PivotKind.HIGH,
                    high_value,
                    index,
                    confirmation_index,
                    times,
                    high_prominence,
                )
            )
        elif is_low:
            candidates.append(
                _pivot(
                    PivotKind.LOW,
                    low_value,
                    index,
                    confirmation_index,
                    times,
                    low_prominence,
                )
            )

    alternating: list[PivotEvidence] = []
    for candidate in candidates:
        if not alternating:
            alternating.append(candidate)
            continue

        previous = alternating[-1]
        if candidate.kind is previous.kind:
            if _is_more_extreme(candidate, previous):
                alternating[-1] = candidate
            continue

        reference_atr = max(float(atr[candidate.occurrence_index]), 1e-12)
        move_atr = abs(candidate.price - previous.price) / reference_atr
        if move_atr >= cfg.minimum_swing_atr:
            alternating.append(candidate)

    return candles, tuple(alternating)


def classify_market_structure(
    df: pd.DataFrame,
    context: DetectionContext,
    config: MarketStructureConfig | None = None,
    *,
    time_column: str = "time",
) -> MarketStructureResult:
    """Label causal pivots as HH, HL, LH, LL, or equal levels."""

    cfg = config or MarketStructureConfig()
    candles, pivots = extract_causal_pivots(
        df,
        context,
        cfg,
        time_column=time_column,
    )
    if candles.empty:
        return MarketStructureResult(
            context=context,
            points=(),
            current_regime=TrendDirection.UNKNOWN,
            last_high_label=None,
            last_low_label=None,
            closed_candle_count=0,
            parameter_version=cfg.parameter_version,
        )

    atr = true_range_atr(candles, cfg.atr_period).to_numpy(dtype=float)
    previous_high: PivotEvidence | None = None
    previous_low: PivotEvidence | None = None
    latest_high_label: StructureLabel | None = None
    latest_low_label: StructureLabel | None = None
    points: list[MarketStructurePoint] = []

    for pivot in pivots:
        reference_atr = max(float(atr[pivot.occurrence_index]), 1e-12)
        tolerance = cfg.equal_level_tolerance_atr * reference_atr
        change_atr: float | None = None

        if pivot.kind is PivotKind.HIGH:
            if previous_high is None:
                label = StructureLabel.INITIAL_HIGH
            else:
                difference = pivot.price - previous_high.price
                change_atr = difference / reference_atr
                if difference > tolerance:
                    label = StructureLabel.HIGHER_HIGH
                elif difference < -tolerance:
                    label = StructureLabel.LOWER_HIGH
                else:
                    label = StructureLabel.EQUAL_HIGH
            previous_high = pivot
            latest_high_label = label
        else:
            if previous_low is None:
                label = StructureLabel.INITIAL_LOW
            else:
                difference = pivot.price - previous_low.price
                change_atr = difference / reference_atr
                if difference > tolerance:
                    label = StructureLabel.HIGHER_LOW
                elif difference < -tolerance:
                    label = StructureLabel.LOWER_LOW
                else:
                    label = StructureLabel.EQUAL_LOW
            previous_low = pivot
            latest_low_label = label

        regime = _regime(latest_high_label, latest_low_label)
        points.append(
            MarketStructurePoint(
                pivot=pivot,
                label=label,
                change_atr=change_atr,
                regime_after=regime,
            )
        )

    current_regime = (
        points[-1].regime_after if points else TrendDirection.UNKNOWN
    )
    return MarketStructureResult(
        context=context,
        points=tuple(points),
        current_regime=current_regime,
        last_high_label=latest_high_label,
        last_low_label=latest_low_label,
        closed_candle_count=len(candles),
        parameter_version=cfg.parameter_version,
    )


def _pivot(
    kind: PivotKind,
    price: float,
    occurrence_index: int,
    confirmation_index: int,
    times: pd.Series,
    strength_atr: float,
) -> PivotEvidence:
    return PivotEvidence(
        kind=kind,
        price=float(price),
        occurrence_index=occurrence_index,
        occurrence_time=times.iloc[occurrence_index].to_pydatetime(),
        confirmation_index=confirmation_index,
        confirmation_time=times.iloc[confirmation_index].to_pydatetime(),
        strength_atr=max(0.0, float(strength_atr)),
    )


def _is_more_extreme(candidate: PivotEvidence, previous: PivotEvidence) -> bool:
    if candidate.kind is PivotKind.HIGH:
        return candidate.price > previous.price
    return candidate.price < previous.price


def _regime(
    high_label: StructureLabel | None,
    low_label: StructureLabel | None,
) -> TrendDirection:
    if (
        high_label is StructureLabel.HIGHER_HIGH
        and low_label is StructureLabel.HIGHER_LOW
    ):
        return TrendDirection.UP
    if (
        high_label is StructureLabel.LOWER_HIGH
        and low_label is StructureLabel.LOWER_LOW
    ):
        return TrendDirection.DOWN
    if high_label is None or low_label is None:
        return TrendDirection.UNKNOWN
    return TrendDirection.SIDEWAYS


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
