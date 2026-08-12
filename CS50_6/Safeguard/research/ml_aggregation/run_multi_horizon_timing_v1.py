"""Run the isolated Multi-Horizon Timing V1 research backtest.

The runner deliberately does not import or modify the production signal path. It
reuses cached PatternSignalCandidateV2 feature panels and cached OHLCV data, fits
point-in-time rolling models for four absolute-return horizons, combines those
forecasts into one customer-style timing score, and simulates a long/cash user.

Primary model families are Ridge and shallow LightGBM. The existing analytical
V2 rule score is included as a frozen comparison. All model labels are normalized
by volatility known at decision time, and a training row is usable only after its
target end time is strictly earlier than the prediction decision time.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler


META_COLUMNS = {
    "horizon",
    "ticker",
    "decision_time",
    "snapshot_identity",
    "feature_version",
    "candidate_schema_version",
    "source_data_version",
}


@dataclass(frozen=True)
class ComponentSpec:
    name: str
    source_horizon: str
    holding_bars: int
    volatility_window_bars: int
    training_decisions: int
    minimum_training_decisions: int
    retrain_every_decisions: int
    weight: float
    max_staleness_days: float


COMPONENTS = {
    "4h": ComponentSpec("4h", "4h", 8, 260, 48, 30, 8, 1.0 / 6.0, 4.0),
    "1d": ComponentSpec("1d", "1_session", 7, 390, 126, 80, 5, 1.0 / 6.0, 4.0),
    "5d": ComponentSpec("5d", "5_sessions", 5, 60, 156, 104, 4, 1.0 / 3.0, 14.0),
    "10d": ComponentSpec("10d", "5_sessions", 10, 60, 260, 156, 4, 1.0 / 3.0, 14.0),
}

THRESHOLDS = {
    "loose_60_50": (60.0, 50.0),
    "base_65_55": (65.0, 55.0),
    "strict_70_60": (70.0, 60.0),
}

SCORE_WEIGHTS = {name: spec.weight for name, spec in COMPONENTS.items()}
FAMILIES = ("ridge", "lightgbm")
COST_RATE = 10.0 / 10_000.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "full"), default="full")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--output-root", type=Path, default=None)
    parser.add_argument("--max-workers", type=int, default=4)
    return parser.parse_args()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_ready(value):
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {str(k): json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(v) for v in value]
    return value


def stable_config_hash(payload: dict) -> str:
    encoded = json.dumps(json_ready(payload), sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def load_feature_panels(repo_root: Path, smoke: bool):
    balanced_path = (
        repo_root
        / "artifacts/ml_aggregation/balanced_60/feature_panel/features.csv.gz"
    )
    weekly_path = (
        repo_root
        / "artifacts/ml_aggregation/weekly_reliability_v1/panel/features.csv.gz"
    )
    print(f"Loading cached features: {balanced_path}", flush=True)
    balanced = pd.read_csv(balanced_path, low_memory=False)
    balanced["decision_time"] = pd.to_datetime(
        balanced["decision_time"], utc=True, errors="coerce"
    )
    feature_columns = tuple(
        column
        for column in balanced.columns
        if column not in META_COLUMNS
        and pd.api.types.is_numeric_dtype(balanced[column])
    )
    panels = {
        "4h": balanced.loc[balanced["horizon"].eq("4h")].copy(),
        "1_session": balanced.loc[balanced["horizon"].eq("1_session")].copy(),
    }
    del balanced
    gc.collect()

    print(f"Loading cached weekly features: {weekly_path}", flush=True)
    weekly = pd.read_csv(weekly_path, low_memory=False)
    weekly["decision_time"] = pd.to_datetime(
        weekly["decision_time"], utc=True, errors="coerce"
    )
    missing = [column for column in feature_columns if column not in weekly.columns]
    if missing:
        raise RuntimeError(f"Weekly feature schema is missing {len(missing)} columns")
    panels["5_sessions"] = weekly

    common_tickers = set.intersection(
        *(set(frame["ticker"].dropna().astype(str)) for frame in panels.values())
    )
    if smoke:
        common_tickers = set(sorted(common_tickers)[:12])
    tickers = tuple(sorted(common_tickers))
    if not tickers:
        raise RuntimeError("No ticker has feature support in all three source horizons")

    for horizon, frame in tuple(panels.items()):
        frame = frame.loc[frame["ticker"].isin(tickers)].copy()
        frame = frame.sort_values(["decision_time", "ticker"]).reset_index(drop=True)
        for column in feature_columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").astype(
                np.float32
            )
        panels[horizon] = frame

    support = []
    for horizon, frame in panels.items():
        support.append(
            {
                "source_horizon": horizon,
                "rows": int(len(frame)),
                "tickers": int(frame["ticker"].nunique()),
                "decisions": int(frame["decision_time"].nunique()),
                "first_decision": frame["decision_time"].min(),
                "last_decision": frame["decision_time"].max(),
            }
        )
    return panels, feature_columns, tickers, pd.DataFrame(support)


def load_market_data(data_root: Path, horizon: str, tickers: Iterable[str]):
    market = {}
    data_dir = data_root / horizon
    for ticker in tickers:
        path = data_dir / f"{ticker}.csv.gz"
        if not path.exists():
            continue
        frame = pd.read_csv(path, usecols=["time", "open", "close"])
        frame["time"] = pd.to_datetime(frame["time"], utc=True, errors="coerce")
        frame["open"] = pd.to_numeric(frame["open"], errors="coerce")
        frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
        frame = (
            frame.dropna(subset=["time", "open", "close"])
            .sort_values("time")
            .drop_duplicates("time", keep="last")
            .reset_index(drop=True)
        )
        if len(frame) >= 3:
            market[ticker] = frame
    return market


def build_label_panel(
    keys: pd.DataFrame,
    market: dict[str, pd.DataFrame],
    spec: ComponentSpec,
) -> pd.DataFrame:
    keys = keys[["ticker", "decision_time"]].reset_index(drop=True).copy()
    n_rows = len(keys)
    future_return = np.full(n_rows, np.nan, dtype=np.float64)
    target_z = np.full(n_rows, np.nan, dtype=np.float64)
    target_sigma = np.full(n_rows, np.nan, dtype=np.float64)
    execution_ns = np.full(
        n_rows, np.datetime64("NaT", "ns"), dtype="datetime64[ns]"
    )
    target_end_ns = np.full(
        n_rows, np.datetime64("NaT", "ns"), dtype="datetime64[ns]"
    )

    grouped_indices = keys.groupby("ticker", sort=False).indices
    for ticker, positions in grouped_indices.items():
        bars = market.get(str(ticker))
        if bars is None:
            continue
        positions = np.asarray(positions, dtype=np.int64)
        bar_times = pd.DatetimeIndex(bars["time"]).as_unit("ns").asi8
        decision_times = (
            pd.DatetimeIndex(keys.loc[positions, "decision_time"])
            .as_unit("ns")
            .asi8
        )
        opens = bars["open"].to_numpy(dtype=np.float64)
        closes = bars["close"].to_numpy(dtype=np.float64)
        execution_index = np.searchsorted(bar_times, decision_times, side="right")
        target_index = execution_index + spec.holding_bars
        history_index = execution_index - 1
        valid = (
            (execution_index >= 0)
            & (history_index >= 0)
            & (target_index < len(bars))
            & np.isfinite(opens[np.minimum(execution_index, len(opens) - 1)])
        )
        if not valid.any():
            continue

        single_bar_returns = pd.Series(closes).pct_change()
        minimum_volatility_bars = max(20, spec.volatility_window_bars // 4)
        rolling_sigma = (
            single_bar_returns.rolling(
                spec.volatility_window_bars,
                min_periods=minimum_volatility_bars,
            )
            .std(ddof=1)
            .to_numpy(dtype=np.float64)
        )
        local = np.flatnonzero(valid)
        row_positions = positions[local]
        exec_positions = execution_index[local]
        end_positions = target_index[local]
        hist_positions = history_index[local]
        raw_return = closes[end_positions] / opens[exec_positions] - 1.0
        sigma = rolling_sigma[hist_positions] * math.sqrt(spec.holding_bars)
        sigma = np.where(np.isfinite(sigma), np.maximum(sigma, 0.002), np.nan)
        normalized = np.clip(raw_return / sigma, -5.0, 5.0)

        future_return[row_positions] = raw_return
        target_sigma[row_positions] = sigma
        target_z[row_positions] = normalized
        execution_ns[row_positions] = bar_times[exec_positions].astype("datetime64[ns]")
        target_end_ns[row_positions] = bar_times[end_positions].astype("datetime64[ns]")

    keys["execution_time"] = pd.to_datetime(execution_ns, utc=True)
    keys["target_end_time"] = pd.to_datetime(target_end_ns, utc=True)
    keys["future_return"] = future_return
    keys["target_sigma"] = target_sigma
    keys["target_z"] = target_z
    return keys


def select_evaluation_times(
    panels: dict[str, pd.DataFrame], smoke: bool
) -> tuple[dict[str, pd.DatetimeIndex], pd.Timestamp, pd.Timestamp]:
    four_hour_times = pd.DatetimeIndex(
        sorted(panels["4h"]["decision_time"].dropna().unique())
    )
    minimum = COMPONENTS["4h"].minimum_training_decisions
    if len(four_hour_times) <= minimum + 2:
        raise RuntimeError("The 4h panel is too short for the frozen rolling window")
    four_hour_eval = four_hour_times[minimum:]
    if smoke:
        four_hour_eval = four_hour_eval[:6]
    anchor = pd.Timestamp(four_hour_eval.min())
    end = pd.Timestamp(four_hour_eval.max())

    daily_times = pd.DatetimeIndex(
        sorted(panels["1_session"]["decision_time"].dropna().unique())
    )
    weekly_times = pd.DatetimeIndex(
        sorted(panels["5_sessions"]["decision_time"].dropna().unique())
    )
    evaluations = {
        "4h": four_hour_eval,
        "1d": daily_times[
            (daily_times >= anchor - pd.Timedelta(days=14)) & (daily_times <= end)
        ],
        "5d": weekly_times[
            (weekly_times >= anchor - pd.Timedelta(days=28)) & (weekly_times <= end)
        ],
        "10d": weekly_times[
            (weekly_times >= anchor - pd.Timedelta(days=28)) & (weekly_times <= end)
        ],
    }
    return evaluations, anchor, end


def sample_weights_by_decision(decisions: pd.Series) -> np.ndarray:
    values = pd.DatetimeIndex(decisions).asi8
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    weights = 1.0 / counts[inverse].astype(np.float64)
    weights *= len(weights) / weights.sum()
    return weights


def fit_models(
    x_train: np.ndarray,
    y_train: np.ndarray,
    sample_weight: np.ndarray,
    max_workers: int,
    smoke: bool,
):
    variation = np.nanstd(x_train, axis=0)
    selected = np.flatnonzero(np.isfinite(variation) & (variation > 1e-8))
    if len(selected) == 0:
        raise RuntimeError("Every aggregation feature is constant in a training fold")
    x_selected = np.nan_to_num(
        x_train[:, selected], nan=0.0, posinf=0.0, neginf=0.0, copy=True
    ).astype(np.float32, copy=False)
    lower, upper = np.nanquantile(y_train, [0.01, 0.99])
    y_fit = np.clip(y_train, lower, upper).astype(np.float32, copy=False)

    lightgbm = LGBMRegressor(
        objective="regression",
        n_estimators=70 if smoke else 160,
        learning_rate=0.04,
        num_leaves=15,
        max_depth=4,
        min_child_samples=12 if smoke else 50,
        subsample=0.85,
        colsample_bytree=0.65,
        reg_alpha=0.10,
        reg_lambda=2.0,
        random_state=42,
        n_jobs=max(1, min(max_workers, 4)),
        verbosity=-1,
    )
    lightgbm.fit(x_selected, y_fit, sample_weight=sample_weight)

    scaler = StandardScaler(copy=False)
    x_scaled = scaler.fit_transform(x_selected)
    ridge = Ridge(alpha=25.0, solver="lsqr", tol=1e-3, max_iter=2_000)
    ridge.fit(x_scaled, y_fit, sample_weight=sample_weight)
    return {
        "selected": selected,
        "ridge": ridge,
        "ridge_scaler": scaler,
        "lightgbm": lightgbm,
    }


def rolling_predict_component(
    features: pd.DataFrame,
    labels: pd.DataFrame,
    feature_columns: tuple[str, ...],
    spec: ComponentSpec,
    evaluation_times: pd.DatetimeIndex,
    max_workers: int,
    smoke: bool,
) -> pd.DataFrame:
    if not features[["ticker", "decision_time"]].reset_index(drop=True).equals(
        labels[["ticker", "decision_time"]].reset_index(drop=True)
    ):
        raise RuntimeError(f"Feature/label alignment failed for {spec.name}")

    feature_times = features["decision_time"]
    target_end = labels["target_end_time"]
    state = None
    state_metadata = {}
    output = []
    predictions_since_fit = spec.retrain_every_decisions

    for evaluation_time in pd.DatetimeIndex(evaluation_times):
        evaluation_mask = feature_times.eq(evaluation_time)
        if evaluation_mask.sum() == 0:
            continue
        should_fit = state is None or predictions_since_fit >= spec.retrain_every_decisions
        if should_fit:
            eligible = (
                labels["target_z"].notna()
                & target_end.notna()
                & target_end.lt(evaluation_time)
                & feature_times.lt(evaluation_time)
            )
            eligible_times = pd.DatetimeIndex(
                sorted(feature_times.loc[eligible].unique())
            )
            if len(eligible_times) < spec.minimum_training_decisions:
                continue
            selected_times = eligible_times[-spec.training_decisions :]
            training_mask = eligible & feature_times.isin(selected_times)
            if training_mask.sum() < (80 if smoke else 500):
                continue
            x_train = features.loc[training_mask, feature_columns].to_numpy(
                dtype=np.float32, copy=True
            )
            y_train = labels.loc[training_mask, "target_z"].to_numpy(
                dtype=np.float64
            )
            weights = sample_weights_by_decision(feature_times.loc[training_mask])
            state = fit_models(
                x_train,
                y_train,
                weights,
                max_workers=max_workers,
                smoke=smoke,
            )
            state_metadata = {
                "training_samples": int(training_mask.sum()),
                "training_decisions": int(len(selected_times)),
                "training_first_decision": pd.Timestamp(selected_times.min()),
                "training_last_decision": pd.Timestamp(selected_times.max()),
                "latest_mature_target": pd.Timestamp(target_end.loc[training_mask].max()),
                "selected_features": int(len(state["selected"])),
            }
            predictions_since_fit = 0
            print(
                f"[{spec.name}] refit at {evaluation_time}: "
                f"{state_metadata['training_decisions']} decisions, "
                f"{state_metadata['training_samples']} rows, "
                f"{state_metadata['selected_features']} features",
                flush=True,
            )

        if state is None:
            continue
        x_evaluation = features.loc[evaluation_mask, feature_columns].to_numpy(
            dtype=np.float32, copy=True
        )
        x_evaluation = np.nan_to_num(
            x_evaluation[:, state["selected"]],
            nan=0.0,
            posinf=0.0,
            neginf=0.0,
            copy=False,
        )
        predictions = {
            "lightgbm": state["lightgbm"].predict(x_evaluation),
            "ridge": state["ridge"].predict(
                state["ridge_scaler"].transform(x_evaluation.copy())
            ),
        }
        metadata = features.loc[evaluation_mask, ["ticker", "decision_time"]].reset_index(
            drop=True
        )
        observed = labels.loc[
            evaluation_mask,
            ["execution_time", "target_end_time", "future_return", "target_sigma", "target_z"],
        ].reset_index(drop=True)
        for family, values in predictions.items():
            result = pd.concat([metadata, observed], axis=1)
            result["family"] = family
            result["component"] = spec.name
            result["prediction_z"] = np.clip(values, -5.0, 5.0)
            result["evidence"] = np.tanh(result["prediction_z"])
            for key, value in state_metadata.items():
                result[key] = value
            output.append(result)
        predictions_since_fit += 1

    if not output:
        raise RuntimeError(f"No OOS prediction was produced for {spec.name}")
    prediction_panel = pd.concat(output, ignore_index=True)
    prediction_panel = prediction_panel.sort_values(
        ["family", "decision_time", "ticker"]
    ).reset_index(drop=True)
    return prediction_panel


def load_rule_predictions(repo_root: Path, tickers: tuple[str, ...]) -> pd.DataFrame:
    rows = []
    mapping = {
        "4h": ("4h",),
        "1_session": ("1d",),
        "5_sessions": ("5d", "10d"),
    }
    for source_horizon, components in mapping.items():
        path = (
            repo_root
            / f"artifacts/pattern_backtest/balanced_60/{source_horizon}/signals.csv.gz"
        )
        frame = pd.read_csv(path)
        frame = frame.loc[
            frame["model"].eq("v2_analytical") & frame["ticker"].isin(tickers),
            ["ticker", "decision_time", "alpha_score"],
        ].copy()
        frame["decision_time"] = pd.to_datetime(
            frame["decision_time"], utc=True, errors="coerce"
        )
        frame["alpha_score"] = pd.to_numeric(
            frame["alpha_score"], errors="coerce"
        ).clip(-1.0, 1.0)
        for component in components:
            part = frame.rename(columns={"alpha_score": "evidence"}).copy()
            part["prediction_z"] = np.arctanh(part["evidence"].clip(-0.999, 0.999))
            part["family"] = "rule_v2"
            part["component"] = component
            rows.append(
                part[
                    [
                        "ticker",
                        "decision_time",
                        "family",
                        "component",
                        "prediction_z",
                        "evidence",
                    ]
                ]
            )
    return pd.concat(rows, ignore_index=True).sort_values(
        ["family", "component", "decision_time", "ticker"]
    )


def build_composite_scores(
    component_predictions: pd.DataFrame,
    tickers: tuple[str, ...],
) -> pd.DataFrame:
    rows = []
    for family, family_predictions in component_predictions.groupby("family"):
        four_hour = family_predictions.loc[
            family_predictions["component"].eq("4h"), "decision_time"
        ]
        if four_hour.empty:
            continue
        first_four_hour = four_hour.min()
        last_four_hour = four_hour.max()
        family_predictions = family_predictions.loc[
            family_predictions["decision_time"].between(
                first_four_hour - pd.Timedelta(days=28), last_four_hour
            )
        ]
        event_times = pd.DatetimeIndex(
            sorted(family_predictions["decision_time"].dropna().unique())
        )
        event_times = event_times[
            (event_times >= first_four_hour) & (event_times <= last_four_hour)
        ]
        for ticker in tickers:
            ticker_predictions = family_predictions.loc[
                family_predictions["ticker"].eq(ticker)
            ]
            if ticker_predictions.empty:
                continue
            output = pd.DataFrame({"decision_time": event_times})
            output["ticker"] = ticker
            valid = np.ones(len(output), dtype=bool)
            weighted_evidence = np.zeros(len(output), dtype=np.float64)
            for component, spec in COMPONENTS.items():
                source = ticker_predictions.loc[
                    ticker_predictions["component"].eq(component),
                    ["decision_time", "evidence"],
                ].drop_duplicates("decision_time", keep="last")
                if source.empty:
                    valid[:] = False
                    output[f"{component}_evidence"] = np.nan
                    output[f"{component}_age_days"] = np.nan
                    continue
                evidence = source.set_index("decision_time")["evidence"]
                alignment_index = evidence.index.union(event_times).sort_values()
                evidence = evidence.reindex(alignment_index).ffill().reindex(event_times)
                update_time = pd.Series(
                    source["decision_time"].to_numpy(),
                    index=source["decision_time"],
                )
                update_time = (
                    update_time.reindex(update_time.index.union(event_times).sort_values())
                    .ffill()
                    .reindex(event_times)
                )
                ages = (
                    pd.Series(event_times, index=event_times) - update_time
                ).dt.total_seconds() / 86_400.0
                component_valid = evidence.notna() & ages.le(spec.max_staleness_days)
                valid &= component_valid.to_numpy()
                values = evidence.fillna(0.0).to_numpy(dtype=np.float64)
                weighted_evidence += spec.weight * values
                output[f"{component}_evidence"] = evidence.to_numpy()
                output[f"{component}_age_days"] = ages.to_numpy()
            output["family"] = family
            output["signal_strength"] = weighted_evidence
            output["score"] = 50.0 + 50.0 * weighted_evidence
            output["all_components_valid"] = valid
            rows.append(output.loc[valid])
    if not rows:
        raise RuntimeError("No family produced a four-component composite score")
    return pd.concat(rows, ignore_index=True).sort_values(
        ["family", "decision_time", "ticker"]
    )


def common_backtest_support(
    scores: pd.DataFrame,
    market_4h: dict[str, pd.DataFrame],
    tickers: tuple[str, ...],
) -> tuple[pd.Timestamp, pd.Timestamp, tuple[str, ...]]:
    supported_tickers = tuple(
        ticker
        for ticker in tickers
        if ticker in market_4h
        and all(
            not scores.loc[
                scores["family"].eq(family) & scores["ticker"].eq(ticker)
            ].empty
            for family in ("ridge", "lightgbm", "rule_v2")
        )
    )
    if not supported_tickers:
        raise RuntimeError("No ticker has complete model, rule, and 30m support")
    family_starts = scores.groupby("family")["decision_time"].min()
    family_ends = scores.groupby("family")["decision_time"].max()
    start = family_starts.max()
    market_end = min(market_4h[ticker]["time"].max() for ticker in supported_tickers)
    end = min(family_ends.min(), market_end)
    if start >= end:
        raise RuntimeError(f"Common strategy support is empty: {start} to {end}")
    return pd.Timestamp(start), pd.Timestamp(end), supported_tickers


def simulate_strategy(
    family_scores: pd.DataFrame,
    market_4h: dict[str, pd.DataFrame],
    tickers: tuple[str, ...],
    start: pd.Timestamp,
    end: pd.Timestamp,
    entry_threshold: float,
    exit_threshold: float,
    cost_rate: float,
) -> tuple[pd.DataFrame, dict]:
    gross_series = []
    cost_series = []
    exposure_series = []
    turnover_series = []
    trade_series = []

    for ticker in tickers:
        bars = market_4h[ticker]
        times = pd.DatetimeIndex(bars["time"])
        times_ns = times.as_unit("ns").asi8
        opens = bars["open"].to_numpy(dtype=np.float64)
        start_index = int(np.searchsorted(times_ns, start.value, side="right"))
        end_index = int(np.searchsorted(times_ns, end.value, side="right") - 1)
        if start_index < 0 or end_index <= start_index:
            continue

        ticker_scores = family_scores.loc[
            family_scores["ticker"].eq(ticker)
            & family_scores["decision_time"].between(start, end),
            ["decision_time", "score"],
        ].sort_values("decision_time")
        updates = {}
        current_position = 0.0
        for row in ticker_scores.itertuples(index=False):
            execution_index = int(
                np.searchsorted(times_ns, pd.Timestamp(row.decision_time).value, side="right")
            )
            if execution_index < start_index or execution_index > end_index:
                continue
            if current_position == 0.0 and float(row.score) >= entry_threshold:
                current_position = 1.0
            elif current_position == 1.0 and float(row.score) < exit_threshold:
                current_position = 0.0
            updates[execution_index] = current_position

        position = 0.0
        index = times[start_index + 1 : end_index + 1]
        gross = np.zeros(len(index), dtype=np.float64)
        costs = np.zeros(len(index), dtype=np.float64)
        exposures = np.zeros(len(index), dtype=np.float64)
        turnover = np.zeros(len(index), dtype=np.float64)
        trades = np.zeros(len(index), dtype=np.float64)
        for offset, bar_index in enumerate(range(start_index, end_index)):
            if bar_index in updates:
                next_position = updates[bar_index]
                delta = abs(next_position - position)
                if delta > 0:
                    turnover[offset] = delta
                    costs[offset] = cost_rate * delta
                    trades[offset] = 1.0
                position = next_position
            gross[offset] = position * (opens[bar_index + 1] / opens[bar_index] - 1.0)
            exposures[offset] = position
        gross_series.append(pd.Series(gross, index=index, name=ticker))
        cost_series.append(pd.Series(costs, index=index, name=ticker))
        exposure_series.append(pd.Series(exposures, index=index, name=ticker))
        turnover_series.append(pd.Series(turnover, index=index, name=ticker))
        trade_series.append(pd.Series(trades, index=index, name=ticker))

    if not gross_series:
        raise RuntimeError("No ticker could be simulated on the common support")
    denominator = float(len(tickers))
    gross = pd.concat(gross_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    costs = pd.concat(cost_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    exposure = (
        pd.concat(exposure_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    )
    turnover = (
        pd.concat(turnover_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    )
    trades = pd.concat(trade_series, axis=1).fillna(0.0).sum(axis=1)
    result = pd.DataFrame(
        {
            "timestamp": gross.index,
            "gross_return": gross.to_numpy(),
            "cost": costs.reindex(gross.index).to_numpy(),
            "net_return": (gross - costs).to_numpy(),
            "exposure": exposure.reindex(gross.index).to_numpy(),
            "turnover": turnover.reindex(gross.index).to_numpy(),
            "trades": trades.reindex(gross.index).to_numpy(),
        }
    )
    auxiliary = {
        "trade_count": int(result["trades"].sum()),
        "total_two_sided_turnover": float(result["turnover"].sum()),
        "total_cost_fraction": float(result["cost"].sum()),
    }
    return result, auxiliary


def simulate_buy_hold(
    market_4h: dict[str, pd.DataFrame],
    tickers: tuple[str, ...],
    start: pd.Timestamp,
    end: pd.Timestamp,
    cost_rate: float,
) -> tuple[pd.DataFrame, dict]:
    gross_series = []
    cost_series = []
    exposure_series = []
    for ticker in tickers:
        bars = market_4h[ticker]
        times = pd.DatetimeIndex(bars["time"])
        times_ns = times.as_unit("ns").asi8
        opens = bars["open"].to_numpy(dtype=np.float64)
        start_index = int(np.searchsorted(times_ns, start.value, side="right"))
        end_index = int(np.searchsorted(times_ns, end.value, side="right") - 1)
        if end_index <= start_index:
            continue
        index = times[start_index + 1 : end_index + 1]
        gross = opens[start_index + 1 : end_index + 1] / opens[start_index:end_index] - 1.0
        costs = np.zeros(len(index), dtype=np.float64)
        costs[0] = cost_rate
        gross_series.append(pd.Series(gross, index=index, name=ticker))
        cost_series.append(pd.Series(costs, index=index, name=ticker))
        exposure_series.append(pd.Series(np.ones(len(index)), index=index, name=ticker))
    denominator = float(len(tickers))
    gross = pd.concat(gross_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    costs = pd.concat(cost_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    exposure = (
        pd.concat(exposure_series, axis=1).fillna(0.0).sum(axis=1) / denominator
    )
    result = pd.DataFrame(
        {
            "timestamp": gross.index,
            "gross_return": gross.to_numpy(),
            "cost": costs.reindex(gross.index).to_numpy(),
            "net_return": (gross - costs).to_numpy(),
            "exposure": exposure.reindex(gross.index).to_numpy(),
            "turnover": 0.0,
            "trades": 0.0,
        }
    )
    result.loc[result.index[0], "turnover"] = 1.0
    auxiliary = {
        "trade_count": len(gross_series),
        "total_two_sided_turnover": 1.0,
        "total_cost_fraction": float(result["cost"].sum()),
    }
    return result, auxiliary


def daily_compound(series: pd.Series) -> pd.Series:
    frame = pd.DataFrame({"timestamp": pd.to_datetime(series.index, utc=True), "r": series.values})
    frame["date"] = frame["timestamp"].dt.floor("D")
    return frame.groupby("date")["r"].apply(lambda values: (1.0 + values).prod() - 1.0)


def performance_metrics(
    timeseries: pd.DataFrame,
    auxiliary: dict,
    family: str,
    threshold_name: str,
) -> dict:
    net = pd.Series(
        timeseries["net_return"].to_numpy(dtype=np.float64),
        index=pd.DatetimeIndex(timeseries["timestamp"]),
    )
    gross = pd.Series(
        timeseries["gross_return"].to_numpy(dtype=np.float64),
        index=pd.DatetimeIndex(timeseries["timestamp"]),
    )
    daily_net = daily_compound(net)
    daily_gross = daily_compound(gross)
    total_net = float((1.0 + net).prod() - 1.0)
    total_gross = float((1.0 + gross).prod() - 1.0)
    span_days = max(
        (pd.Timestamp(net.index.max()) - pd.Timestamp(net.index.min())).total_seconds()
        / 86_400.0,
        1.0,
    )
    years = span_days / 365.25
    cagr = (1.0 + total_net) ** (1.0 / years) - 1.0 if total_net > -1 else -1.0
    daily_std = float(daily_net.std(ddof=1)) if len(daily_net) > 1 else np.nan
    annual_volatility = daily_std * math.sqrt(252.0) if np.isfinite(daily_std) else np.nan
    sharpe = (
        float(daily_net.mean() / daily_std * math.sqrt(252.0))
        if np.isfinite(daily_std) and daily_std > 0
        else np.nan
    )
    downside = daily_net.loc[daily_net < 0]
    downside_std = float(downside.std(ddof=1)) if len(downside) > 1 else np.nan
    sortino = (
        float(daily_net.mean() / downside_std * math.sqrt(252.0))
        if np.isfinite(downside_std) and downside_std > 0
        else np.nan
    )
    equity = (1.0 + net).cumprod()
    drawdown = equity / equity.cummax() - 1.0
    var_5 = float(daily_net.quantile(0.05)) if len(daily_net) else np.nan
    tail = daily_net.loc[daily_net <= var_5]
    return {
        "family": family,
        "threshold": threshold_name,
        "start": net.index.min(),
        "end": net.index.max(),
        "trading_days": int(len(daily_net)),
        "total_return_net": total_net,
        "total_return_gross": total_gross,
        "cagr_net": cagr,
        "annualized_mean_net": float(daily_net.mean() * 252.0),
        "annualized_volatility_net": annual_volatility,
        "sharpe_net": sharpe,
        "sortino_net": sortino,
        "max_drawdown_net": float(drawdown.min()) if len(drawdown) else np.nan,
        "daily_hit_rate": float((daily_net > 0).mean()) if len(daily_net) else np.nan,
        "daily_skewness": float(daily_net.skew()) if len(daily_net) >= 3 else np.nan,
        "daily_excess_kurtosis": float(daily_net.kurt()) if len(daily_net) >= 4 else np.nan,
        "daily_var_5": var_5,
        "daily_cvar_5": float(tail.mean()) if len(tail) else np.nan,
        "average_exposure": float(timeseries["exposure"].mean()),
        "trade_count": int(auxiliary["trade_count"]),
        "total_two_sided_turnover": float(auxiliary["total_two_sided_turnover"]),
        "annualized_two_sided_turnover": float(
            auxiliary["total_two_sided_turnover"] / years
        ),
        "total_cost_fraction": float(auxiliary["total_cost_fraction"]),
        "daily_gross_skewness": float(daily_gross.skew()) if len(daily_gross) >= 3 else np.nan,
    }


def correlation_rows(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    family: str,
    target: str,
    minimum_time_observations: int = 5,
) -> list[dict]:
    valid = frame[["ticker", "decision_time", x_column, y_column]].dropna()
    rows = []
    for scope, group_column, minimum in (
        ("time_series_by_ticker", "ticker", minimum_time_observations),
        ("cross_section_by_decision", "decision_time", 20),
    ):
        for method in ("spearman", "pearson"):
            correlations = []
            observations = []
            for _, group in valid.groupby(group_column):
                if len(group) < minimum:
                    continue
                if group[x_column].nunique() < 2 or group[y_column].nunique() < 2:
                    continue
                value = group[x_column].corr(group[y_column], method=method)
                if np.isfinite(value):
                    correlations.append(float(value))
                    observations.append(int(len(group)))
            rows.append(
                {
                    "family": family,
                    "target": target,
                    "scope": scope,
                    "method": method,
                    "pair_count": int(len(valid)),
                    "group_count": int(len(correlations)),
                    "mean_ic": float(np.mean(correlations)) if correlations else np.nan,
                    "median_ic": float(np.median(correlations)) if correlations else np.nan,
                    "positive_ratio": float(np.mean(np.asarray(correlations) > 0))
                    if correlations
                    else np.nan,
                    "mean_group_observations": float(np.mean(observations))
                    if observations
                    else np.nan,
                }
            )
    return rows


def evaluate_component_ic(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    model_predictions = predictions.loc[predictions["family"].isin(FAMILIES)]
    for (family, component), frame in model_predictions.groupby(["family", "component"]):
        rows.extend(
            correlation_rows(
                frame,
                "prediction_z",
                "target_z",
                family,
                f"{component}_target_z",
            )
        )
        rows.extend(
            correlation_rows(
                frame,
                "prediction_z",
                "future_return",
                family,
                f"{component}_raw_return",
            )
        )
    return pd.DataFrame(rows)


def build_score_labels(
    scores: pd.DataFrame,
    market_4h: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    keys = scores[["ticker", "decision_time"]].drop_duplicates().reset_index(drop=True)
    evaluation_specs = {
        "4h": ComponentSpec("4h", "4h", 8, 260, 0, 0, 0, 1 / 6, 0),
        "1d": ComponentSpec("1d", "4h", 13, 260, 0, 0, 0, 1 / 6, 0),
        "5d": ComponentSpec("5d", "4h", 65, 260, 0, 0, 0, 1 / 3, 0),
        "10d": ComponentSpec("10d", "4h", 130, 260, 0, 0, 0, 1 / 3, 0),
    }
    output = keys.copy()
    for name, spec in evaluation_specs.items():
        labels = build_label_panel(keys, market_4h, spec)
        output[f"{name}_raw_return"] = labels["future_return"]
        output[f"{name}_target_z"] = labels["target_z"]
        output[f"{name}_target_end_time"] = labels["target_end_time"]
    z_columns = [f"{name}_target_z" for name in COMPONENTS]
    output["composite_target_z"] = 0.0
    for name, weight in SCORE_WEIGHTS.items():
        output["composite_target_z"] += weight * output[f"{name}_target_z"]
    output.loc[output[z_columns].isna().any(axis=1), "composite_target_z"] = np.nan
    return output


def evaluate_score_ic(scores: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    merged = scores.merge(labels, on=["ticker", "decision_time"], how="left")
    rows = []
    targets = [
        *(f"{name}_raw_return" for name in COMPONENTS),
        *(f"{name}_target_z" for name in COMPONENTS),
        "composite_target_z",
    ]
    for family, frame in merged.groupby("family"):
        for target in targets:
            rows.extend(
                correlation_rows(
                    frame,
                    "signal_strength",
                    target,
                    family,
                    target,
                )
            )
    return pd.DataFrame(rows)


def distribution_summary(scores: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    merged = scores.merge(labels, on=["ticker", "decision_time"], how="left")
    rows = []
    for family, family_frame in merged.groupby("family"):
        for threshold_name, (entry, _) in THRESHOLDS.items():
            selected = family_frame.loc[family_frame["score"] >= entry]
            for component in COMPONENTS:
                column = f"{component}_raw_return"
                values = selected[column].dropna()
                rows.append(
                    {
                        "family": family,
                        "threshold": threshold_name,
                        "future_horizon": component,
                        "observations": int(len(values)),
                        "mean_return": float(values.mean()) if len(values) else np.nan,
                        "median_return": float(values.median()) if len(values) else np.nan,
                        "hit_rate": float((values > 0).mean()) if len(values) else np.nan,
                        "skewness": float(values.skew()) if len(values) >= 3 else np.nan,
                        "excess_kurtosis": float(values.kurt()) if len(values) >= 4 else np.nan,
                    }
                )
    return pd.DataFrame(rows)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    if frame.empty:
        return "_No observations._"
    subset = frame.loc[:, [column for column in columns if column in frame.columns]].copy()

    def format_value(value):
        if pd.isna(value):
            return "NA"
        if isinstance(value, (float, np.floating)):
            return f"{float(value):.4f}"
        if isinstance(value, pd.Timestamp):
            return value.isoformat()
        return str(value).replace("|", "\\|")

    header = "| " + " | ".join(subset.columns) + " |"
    separator = "| " + " | ".join("---" for _ in subset.columns) + " |"
    rows = [
        "| " + " | ".join(format_value(value) for value in row) + " |"
        for row in subset.itertuples(index=False, name=None)
    ]
    return "\n".join([header, separator, *rows])


def write_report(
    path: Path,
    mode: str,
    support: pd.DataFrame,
    prediction_support: pd.DataFrame,
    score_stats: pd.DataFrame,
    performance: pd.DataFrame,
    score_ic: pd.DataFrame,
    component_ic: pd.DataFrame,
    distributions: pd.DataFrame,
    common_start: pd.Timestamp,
    common_end: pd.Timestamp,
    ticker_count: int,
    runtime_seconds: float,
) -> None:
    primary = performance.loc[
        performance["threshold"].isin(["base_65_55", "always_long"])
    ].copy()
    primary = primary.sort_values(["threshold", "family"])
    primary_ic = score_ic.loc[
        score_ic["scope"].eq("time_series_by_ticker")
        & score_ic["method"].eq("spearman")
        & score_ic["target"].isin(
            ["4h_raw_return", "1d_raw_return", "5d_raw_return", "10d_raw_return", "composite_target_z"]
        )
    ].copy()
    component_primary = component_ic.loc[
        component_ic["scope"].eq("time_series_by_ticker")
        & component_ic["method"].eq("spearman")
        & component_ic["target"].str.endswith("_target_z", na=False)
    ].copy()
    base_distributions = distributions.loc[
        distributions["threshold"].eq("base_65_55")
    ].copy()

    trading_days = int(primary["trading_days"].max()) if not primary.empty else 0
    active = primary.loc[primary["threshold"].eq("base_65_55")]
    no_trade = active.loc[active["trade_count"].eq(0), "family"].tolist()
    limitations = [
        f"严格共同策略区间只有 {trading_days} 个交易日；4h 免费数据是决定性瓶颈。",
        "4h 模型只有约 30 个先前决策点作为最小时间训练样本；大量横截面行不能替代独立时间样本。",
        "资产池仍是固定的研究股票池，并非 point-in-time 指数成分，幸存者偏差没有被完全消除。",
        "没有建模税费、借贷、订单延迟差异或状态相关冲击成本；10bps 只是统一摩擦假设。",
        "本实验验证的是 long/cash 时序使用方式，不能替代此前周频横截面选股证据。",
    ]
    if no_trade:
        limitations.append(
            "主阈值没有触发交易的模型：" + ", ".join(no_trade) + "；这表示分数幅度/阈值尚未校准，而不是可直接解释为低风险。"
        )

    lines = [
        "# Multi-Horizon Timing V1 回测报告",
        "",
        f"- 运行模式：`{mode}`",
        f"- 运行完成时间：`{utc_now()}`",
        f"- 运行耗时：`{runtime_seconds / 60.0:.2f}` 分钟",
        f"- 共同股票数：`{ticker_count}`",
        f"- 可交易共同区间：`{common_start}` 至 `{common_end}`",
        "- 研究状态：`prototype / not production-ready`",
        "",
        "## 1. 实验回答的问题",
        "",
        "本实验不再把信号解释为横截面名次，而是模拟普通用户在任意时点看到一个 0-100 综合分数后，决定持有该股票或现金。四个模型分量分别预测未来 4 个交易小时、1 个交易日、5 个交易日和 10 个交易日的绝对风险调整收益。",
        "",
        "综合公式：`score = 50 + 50 * (1/6*e_4h + 1/6*e_1d + 1/3*e_5d + 1/3*e_10d)`，其中 `e_h = tanh(predicted risk-adjusted return_h)`。Ridge 与 LightGBM 分开形成综合信号，不学习二层权重。",
        "",
        "## 2. 数据与 OOS 支持",
        "",
        markdown_table(
            support,
            ["source_horizon", "rows", "tickers", "decisions", "first_decision", "last_decision"],
        ),
        "",
        markdown_table(
            prediction_support,
            ["family", "component", "rows", "tickers", "decisions", "first_decision", "last_decision"],
        ),
        "",
        "每次滚动重训只使用 `target_end_time < current_decision_time` 的样本。信号在下一根可交易 30m bar 开盘执行，因此没有使用同一决策时点之后才能知道的价格。",
        "",
        "## 3. 模拟策略",
        "",
        "- 每只股票拥有固定等额资金袖套；未持有时该袖套留在现金，不把资金转配给其他股票。",
        "- 主规则：空仓且分数达到 65 时买入；持仓且分数低于 55 时卖出。",
        "- 敏感性规则：60/50 与 70/60。",
        "- 每次仓位变化按双边换手计量，单边成交摩擦为 10bps。",
        "- 对照包括相同聚合口径的 V2 analytical rule score，以及固定袖套等权买入持有。",
        "",
        "## 4. 策略结果",
        "",
        markdown_table(
            primary,
            [
                "family",
                "threshold",
                "trading_days",
                "total_return_net",
                "total_return_gross",
                "sharpe_net",
                "sortino_net",
                "max_drawdown_net",
                "average_exposure",
                "trade_count",
                "total_two_sided_turnover",
                "daily_skewness",
                "daily_excess_kurtosis",
                "daily_cvar_5",
            ],
        ),
        "",
        "完整的三组阈值结果保存在 `performance_metrics.csv`。由于样本不足两个月，CAGR、年化收益和 Sharpe 会被严重放大；本报告优先看总收益、回撤、暴露、换手和 IC。",
        "",
        "## 5. 综合信号与未来收益",
        "",
        markdown_table(
            primary_ic,
            ["family", "target", "pair_count", "group_count", "mean_ic", "median_ic", "positive_ratio", "mean_group_observations"],
        ),
        "",
        "上表主口径是逐股票时间序列 Spearman IC。横截面 IC 只作为诊断，保存在完整 CSV 中；这避免把客户的绝对时序信号再次误读为选股排名。",
        "",
        "## 6. 四个模型分量的独立 IC",
        "",
        markdown_table(
            component_primary,
            ["family", "target", "pair_count", "group_count", "mean_ic", "median_ic", "positive_ratio"],
        ),
        "",
        "## 7. 高分条件下的未来收益分布",
        "",
        markdown_table(
            base_distributions,
            ["family", "future_horizon", "observations", "mean_return", "median_return", "hit_rate", "skewness", "excess_kurtosis"],
        ),
        "",
        "## 8. 分数分布",
        "",
        markdown_table(
            score_stats,
            ["family", "count", "mean", "std", "min", "p05", "p25", "median", "p75", "p95", "max"],
        ),
        "",
        "## 9. 当前能得出的结论",
        "",
        "这次运行可以验证管线是否按客户产品愿景工作、四 horizon 是否能无未来信息地组合、以及阈值策略是否会产生可解释交易。它不能验证长期经济价值。任何正收益、Sharpe 或尾部形态都必须结合共同样本长度与同期美股行情理解。",
        "",
        "当前最有价值的判断顺序应是：先看各 horizon 的逐股票时间序列 IC 是否方向一致，再看主阈值是否有足够触发次数，最后才看净收益。若 IC 弱而收益高，应优先解释为市场暴露或短样本，而不是模型已经可靠。",
        "",
        "## 10. 限制与下一步",
        "",
        *[f"- {item}" for item in limitations],
        "",
        "在获得更长 intraday 数据前，不建议学习 horizon 二层权重，也不建议把本实验分数替换到生产前端。下一步应先与客户确认综合分数的用户行为假设与可接受的数据预算。",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def score_distribution(scores: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for family, values in scores.groupby("family")["score"]:
        rows.append(
            {
                "family": family,
                "count": int(values.count()),
                "mean": float(values.mean()),
                "std": float(values.std(ddof=1)),
                "min": float(values.min()),
                "p05": float(values.quantile(0.05)),
                "p25": float(values.quantile(0.25)),
                "median": float(values.median()),
                "p75": float(values.quantile(0.75)),
                "p95": float(values.quantile(0.95)),
                "max": float(values.max()),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    args = parse_args()
    started = time.perf_counter()
    repo_root = (
        args.repo_root.resolve()
        if args.repo_root
        else Path(__file__).resolve().parents[4]
    )
    output_root = (
        args.output_root.resolve()
        if args.output_root
        else repo_root
        / "artifacts/ml_aggregation/multi_horizon_timing_v1"
        / args.mode
    )
    output_root.mkdir(parents=True, exist_ok=True)
    data_root = repo_root / "artifacts/pattern_backtest/latest/data"
    smoke = args.mode == "smoke"
    config = {
        "version": "multi-horizon-timing-v1",
        "mode": args.mode,
        "components": {name: asdict(spec) for name, spec in COMPONENTS.items()},
        "thresholds": THRESHOLDS,
        "cost_rate": COST_RATE,
        "ridge": {"alpha": 25.0, "solver": "lsqr"},
        "lightgbm": {
            "n_estimators": 70 if smoke else 160,
            "learning_rate": 0.04,
            "num_leaves": 15,
            "max_depth": 4,
        },
        "score_formula": "50 + 50 * weighted_sum(tanh(predicted_z))",
        "config_hash": None,
    }
    config["config_hash"] = stable_config_hash(config)
    print(
        f"Starting Multi-Horizon Timing V1 ({args.mode}, {config['config_hash']})",
        flush=True,
    )

    panels, feature_columns, tickers, support = load_feature_panels(repo_root, smoke)
    evaluations, anchor, evaluation_end = select_evaluation_times(panels, smoke)
    print(
        f"Feature universe: {len(tickers)} tickers, {len(feature_columns)} numeric features; "
        f"4h OOS request {anchor} to {evaluation_end}",
        flush=True,
    )

    market_4h = load_market_data(data_root, "4h", tickers)
    tickers = tuple(ticker for ticker in tickers if ticker in market_4h)
    for horizon in panels:
        panels[horizon] = panels[horizon].loc[
            panels[horizon]["ticker"].isin(tickers)
        ].reset_index(drop=True)

    predictions = []
    four_labels = build_label_panel(
        panels["4h"][["ticker", "decision_time"]], market_4h, COMPONENTS["4h"]
    )
    four_predictions = rolling_predict_component(
        panels["4h"],
        four_labels,
        feature_columns,
        COMPONENTS["4h"],
        evaluations["4h"],
        args.max_workers,
        smoke,
    )
    predictions.append(four_predictions)
    four_predictions.to_csv(output_root / "component_4h_predictions.csv.gz", index=False)

    market_daily = load_market_data(data_root, "1_session", tickers)
    one_day_labels = build_label_panel(
        panels["1_session"][["ticker", "decision_time"]],
        market_daily,
        COMPONENTS["1d"],
    )
    one_day_predictions = rolling_predict_component(
        panels["1_session"],
        one_day_labels,
        feature_columns,
        COMPONENTS["1d"],
        evaluations["1d"],
        args.max_workers,
        smoke,
    )
    predictions.append(one_day_predictions)
    one_day_predictions.to_csv(output_root / "component_1d_predictions.csv.gz", index=False)
    del market_daily, one_day_labels, one_day_predictions
    gc.collect()

    market_weekly = load_market_data(data_root, "5_sessions", tickers)
    for component in ("5d", "10d"):
        labels = build_label_panel(
            panels["5_sessions"][["ticker", "decision_time"]],
            market_weekly,
            COMPONENTS[component],
        )
        component_predictions = rolling_predict_component(
            panels["5_sessions"],
            labels,
            feature_columns,
            COMPONENTS[component],
            evaluations[component],
            args.max_workers,
            smoke,
        )
        predictions.append(component_predictions)
        component_predictions.to_csv(
            output_root / f"component_{component}_predictions.csv.gz", index=False
        )
        del labels, component_predictions
        gc.collect()
    del market_weekly
    gc.collect()

    model_predictions = pd.concat(predictions, ignore_index=True)
    rule_predictions = load_rule_predictions(repo_root, tickers)
    all_predictions = pd.concat(
        [model_predictions, rule_predictions], ignore_index=True, sort=False
    )
    all_predictions.to_csv(output_root / "component_predictions.csv.gz", index=False)

    prediction_support = (
        all_predictions.groupby(["family", "component"])
        .agg(
            rows=("ticker", "size"),
            tickers=("ticker", "nunique"),
            decisions=("decision_time", "nunique"),
            first_decision=("decision_time", "min"),
            last_decision=("decision_time", "max"),
        )
        .reset_index()
    )
    prediction_support.to_csv(output_root / "prediction_support.csv", index=False)

    scores = build_composite_scores(all_predictions, tickers)
    common_start, common_end, common_tickers = common_backtest_support(
        scores, market_4h, tickers
    )
    scores = scores.loc[
        scores["ticker"].isin(common_tickers)
        & scores["decision_time"].between(common_start, common_end)
    ].reset_index(drop=True)
    scores.to_csv(output_root / "composite_signals.csv.gz", index=False)
    score_stats = score_distribution(scores)
    score_stats.to_csv(output_root / "score_distribution.csv", index=False)

    portfolio_outputs = []
    performance_rows = []
    for family in ("ridge", "lightgbm", "rule_v2"):
        family_scores = scores.loc[scores["family"].eq(family)]
        for threshold_name, (entry, exit_) in THRESHOLDS.items():
            simulation, auxiliary = simulate_strategy(
                family_scores,
                market_4h,
                common_tickers,
                common_start,
                common_end,
                entry,
                exit_,
                COST_RATE,
            )
            simulation["family"] = family
            simulation["threshold"] = threshold_name
            portfolio_outputs.append(simulation)
            performance_rows.append(
                performance_metrics(simulation, auxiliary, family, threshold_name)
            )

    benchmark, benchmark_auxiliary = simulate_buy_hold(
        market_4h, common_tickers, common_start, common_end, COST_RATE
    )
    benchmark["family"] = "equal_weight_buy_hold"
    benchmark["threshold"] = "always_long"
    portfolio_outputs.append(benchmark)
    performance_rows.append(
        performance_metrics(
            benchmark,
            benchmark_auxiliary,
            "equal_weight_buy_hold",
            "always_long",
        )
    )
    portfolio = pd.concat(portfolio_outputs, ignore_index=True)
    portfolio.to_csv(output_root / "portfolio_timeseries.csv.gz", index=False)
    performance = pd.DataFrame(performance_rows)
    performance.to_csv(output_root / "performance_metrics.csv", index=False)

    component_ic = evaluate_component_ic(model_predictions)
    component_ic.to_csv(output_root / "component_ic.csv", index=False)
    score_labels = build_score_labels(scores, market_4h)
    score_labels.to_csv(output_root / "score_future_returns.csv.gz", index=False)
    score_ic = evaluate_score_ic(scores, score_labels)
    score_ic.to_csv(output_root / "score_ic.csv", index=False)
    distributions = distribution_summary(scores, score_labels)
    distributions.to_csv(output_root / "conditional_distributions.csv", index=False)

    runtime_seconds = time.perf_counter() - started
    manifest = {
        "started_at_utc": datetime.fromtimestamp(
            time.time() - runtime_seconds, tz=timezone.utc
        ).isoformat(),
        "completed_at_utc": utc_now(),
        "runtime_seconds": runtime_seconds,
        "repo_root": repo_root,
        "output_root": output_root,
        "data_root": data_root,
        "config": config,
        "feature_columns": len(feature_columns),
        "feature_tickers": len(tickers),
        "common_tickers": len(common_tickers),
        "common_start": common_start,
        "common_end": common_end,
        "support": support.to_dict("records"),
        "prediction_support": prediction_support.to_dict("records"),
        "important_limit": "The 4h free-data cache determines the common strategy sample.",
    }
    (output_root / "run_manifest.json").write_text(
        json.dumps(json_ready(manifest), indent=2, sort_keys=True), encoding="utf-8"
    )

    report_path = output_root / "multi_horizon_timing_v1_report_zh.md"
    write_report(
        report_path,
        args.mode,
        support,
        prediction_support,
        score_stats,
        performance,
        score_ic,
        component_ic,
        distributions,
        common_start,
        common_end,
        len(common_tickers),
        runtime_seconds,
    )
    if args.mode == "full":
        docs_report = (
            repo_root
            / "CS50_6/Safeguard/docs/pattern_detection_v2/reports/multi_horizon_timing_v1_report_zh.md"
        )
        write_report(
            docs_report,
            args.mode,
            support,
            prediction_support,
            score_stats,
            performance,
            score_ic,
            component_ic,
            distributions,
            common_start,
            common_end,
            len(common_tickers),
            runtime_seconds,
        )

    print("\nPrimary performance:", flush=True)
    print(
        performance.loc[
            performance["threshold"].isin(["base_65_55", "always_long"]),
            [
                "family",
                "threshold",
                "trading_days",
                "total_return_net",
                "sharpe_net",
                "max_drawdown_net",
                "average_exposure",
                "trade_count",
            ],
        ].to_string(index=False),
        flush=True,
    )
    print(f"Report: {report_path}", flush=True)
    print(f"Completed in {runtime_seconds / 60.0:.2f} minutes", flush=True)


if __name__ == "__main__":
    main()
