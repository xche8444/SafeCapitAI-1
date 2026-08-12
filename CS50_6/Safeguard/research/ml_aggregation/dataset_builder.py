"""Build reusable ML feature and target panels from candidate snapshots."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

import pandas as pd

from .candidate_store import CandidateSnapshot, CandidateSnapshotStore
from .contracts import AggregationFeatureSchema, TargetSpec
from .feature_builder import PatternAggregationFeatureBuilder


_KEY_COLUMNS = ("horizon", "ticker", "decision_time")


def infer_feature_schema(snapshots: Iterable[CandidateSnapshot]) -> AggregationFeatureSchema:
    materialized = list(snapshots)
    candidates = [candidate for snapshot in materialized for candidate in snapshot.candidates]
    return PatternAggregationFeatureBuilder.infer_schema(candidates)


def build_feature_panel(
    store: CandidateSnapshotStore,
    *,
    schema: AggregationFeatureSchema | None = None,
    horizons: Iterable[str] | None = None,
) -> tuple[pd.DataFrame, AggregationFeatureSchema]:
    snapshots = list(store.iter_snapshots(horizons=horizons))
    if not snapshots:
        raise ValueError("No candidate snapshots were found")
    resolved_schema = schema or infer_feature_schema(snapshots)
    builder = PatternAggregationFeatureBuilder(resolved_schema)
    rows = []
    for snapshot in snapshots:
        rows.append({
            "horizon": snapshot.horizon,
            "ticker": snapshot.ticker,
            "decision_time": pd.Timestamp(snapshot.decision_time),
            "snapshot_identity": snapshot.cache_identity,
            "feature_version": resolved_schema.feature_version,
            "candidate_schema_version": snapshot.schema_version,
            "source_data_version": snapshot.source_data_version,
            **builder.transform(snapshot.candidates),
        })
    frame = pd.DataFrame(rows)
    frame = frame.drop_duplicates(subset=list(_KEY_COLUMNS), keep="last")
    frame = frame.sort_values(list(_KEY_COLUMNS)).reset_index(drop=True)
    return frame, resolved_schema


def attach_target(
    feature_panel: pd.DataFrame,
    return_panel: pd.DataFrame,
    target: TargetSpec,
) -> pd.DataFrame:
    """Attach raw labels without fitting global clipping parameters.

    `return_panel` must already use next-open execution and contain the exact
    target horizon requested. Quantile clipping is intentionally deferred to
    each rolling training window.
    """
    required = {*_KEY_COLUMNS, "execution_time", "target_end_time", "future_return"}
    missing = sorted(required - set(return_panel.columns))
    if missing:
        raise ValueError(f"return_panel is missing required columns: {missing}")
    returns = return_panel.copy()
    returns["decision_time"] = pd.to_datetime(returns["decision_time"], utc=True)
    returns["execution_time"] = pd.to_datetime(returns["execution_time"], utc=True)
    returns["target_end_time"] = pd.to_datetime(returns["target_end_time"], utc=True)
    returns = returns[returns["horizon"] == target.horizon].copy()
    returns = returns.rename(columns={"future_return": "target_absolute_return"})
    group = returns.groupby(["horizon", "decision_time"], observed=True)["target_absolute_return"]
    returns["target_cross_sectional_excess"] = returns["target_absolute_return"] - group.transform("mean")
    percentile = group.rank(method="average", pct=True)
    returns["target_cross_sectional_rank"] = 2.0 * percentile - 1.0

    target_column = {
        "absolute_return": "target_absolute_return",
        "cross_sectional_excess": "target_cross_sectional_excess",
        "cross_sectional_rank": "target_cross_sectional_rank",
    }[target.kind]
    returns["target"] = returns[target_column]
    returns["target_name"] = target.name
    returns["target_version"] = target.version

    features = feature_panel.copy()
    features["decision_time"] = pd.to_datetime(features["decision_time"], utc=True)
    output = features.merge(
        returns[[
            *_KEY_COLUMNS,
            "execution_time",
            "target_end_time",
            "target_absolute_return",
            "target_cross_sectional_excess",
            "target_cross_sectional_rank",
            "target",
            "target_name",
            "target_version",
        ]],
        on=list(_KEY_COLUMNS),
        how="inner",
        validate="one_to_one",
    )
    return output.sort_values(["decision_time", "ticker"]).reset_index(drop=True)


def label_availability_by_decision(dataset: pd.DataFrame) -> dict[pd.Timestamp, pd.Timestamp]:
    required = {"decision_time", "target_end_time"}
    if not required.issubset(dataset.columns):
        raise ValueError("dataset must contain decision_time and target_end_time")
    grouped = dataset.groupby("decision_time", observed=True)["target_end_time"].max()
    return {pd.Timestamp(decision): pd.Timestamp(end) for decision, end in grouped.items()}


def write_dataset_bundle(
    output: str | Path,
    dataset: pd.DataFrame,
    schema: AggregationFeatureSchema,
    target: TargetSpec,
) -> None:
    root = Path(output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    parquet_path = root / "dataset.parquet"
    temporary = root / "dataset.tmp.parquet"
    try:
        dataset.to_parquet(temporary, index=False)
    except ImportError as exc:
        raise RuntimeError("Writing the ML dataset requires pyarrow or fastparquet") from exc
    os.replace(temporary, parquet_path)
    metadata = {
        "rows": len(dataset),
        "tickers": int(dataset["ticker"].nunique()),
        "decisions": int(dataset["decision_time"].nunique()),
        "decision_start": dataset["decision_time"].min().isoformat(),
        "decision_end": dataset["decision_time"].max().isoformat(),
        "feature_schema": asdict(schema),
        "target": asdict(target),
    }
    temporary_metadata = root / "metadata.tmp.json"
    temporary_metadata.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    os.replace(temporary_metadata, root / "metadata.json")
