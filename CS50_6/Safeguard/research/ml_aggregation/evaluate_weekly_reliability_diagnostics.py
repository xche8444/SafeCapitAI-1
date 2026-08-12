"""Return-source, concentration, regime, and paired weekly diagnostics."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.data import load_horizon
from research.pattern_backtest.evaluation import evaluate_portfolio

from .evaluate_weekly_reliability_core import (
    ANNUAL_PERIODS,
    TOP_COUNT,
    _bootstrap_interval,
    _hac_mean,
    _long_signals,
    _portfolio_periods,
    _portfolio_summary,
    _tail_rows,
    _write_csv,
    _write_json,
)


PROTOCOL_ID = "weekly-lgbm-reliability-v1.0"


def _beta_controls(data_root: Path, spy_path: Path, keys: pd.DataFrame) -> pd.DataFrame:
    spy = pd.read_csv(spy_path, compression="gzip")
    spy["time"] = pd.to_datetime(spy["time"], utc=True)
    spy["spy_return"] = spy["close"].pct_change()
    spy_returns = spy[["time", "spy_return"]].dropna()
    frames = load_horizon(data_root, "5_sessions")
    rows = []
    decisions_by_ticker = {
        ticker: tuple(sorted(group["decision_time"].unique()))
        for ticker, group in keys.groupby("ticker", sort=False)
    }
    for ticker, decisions in decisions_by_ticker.items():
        frame = frames.get(ticker)
        if frame is None:
            continue
        asset = frame[["time", "close"]].copy()
        asset["asset_return"] = asset["close"].pct_change()
        merged = asset[["time", "asset_return"]].merge(spy_returns, on="time", how="inner").dropna()
        covariance = merged["asset_return"].rolling(60, min_periods=60).cov(merged["spy_return"])
        variance = merged["spy_return"].rolling(60, min_periods=60).var()
        merged["beta_60d"] = covariance / variance.replace(0.0, np.nan)
        for decision in decisions:
            position = int(merged["time"].searchsorted(pd.Timestamp(decision), side="right")) - 1
            if position < 0:
                continue
            beta = float(merged.iloc[position]["beta_60d"])
            if np.isfinite(beta):
                rows.append({"ticker": ticker, "decision_time": decision, "beta_60d": beta})
    return pd.DataFrame(rows)


def _residual_panel(panel: pd.DataFrame, beta: pd.DataFrame) -> pd.DataFrame:
    data = panel.merge(beta, on=["ticker", "decision_time"], how="inner", validate="one_to_one")
    rows = []
    controls = ["momentum_20d", "momentum_60d", "volatility_20d", "beta_60d"]
    for decision, cross in data.groupby("decision_time", sort=True):
        cross = cross.dropna(subset=["lightgbm_shallow", *controls]).copy()
        if len(cross) < 30:
            continue
        matrix = cross[controls].to_numpy(float)
        mean = matrix.mean(axis=0)
        scale = matrix.std(axis=0, ddof=0)
        scale[scale == 0] = 1.0
        matrix = (matrix - mean) / scale
        matrix = np.column_stack([np.ones(len(matrix)), matrix])
        target = cross["lightgbm_shallow"].to_numpy(float)
        coefficients, _, _, _ = np.linalg.lstsq(matrix, target, rcond=None)
        cross["lightgbm_residual"] = target - matrix @ coefficients
        rows.append(cross)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def _stat_row(name: str, values: pd.Series) -> dict:
    array = values.to_numpy(float)
    mean, standard_error, t_stat = _hac_mean(array)
    lower, upper = _bootstrap_interval(array)
    return {
        "comparison": name, "observations": len(array), "mean_difference": mean,
        "hac_standard_error": standard_error, "hac_t_stat": t_stat,
        "bootstrap_95_lower": lower, "bootstrap_95_upper": upper,
    }


def _paired_tests(tail: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for comparator in ("momentum_20d", "v2_actionable", "v2_analytical"):
        for metric in ("spearman_ic", "top10_excess", "top10_bottom10_spread", "decile_spread"):
            pivot = tail[tail["model"].isin(["lightgbm_shallow", comparator])].pivot(
                index="decision_time", columns="model", values=metric
            ).dropna()
            rows.append(_stat_row(
                f"lightgbm_shallow_minus_{comparator}__{metric}",
                pivot["lightgbm_shallow"] - pivot[comparator],
            ))
        for strategy in ("long_only", "long_short"):
            selected = periods[
                periods["model"].isin(["lightgbm_shallow", comparator])
                & (periods["strategy"] == strategy)
            ]
            pivot = selected.pivot(index="decision_time", columns="model", values="net_return").dropna()
            rows.append(_stat_row(
                f"lightgbm_shallow_minus_{comparator}__{strategy}_net_return",
                pivot["lightgbm_shallow"] - pivot[comparator],
            ))
    return pd.DataFrame(rows)


def _adjusted_hit_inference(tail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for model, frame in tail.groupby("model", sort=True):
        for metric, random_rate in (
            ("top10_realized_top_quartile", 0.25),
            ("top10_realized_top_decile", 0.10),
        ):
            values = frame[metric] - random_rate
            row = _stat_row(f"{model}__{metric}_minus_random", values)
            row["model"] = model
            row["metric"] = metric
            row["random_rate"] = random_rate
            rows.append(row)
    return pd.DataFrame(rows)


def _gated_results(signals: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    periods = []
    summaries = {}
    for model, frame in signals.groupby("model", sort=True):
        summaries[model] = {}
        for strategy in ("long_only", "long_short"):
            metrics, result = evaluate_portfolio(
                frame, strategy, HORIZONS["5_sessions"].annual_periods
            )
            result["model"] = model
            result["strategy"] = strategy
            periods.append(result)
            summaries[model][strategy] = metrics
    return pd.concat(periods, ignore_index=True), summaries


def _contributions(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for decision, cross in panel.groupby("decision_time", sort=True):
        top = cross.nlargest(TOP_COUNT, "lightgbm_shallow")
        for _, observation in top.iterrows():
            rows.append({
                "decision_time": decision, "ticker": observation["ticker"],
                "gross_contribution": float(observation["strategy_future_return"]) / TOP_COUNT,
            })
    result = pd.DataFrame(rows)
    summary = result.groupby("ticker", observed=True)["gross_contribution"].agg(
        periods="count", total_contribution="sum", mean_contribution="mean"
    ).reset_index()
    positive_total = summary["total_contribution"].clip(lower=0.0).sum()
    summary["share_of_positive_contribution"] = (
        summary["total_contribution"].clip(lower=0.0) / positive_total
        if positive_total > 0 else np.nan
    )
    return summary.sort_values("total_contribution", ascending=False).reset_index(drop=True)


def _concentration_stress(panel: pd.DataFrame, contribution: pd.DataFrame) -> pd.DataFrame:
    rows = []
    ranked_names = contribution["ticker"].tolist()
    for remove_count in (0, 1, 3, 5):
        removed = set(ranked_names[:remove_count])
        sample = panel[~panel["ticker"].isin(removed)].copy()
        signal = sample[["ticker", "decision_time", "strategy_future_return", "lightgbm_shallow"]]
        signal = signal.rename(columns={
            "strategy_future_return": "future_return", "lightgbm_shallow": "alpha_score"
        })
        signal["model"] = f"lightgbm_shallow_remove_top_{remove_count}"
        periods = _portfolio_periods(signal)
        summary = _portfolio_summary(periods)
        summary["removed_count"] = remove_count
        summary["removed_tickers"] = ",".join(sorted(removed))
        rows.append(summary)
    return pd.concat(rows, ignore_index=True)


def _spy_states(spy_path: Path, decisions: tuple[pd.Timestamp, ...]) -> pd.DataFrame:
    spy = pd.read_csv(spy_path, compression="gzip")
    spy["time"] = pd.to_datetime(spy["time"], utc=True)
    spy["return_20d"] = spy["close"] / spy["close"].shift(20) - 1.0
    spy["sma_200"] = spy["close"].rolling(200, min_periods=200).mean()
    spy["volatility_20d"] = spy["close"].pct_change().rolling(20, min_periods=20).std()
    spy["volatility_median_past"] = spy["volatility_20d"].expanding(52).median().shift(1)
    spy["drawdown_252"] = spy["close"] / spy["close"].rolling(252, min_periods=252).max() - 1.0
    rows = []
    for decision in decisions:
        position = int(spy["time"].searchsorted(decision, side="right")) - 1
        if position < 0:
            continue
        row = spy.iloc[position]
        if pd.isna(row["sma_200"]):
            continue
        rows.append({
            "decision_time": decision,
            "trend_regime": "above_sma200" if row["close"] >= row["sma_200"] else "below_sma200",
            "momentum_regime": "spy_20d_positive" if row["return_20d"] >= 0 else "spy_20d_negative",
            "volatility_regime": "high_volatility" if row["volatility_20d"] >= row["volatility_median_past"] else "low_volatility",
            "drawdown_regime": "drawdown_below_10pct" if row["drawdown_252"] <= -0.10 else "drawdown_above_10pct",
        })
    return pd.DataFrame(rows)


def _regime_metrics(tail: pd.DataFrame, periods: pd.DataFrame, states: pd.DataFrame) -> pd.DataFrame:
    primary_tail = tail[tail["model"] == "lightgbm_shallow"].merge(states, on="decision_time")
    primary_periods = periods[periods["model"] == "lightgbm_shallow"].merge(states, on="decision_time")
    rows = []
    for column in ("trend_regime", "momentum_regime", "volatility_regime", "drawdown_regime"):
        for value, frame in primary_tail.groupby(column):
            if len(frame) < 26:
                continue
            rows.append({
                "regime_type": column, "regime": value, "strategy": "tail",
                "periods": len(frame), "mean_ic": frame["spearman_ic"].mean(),
                "mean_top10_excess": frame["top10_excess"].mean(),
                "net_total_return": np.nan, "sharpe": np.nan,
            })
        for (strategy, value), frame in primary_periods.groupby(["strategy", column]):
            if len(frame) < 26:
                continue
            net = frame["net_return"].to_numpy(float)
            rows.append({
                "regime_type": column, "regime": value, "strategy": strategy,
                "periods": len(frame), "mean_ic": np.nan, "mean_top10_excess": np.nan,
                "net_total_return": float(np.prod(1.0 + net) - 1.0),
                "sharpe": float(np.mean(net) / np.std(net, ddof=1) * math.sqrt(ANNUAL_PERIODS)) if np.std(net, ddof=1) > 0 else np.nan,
            })
    return pd.DataFrame(rows)


def _market_regressions(periods: pd.DataFrame) -> pd.DataFrame:
    benchmark = periods[periods["model"].isin(["SPY", "QQQ"])][
        ["model", "decision_time", "net_return"]
    ].pivot(index="decision_time", columns="model", values="net_return").reset_index()
    rows = []
    models = periods[~periods["model"].isin(["SPY", "QQQ"])]
    for (model, strategy), frame in models.groupby(["model", "strategy"], sort=True):
        merged = frame[["decision_time", "net_return"]].merge(benchmark, on="decision_time").dropna()
        for reference in ("SPY", "QQQ"):
            x = merged[reference].to_numpy(float)
            y = merged["net_return"].to_numpy(float)
            matrix = np.column_stack([np.ones(len(x)), x])
            coefficients, _, _, _ = np.linalg.lstsq(matrix, y, rcond=None)
            fitted = matrix @ coefficients
            residual = y - fitted
            total = np.sum((y - y.mean()) ** 2)
            rows.append({
                "model": model, "strategy": strategy, "benchmark": reference,
                "observations": len(merged), "weekly_alpha": coefficients[0],
                "annualized_alpha_linear": coefficients[0] * ANNUAL_PERIODS,
                "beta": coefficients[1],
                "r_squared": 1.0 - np.sum(residual ** 2) / total if total > 0 else np.nan,
            })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--core-root", required=True)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--benchmark-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    core = Path(args.core_root)
    output = Path(args.output)
    panel = pd.read_csv(core / "paired_common_panel.csv.gz", compression="gzip")
    panel["decision_time"] = pd.to_datetime(panel["decision_time"], utc=True)
    signals = pd.read_csv(core / "paired_signals.csv.gz", compression="gzip")
    signals["decision_time"] = pd.to_datetime(signals["decision_time"], utc=True)
    tail = pd.read_csv(core / "tail_by_decision.csv")
    tail["decision_time"] = pd.to_datetime(tail["decision_time"], utc=True)
    periods = pd.read_csv(core / "portfolio_periods.csv")
    periods["decision_time"] = pd.to_datetime(periods["decision_time"], utc=True)

    benchmark_root = Path(args.benchmark_root)
    beta = _beta_controls(Path(args.data_root), benchmark_root / "SPY.csv.gz", panel)
    residual_panel = _residual_panel(panel, beta)
    residual_signals = residual_panel[[
        "ticker", "decision_time", "strategy_future_return", "lightgbm_residual"
    ]].rename(columns={
        "strategy_future_return": "future_return", "lightgbm_residual": "alpha_score"
    })
    residual_signals["model"] = "lightgbm_residual"
    residual_tail, residual_deciles = _tail_rows(residual_signals)
    residual_periods = _portfolio_periods(residual_signals)
    residual_summary = _portfolio_summary(residual_periods)

    paired = _paired_tests(tail, periods)
    adjusted_hits = _adjusted_hit_inference(tail)
    gated_periods, gated_summary = _gated_results(signals)
    contribution = _contributions(panel)
    concentration = _concentration_stress(panel, contribution)
    decisions = tuple(sorted(panel["decision_time"].unique()))
    states = _spy_states(benchmark_root / "SPY.csv.gz", decisions)
    regimes = _regime_metrics(tail, periods, states)
    market = _market_regressions(periods)

    _write_csv(beta, output / "rolling_beta_controls.csv")
    _write_csv(residual_tail, output / "residual_tail_by_decision.csv")
    _write_csv(residual_deciles, output / "residual_decile_returns.csv")
    _write_csv(residual_periods, output / "residual_portfolio_periods.csv")
    _write_csv(residual_summary, output / "residual_portfolio_summary.csv")
    _write_csv(paired, output / "paired_difference_tests.csv")
    _write_csv(adjusted_hits, output / "random_adjusted_hit_tests.csv")
    _write_csv(gated_periods, output / "actionable_gated_periods.csv")
    _write_json(gated_summary, output / "actionable_gated_metrics.json")
    _write_csv(contribution, output / "lightgbm_ticker_contributions.csv")
    _write_csv(concentration, output / "concentration_stress.csv")
    _write_csv(states, output / "spy_regime_states.csv")
    _write_csv(regimes, output / "regime_metrics.csv")
    _write_csv(market, output / "market_regressions.csv")
    _write_json({
        "protocol_id": PROTOCOL_ID,
        "paired_decisions": len(decisions),
        "beta_rows": len(beta),
        "residual_decisions": int(residual_panel["decision_time"].nunique()),
        "sector_residualization": "not_available_without_point_in_time_sector_history",
        "outputs_complete": True,
    }, output / "diagnostics_manifest.json")


if __name__ == "__main__":
    main()
