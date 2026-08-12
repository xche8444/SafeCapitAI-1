"""Paired weekly reliability evaluation for the Frozen-2018 universe."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from research.pattern_backtest.config import COST_BPS

from .evaluate_weekly_reliability_core import (
    BOOTSTRAP_BLOCK,
    BOOTSTRAP_REPETITIONS,
    HAC_LAG,
    RANDOM_SEED,
    _benchmark_returns,
    _bootstrap_interval,
    _hac_mean,
    _inference_summary,
    _momentum_controls,
    _portfolio_periods,
    _portfolio_summary,
    _rank_sets,
    _read_signal,
    _relation_rows,
    _rolling_52,
    _tail_rows,
    _target_model,
    _write_csv,
    _write_json,
    _yearly,
)


PROTOCOL_ID = "weekly-frozen-2018-v1.0"
MINIMUM_CROSS_SECTION = 30


def _common_panel(ml_path: Path, rule_path: Path, data_root: Path) -> pd.DataFrame:
    ml = _read_signal(ml_path)
    shallow = _target_model(ml, "lightgbm_shallow")
    ridge = _target_model(ml, "ridge_alpha_1")
    base = shallow[[
        "horizon", "ticker", "decision_time", "strategy_future_return", "alpha_score"
    ]].rename(columns={"alpha_score": "lightgbm_shallow"})
    base = base.merge(
        ridge[["ticker", "decision_time", "alpha_score"]].rename(columns={"alpha_score": "ridge_alpha_1"}),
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
        "lightgbm_shallow", "ridge_alpha_1", "v2_analytical", "v2_actionable",
        "momentum_20d", "strategy_future_return",
    ]
    base = base.dropna(subset=required)
    counts = base.groupby("decision_time")["ticker"].nunique()
    valid = counts[counts >= MINIMUM_CROSS_SECTION].index
    return base[base["decision_time"].isin(valid)].sort_values(["decision_time", "ticker"]).reset_index(drop=True)


def _long_signals(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for model in (
        "lightgbm_shallow", "ridge_alpha_1", "v2_analytical", "v2_actionable", "momentum_20d"
    ):
        part = panel[["ticker", "decision_time", "strategy_future_return", model]].copy()
        part = part.rename(columns={model: "alpha_score", "strategy_future_return": "future_return"})
        part["model"] = model
        rows.append(part)
    return pd.concat(rows, ignore_index=True)


def _paired_differences(tail: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for comparator in ("ridge_alpha_1", "momentum_20d"):
        for metric in ("spearman_ic", "top10_excess", "top10_bottom10_spread", "decile_spread"):
            pivot = tail.pivot(index="decision_time", columns="model", values=metric).dropna(
                subset=["lightgbm_shallow", comparator]
            )
            values = (pivot["lightgbm_shallow"] - pivot[comparator]).to_numpy(float)
            mean, standard_error, t_stat = _hac_mean(values)
            lower, upper = _bootstrap_interval(values)
            rows.append({
                "primary": "lightgbm_shallow", "comparator": comparator,
                "sample": "tail", "metric": metric, "observations": len(values),
                "mean_difference": mean, "hac_standard_error": standard_error,
                "hac_t_stat": t_stat, "bootstrap_95_lower": lower,
                "bootstrap_95_upper": upper,
            })
        for strategy in ("long_only", "long_short"):
            selected = periods[
                (periods["strategy"] == strategy)
                & periods["model"].isin(["lightgbm_shallow", comparator])
            ]
            pivot = selected.pivot(index="decision_time", columns="model", values="net_return").dropna(
                subset=["lightgbm_shallow", comparator]
            )
            values = (pivot["lightgbm_shallow"] - pivot[comparator]).to_numpy(float)
            mean, standard_error, t_stat = _hac_mean(values)
            lower, upper = _bootstrap_interval(values)
            rows.append({
                "primary": "lightgbm_shallow", "comparator": comparator,
                "sample": strategy, "metric": "net_return", "observations": len(values),
                "mean_difference": mean, "hac_standard_error": standard_error,
                "hac_t_stat": t_stat, "bootstrap_95_lower": lower,
                "bootstrap_95_upper": upper,
            })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--ml-signals", required=True)
    parser.add_argument("--rule-signals", required=True)
    parser.add_argument("--benchmark-root", required=True)
    parser.add_argument("--universe-manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    universe = json.loads(Path(args.universe_manifest).read_text(encoding="utf-8"))
    snapshot_floor = (
        pd.Timestamp(universe["snapshot_date"])
        .tz_localize("America/New_York")
        .replace(hour=16)
        .tz_convert("UTC")
    )
    panel = _common_panel(Path(args.ml_signals), Path(args.rule_signals), Path(args.data_root))
    panel = panel.loc[panel["decision_time"] >= snapshot_floor].reset_index(drop=True)
    if panel.empty:
        raise RuntimeError("Frozen-2018 paired panel is empty")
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
    paired = _paired_differences(tail, periods)

    _write_csv(panel, output / "paired_common_panel.csv.gz", compression="gzip")
    _write_csv(signals, output / "paired_signals.csv.gz", compression="gzip")
    _write_csv(tail, output / "tail_by_decision.csv")
    _write_csv(deciles, output / "decile_returns.csv")
    _write_csv(periods, output / "portfolio_periods.csv")
    _write_csv(portfolio_summary, output / "portfolio_summary.csv")
    _write_csv(inference, output / "inference_summary.csv")
    _write_csv(paired, output / "paired_model_differences.csv")
    _write_csv(relation, output / "lightgbm_momentum_relation.csv")
    _write_csv(yearly, output / "yearly_metrics.csv")
    _write_csv(rolling, output / "rolling_52_week_metrics.csv")

    manifest = {
        "protocol_id": PROTOCOL_ID,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_decision_floor": snapshot_floor.isoformat(),
        "source_universe_count": universe["source_universe_count"],
        "eligible_universe_count": universe["eligible_count"],
        "excluded_universe_count": universe["excluded_count"],
        "decisions": len(decisions),
        "decision_start": pd.Timestamp(decisions[0]).isoformat(),
        "decision_end": pd.Timestamp(decisions[-1]).isoformat(),
        "tickers": int(panel["ticker"].nunique()),
        "paired_rows": len(panel),
        "minimum_cross_section": int(panel.groupby("decision_time")["ticker"].nunique().min()),
        "maximum_cross_section": int(panel.groupby("decision_time")["ticker"].nunique().max()),
        "models": sorted(signals["model"].unique()),
        "primary_model": "future_5d cross-sectional excess + lightgbm_shallow",
        "linear_baseline": "future_5d cross-sectional excess + ridge_alpha_1",
        "cost_bps": COST_BPS,
        "hac_lag": HAC_LAG,
        "bootstrap_block": BOOTSTRAP_BLOCK,
        "bootstrap_repetitions": BOOTSTRAP_REPETITIONS,
        "random_seed": RANDOM_SEED,
    }
    _write_json(manifest, output / "core_evaluation_manifest.json")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
