"""Build the frozen latest-rolling LightGBM production bundle.

The builder consumes cached V2 feature panels.  It does not rerun pattern
detection.  Each component is fitted on the latest label-mature rolling window
using the exact target and shallow-tree definition from the frozen experiment.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import tempfile

from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd

from research.ml_aggregation.run_multi_horizon_timing_v1 import (
    COMPONENTS,
    build_label_panel,
    load_feature_panels,
    load_market_data,
)


REPO_ROOT = Path(__file__).resolve().parents[4]
DATA_ROOT = REPO_ROOT / "artifacts/pattern_backtest/latest/data"
SCHEMA_PATH = (
    REPO_ROOT
    / "artifacts/ml_aggregation/balanced_60/feature_panel/feature_schema.json"
)
OUTPUT_ROOT = (
    REPO_ROOT
    / "CS50_6/Safeguard/pipeline/v2/models/multi_horizon_lightgbm_v1"
)

MODEL_PARAMETERS = {
    "objective": "regression",
    "n_estimators": 160,
    "learning_rate": 0.04,
    "num_leaves": 15,
    "max_depth": 4,
    "min_child_samples": 50,
    "subsample": 0.85,
    "colsample_bytree": 0.65,
    "reg_alpha": 0.10,
    "reg_lambda": 2.0,
    "random_state": 42,
    "n_jobs": 4,
    "verbosity": -1,
}


def _decision_weights(decisions: pd.Series) -> np.ndarray:
    counts = decisions.groupby(decisions).transform("size").to_numpy(dtype=float)
    weights = np.divide(
        1.0,
        counts,
        out=np.zeros_like(counts, dtype=float),
        where=counts > 0,
    )
    total = weights.sum()
    return weights * (len(weights) / total) if total > 0 else weights


def _timestamp(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).isoformat()


def build_bundle() -> Path:
    panels, feature_columns, tickers, support = load_feature_panels(
        REPO_ROOT,
        smoke=False,
    )
    feature_schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    manifest = {
        "bundle_version": "multi-horizon-lightgbm-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "score_formula": "50 + 50 * weighted_sum(tanh(prediction_z))",
        "weights": {name: spec.weight for name, spec in COMPONENTS.items()},
        "model_parameters": MODEL_PARAMETERS,
        "feature_schema": feature_schema,
        "feature_columns": len(feature_columns),
        "ticker_count": len(tickers),
        "support": support.astype(object).where(pd.notna(support), None).to_dict("records"),
        "components": {},
    }

    market_cache: dict[str, dict[str, pd.DataFrame]] = {}
    for component_name, spec in COMPONENTS.items():
        panel = panels[spec.source_horizon].copy()
        market = market_cache.get(spec.source_horizon)
        if market is None:
            market = load_market_data(DATA_ROOT, spec.source_horizon, tickers)
            market_cache[spec.source_horizon] = market

        labels = build_label_panel(
            panel[["ticker", "decision_time"]],
            market,
            spec,
        )
        for column in (
            "execution_time",
            "target_end_time",
            "future_return",
            "target_sigma",
            "target_z",
        ):
            panel[column] = labels[column].to_numpy()

        model_as_of = panel["decision_time"].max()
        mature = panel.loc[
            panel["target_z"].notna()
            & panel["target_end_time"].notna()
            & panel["target_end_time"].lt(model_as_of)
        ].copy()
        available_decisions = sorted(mature["decision_time"].dropna().unique())
        training_decisions = available_decisions[-spec.training_decisions :]
        train = mature.loc[mature["decision_time"].isin(training_decisions)].copy()
        if train["decision_time"].nunique() < spec.minimum_training_decisions:
            raise RuntimeError(
                f"{component_name} has only {train['decision_time'].nunique()} "
                "mature training decisions"
            )

        x_train = train.loc[:, feature_columns].to_numpy(dtype=np.float32)
        y_train = train["target_z"].to_numpy(dtype=np.float64)
        variation = np.nanstd(x_train, axis=0)
        selected_indices = np.flatnonzero(
            np.isfinite(variation) & (variation > 1e-8)
        )
        if not len(selected_indices):
            raise RuntimeError(f"{component_name} has no varying features")
        selected_features = [feature_columns[index] for index in selected_indices]
        x_selected = np.nan_to_num(
            x_train[:, selected_indices],
            nan=0.0,
            posinf=0.0,
            neginf=0.0,
            copy=True,
        )
        lower, upper = np.nanquantile(y_train, [0.01, 0.99])
        y_fit = np.clip(y_train, lower, upper).astype(np.float32)

        model = LGBMRegressor(**MODEL_PARAMETERS)
        model.fit(
            x_selected,
            y_fit,
            sample_weight=_decision_weights(train["decision_time"]),
        )
        model_file = f"{component_name}.txt"
        # LightGBM's Windows C API cannot write paths containing non-ASCII
        # characters. Save through the system temp directory, then copy with
        # Python's Unicode-safe filesystem API.
        with tempfile.TemporaryDirectory(prefix="safecapitai_lgbm_") as temp_dir:
            temporary_model = Path(temp_dir) / model_file
            model.booster_.save_model(str(temporary_model))
            shutil.copyfile(temporary_model, OUTPUT_ROOT / model_file)

        manifest["components"][component_name] = {
            "model_file": model_file,
            "source_horizon": spec.source_horizon,
            "holding_bars": spec.holding_bars,
            "weight": spec.weight,
            "training_window_decisions": spec.training_decisions,
            "minimum_training_decisions": spec.minimum_training_decisions,
            "training_rows": len(train),
            "training_decisions": int(train["decision_time"].nunique()),
            "training_first_decision": _timestamp(train["decision_time"].min()),
            "training_last_decision": _timestamp(train["decision_time"].max()),
            "latest_mature_target": _timestamp(train["target_end_time"].max()),
            "model_as_of": _timestamp(model_as_of),
            "target_clip": [float(lower), float(upper)],
            "selected_features": selected_features,
        }

    manifest_path = OUTPUT_ROOT / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=True, default=str) + "\n",
        encoding="utf-8",
    )
    print(f"Production bundle written to {OUTPUT_ROOT}")
    return manifest_path


if __name__ == "__main__":
    build_bundle()
