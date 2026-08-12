"""Point-in-time pattern attribution and identity-block selection experiment."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from .contracts import RollingTrainingSpec
from .dataset_builder import attach_target, label_availability_by_decision
from .model_variants import fixed_model_variants
from .run_rolling_backtest import _read_features, build_return_panel, default_target_specs
from .rolling_trainer import (
    _clip_training_target,
    build_rolling_fits,
    feature_columns,
    rolling_predict,
)


PROTOCOL_ID = "pattern-attribution-v1.0"
RANDOM_SEED = 5703
CLIENT_PRIORITY_PATTERNS = (
    "bullish_engulfing",
    "bearish_engulfing",
    "doji",
    "head_and_shoulders",
    "inverse_head_and_shoulders",
    "shooting_star",
    "evening_star",
    "double_top",
    "double_bottom",
)


def _write_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _write_frame(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    compression = "gzip" if path.suffix == ".gz" else None
    frame.to_csv(temporary, index=False, compression=compression)
    os.replace(temporary, path)


def _pattern_slug(feature: str) -> str | None:
    if not feature.startswith("pattern__"):
        return None
    remainder = feature[len("pattern__"):]
    slug, separator, _metric = remainder.rpartition("__")
    if not separator or slug == "__other__":
        return None
    return slug


def _pattern_groups(columns: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for column in columns:
        slug = _pattern_slug(column)
        if slug is not None and slug != "_other_":
            grouped[slug].append(column)
    return {key: tuple(value) for key, value in sorted(grouped.items())}


def _snapshot_floor(manifest_path: Path) -> pd.Timestamp:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return (
        pd.Timestamp(manifest["snapshot_date"])
        .tz_localize("America/New_York")
        .replace(hour=16)
        .tz_convert("UTC")
    )


def _safe_spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if valid.sum() < 3:
        return float("nan")
    left_rank = pd.Series(left[valid]).rank(method="average")
    right_rank = pd.Series(right[valid]).rank(method="average")
    if left_rank.nunique() < 2 or right_rank.nunique() < 2:
        return float("nan")
    return float(left_rank.corr(right_rank))


def _lightgbm_variant():
    variants = fixed_model_variants(random_state=RANDOM_SEED)
    return next(variant for variant in variants if variant.variant_id == "lightgbm_shallow")


def _fit_selector(
    dataset: pd.DataFrame,
    train_decisions: tuple[pd.Timestamp, ...],
    columns: tuple[str, ...],
    target,
    parameters: dict,
) -> LGBMRegressor:
    train = dataset.loc[dataset["decision_time"].isin(train_decisions)].dropna(subset=["target"])
    x_train = train.loc[:, columns].replace([np.inf, -np.inf], np.nan).fillna(0.0)
    y_train = _clip_training_target(train["target"].astype(float), target)
    estimator = LGBMRegressor(**parameters)
    estimator.fit(x_train, y_train)
    return estimator


def _normalise(values: dict[str, float]) -> dict[str, float]:
    denominator = float(sum(max(0.0, value) for value in values.values()))
    if denominator <= 0:
        return {key: 0.0 for key in values}
    return {key: max(0.0, value) / denominator for key, value in values.items()}


def _stable_selection(
    history: list[dict[str, float]],
    pattern_names: tuple[str, ...],
    lookback: int,
    count: int,
) -> tuple[tuple[str, ...], dict[str, dict[str, float]]]:
    recent = history[-lookback:]
    diagnostics: dict[str, dict[str, float]] = {}
    for pattern in pattern_names:
        values = np.asarray([row.get(pattern, 0.0) for row in recent], dtype=float)
        median_gain = float(np.median(values)) if len(values) else 0.0
        mean_gain = float(np.mean(values)) if len(values) else 0.0
        nonzero_frequency = float(np.mean(values > 0.0)) if len(values) else 0.0
        stability_score = median_gain * (0.5 + 0.5 * nonzero_frequency)
        if stability_score <= 0:
            stability_score = 0.25 * mean_gain * nonzero_frequency
        diagnostics[pattern] = {
            "median_gain_share": median_gain,
            "mean_gain_share": mean_gain,
            "nonzero_frequency": nonzero_frequency,
            "stability_score": stability_score,
        }
    ranked = sorted(
        pattern_names,
        key=lambda name: (-diagnostics[name]["stability_score"], name),
    )
    return tuple(sorted(ranked[:count])), diagnostics


def _attach_strategy_return(predictions: pd.DataFrame, dataset: pd.DataFrame) -> pd.DataFrame:
    absolute = dataset[["ticker", "decision_time", "target_absolute_return"]].drop_duplicates(
        ["ticker", "decision_time"]
    )
    result = predictions.drop(columns=["strategy_future_return"], errors="ignore").merge(
        absolute, on=["ticker", "decision_time"], how="left", validate="many_to_one"
    )
    return result.rename(columns={"target_absolute_return": "strategy_future_return"})


def _baseline_signals(path: Path, decisions: tuple[pd.Timestamp, ...]) -> pd.DataFrame:
    frame = pd.read_csv(path, compression="gzip")
    frame["decision_time"] = pd.to_datetime(frame["decision_time"], utc=True)
    frame = frame.loc[frame["decision_time"].isin(decisions)].copy()
    all_patterns = frame.loc[frame["model"].str.endswith("__lightgbm_shallow")].copy()
    all_patterns["model"] = "all_patterns"
    ridge = frame.loc[frame["model"].str.endswith("__ridge_alpha_1")].copy()
    ridge["model"] = "ridge_alpha_1"
    return pd.concat([all_patterns, ridge], ignore_index=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--feature-root", required=True)
    parser.add_argument("--baseline-signals", required=True)
    parser.add_argument("--universe-manifest", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--training-decisions", type=int, default=104)
    parser.add_argument("--minimum-training-decisions", type=int, default=52)
    parser.add_argument("--rolling-pattern-count", type=int, default=12)
    parser.add_argument("--stability-lookback", type=int, default=13)
    parser.add_argument("--permutation-repeats", type=int, default=5)
    parser.add_argument("--tree-snapshot-every", type=int, default=13)
    parser.add_argument("--max-evaluation-decisions", type=int, default=None)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    features = _read_features(Path(args.feature_root))
    target = next(
        item
        for item in default_target_specs("5_sessions", kind="cross_sectional_excess")
        if item.holding_periods == 5
    )
    returns = build_return_panel(
        Path(args.data_root), "5_sessions", features["decision_time"].unique(), target
    )
    dataset = attach_target(features, returns, target)
    dataset["decision_time"] = pd.to_datetime(dataset["decision_time"], utc=True)
    all_features = feature_columns(dataset)
    groups = _pattern_groups(all_features)
    pattern_names = tuple(groups)
    if len(pattern_names) != 41:
        raise RuntimeError(f"Expected 41 pattern groups, found {len(pattern_names)}")
    missing_client = sorted(set(CLIENT_PRIORITY_PATTERNS).difference(groups))
    if missing_client:
        raise RuntimeError(f"Client-priority patterns missing from schema: {missing_client}")
    if not 1 <= args.rolling_pattern_count <= len(pattern_names):
        raise ValueError("rolling-pattern-count must be between 1 and the pattern-group count")

    training = RollingTrainingSpec(
        horizon="5_sessions",
        training_decisions=args.training_decisions,
        minimum_training_decisions=args.minimum_training_decisions,
    )
    fits = build_rolling_fits(
        dataset["decision_time"].unique(),
        label_availability_by_decision(dataset),
        training,
    )
    floor = _snapshot_floor(Path(args.universe_manifest))
    fits = tuple(fit for fit in fits if pd.Timestamp(fit.prediction_decision) >= floor)
    if args.max_evaluation_decisions is not None:
        fits = fits[-max(1, args.max_evaluation_decisions):]
    evaluation_times = tuple(pd.Timestamp(fit.prediction_decision) for fit in fits)
    variant = _lightgbm_variant()

    pattern_history: list[dict[str, float]] = []
    selection_by_decision: dict[pd.Timestamp, tuple[str, ...]] = {}
    selection_rows: list[dict] = []
    group_rows: list[dict] = []
    feature_rows: list[dict] = []
    tree_root = output / "tree_snapshots"

    for fit_index, fit in enumerate(fits):
        decision = pd.Timestamp(fit.prediction_decision)
        estimator = _fit_selector(
            dataset,
            tuple(pd.Timestamp(value) for value in fit.train_decisions),
            all_features,
            target,
            variant.parameters,
        )
        booster = estimator.booster_
        gain = booster.feature_importance(importance_type="gain").astype(float)
        split = booster.feature_importance(importance_type="split").astype(float)
        gain_total = float(gain.sum()) or 1.0
        split_total = float(split.sum()) or 1.0
        test = dataset.loc[dataset["decision_time"] == decision].copy()
        x_test = test.loc[:, all_features].replace([np.inf, -np.inf], np.nan).fillna(0.0)
        shap = booster.predict(x_test, pred_contrib=True)
        mean_abs_shap = np.mean(np.abs(shap[:, :-1]), axis=0)
        shap_total = float(mean_abs_shap.sum()) or 1.0

        feature_gain = dict(zip(all_features, gain))
        feature_split = dict(zip(all_features, split))
        feature_shap = dict(zip(all_features, mean_abs_shap))
        pattern_gain = {
            pattern: float(sum(feature_gain[column] for column in columns))
            for pattern, columns in groups.items()
        }
        pattern_gain_share = _normalise(pattern_gain)
        pattern_history.append(pattern_gain_share)
        selected, selection_diagnostics = _stable_selection(
            pattern_history,
            pattern_names,
            args.stability_lookback,
            args.rolling_pattern_count,
        )
        selection_by_decision[decision] = selected

        baseline_prediction = estimator.predict(x_test)
        target_values = test["target"].to_numpy(dtype=float)
        baseline_ic = _safe_spearman(baseline_prediction, target_values)
        pattern_permutation: dict[str, float] = {}
        for pattern, columns in groups.items():
            drops: list[float] = []
            for repetition in range(max(0, args.permutation_repeats)):
                digest = hashlib.sha256(
                    f"{RANDOM_SEED}|{decision.isoformat()}|{pattern}|{repetition}".encode("utf-8")
                ).hexdigest()
                rng = np.random.default_rng(int(digest[:16], 16))
                order = rng.permutation(len(x_test))
                permuted = x_test.copy()
                permuted.loc[:, columns] = x_test.loc[:, columns].to_numpy()[order]
                permuted_ic = _safe_spearman(estimator.predict(permuted), target_values)
                if np.isfinite(baseline_ic) and np.isfinite(permuted_ic):
                    drops.append(baseline_ic - permuted_ic)
            pattern_permutation[pattern] = float(np.mean(drops)) if drops else float("nan")

        pattern_shap = {
            pattern: float(sum(feature_shap[column] for column in columns))
            for pattern, columns in groups.items()
        }
        pattern_shap_share = _normalise(pattern_shap)
        for column in all_features:
            slug = _pattern_slug(column)
            feature_rows.append({
                "decision_time": decision,
                "feature": column,
                "group_kind": "pattern" if slug in groups else "context",
                "group_name": slug if slug in groups else "shared_context",
                "gain": feature_gain[column],
                "gain_share_total": feature_gain[column] / gain_total,
                "split_count": feature_split[column],
                "split_share_total": feature_split[column] / split_total,
                "mean_abs_oos_shap": feature_shap[column],
                "shap_share_total": feature_shap[column] / shap_total,
            })
        for pattern, columns in groups.items():
            count_column = f"pattern__{pattern}__count"
            counts = test[count_column].astype(float) if count_column in test else pd.Series(0.0, index=test.index)
            diagnostics = selection_diagnostics[pattern]
            group_rows.append({
                "decision_time": decision,
                "pattern": pattern,
                "gain": pattern_gain[pattern],
                "gain_share_within_patterns": pattern_gain_share[pattern],
                "split_count": float(sum(feature_split[column] for column in columns)),
                "mean_abs_oos_shap": pattern_shap[pattern],
                "shap_share_within_patterns": pattern_shap_share[pattern],
                "permutation_ic_drop": pattern_permutation[pattern],
                "selector_oos_ic": baseline_ic,
                "cross_section_prevalence": float((counts > 0).mean()),
                "mean_candidate_count": float(counts.mean()),
                "client_priority": pattern in CLIENT_PRIORITY_PATTERNS,
                "rolling_selected": pattern in selected,
                **diagnostics,
            })
            selection_rows.append({
                "decision_time": decision,
                "pattern": pattern,
                "selected": pattern in selected,
                "client_priority": pattern in CLIENT_PRIORITY_PATTERNS,
                **diagnostics,
            })

        if args.tree_snapshot_every > 0 and (
            fit_index == 0
            or fit_index == len(fits) - 1
            or fit_index % args.tree_snapshot_every == 0
        ):
            tree_root.mkdir(parents=True, exist_ok=True)
            tree_path = tree_root / f"{decision.strftime('%Y%m%dT%H%M%S%z')}.txt.gz"
            with gzip.open(tree_path, "wt", encoding="utf-8") as stream:
                stream.write(booster.model_to_string())

    client_columns = tuple(
        column
        for column in all_features
        if _pattern_slug(column) is None or _pattern_slug(column) in CLIENT_PRIORITY_PATTERNS
    )
    client_drop = [column for column in all_features if column not in client_columns]
    client_dataset = dataset.drop(columns=client_drop)
    client_predictions = rolling_predict(
        client_dataset,
        target,
        training,
        (variant,),
        evaluation_decisions=len(evaluation_times),
        evaluation_times=evaluation_times,
    )
    client_predictions = _attach_strategy_return(client_predictions, dataset)
    client_predictions["model"] = "client_priority_9"

    selection_buckets: dict[tuple[str, ...], list[pd.Timestamp]] = defaultdict(list)
    for decision, selected in selection_by_decision.items():
        selection_buckets[selected].append(decision)
    rolling_parts: list[pd.DataFrame] = []
    for selected, decisions in sorted(selection_buckets.items()):
        selected_columns = tuple(
            column
            for column in all_features
            if _pattern_slug(column) is None or _pattern_slug(column) in selected
        )
        selected_drop = [column for column in all_features if column not in selected_columns]
        selected_dataset = dataset.drop(columns=selected_drop)
        predictions = rolling_predict(
            selected_dataset,
            target,
            training,
            (variant,),
            evaluation_decisions=len(decisions),
            evaluation_times=decisions,
        )
        predictions = _attach_strategy_return(predictions, dataset)
        predictions["model"] = "rolling_selected_12"
        predictions["selected_patterns"] = "|".join(selected)
        rolling_parts.append(predictions)
    rolling_predictions = pd.concat(rolling_parts, ignore_index=True)

    baseline = _baseline_signals(Path(args.baseline_signals), evaluation_times)
    signals = pd.concat([baseline, client_predictions, rolling_predictions], ignore_index=True, sort=False)
    signals = signals.sort_values(["decision_time", "model", "ticker"]).reset_index(drop=True)
    _write_frame(signals, output / "signals.csv.gz")
    _write_frame(pd.DataFrame(group_rows), output / "pattern_attribution_by_decision.csv.gz")
    _write_frame(pd.DataFrame(feature_rows), output / "feature_attribution_by_decision.csv.gz")
    _write_frame(pd.DataFrame(selection_rows), output / "rolling_selection_by_decision.csv.gz")

    manifest = {
        "protocol_id": PROTOCOL_ID,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_decision_floor": floor.isoformat(),
        "target": asdict(target),
        "training": asdict(training),
        "lightgbm_variant": asdict(variant),
        "feature_count_all": len(all_features),
        "shared_context_feature_count": sum(_pattern_slug(column) is None for column in all_features),
        "pattern_group_count": len(pattern_names),
        "features_per_pattern": {name: len(groups[name]) for name in pattern_names},
        "client_priority_patterns": CLIENT_PRIORITY_PATTERNS,
        "client_priority_feature_count": len(client_columns),
        "rolling_pattern_count": args.rolling_pattern_count,
        "stability_lookback": args.stability_lookback,
        "permutation_repeats": args.permutation_repeats,
        "tree_snapshot_every": args.tree_snapshot_every,
        "evaluation_decisions": len(evaluation_times),
        "evaluation_start": evaluation_times[0].isoformat(),
        "evaluation_end": evaluation_times[-1].isoformat(),
        "signal_rows": len(signals),
        "selection_feature_semantics": "pattern identity blocks with shared AOI/lifecycle/global context retained",
    }
    _write_json(manifest, output / "run_manifest.json")
    print(json.dumps(manifest, indent=2, default=str))


if __name__ == "__main__":
    main()
