"""Backfill only missing predictions for an exact common evaluation calendar."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.evaluation import evaluate_all

from .align_existing_predictions import SOURCE_LAYOUT, _read_signals
from .contracts import RollingTrainingSpec
from .dataset_builder import attach_target
from .model_variants import fixed_model_variants
from .rolling_trainer import rolling_predict
from .run_rolling_backtest import (
    TRAINING_DEFAULTS,
    _predictive_ic,
    _read_features,
    _write_frame,
    _write_json,
)
from .targets import build_return_panel, default_target_specs, strategy_target_spec


def _shared_label_calendar(datasets: dict[str, pd.DataFrame], size: int) -> tuple[pd.Timestamp, ...]:
    calendars = [set(frame["decision_time"]) for frame in datasets.values()]
    common = tuple(sorted(set.intersection(*calendars))) if calendars else ()
    if len(common) < size:
        raise RuntimeError(f"Only {len(common)} shared label decisions are available; requested {size}")
    return common[-size:]


def _load_completed_signals(artifacts_root: Path, horizon: str) -> pd.DataFrame:
    frames = [
        _read_signals(artifacts_root / source / horizon / "ml_signals.csv.gz")
        for source in SOURCE_LAYOUT[horizon]
    ]
    signals = pd.concat(frames, ignore_index=True)
    key = ["model", "ticker", "decision_time"]
    if signals.duplicated(key).any():
        raise ValueError(f"Duplicate completed predictions for {horizon}")
    return signals


def _comparison_rows(ic_summary: dict, strategy_summary: dict, horizon: str) -> list[dict]:
    rows = []
    for model in sorted(ic_summary):
        ic = ic_summary[model]["ic_all"]
        strategy = strategy_summary[model]
        parts = model.split("__")
        rows.append({
            "horizon": horizon,
            "target": parts[1],
            "variant": "__".join(parts[3:]),
            "model": model,
            "decisions": ic["timestamps"],
            "mean_spearman_ic": ic["mean_spearman_ic"],
            "spearman_icir": ic["spearman_icir"],
            "spearman_positive_ratio": ic["spearman_positive_ratio"],
            "long_only_net_return": strategy["long_only"]["net_total_return"],
            "long_only_sharpe": strategy["long_only"]["sharpe"],
            "long_only_turnover": strategy["long_only"]["average_turnover"],
            "long_short_net_return": strategy["long_short"]["net_total_return"],
            "long_short_sharpe": strategy["long_short"]["sharpe"],
            "long_short_turnover": strategy["long_short"]["average_turnover"],
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--feature-root", required=True)
    parser.add_argument("--artifacts-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--evaluation-decisions", type=int, default=60)
    parser.add_argument(
        "--horizons", nargs="*", choices=tuple(SOURCE_LAYOUT), default=list(SOURCE_LAYOUT)
    )
    args = parser.parse_args()

    data_root = Path(args.data_root).resolve()
    artifacts_root = Path(args.artifacts_root).resolve()
    output = Path(args.output).resolve()
    features = _read_features(Path(args.feature_root).resolve())
    features["decision_time"] = pd.to_datetime(features["decision_time"], utc=True)
    variants = fixed_model_variants()
    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "evaluation_decisions": args.evaluation_decisions,
        "backfill_rule": "fit_only_model_target_decisions_missing_from_exact_shared_calendar",
        "horizons": {},
    }
    comparisons = []

    for horizon in args.horizons:
        horizon_features = features[features["horizon"] == horizon].copy()
        decisions = tuple(sorted(horizon_features["decision_time"].unique()))
        target_specs = default_target_specs(horizon)
        datasets = {}
        for target in target_specs:
            returns = build_return_panel(data_root, horizon, decisions, target)
            datasets[target.name] = attach_target(horizon_features, returns, target)
        exact_calendar = _shared_label_calendar(datasets, args.evaluation_decisions)
        exact_set = set(exact_calendar)
        completed = _load_completed_signals(artifacts_root, horizon)
        retained = completed[completed["decision_time"].isin(exact_set)].copy()

        default_training, default_minimum = TRAINING_DEFAULTS[horizon]
        training = RollingTrainingSpec(
            horizon=horizon,
            training_decisions=default_training,
            minimum_training_decisions=default_minimum,
        )
        strategy_spec = strategy_target_spec(horizon)
        strategy_returns = build_return_panel(data_root, horizon, decisions, strategy_spec)
        strategy_returns = strategy_returns.rename(columns={"future_return": "strategy_future_return"})
        backfilled_frames = []
        target_audit = []

        for target in target_specs:
            existing_target = retained[retained["target_name"] == target.name]
            existing_decisions = set(existing_target["decision_time"])
            missing = tuple(sorted(exact_set.difference(existing_decisions)))
            if missing:
                backfill = rolling_predict(
                    datasets[target.name],
                    target,
                    training,
                    variants,
                    evaluation_times=missing,
                )
                backfill = backfill.merge(
                    strategy_returns[["horizon", "ticker", "decision_time", "strategy_future_return"]],
                    on=["horizon", "ticker", "decision_time"],
                    how="left",
                    validate="many_to_one",
                )
                backfilled_frames.append(backfill)
            target_audit.append({
                "target_name": target.name,
                "retained_decisions": len(existing_decisions),
                "backfilled_decisions": len(missing),
                "backfilled_timestamps": [value.isoformat() for value in missing],
            })

        frames = [retained, *backfilled_frames]
        exact_signals = pd.concat(frames, ignore_index=True)
        exact_signals = exact_signals[exact_signals["decision_time"].isin(exact_set)]
        key = ["model", "ticker", "decision_time"]
        if exact_signals.duplicated(key).any():
            raise ValueError(f"Duplicate exact-calendar predictions for {horizon}")
        coverage = exact_signals.groupby("model", observed=True)["decision_time"].nunique()
        incomplete = coverage[coverage != args.evaluation_decisions]
        if not incomplete.empty:
            raise RuntimeError(f"Incomplete exact calendar for {horizon}: {incomplete.to_dict()}")

        horizon_output = output / horizon
        _write_frame(exact_signals, horizon_output / "exact_ml_signals.csv.gz")
        ic_summary = _predictive_ic(exact_signals, horizon_output)
        strategy_summary = evaluate_all(
            exact_signals.assign(future_return=exact_signals["strategy_future_return"]),
            HORIZONS[horizon].annual_periods,
            horizon_output / "strategy_evaluation",
        )
        comparisons.extend(_comparison_rows(ic_summary, strategy_summary, horizon))
        manifest["horizons"][horizon] = {
            "training": asdict(training),
            "calendar_start": exact_calendar[0].isoformat(),
            "calendar_end": exact_calendar[-1].isoformat(),
            "calendar_decisions": len(exact_calendar),
            "retained_signal_rows": len(retained),
            "backfilled_signal_rows": sum(len(frame) for frame in backfilled_frames),
            "final_signal_rows": len(exact_signals),
            "targets": target_audit,
        }
        _write_json(manifest, output / "backfill_status.json")

    comparison = pd.DataFrame(comparisons).sort_values(["horizon", "target", "variant"])
    comparison.to_csv(output / "exact60_model_comparison.csv", index=False)
    manifest["comparison_rows"] = len(comparison)
    manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(manifest, output / "backfill_manifest.json")
    _write_json(manifest, output / "backfill_status.json")


if __name__ == "__main__":
    main()
