"""Strict past-only rolling estimators for pattern aggregation features."""

from __future__ import annotations

from dataclasses import asdict
from typing import Iterable

import numpy as np
import pandas as pd

from .contracts import ModelVariantSpec, RollingTrainingSpec, TargetSpec
from .dataset_builder import label_availability_by_decision
from .rolling_plan import build_rolling_fits


_NON_FEATURE_COLUMNS = {
    "horizon", "ticker", "decision_time", "snapshot_identity", "feature_version",
    "candidate_schema_version", "source_data_version", "execution_time",
    "target_end_time", "target_absolute_return", "target_cross_sectional_excess",
    "target_cross_sectional_rank", "target", "target_name", "target_version",
}


def feature_columns(dataset: pd.DataFrame) -> tuple[str, ...]:
    return tuple(
        column for column in dataset.select_dtypes(include=[np.number]).columns
        if column not in _NON_FEATURE_COLUMNS
    )


def _estimator(variant: ModelVariantSpec):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import ElasticNet, Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    if variant.family == "lightgbm":
        try:
            from lightgbm import LGBMRegressor
        except ImportError as exc:
            raise RuntimeError(
                "LightGBM variants require the optional lightgbm package"
            ) from exc
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("model", LGBMRegressor(**variant.parameters)),
        ])
    model = Ridge(**variant.parameters) if variant.family == "ridge" else ElasticNet(**variant.parameters)
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
        ("model", model),
    ])


def _clip_training_target(values: pd.Series, target: TargetSpec) -> pd.Series:
    lower = (
        values.quantile(target.clip_lower_quantile)
        if target.clip_lower_quantile is not None else None
    )
    upper = (
        values.quantile(target.clip_upper_quantile)
        if target.clip_upper_quantile is not None else None
    )
    return values.clip(lower=lower, upper=upper)


def rolling_predict(
    dataset: pd.DataFrame,
    target: TargetSpec,
    training: RollingTrainingSpec,
    variants: tuple[ModelVariantSpec, ...],
    *,
    evaluation_decisions: int = 60,
    evaluation_times: Iterable[pd.Timestamp | str] | None = None,
) -> pd.DataFrame:
    data = dataset.dropna(subset=["target", "target_end_time"]).copy()
    data["decision_time"] = pd.to_datetime(data["decision_time"], utc=True)
    data["target_end_time"] = pd.to_datetime(data["target_end_time"], utc=True)
    counts = data.groupby("decision_time", observed=True)["ticker"].nunique()
    valid_decisions = counts[counts >= training.minimum_cross_section].index
    data = data[data["decision_time"].isin(valid_decisions)]
    decisions = tuple(sorted(data["decision_time"].unique()))
    evaluation_set = (
        {pd.Timestamp(value) for value in evaluation_times}
        if evaluation_times is not None
        else set(decisions[-evaluation_decisions:])
    )
    fits = build_rolling_fits(
        decisions,
        label_availability_by_decision(data),
        training,
    )
    columns = feature_columns(data)
    if not columns:
        raise ValueError("No numeric aggregation features were found")
    rows = []
    for fit in fits:
        if fit.prediction_decision not in evaluation_set:
            continue
        train = data[data["decision_time"].isin(fit.train_decisions)]
        predict = data[data["decision_time"] == fit.prediction_decision]
        if train.empty or predict.empty:
            continue
        clipped_target = _clip_training_target(train["target"].astype(float), target)
        for variant in variants:
            estimator = _estimator(variant)
            estimator.fit(train.loc[:, columns], clipped_target)
            scores = estimator.predict(predict.loc[:, columns])
            for position, (_, observation) in enumerate(predict.iterrows()):
                rows.append({
                    "horizon": training.horizon,
                    "ticker": observation["ticker"],
                    "decision_time": fit.prediction_decision,
                    "execution_time": observation["execution_time"],
                    "target_end_time": observation["target_end_time"],
                    "target_name": target.name,
                    "target_kind": target.kind,
                    "model": f"{target.name}__{variant.variant_id}",
                    "model_family": variant.family,
                    "alpha_score": float(scores[position]),
                    "target_future_return": float(observation["target_absolute_return"]),
                    "train_start": fit.train_start,
                    "train_end": fit.train_end,
                    "train_decisions": len(fit.train_decisions),
                    "train_rows": len(train),
                    "feature_count": len(columns),
                    "model_parameters": asdict(variant),
                })
    return pd.DataFrame(rows)
