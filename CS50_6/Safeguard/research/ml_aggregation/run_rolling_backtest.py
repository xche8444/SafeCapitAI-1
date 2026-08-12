"""Run point-in-time ML aggregation IC and default-strategy backtests."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.evaluation import evaluate_all, evaluate_ic

from .contracts import AggregationFeatureSchema, RollingTrainingSpec
from .dataset_builder import attach_target
from .model_variants import fixed_model_variants
from .rolling_trainer import rolling_predict
from .targets import build_return_panel, default_target_specs, strategy_target_spec


TRAINING_DEFAULTS = {
    "4h": (40, 20),
    "1_session": (126, 60),
    "5_sessions": (104, 52),
}


def _read_features(root: Path) -> pd.DataFrame:
    parquet = root / "features.parquet"
    compressed_csv = root / "features.csv.gz"
    if parquet.exists():
        return pd.read_parquet(parquet)
    if compressed_csv.exists():
        return pd.read_csv(compressed_csv, compression="gzip")
    raise FileNotFoundError(f"No feature panel found under {root}")


def _write_frame(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False, compression="gzip")
    os.replace(temporary, path)


def _write_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _predictive_ic(signals: pd.DataFrame, output: Path) -> dict:
    rows = []
    summary = {}
    for model, frame in signals.groupby("model", sort=True):
        evaluation = frame.assign(future_return=frame["target_future_return"])
        all_ic, all_summary = evaluate_ic(evaluation, active_only=False)
        active_ic, active_summary = evaluate_ic(evaluation, active_only=True)
        all_ic["model"] = model
        all_ic["sample"] = "all"
        active_ic["model"] = model
        active_ic["sample"] = "active"
        rows.extend([all_ic, active_ic])
        summary[model] = {"ic_all": all_summary, "ic_active": active_summary}
    combined = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    combined.to_csv(output / "predictive_ic_by_timestamp.csv", index=False)
    _write_json(summary, output / "predictive_ic_metrics.json")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--feature-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--horizons", nargs="*", choices=tuple(HORIZONS), default=list(HORIZONS))
    parser.add_argument("--evaluation-decisions", type=int, default=60)
    parser.add_argument("--training-decisions", type=int, default=None)
    parser.add_argument("--minimum-training-decisions", type=int, default=None)
    parser.add_argument("--target-kind", choices=("absolute_return", "cross_sectional_excess", "cross_sectional_rank"), default="cross_sectional_excess")
    parser.add_argument("--target-labels", nargs="*", choices=("1d", "5d", "10d"), default=None)
    parser.add_argument("--variants", nargs="*", default=None)
    args = parser.parse_args()

    data_root = Path(args.data_root).resolve()
    output = Path(args.output).resolve()
    features = _read_features(Path(args.feature_root).resolve())
    features["decision_time"] = pd.to_datetime(features["decision_time"], utc=True)
    available_variants = fixed_model_variants()
    if args.variants:
        requested = set(args.variants)
        variants = tuple(item for item in available_variants if item.variant_id in requested)
        missing = requested.difference(item.variant_id for item in variants)
        if missing:
            raise ValueError(f"Unknown model variants: {', '.join(sorted(missing))}")
    else:
        variants = available_variants

    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "evaluation_decisions": args.evaluation_decisions,
        "target_kind": args.target_kind,
        "variants": [asdict(item) for item in variants],
        "horizons": {},
    }
    for horizon in args.horizons:
        horizon_features = features[features["horizon"] == horizon].copy()
        decisions = tuple(sorted(horizon_features["decision_time"].unique()))
        default_training, default_minimum = TRAINING_DEFAULTS[horizon]
        training = RollingTrainingSpec(
            horizon=horizon,
            training_decisions=args.training_decisions or default_training,
            minimum_training_decisions=args.minimum_training_decisions or default_minimum,
        )
        strategy_spec = strategy_target_spec(horizon)
        strategy_returns = build_return_panel(data_root, horizon, decisions, strategy_spec)
        strategy_returns = strategy_returns.rename(columns={"future_return": "strategy_future_return"})
        prediction_frames = []
        target_rows = []
        targets = default_target_specs(horizon, kind=args.target_kind)
        if args.target_labels:
            targets = tuple(
                target for target in targets
                if any(f"__future_{label}__" in target.name for label in args.target_labels)
            )
        for target in targets:
            returns = build_return_panel(data_root, horizon, decisions, target)
            dataset = attach_target(horizon_features, returns, target)
            predictions = rolling_predict(
                dataset,
                target,
                training,
                variants,
                evaluation_decisions=args.evaluation_decisions,
            )
            prediction_frames.append(predictions)
            target_rows.append({
                "target": asdict(target),
                "dataset_rows": len(dataset),
                "dataset_decisions": int(dataset["decision_time"].nunique()) if not dataset.empty else 0,
                "prediction_rows": len(predictions),
                "prediction_decisions": int(predictions["decision_time"].nunique()) if not predictions.empty else 0,
            })
        signals = pd.concat(prediction_frames, ignore_index=True) if prediction_frames else pd.DataFrame()
        if signals.empty:
            raise RuntimeError(
                f"No predictions for {horizon}; extend candidate history or lower the explicit smoke-test minimum"
            )
        signals = signals.merge(
            strategy_returns[["horizon", "ticker", "decision_time", "strategy_future_return"]],
            on=["horizon", "ticker", "decision_time"],
            how="left",
            validate="many_to_one",
        )
        horizon_output = output / horizon
        _write_frame(signals, horizon_output / "ml_signals.csv.gz")
        ic_summary = _predictive_ic(signals, horizon_output)
        strategy_summary = evaluate_all(
            signals.assign(future_return=signals["strategy_future_return"]),
            HORIZONS[horizon].annual_periods,
            horizon_output / "strategy_evaluation",
        )
        manifest["horizons"][horizon] = {
            "training": asdict(training),
            "feature_decisions": len(decisions),
            "targets": target_rows,
            "prediction_rows": len(signals),
            "predictive_ic": ic_summary,
            "strategy": strategy_summary,
        }
        _write_json(manifest, output / "run_status.json")
    manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(manifest, output / "run_manifest.json")
    _write_json(manifest, output / "run_status.json")


if __name__ == "__main__":
    main()
