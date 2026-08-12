"""Strict past-only rolling fit plans for cross-sectional panel data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd

from .contracts import RollingTrainingSpec


@dataclass(frozen=True)
class RollingFit:
    fit_id: str
    horizon: str
    train_decisions: tuple[pd.Timestamp, ...]
    prediction_decision: pd.Timestamp
    train_start: pd.Timestamp
    train_end: pd.Timestamp


def build_rolling_fits(
    decision_times: Iterable[pd.Timestamp | str],
    label_available_at: dict[pd.Timestamp, pd.Timestamp],
    spec: RollingTrainingSpec,
) -> tuple[RollingFit, ...]:
    """Create rolling fits whose training labels exist before prediction time.

    `label_available_at` is mandatory. A historical feature row can enter the
    training window only when its future-return endpoint is strictly earlier
    than the prediction decision, preventing overlapping-target leakage.
    """
    decisions = tuple(sorted({pd.Timestamp(value) for value in decision_times}))
    availability = {
        pd.Timestamp(decision): pd.Timestamp(available)
        for decision, available in label_available_at.items()
    }
    fits: list[RollingFit] = []
    last_fit_position: int | None = None

    for position, prediction_time in enumerate(decisions):
        if last_fit_position is not None and position - last_fit_position < spec.retrain_every_decisions:
            continue
        eligible_history = [
            decision for decision in decisions[:position]
            if decision in availability and availability[decision] < prediction_time
        ]
        train = tuple(eligible_history[-spec.training_decisions:])
        if len(train) < spec.minimum_training_decisions:
            continue
        fits.append(RollingFit(
            fit_id=f"{spec.horizon}__{prediction_time.isoformat()}",
            horizon=spec.horizon,
            train_decisions=train,
            prediction_decision=prediction_time,
            train_start=train[0],
            train_end=train[-1],
        ))
        last_fit_position = position
    return tuple(fits)
