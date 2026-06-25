"""
pipeline/boost/labels.py — outcome label generation (backtesting).
"""
from __future__ import annotations

import pandas as pd

from ._constants import (
    OUTCOME_THRESHOLD, _EXPECTED_AFTER, ATR_MULTIPLIER, MAX_WAIT_BARS,
)
from .features import _compute_atr_absolute


def _compute_outcome(
    ohlcv: pd.DataFrame,
    ref_idx: int,
    horizon: int,
    direction: str,
) -> int | None:
    """
    Fixed-horizon label: 1 if price moved in the expected direction
    within `horizon` bars, 0 otherwise. Returns None if out of data.
    """
    exit_idx = ref_idx + horizon
    if exit_idx >= len(ohlcv):
        return None
    price_entry = ohlcv["close_price"].iloc[ref_idx]
    price_exit  = ohlcv["close_price"].iloc[exit_idx]
    if price_entry == 0 or pd.isna(price_entry):
        return None
    actual_return = (price_exit - price_entry) / price_entry
    if actual_return > OUTCOME_THRESHOLD:
        actual_move = "up"
    elif actual_return < -OUTCOME_THRESHOLD:
        actual_move = "down"
    else:
        actual_move = "flat"
    expected_move = _EXPECTED_AFTER.get(direction, "flat")
    if expected_move == "flat":
        return 1 if actual_move == "flat" else 0
    return 1 if actual_move == expected_move else 0


def _compute_outcome_adaptive(
    ohlcv: pd.DataFrame,
    ref_idx: int,
    direction: str,
    family: str = "chart",
    interval: str = "1h",
) -> int | None:
    """
    ATR-adaptive label: scan bar-by-bar until price moves ≥ ATR_MULTIPLIER×ATR
    or MAX_WAIT_BARS is reached, then check direction vs expectation.
    Returns 1 / 0 / None (out of data).
    [v2] ATR_MULTIPLIER is now interval-aware (1h=1.0, 1d=1.5, 1wk=2.0).
    """
    max_bars    = MAX_WAIT_BARS.get(family, 50)
    atr         = _compute_atr_absolute(ohlcv, ref_idx)
    entry_price = float(ohlcv["close_price"].iloc[ref_idx])
    if entry_price == 0 or pd.isna(entry_price):
        return None

    atr_mul = ATR_MULTIPLIER.get(interval, 1.0) if isinstance(ATR_MULTIPLIER, dict) else ATR_MULTIPLIER
    target = atr * atr_mul
    if target > 0:
        for k in range(1, max_bars + 1):
            idx = ref_idx + k
            if idx >= len(ohlcv):
                return None
            price = float(ohlcv["close_price"].iloc[idx])
            move  = price - entry_price
            if move >= target:
                return 1 if direction == "bullish" else 0
            if move <= -target:
                return 1 if direction == "bearish" else 0

    # fallback: evaluate at max_bars
    exit_idx = ref_idx + max_bars
    if exit_idx >= len(ohlcv):
        return None
    price_exit    = float(ohlcv["close_price"].iloc[exit_idx])
    actual_return = (price_exit - entry_price) / entry_price
    if actual_return > OUTCOME_THRESHOLD:
        actual_move = "up"
    elif actual_return < -OUTCOME_THRESHOLD:
        actual_move = "down"
    else:
        actual_move = "flat"
    expected_move = _EXPECTED_AFTER.get(direction, "flat")
    if expected_move == "flat":
        return 1 if actual_move == "flat" else 0
    return 1 if actual_move == expected_move else 0


def _compute_breakout_outcome(
    ohlcv: pd.DataFrame,
    ref_idx: int,
    family: str = "chart",
    interval: str = "1h",
) -> int | None:
    """
    For neutral consolidation patterns (Rectangle, Sym. Triangle, Megaphone):
    label=1 (bullish breakout) if price moves UP ≥ ATR first;
    label=0 if price moves DOWN first or neither within MAX_WAIT_BARS.
    [v2] ATR_MULTIPLIER is now interval-aware (1h=1.0, 1d=1.5, 1wk=2.0).
    """
    max_bars    = MAX_WAIT_BARS.get(family, 50)
    atr         = _compute_atr_absolute(ohlcv, ref_idx)
    entry_price = float(ohlcv["close_price"].iloc[ref_idx])
    if entry_price == 0 or pd.isna(entry_price) or atr == 0:
        return None
    atr_mul = ATR_MULTIPLIER.get(interval, 1.0) if isinstance(ATR_MULTIPLIER, dict) else ATR_MULTIPLIER
    target = atr * atr_mul
    for k in range(1, max_bars + 1):
        idx = ref_idx + k
        if idx >= len(ohlcv):
            return None
        price = float(ohlcv["close_price"].iloc[idx])
        if price - entry_price >= target:
            return 1
        if entry_price - price >= target:
            return 0
    return 0  # no clear breakout within max_bars → non-bullish
