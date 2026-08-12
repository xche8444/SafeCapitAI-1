"""Point-in-time future-return targets built from frozen OHLC snapshots."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.data import load_horizon

from .contracts import TargetSpec


TARGET_BARS = {
    "4h": (("4h", 8), ("1d", 13), ("2d", 26)),
    "1_session": (("4h", 4), ("1d", 7), ("2d", 14)),
    "5_sessions": (("1d", 1), ("5d", 5), ("10d", 10)),
}


def default_target_specs(
    horizon: str,
    *,
    kind: str = "cross_sectional_excess",
) -> tuple[TargetSpec, ...]:
    if horizon not in TARGET_BARS:
        raise ValueError(f"Unsupported horizon: {horizon}")
    return tuple(
        TargetSpec(
            name=f"{horizon}__future_{label}__{kind}",
            horizon=horizon,
            holding_periods=bars,
            kind=kind,
        )
        for label, bars in TARGET_BARS[horizon]
    )


def strategy_target_spec(horizon: str) -> TargetSpec:
    return TargetSpec(
        name=f"{horizon}__strategy_holding_return",
        horizon=horizon,
        holding_periods=HORIZONS[horizon].target_bars,
        kind="absolute_return",
        clip_lower_quantile=None,
        clip_upper_quantile=None,
    )


def build_return_panel(
    data_root: str | Path,
    horizon: str,
    decision_times: Iterable[pd.Timestamp | str],
    target: TargetSpec,
) -> pd.DataFrame:
    """Return from the permitted post-decision open to a later bar open."""
    if target.horizon != horizon:
        raise ValueError("Target horizon does not match requested data horizon")
    decisions = tuple(sorted({pd.Timestamp(value) for value in decision_times}))
    frames = load_horizon(Path(data_root), horizon)
    rows = []
    for ticker, frame in frames.items():
        times = frame["time"]
        for decision in decisions:
            first_after = int(times.searchsorted(decision, side="right"))
            entry_position = first_after + target.execution_lag_bars - 1
            exit_position = entry_position + target.holding_periods
            if entry_position >= len(frame) or exit_position >= len(frame):
                continue
            entry = frame.iloc[entry_position]
            exit_row = frame.iloc[exit_position]
            entry_price = float(entry["open"])
            exit_price = float(exit_row["open"])
            if entry_price <= 0 or exit_price <= 0:
                continue
            rows.append({
                "horizon": horizon,
                "ticker": ticker,
                "decision_time": decision,
                "execution_time": pd.Timestamp(entry["time"]),
                "target_end_time": pd.Timestamp(exit_row["time"]),
                "future_return": exit_price / entry_price - 1.0,
            })
    return pd.DataFrame(rows)
