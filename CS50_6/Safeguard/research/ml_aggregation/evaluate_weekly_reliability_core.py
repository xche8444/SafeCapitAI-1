"""Paired weekly baseline, tail, portfolio, and inference evaluation."""

from __future__ import annotations

import argparse
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from research.pattern_backtest.config import COST_BPS
from research.pattern_backtest.data import load_horizon


PROTOCOL_ID = "weekly-lgbm-reliability-v1.0"
ANNUAL_PERIODS = 252.0 / 5.0
TOP_COUNT = 10
HAC_LAG = 4
BOOTSTRAP_BLOCK = 13
BOOTSTRAP_REPETITIONS = 10_000
RANDOM_SEED = 5703


def _read_signal(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, compression="gzip")
    frame["decision_time"] = pd.to_datetime(frame["decision_time"], utc=True)
    return frame


def _write_csv(frame: pd.DataFrame, path: Path, *, compression: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False, compression=compression)
    os.replace(temporary, path)


def _write_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _target_model(frame: pd.DataFrame, variant: str) -> pd.DataFrame:
    selected = frame[
        frame["model"].str.endswith(f"__{variant}")
        & frame["target_name"].str.contains("__future_5d__", regex=False)
    ].copy()
    if selected.empty:
        raise ValueError(f"Missing future-5d predictions for {variant}")
    return selected


def _momentum_controls(
    data_root: Path,
    keys: pd.DataFrame,
) -> pd.DataFrame:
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
        times = frame["time"]
        closes = frame["close"].to_numpy(dtype=float)
        for decision in decisions:
            position = int(times.searchsorted(pd.Timestamp(decision), side="right")) - 1
            if position < 60 or closes[position] <= 0:
                continue
            daily_returns = pd.Series(closes[position - 20:position + 1]).pct_change().dropna()
            rows.append({
                "ticker": ticker,
                "decision_time": pd.Timestamp(decision),
                "momentum_20d": closes[position] / closes[position - 20] - 1.0,
                "momentum_60d": closes[position] / closes[position - 60] - 1.0,
                "volatility_20d": float(daily_returns.std(ddof=1)),
            })
    return pd.DataFrame(rows)


def _benchmark_returns(path: Path, decisions: tuple[pd.Timestamp, ...], name: str) -> pd.DataFrame:
    frame = pd.read_csv(path, compression="gzip")
    frame["time"] = pd.to_datetime(frame["time"], utc=True)
    rows = []
    for decision in decisions:
        entry_position = int(frame["time"].searchsorted(decision, side="right"))
        exit_position = entry_position + 5
        if exit_position >= len(frame):
            continue
        entry = float(frame.iloc[entry_position]["open"])
        exit_price = float(frame.iloc[exit_position]["open"])
        rows.append({
            "decision_time": decision,
            "model": name,
            "net_return": exit_price / entry - 1.0,
            "gross_return": exit_price / entry - 1.0,
            "turnover": 0.0,
            "cost": 0.0,
        })
    return pd.DataFrame(rows)


def _common_panel(
    primary_path: Path,
    robustness_path: Path,
    rule_path: Path,
    data_root: Path,
) -> pd.DataFrame:
    primary_all = _read_signal(primary_path)
    robust_all = _read_signal(robustness_path)
    shallow = _target_model(primary_all, "lightgbm_shallow")
    base = shallow[[
        "horizon", "ticker", "decision_time", "strategy_future_return", "alpha_score"
    ]].rename(columns={"alpha_score": "lightgbm_shallow"})
    for variant in ("lightgbm_balanced", "lightgbm_interaction"):
        selected = _target_model(robust_all, variant)[["ticker", "decision_time", "alpha_score"]]
        base = base.merge(
            selected.rename(columns={"alpha_score": variant}),
            on=["ticker", "decision_time"], how="inner", validate="one_to_one",
        )
    rules = _read_signal(rule_path)
    rule_wide = rules.pivot(
        index=["ticker", "decision_time"], columns="model", values="alpha_score"
    ).reset_index()
    base = base.merge(rule_wide, on=["ticker", "decision_time"], how="inner", validate="one_to_one")
    controls = _momentum_controls(data_root, base[["ticker", "decision_time"]])
    base = base.merge(controls, on=["ticker", "decision_time"], how="inner", validate="one_to_one")
    required = [
        "lightgbm_shallow", "lightgbm_balanced", "lightgbm_interaction",
        "v2_analytical", "v2_actionable", "momentum_20d", "strategy_future_return",
    ]
    base = base.dropna(subset=required)
    counts = base.groupby("decision_time")["ticker"].nunique()
    valid = counts[counts >= 30].index
    return base[base["decision_time"].isin(valid)].sort_values(["decision_time", "ticker"]).reset_index(drop=True)


def _long_signals(panel: pd.DataFrame) -> pd.DataFrame:
    models = (
        "lightgbm_shallow", "lightgbm_balanced", "lightgbm_interaction",
        "v2_analytical", "v2_actionable", "momentum_20d",
    )
    rows = []
    for model in models:
        part = panel[["ticker", "decision_time", "strategy_future_return", model]].copy()
        part = part.rename(columns={model: "alpha_score", "strategy_future_return": "future_return"})
        part["model"] = model
        rows.append(part)
    return pd.concat(rows, ignore_index=True)


def _rank_sets(cross: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ranked = cross.sort_values("alpha_score", ascending=False)
    top = ranked.head(TOP_COUNT)
    bottom = ranked.tail(TOP_COUNT)
    decile_count = max(TOP_COUNT, int(math.ceil(len(ranked) * 0.10)))
    return top, bottom, ranked.head(decile_count), ranked.tail(decile_count)


def _tail_rows(signals: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    deciles = []
    for (model, decision), cross in signals.groupby(["model", "decision_time"], sort=True):
        top, bottom, top_decile, bottom_decile = _rank_sets(cross)
        actual_rank = cross["future_return"].rank(pct=True)
        actual_rank_by_ticker = dict(zip(cross["ticker"], actual_rank))
        universe = float(cross["future_return"].mean())
        rows.append({
            "model": model,
            "decision_time": decision,
            "n_assets": len(cross),
            "spearman_ic": cross["alpha_score"].rank().corr(cross["future_return"].rank()),
            "top10_return": float(top["future_return"].mean()),
            "bottom10_return": float(bottom["future_return"].mean()),
            "universe_return": universe,
            "top10_excess": float(top["future_return"].mean() - universe),
            "top10_bottom10_spread": float(top["future_return"].mean() - bottom["future_return"].mean()),
            "top_decile_excess": float(top_decile["future_return"].mean() - universe),
            "decile_spread": float(top_decile["future_return"].mean() - bottom_decile["future_return"].mean()),
            "top10_realized_top_quartile": float(np.mean([actual_rank_by_ticker[ticker] >= 0.75 for ticker in top["ticker"]])),
            "top10_realized_top_decile": float(np.mean([actual_rank_by_ticker[ticker] >= 0.90 for ticker in top["ticker"]])),
        })
        ranked = cross.sort_values("alpha_score")
        ranked["predicted_decile"] = pd.qcut(
            ranked["alpha_score"].rank(method="first"), 10, labels=False
        ) + 1
        for decile, group in ranked.groupby("predicted_decile"):
            deciles.append({
                "model": model,
                "decision_time": decision,
                "predicted_decile": int(decile),
                "mean_future_return": float(group["future_return"].mean()),
                "n_assets": len(group),
            })
    return pd.DataFrame(rows), pd.DataFrame(deciles)


def _drift(weights: dict[str, float], returns: dict[str, float]) -> dict[str, float]:
    if not weights:
        return {}
    portfolio_return = sum(weight * returns.get(ticker, 0.0) for ticker, weight in weights.items())
    denominator = 1.0 + portfolio_return
    if denominator <= 0:
        return {}
    return {
        ticker: weight * (1.0 + returns.get(ticker, 0.0)) / denominator
        for ticker, weight in weights.items()
    }


def _portfolio_periods(signals: pd.DataFrame) -> pd.DataFrame:
    rows = []
    cost_rate = COST_BPS / 10000.0
    for model, model_frame in signals.groupby("model", sort=True):
        for strategy in ("long_only", "long_short"):
            previous_weights = {}
            previous_returns = {}
            for decision, cross in model_frame.groupby("decision_time", sort=True):
                top, bottom, _, _ = _rank_sets(cross)
                if strategy == "long_only":
                    target = {ticker: 1.0 / TOP_COUNT for ticker in top["ticker"]}
                else:
                    target = {ticker: 0.5 / TOP_COUNT for ticker in top["ticker"]}
                    target.update({ticker: -0.5 / TOP_COUNT for ticker in bottom["ticker"]})
                pretrade = _drift(previous_weights, previous_returns)
                names = set(target).union(pretrade)
                turnover = sum(abs(target.get(name, 0.0) - pretrade.get(name, 0.0)) for name in names)
                returns = dict(zip(cross["ticker"], cross["future_return"].astype(float)))
                gross = sum(weight * returns.get(ticker, 0.0) for ticker, weight in target.items())
                cost = turnover * cost_rate
                rows.append({
                    "model": model, "strategy": strategy, "decision_time": decision,
                    "gross_return": gross, "net_return": gross - cost,
                    "turnover": turnover, "cost": cost,
                    "gross_exposure": sum(abs(value) for value in target.values()),
                    "net_exposure": sum(target.values()),
                    "holdings": ",".join(sorted(target)),
                })
                previous_weights = target
                previous_returns = returns

    equal = signals[signals["model"] == "lightgbm_shallow"]
    previous_weights = {}
    previous_returns = {}
    for decision, cross in equal.groupby("decision_time", sort=True):
        target = {ticker: 1.0 / len(cross) for ticker in cross["ticker"]}
        pretrade = _drift(previous_weights, previous_returns)
        names = set(target).union(pretrade)
        turnover = sum(abs(target.get(name, 0.0) - pretrade.get(name, 0.0)) for name in names)
        returns = dict(zip(cross["ticker"], cross["future_return"].astype(float)))
        gross = sum(target[ticker] * returns[ticker] for ticker in target)
        cost = turnover * cost_rate
        rows.append({
            "model": "equal_weight_universe", "strategy": "long_only", "decision_time": decision,
            "gross_return": gross, "net_return": gross - cost, "turnover": turnover,
            "cost": cost, "gross_exposure": 1.0, "net_exposure": 1.0,
            "holdings": ",".join(sorted(target)),
        })
        previous_weights = target
        previous_returns = returns
    return pd.DataFrame(rows)


def _max_consecutive_losses(values: np.ndarray) -> int:
    longest = current = 0
    for value in values:
        current = current + 1 if value < 0 else 0
        longest = max(longest, current)
    return longest


def _portfolio_summary(periods: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (model, strategy), frame in periods.groupby(["model", "strategy"], sort=True):
        frame = frame.sort_values("decision_time")
        net = frame["net_return"].to_numpy(float)
        gross = frame["gross_return"].to_numpy(float)
        equity = np.cumprod(1.0 + net)
        peak = np.maximum.accumulate(equity)
        drawdown = equity / peak - 1.0
        years = len(net) / ANNUAL_PERIODS
        volatility = np.std(net, ddof=1) * math.sqrt(ANNUAL_PERIODS)
        downside = np.std(np.minimum(net, 0.0), ddof=1) * math.sqrt(ANNUAL_PERIODS)
        cagr = equity[-1] ** (1.0 / years) - 1.0 if years > 0 and equity[-1] > 0 else np.nan
        maximum_drawdown = float(drawdown.min())
        rows.append({
            "model": model, "strategy": strategy, "periods": len(frame),
            "gross_total_return": float(np.prod(1.0 + gross) - 1.0),
            "net_total_return": float(equity[-1] - 1.0), "cagr": cagr,
            "annual_volatility": volatility,
            "sharpe": float(np.mean(net) / np.std(net, ddof=1) * math.sqrt(ANNUAL_PERIODS)) if np.std(net, ddof=1) > 0 else np.nan,
            "sortino": float(np.mean(net) * ANNUAL_PERIODS / downside) if downside > 0 else np.nan,
            "max_drawdown": maximum_drawdown,
            "calmar": float(cagr / abs(maximum_drawdown)) if maximum_drawdown < 0 else np.nan,
            "win_rate": float(np.mean(net > 0)), "worst_week": float(np.min(net)),
            "max_consecutive_losses": _max_consecutive_losses(net),
            "average_turnover": float(frame["turnover"].mean()),
            "total_turnover": float(frame["turnover"].sum()),
            "total_cost": float(frame["cost"].sum()),
            "average_gross_exposure": float(frame["gross_exposure"].mean()),
            "average_net_exposure": float(frame["net_exposure"].mean()),
        })
    return pd.DataFrame(rows)


def _hac_mean(values: np.ndarray, lag: int = HAC_LAG) -> tuple[float, float, float]:
    values = values[np.isfinite(values)]
    n = len(values)
    mean = float(np.mean(values))
    residual = values - mean
    long_run = float(np.dot(residual, residual) / n)
    for order in range(1, min(lag, n - 1) + 1):
        weight = 1.0 - order / (lag + 1.0)
        covariance = float(np.dot(residual[order:], residual[:-order]) / n)
        long_run += 2.0 * weight * covariance
    standard_error = math.sqrt(max(long_run, 0.0) / n)
    return mean, standard_error, mean / standard_error if standard_error > 0 else np.nan


def _bootstrap_interval(values: np.ndarray) -> tuple[float, float]:
    values = values[np.isfinite(values)]
    n = len(values)
    blocks = int(math.ceil(n / BOOTSTRAP_BLOCK))
    rng = np.random.default_rng(RANDOM_SEED)
    starts = rng.integers(0, n, size=(BOOTSTRAP_REPETITIONS, blocks))
    offsets = np.arange(BOOTSTRAP_BLOCK)
    indices = (starts[..., None] + offsets) % n
    indices = indices.reshape(BOOTSTRAP_REPETITIONS, -1)[:, :n]
    means = values[indices].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _inference_summary(tail: pd.DataFrame) -> pd.DataFrame:
    metrics = (
        "spearman_ic", "top10_excess", "top10_bottom10_spread",
        "top_decile_excess", "decile_spread",
        "top10_realized_top_quartile", "top10_realized_top_decile",
    )
    rows = []
    for model, frame in tail.groupby("model", sort=True):
        for metric in metrics:
            values = frame[metric].to_numpy(float)
            mean, standard_error, t_stat = _hac_mean(values)
            lower, upper = _bootstrap_interval(values)
            rows.append({
                "model": model, "metric": metric, "observations": len(values),
                "mean": mean, "hac_standard_error": standard_error,
                "hac_t_stat": t_stat, "bootstrap_95_lower": lower,
                "bootstrap_95_upper": upper,
            })
    return pd.DataFrame(rows)


def _relation_rows(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for decision, cross in panel.groupby("decision_time", sort=True):
        lightgbm_top = set(cross.nlargest(TOP_COUNT, "lightgbm_shallow")["ticker"])
        momentum_top = set(cross.nlargest(TOP_COUNT, "momentum_20d")["ticker"])
        intersection = lightgbm_top.intersection(momentum_top)
        union = lightgbm_top.union(momentum_top)
        rows.append({
            "decision_time": decision,
            "score_spearman": cross["lightgbm_shallow"].rank().corr(cross["momentum_20d"].rank()),
            "top10_overlap": len(intersection),
            "top10_jaccard": len(intersection) / len(union) if union else np.nan,
        })
    return pd.DataFrame(rows)


def _yearly(tail: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    rows = []
    tail_data = tail.copy()
    tail_data["year"] = pd.to_datetime(tail_data["decision_time"], utc=True).dt.year
    for (model, year), frame in tail_data.groupby(["model", "year"]):
        rows.append({
            "model": model, "strategy": "tail", "year": year, "periods": len(frame),
            "mean_ic": frame["spearman_ic"].mean(),
            "mean_top10_excess": frame["top10_excess"].mean(),
            "total_return": np.nan, "sharpe": np.nan,
        })
    portfolio = periods.copy()
    portfolio["year"] = pd.to_datetime(portfolio["decision_time"], utc=True).dt.year
    for (model, strategy, year), frame in portfolio.groupby(["model", "strategy", "year"]):
        net = frame["net_return"].to_numpy(float)
        rows.append({
            "model": model, "strategy": strategy, "year": year, "periods": len(frame),
            "mean_ic": np.nan, "mean_top10_excess": np.nan,
            "total_return": float(np.prod(1.0 + net) - 1.0),
            "sharpe": float(np.mean(net) / np.std(net, ddof=1) * math.sqrt(ANNUAL_PERIODS)) if len(net) > 1 and np.std(net, ddof=1) > 0 else np.nan,
        })
    return pd.DataFrame(rows)


def _rolling_52(tail: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for model, frame in tail.groupby("model", sort=True):
        frame = frame.sort_values("decision_time")
        for index in range(51, len(frame)):
            window = frame.iloc[index - 51:index + 1]
            rows.append({
                "model": model, "strategy": "tail", "decision_time": frame.iloc[index]["decision_time"],
                "rolling_ic": window["spearman_ic"].mean(),
                "rolling_top10_excess": window["top10_excess"].mean(),
                "rolling_sharpe": np.nan,
            })
    for (model, strategy), frame in periods.groupby(["model", "strategy"], sort=True):
        frame = frame.sort_values("decision_time")
        for index in range(51, len(frame)):
            window = frame.iloc[index - 51:index + 1]["net_return"].to_numpy(float)
            rows.append({
                "model": model, "strategy": strategy, "decision_time": frame.iloc[index]["decision_time"],
                "rolling_ic": np.nan, "rolling_top10_excess": np.nan,
                "rolling_sharpe": float(np.mean(window) / np.std(window, ddof=1) * math.sqrt(ANNUAL_PERIODS)) if np.std(window, ddof=1) > 0 else np.nan,
            })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--primary-signals", required=True)
    parser.add_argument("--robustness-signals", required=True)
    parser.add_argument("--rule-signals", required=True)
    parser.add_argument("--benchmark-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    panel = _common_panel(
        Path(args.primary_signals), Path(args.robustness_signals),
        Path(args.rule_signals), Path(args.data_root),
    )
    signals = _long_signals(panel)
    tail, deciles = _tail_rows(signals)
    periods = _portfolio_periods(signals)
    decisions = tuple(sorted(panel["decision_time"].unique()))
    benchmark_root = Path(args.benchmark_root)
    benchmark_periods = pd.concat([
        _benchmark_returns(benchmark_root / "SPY.csv.gz", decisions, "SPY"),
        _benchmark_returns(benchmark_root / "QQQ.csv.gz", decisions, "QQQ"),
    ], ignore_index=True)
    benchmark_periods["strategy"] = "buy_hold"
    benchmark_periods["gross_exposure"] = 1.0
    benchmark_periods["net_exposure"] = 1.0
    benchmark_periods["holdings"] = benchmark_periods["model"]
    periods = pd.concat([periods, benchmark_periods], ignore_index=True)

    portfolio_summary = _portfolio_summary(periods)
    inference = _inference_summary(tail)
    relation = _relation_rows(panel)
    yearly = _yearly(tail, periods)
    rolling = _rolling_52(tail, periods)

    _write_csv(panel, output / "paired_common_panel.csv.gz", compression="gzip")
    _write_csv(signals, output / "paired_signals.csv.gz", compression="gzip")
    _write_csv(tail, output / "tail_by_decision.csv")
    _write_csv(deciles, output / "decile_returns.csv")
    _write_csv(periods, output / "portfolio_periods.csv")
    _write_csv(portfolio_summary, output / "portfolio_summary.csv")
    _write_csv(inference, output / "inference_summary.csv")
    _write_csv(relation, output / "lightgbm_momentum_relation.csv")
    _write_csv(yearly, output / "yearly_metrics.csv")
    _write_csv(rolling, output / "rolling_52_week_metrics.csv")
    manifest = {
        "protocol_id": PROTOCOL_ID,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "decisions": len(decisions),
        "decision_start": decisions[0].isoformat(),
        "decision_end": decisions[-1].isoformat(),
        "tickers": int(panel["ticker"].nunique()),
        "paired_rows": len(panel),
        "minimum_cross_section": int(panel.groupby("decision_time")["ticker"].nunique().min()),
        "maximum_cross_section": int(panel.groupby("decision_time")["ticker"].nunique().max()),
        "models": sorted(signals["model"].unique()),
        "cost_bps": COST_BPS,
        "hac_lag": HAC_LAG,
        "bootstrap_block": BOOTSTRAP_BLOCK,
        "bootstrap_repetitions": BOOTSTRAP_REPETITIONS,
        "random_seed": RANDOM_SEED,
    }
    _write_json(manifest, output / "core_evaluation_manifest.json")


if __name__ == "__main__":
    main()
