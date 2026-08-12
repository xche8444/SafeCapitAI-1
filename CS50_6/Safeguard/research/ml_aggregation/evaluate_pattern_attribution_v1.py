"""Evaluate pattern-selection experiments and classic-factor exposures."""

from __future__ import annotations

import argparse
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from research.pattern_backtest.data import load_horizon

from .evaluate_weekly_reliability_core import (
    _bootstrap_interval,
    _hac_mean,
    _inference_summary,
    _portfolio_periods,
    _portfolio_summary,
    _rolling_52,
    _tail_rows,
    _write_csv,
    _write_json,
    _yearly,
)


PROTOCOL_ID = "pattern-attribution-v1.0"
PRIMARY_MODELS = ("all_patterns", "client_priority_9", "rolling_selected_12")
FACTOR_COLUMNS = (
    "reversal_5d",
    "momentum_20d",
    "momentum_60d",
    "momentum_120d",
    "relative_momentum_20d",
    "volatility_20d",
    "volatility_60d",
    "market_beta_60d",
    "drawdown_60d",
    "distance_252d_high",
    "volume_surprise_20d",
)


def _spearman(left: pd.Series, right: pd.Series) -> float:
    valid = left.notna() & right.notna()
    if valid.sum() < 5 or left[valid].nunique() < 2 or right[valid].nunique() < 2:
        return float("nan")
    return float(left[valid].rank().corr(right[valid].rank()))


def _factor_panel(data_root: Path, benchmark_root: Path, decisions: set[pd.Timestamp]) -> pd.DataFrame:
    spy = pd.read_csv(benchmark_root / "SPY.csv.gz", compression="gzip")
    spy["time"] = pd.to_datetime(spy["time"], utc=True)
    spy = spy.sort_values("time").drop_duplicates("time")
    spy["market_return"] = spy["close"].pct_change()
    spy["market_momentum_20d"] = spy["close"] / spy["close"].shift(20) - 1.0
    market = spy[["time", "market_return", "market_momentum_20d"]]
    rows: list[pd.DataFrame] = []
    for ticker, raw in load_horizon(data_root, "5_sessions").items():
        frame = raw.sort_values("time").drop_duplicates("time").copy()
        frame = frame.merge(market, on="time", how="left", validate="one_to_one")
        close = frame["close"].astype(float)
        returns = close.pct_change()
        frame["reversal_5d"] = -(close / close.shift(5) - 1.0)
        frame["momentum_20d"] = close / close.shift(20) - 1.0
        frame["momentum_60d"] = close / close.shift(60) - 1.0
        frame["momentum_120d"] = close / close.shift(120) - 1.0
        frame["relative_momentum_20d"] = frame["momentum_20d"] - frame["market_momentum_20d"]
        frame["volatility_20d"] = returns.rolling(20).std(ddof=1) * np.sqrt(252.0)
        frame["volatility_60d"] = returns.rolling(60).std(ddof=1) * np.sqrt(252.0)
        market_variance = frame["market_return"].rolling(60).var(ddof=1)
        frame["market_beta_60d"] = returns.rolling(60).cov(frame["market_return"]) / market_variance
        frame["drawdown_60d"] = close / close.rolling(60).max() - 1.0
        frame["distance_252d_high"] = close / close.rolling(252).max() - 1.0
        volume = frame["volume"].astype(float).replace(0.0, np.nan)
        frame["volume_surprise_20d"] = np.log(volume / volume.rolling(20).median())
        selected = frame.loc[frame["time"].isin(decisions), ["time", *FACTOR_COLUMNS]].copy()
        selected["ticker"] = ticker
        rows.append(selected.rename(columns={"time": "decision_time"}))
    return pd.concat(rows, ignore_index=True)


def _factor_exposures(signals: pd.DataFrame, factors: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    merged = signals[["ticker", "decision_time", "model", "alpha_score"]].merge(
        factors, on=["ticker", "decision_time"], how="inner", validate="many_to_one"
    )
    rows: list[dict] = []
    for (model, decision), part in merged.groupby(["model", "decision_time"], sort=True):
        for factor in FACTOR_COLUMNS:
            rows.append({
                "model": model,
                "decision_time": decision,
                "factor": factor,
                "cross_section": int(part[["alpha_score", factor]].dropna().shape[0]),
                "spearman_exposure": _spearman(part["alpha_score"], part[factor]),
            })
    by_decision = pd.DataFrame(rows)
    summary_rows: list[dict] = []
    for (model, factor), part in by_decision.groupby(["model", "factor"], sort=True):
        values = part["spearman_exposure"].dropna().to_numpy(float)
        mean, standard_error, t_stat = _hac_mean(values)
        lower, upper = _bootstrap_interval(values)
        summary_rows.append({
            "model": model,
            "factor": factor,
            "observations": len(values),
            "mean_spearman_exposure": mean,
            "median_spearman_exposure": float(np.median(values)) if len(values) else float("nan"),
            "mean_absolute_exposure": float(np.mean(np.abs(values))) if len(values) else float("nan"),
            "hac_standard_error": standard_error,
            "hac_t_stat": t_stat,
            "bootstrap_95_lower": lower,
            "bootstrap_95_upper": upper,
        })
    return by_decision, pd.DataFrame(summary_rows)


def _signal_correlations(signals: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict] = []
    models = sorted(signals["model"].unique())
    for left, right in itertools.combinations(models, 2):
        selected = signals.loc[signals["model"].isin([left, right])]
        pivot = selected.pivot(index=["decision_time", "ticker"], columns="model", values="alpha_score")
        for decision, part in pivot.dropna(subset=[left, right]).groupby(level="decision_time"):
            rows.append({
                "left_model": left,
                "right_model": right,
                "decision_time": decision,
                "cross_section": len(part),
                "spearman_correlation": _spearman(part[left], part[right]),
            })
    by_decision = pd.DataFrame(rows)
    summary_rows: list[dict] = []
    for (left, right), part in by_decision.groupby(["left_model", "right_model"], sort=True):
        values = part["spearman_correlation"].dropna().to_numpy(float)
        mean, standard_error, t_stat = _hac_mean(values)
        lower, upper = _bootstrap_interval(values)
        summary_rows.append({
            "left_model": left,
            "right_model": right,
            "observations": len(values),
            "mean_spearman_correlation": mean,
            "median_spearman_correlation": float(np.median(values)) if len(values) else float("nan"),
            "hac_standard_error": standard_error,
            "hac_t_stat": t_stat,
            "bootstrap_95_lower": lower,
            "bootstrap_95_upper": upper,
        })
    return by_decision, pd.DataFrame(summary_rows)


def _paired_differences(tail: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []
    for comparator in ("client_priority_9", "rolling_selected_12"):
        for metric in ("spearman_ic", "top10_excess", "top10_bottom10_spread", "decile_spread"):
            pivot = tail.loc[tail["model"].isin(["all_patterns", comparator])].pivot(
                index="decision_time", columns="model", values=metric
            ).dropna(subset=["all_patterns", comparator])
            values = (pivot["all_patterns"] - pivot[comparator]).to_numpy(float)
            mean, standard_error, t_stat = _hac_mean(values)
            lower, upper = _bootstrap_interval(values)
            rows.append({
                "primary": "all_patterns",
                "comparator": comparator,
                "sample": "tail",
                "metric": metric,
                "observations": len(values),
                "mean_difference": mean,
                "hac_standard_error": standard_error,
                "hac_t_stat": t_stat,
                "bootstrap_95_lower": lower,
                "bootstrap_95_upper": upper,
            })
        for strategy in ("long_only", "long_short"):
            selected = periods.loc[
                (periods["strategy"] == strategy)
                & periods["model"].isin(["all_patterns", comparator])
            ]
            pivot = selected.pivot(index="decision_time", columns="model", values="net_return").dropna(
                subset=["all_patterns", comparator]
            )
            values = (pivot["all_patterns"] - pivot[comparator]).to_numpy(float)
            mean, standard_error, t_stat = _hac_mean(values)
            lower, upper = _bootstrap_interval(values)
            rows.append({
                "primary": "all_patterns",
                "comparator": comparator,
                "sample": strategy,
                "metric": "net_return",
                "observations": len(values),
                "mean_difference": mean,
                "hac_standard_error": standard_error,
                "hac_t_stat": t_stat,
                "bootstrap_95_lower": lower,
                "bootstrap_95_upper": upper,
            })
    return pd.DataFrame(rows)


def _attribution_summary(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = pd.read_csv(path, compression="gzip")
    frame["decision_time"] = pd.to_datetime(frame["decision_time"], utc=True)
    summary = frame.groupby("pattern", sort=True).agg(
        decisions=("decision_time", "nunique"),
        mean_gain_share=("gain_share_within_patterns", "mean"),
        median_gain_share=("gain_share_within_patterns", "median"),
        gain_nonzero_frequency=("gain", lambda value: float((value > 0).mean())),
        mean_shap_share=("shap_share_within_patterns", "mean"),
        mean_permutation_ic_drop=("permutation_ic_drop", "mean"),
        mean_prevalence=("cross_section_prevalence", "mean"),
        mean_candidate_count=("mean_candidate_count", "mean"),
        rolling_selection_frequency=("rolling_selected", "mean"),
        client_priority=("client_priority", "max"),
    ).reset_index()
    frame["year"] = frame["decision_time"].dt.year
    yearly = frame.groupby(["year", "pattern"], sort=True).agg(
        decisions=("decision_time", "nunique"),
        mean_gain_share=("gain_share_within_patterns", "mean"),
        mean_shap_share=("shap_share_within_patterns", "mean"),
        mean_permutation_ic_drop=("permutation_ic_drop", "mean"),
        rolling_selection_frequency=("rolling_selected", "mean"),
    ).reset_index()
    return summary, yearly


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--signals", required=True)
    parser.add_argument("--attribution", required=True)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--benchmark-root", required=True)
    parser.add_argument("--run-manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    signals = pd.read_csv(args.signals, compression="gzip")
    signals["decision_time"] = pd.to_datetime(signals["decision_time"], utc=True)
    prepared = signals[["ticker", "decision_time", "model", "alpha_score", "strategy_future_return"]].copy()
    prepared = prepared.rename(columns={"strategy_future_return": "future_return"}).dropna()
    tail, deciles = _tail_rows(prepared)
    periods = _portfolio_periods(prepared)
    portfolio_summary = _portfolio_summary(periods)
    inference = _inference_summary(tail)
    paired = _paired_differences(tail, periods)
    yearly = _yearly(tail, periods)
    rolling = _rolling_52(tail, periods)

    decisions = set(pd.Timestamp(value) for value in prepared["decision_time"].unique())
    factors = _factor_panel(Path(args.data_root), Path(args.benchmark_root), decisions)
    factor_by_decision, factor_summary = _factor_exposures(signals, factors)
    correlation_by_decision, correlation_summary = _signal_correlations(signals)
    attribution_summary, attribution_yearly = _attribution_summary(Path(args.attribution))

    _write_csv(prepared, output / "paired_signals.csv.gz", compression="gzip")
    _write_csv(tail, output / "tail_by_decision.csv")
    _write_csv(deciles, output / "decile_returns.csv")
    _write_csv(periods, output / "portfolio_periods.csv")
    _write_csv(portfolio_summary, output / "portfolio_summary.csv")
    _write_csv(inference, output / "inference_summary.csv")
    _write_csv(paired, output / "paired_model_differences.csv")
    _write_csv(yearly, output / "yearly_metrics.csv")
    _write_csv(rolling, output / "rolling_52_week_metrics.csv")
    _write_csv(factors, output / "classic_factor_panel.csv.gz", compression="gzip")
    _write_csv(factor_by_decision, output / "factor_exposure_by_decision.csv")
    _write_csv(factor_summary, output / "factor_exposure_summary.csv")
    _write_csv(correlation_by_decision, output / "signal_correlation_by_decision.csv")
    _write_csv(correlation_summary, output / "signal_correlation_summary.csv")
    _write_csv(attribution_summary, output / "pattern_attribution_summary.csv")
    _write_csv(attribution_yearly, output / "pattern_attribution_yearly.csv")

    run = json.loads(Path(args.run_manifest).read_text(encoding="utf-8"))
    manifest = {
        "protocol_id": PROTOCOL_ID,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "models": sorted(prepared["model"].unique()),
        "primary_models": PRIMARY_MODELS,
        "decisions": int(prepared["decision_time"].nunique()),
        "decision_start": prepared["decision_time"].min().isoformat(),
        "decision_end": prepared["decision_time"].max().isoformat(),
        "tickers": int(prepared["ticker"].nunique()),
        "factor_columns": FACTOR_COLUMNS,
        "cost_bps": 10.0,
        "run_manifest": run,
    }
    _write_json(manifest, output / "evaluation_manifest.json")
    print(json.dumps(manifest, indent=2, default=str))


if __name__ == "__main__":
    main()
