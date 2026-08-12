"""Versioned contracts for ML aggregation datasets and rolling experiments."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


TargetKind = Literal["absolute_return", "cross_sectional_excess", "cross_sectional_rank"]


@dataclass(frozen=True)
class TargetSpec:
    name: str
    horizon: str
    holding_periods: int
    kind: TargetKind
    execution_lag_bars: int = 1
    clip_lower_quantile: float | None = 0.01
    clip_upper_quantile: float | None = 0.99
    version: str = "ml-target-v1"

    def __post_init__(self) -> None:
        if self.holding_periods < 1:
            raise ValueError("holding_periods must be positive")
        if self.execution_lag_bars < 1:
            raise ValueError("execution_lag_bars must prevent same-bar execution")
        if self.clip_lower_quantile is not None and not 0 <= self.clip_lower_quantile < 0.5:
            raise ValueError("clip_lower_quantile must be in [0, 0.5)")
        if self.clip_upper_quantile is not None and not 0.5 < self.clip_upper_quantile <= 1:
            raise ValueError("clip_upper_quantile must be in (0.5, 1]")


@dataclass(frozen=True)
class AggregationFeatureSchema:
    pattern_names: tuple[str, ...]
    pattern_families: tuple[str, ...]
    feature_version: str = "ml-aggregation-features-v1"
    top_k_confidences: tuple[int, ...] = (1, 3, 5)

    def __post_init__(self) -> None:
        if len(set(self.pattern_names)) != len(self.pattern_names):
            raise ValueError("pattern_names must be unique")
        if len(set(self.pattern_families)) != len(self.pattern_families):
            raise ValueError("pattern_families must be unique")
        if any(k < 1 for k in self.top_k_confidences):
            raise ValueError("top_k_confidences must be positive")


@dataclass(frozen=True)
class RollingTrainingSpec:
    horizon: str
    training_decisions: int
    minimum_training_decisions: int
    retrain_every_decisions: int = 1
    minimum_cross_section: int = 30
    version: str = "rolling-training-v1"

    def __post_init__(self) -> None:
        if self.training_decisions < 1:
            raise ValueError("training_decisions must be positive")
        if not 1 <= self.minimum_training_decisions <= self.training_decisions:
            raise ValueError("minimum_training_decisions must be within the rolling window")
        if self.retrain_every_decisions < 1:
            raise ValueError("retrain_every_decisions must be positive")
        if self.minimum_cross_section < 2:
            raise ValueError("minimum_cross_section must be at least two")


@dataclass(frozen=True)
class ModelVariantSpec:
    variant_id: str
    family: Literal["ridge", "elastic_net", "lightgbm"]
    parameters: dict[str, Any] = field(default_factory=dict)
    version: str = "ml-model-grid-v1"

    def __post_init__(self) -> None:
        if not self.variant_id.strip():
            raise ValueError("variant_id cannot be empty")
