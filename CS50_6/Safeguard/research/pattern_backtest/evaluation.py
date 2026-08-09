"""Cross-sectional IC and drift-aware portfolio evaluation."""

from __future__ import annotations

import json
from math import sqrt
from pathlib import Path

import numpy as np
import pandas as pd

from .config import COST_BPS, LONG_COUNT, MIN_IC_ASSETS, SHORT_COUNT


def evaluate_all(signals: pd.DataFrame, annual_periods: float, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    ic_rows = []
    summaries = {}
    portfolio_rows = []
    for model, model_frame in signals.groupby("model", sort=True):
        ic_all, summary_all = evaluate_ic(model_frame, active_only=False)
        ic_active, summary_active = evaluate_ic(model_frame, active_only=True)
        ic_all["model"] = model
        ic_all["sample"] = "all"
        ic_active["model"] = model
        ic_active["sample"] = "active"
        ic_rows.extend([ic_all, ic_active])
        summaries[model] = {"ic_all": summary_all, "ic_active": summary_active}
        for strategy in ("long_only", "long_short"):
            metrics, periods = evaluate_portfolio(
                model_frame, strategy, annual_periods
            )
            summaries[model][strategy] = metrics
            periods["model"] = model
            periods["strategy"] = strategy
            portfolio_rows.append(periods)
    ic_frame = pd.concat(ic_rows, ignore_index=True) if ic_rows else pd.DataFrame()
    period_frame = pd.concat(portfolio_rows, ignore_index=True) if portfolio_rows else pd.DataFrame()
    ic_frame.to_csv(output / "ic_by_timestamp.csv", index=False)
    period_frame.to_csv(output / "portfolio_periods.csv", index=False)
    (output / "metrics.json").write_text(
        json.dumps(_finite(summaries), indent=2, allow_nan=False), encoding="utf-8"
    )
    return summaries


def evaluate_ic(frame: pd.DataFrame, active_only: bool) -> tuple[pd.DataFrame, dict]:
    data = frame.dropna(subset=["alpha_score", "future_return"]).copy()
    if active_only:
        data = data[data["alpha_score"] != 0]
    rows = []
    for timestamp, cross in data.groupby("decision_time", sort=True):
        if len(cross) < MIN_IC_ASSETS or cross["alpha_score"].nunique() < 2:
            continue
        rows.append({
            "decision_time": timestamp,
            "n_assets": len(cross),
            "spearman_ic": cross["alpha_score"].rank().corr(
                cross["future_return"].rank()
            ),
            "pearson_ic": cross["alpha_score"].corr(cross["future_return"]),
        })
    result = pd.DataFrame(rows)
    if result.empty:
        return result, _empty_ic()
    values = result["spearman_ic"].dropna()
    pearson = result["pearson_ic"].dropna()
    return result, {
        "timestamps": int(len(result)),
        "mean_assets": float(result["n_assets"].mean()),
        "mean_spearman_ic": float(values.mean()) if len(values) else None,
        "median_spearman_ic": float(values.median()) if len(values) else None,
        "spearman_icir": float(values.mean() / values.std(ddof=1)) if len(values) > 1 and values.std(ddof=1) > 0 else None,
        "spearman_positive_ratio": float((values > 0).mean()) if len(values) else None,
        "mean_pearson_ic": float(pearson.mean()) if len(pearson) else None,
    }


def evaluate_portfolio(
    frame: pd.DataFrame, strategy: str, annual_periods: float
) -> tuple[dict, pd.DataFrame]:
    data = frame.dropna(subset=["alpha_score", "future_return"]).copy()
    data["decision_time"] = pd.to_datetime(data["decision_time"], utc=True)
    previous_weights: dict[str, float] = {}
    previous_returns: dict[str, float] = {}
    rows = []
    cost_rate = COST_BPS / 10000.0
    for timestamp, cross in data.groupby("decision_time", sort=True):
        target = _target_weights(cross, strategy)
        pretrade = _drift_weights(previous_weights, previous_returns)
        names = set(target).union(pretrade)
        turnover = sum(abs(target.get(name, 0.0) - pretrade.get(name, 0.0)) for name in names)
        returns = dict(zip(cross["ticker"], cross["future_return"].astype(float)))
        gross = sum(weight * returns.get(ticker, 0.0) for ticker, weight in target.items())
        cost = turnover * cost_rate
        net = gross - cost
        rows.append({
            "decision_time": timestamp,
            "gross_return": gross,
            "net_return": net,
            "turnover": turnover,
            "cost": cost,
            "n_long": sum(weight > 0 for weight in target.values()),
            "n_short": sum(weight < 0 for weight in target.values()),
            "gross_exposure": sum(abs(weight) for weight in target.values()),
            "net_exposure": sum(target.values()),
            "holdings": ",".join(sorted(target)),
        })
        previous_weights = target
        previous_returns = returns
    periods = pd.DataFrame(rows)
    if periods.empty:
        return _empty_portfolio(), periods
    net = periods["net_return"].to_numpy(dtype=float)
    gross = periods["gross_return"].to_numpy(dtype=float)
    equity = np.cumprod(1.0 + net)
    gross_equity = np.cumprod(1.0 + gross)
    peak = np.maximum.accumulate(equity)
    drawdown = equity / peak - 1.0
    periods["equity"] = equity
    periods["gross_equity"] = gross_equity
    periods["drawdown"] = drawdown
    years = len(net) / annual_periods
    metrics = {
        "periods": int(len(periods)),
        "gross_total_return": float(gross_equity[-1] - 1.0),
        "net_total_return": float(equity[-1] - 1.0),
        "net_cagr": float(equity[-1] ** (1.0 / years) - 1.0) if years > 0 and equity[-1] > 0 else None,
        "annual_volatility": float(np.std(net, ddof=1) * sqrt(annual_periods)) if len(net) > 1 else None,
        "sharpe": float(np.mean(net) / np.std(net, ddof=1) * sqrt(annual_periods)) if len(net) > 1 and np.std(net, ddof=1) > 0 else None,
        "max_drawdown": float(drawdown.min()),
        "win_rate": float((net > 0).mean()),
        "average_turnover": float(periods["turnover"].mean()),
        "total_turnover": float(periods["turnover"].sum()),
        "total_cost": float(periods["cost"].sum()),
        "average_long_count": float(periods["n_long"].mean()),
        "average_short_count": float(periods["n_short"].mean()),
        "average_gross_exposure": float(periods["gross_exposure"].mean()),
    }
    return metrics, periods


def _target_weights(cross: pd.DataFrame, strategy: str) -> dict[str, float]:
    ranked = cross.sort_values("alpha_score", ascending=False)
    longs = ranked[ranked["alpha_score"] > 0].head(LONG_COUNT)
    if strategy == "long_only":
        return {ticker: 1.0 / LONG_COUNT for ticker in longs["ticker"]}
    shorts = ranked[ranked["alpha_score"] < 0].tail(SHORT_COUNT)
    weights = {ticker: 0.5 / LONG_COUNT for ticker in longs["ticker"]}
    weights.update({ticker: -0.5 / SHORT_COUNT for ticker in shorts["ticker"]})
    return weights


def _drift_weights(weights: dict[str, float], returns: dict[str, float]) -> dict[str, float]:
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


def _empty_ic() -> dict:
    return {"timestamps": 0, "mean_assets": None, "mean_spearman_ic": None, "median_spearman_ic": None, "spearman_icir": None, "spearman_positive_ratio": None, "mean_pearson_ic": None}


def _empty_portfolio() -> dict:
    return {"periods": 0, "gross_total_return": 0.0, "net_total_return": 0.0, "net_cagr": None, "annual_volatility": None, "sharpe": None, "max_drawdown": 0.0, "win_rate": None, "average_turnover": 0.0, "total_turnover": 0.0, "total_cost": 0.0, "average_long_count": 0.0, "average_short_count": 0.0, "average_gross_exposure": 0.0}


def _finite(value):
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite(item) for item in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value
