"""Align completed rolling predictions to a common target calendar."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.evaluation import evaluate_all

from .run_rolling_backtest import _predictive_ic, _write_frame, _write_json


SOURCE_LAYOUT = {
    "1_session": (
        "rolling_ridge_full",
        "rolling_lightgbm_full",
        "rolling_elastic_sparse_full",
        "rolling_elastic_balanced_full",
    ),
    "5_sessions": (
        "rolling_ridge_full",
        "rolling_lightgbm_full",
        "rolling_elastic_sparse_full",
        "rolling_elastic_balanced_weekly",
    ),
}


def _read_signals(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    frame = pd.read_csv(path, compression="gzip")
    frame["decision_time"] = pd.to_datetime(frame["decision_time"], utc=True)
    return frame


def _common_calendar(signals: pd.DataFrame) -> tuple[pd.Timestamp, ...]:
    calendars = [
        set(frame["decision_time"])
        for _, frame in signals.groupby("target_name", sort=True)
    ]
    if not calendars:
        return ()
    return tuple(sorted(set.intersection(*calendars)))


def _calendar_audit(signals: pd.DataFrame) -> list[dict]:
    rows = []
    for target_name, frame in signals.groupby("target_name", sort=True):
        decisions = tuple(sorted(frame["decision_time"].unique()))
        rows.append({
            "target_name": target_name,
            "decisions": len(decisions),
            "start": pd.Timestamp(decisions[0]).isoformat(),
            "end": pd.Timestamp(decisions[-1]).isoformat(),
        })
    return rows


def _comparison_rows(ic_summary: dict, strategy_summary: dict, horizon: str) -> list[dict]:
    rows = []
    for model in sorted(ic_summary):
        predictive = ic_summary[model]["ic_all"]
        strategy = strategy_summary[model]
        parts = model.split("__")
        rows.append({
            "horizon": horizon,
            "target": parts[1],
            "variant": "__".join(parts[3:]),
            "model": model,
            "aligned_decisions": predictive["timestamps"],
            "mean_spearman_ic": predictive["mean_spearman_ic"],
            "spearman_icir": predictive["spearman_icir"],
            "spearman_positive_ratio": predictive["spearman_positive_ratio"],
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
    parser.add_argument("--artifacts-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--horizons", nargs="*", choices=tuple(SOURCE_LAYOUT), default=list(SOURCE_LAYOUT)
    )
    args = parser.parse_args()

    artifacts_root = Path(args.artifacts_root).resolve()
    output = Path(args.output).resolve()
    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "alignment_rule": "intersection_of_completed_target_decision_calendars",
        "models_refit": False,
        "horizons": {},
    }
    comparisons = []

    for horizon in args.horizons:
        source_frames = []
        source_paths = []
        for source in SOURCE_LAYOUT[horizon]:
            path = artifacts_root / source / horizon / "ml_signals.csv.gz"
            source_frames.append(_read_signals(path))
            source_paths.append(str(path))
        signals = pd.concat(source_frames, ignore_index=True)
        duplicate_key = ["model", "ticker", "decision_time"]
        if signals.duplicated(duplicate_key).any():
            raise ValueError(f"Duplicate model predictions found for {horizon}")

        original_calendar = _calendar_audit(signals)
        common = _common_calendar(signals)
        if not common:
            raise RuntimeError(f"No common target calendar for {horizon}")
        aligned = signals[signals["decision_time"].isin(common)].copy()
        horizon_output = output / horizon
        _write_frame(aligned, horizon_output / "aligned_ml_signals.csv.gz")
        ic_summary = _predictive_ic(aligned, horizon_output)
        strategy_summary = evaluate_all(
            aligned.assign(future_return=aligned["strategy_future_return"]),
            HORIZONS[horizon].annual_periods,
            horizon_output / "strategy_evaluation",
        )
        comparisons.extend(_comparison_rows(ic_summary, strategy_summary, horizon))
        manifest["horizons"][horizon] = {
            "sources": source_paths,
            "original_target_calendars": original_calendar,
            "common_decisions": len(common),
            "common_start": pd.Timestamp(common[0]).isoformat(),
            "common_end": pd.Timestamp(common[-1]).isoformat(),
            "signal_rows": len(aligned),
            "model_count": int(aligned["model"].nunique()),
            "target_count": int(aligned["target_name"].nunique()),
        }

    comparison = pd.DataFrame(comparisons).sort_values(["horizon", "target", "variant"])
    comparison_path = output / "aligned_model_comparison.csv"
    comparison_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = comparison_path.with_suffix(".tmp.csv")
    comparison.to_csv(temporary, index=False)
    os.replace(temporary, comparison_path)
    manifest["comparison_rows"] = len(comparison)
    manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(manifest, output / "alignment_manifest.json")


if __name__ == "__main__":
    main()
