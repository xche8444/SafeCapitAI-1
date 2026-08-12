"""Generate the Chinese Frozen-2018 weekly reliability report from artifacts."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import pandas as pd


MODEL_ORDER = (
    "lightgbm_shallow", "ridge_alpha_1", "momentum_20d",
    "equal_weight_universe", "v2_actionable", "v2_analytical", "QQQ", "SPY",
)


def _pct(value) -> str:
    return "n/a" if pd.isna(value) else f"{100.0 * float(value):.2f}%"


def _num(value, digits: int = 3) -> str:
    return "n/a" if pd.isna(value) else f"{float(value):.{digits}f}"


def _portfolio_table(summary: pd.DataFrame, strategy: str) -> list[str]:
    selected = summary[summary["strategy"] == strategy].copy()
    order = {name: position for position, name in enumerate(MODEL_ORDER)}
    selected["order"] = selected["model"].map(order).fillna(999)
    selected = selected.sort_values(["order", "model"])
    lines = [
        "| Model | Periods | Net total | CAGR | Sharpe | Max drawdown | Avg turnover |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in selected.itertuples(index=False):
        lines.append(
            f"| {row.model} | {int(row.periods)} | {_pct(row.net_total_return)} | {_pct(row.cagr)} | "
            f"{_num(row.sharpe)} | {_pct(row.max_drawdown)} | {_num(row.average_turnover)} |"
        )
    return lines


def _inference_table(inference: pd.DataFrame, metric: str) -> list[str]:
    selected = inference[inference["metric"] == metric].copy()
    order = {name: position for position, name in enumerate(MODEL_ORDER)}
    selected["order"] = selected["model"].map(order).fillna(999)
    selected = selected.sort_values(["order", "model"])
    lines = [
        "| Model | Observations | Mean | HAC t-stat | Bootstrap 95% CI |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in selected.itertuples(index=False):
        mean = _pct(row.mean) if metric != "spearman_ic" else _num(row.mean, 5)
        lower = _pct(row.bootstrap_95_lower) if metric != "spearman_ic" else _num(row.bootstrap_95_lower, 5)
        upper = _pct(row.bootstrap_95_upper) if metric != "spearman_ic" else _num(row.bootstrap_95_upper, 5)
        lines.append(
            f"| {row.model} | {int(row.observations)} | {mean} | {_num(row.hac_t_stat)} | [{lower}, {upper}] |"
        )
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--universe-manifest", required=True)
    parser.add_argument("--inventory-md", required=True)
    parser.add_argument("--evaluation-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    universe = json.loads(Path(args.universe_manifest).read_text(encoding="utf-8"))
    evaluation_root = Path(args.evaluation_root)
    core = json.loads((evaluation_root / "core_evaluation_manifest.json").read_text(encoding="utf-8"))
    portfolio = pd.read_csv(evaluation_root / "portfolio_summary.csv")
    inference = pd.read_csv(evaluation_root / "inference_summary.csv")
    paired = pd.read_csv(evaluation_root / "paired_model_differences.csv")

    lgbm_top = inference[(inference["model"] == "lightgbm_shallow") & (inference["metric"] == "top10_excess")].iloc[0]
    lgbm_ic = inference[(inference["model"] == "lightgbm_shallow") & (inference["metric"] == "spearman_ic")].iloc[0]
    ridge_top = inference[(inference["model"] == "ridge_alpha_1") & (inference["metric"] == "top10_excess")].iloc[0]
    lgbm_vs_ridge = paired[
        (paired["comparator"] == "ridge_alpha_1") & (paired["sample"] == "tail")
        & (paired["metric"] == "top10_excess")
    ].iloc[0]
    lgbm_long_short = portfolio[
        (portfolio["model"] == "lightgbm_shallow") & (portfolio["strategy"] == "long_short")
    ].iloc[0]
    top_ci_positive = float(lgbm_top.bootstrap_95_lower) > 0
    beats_ridge = float(lgbm_vs_ridge.bootstrap_95_lower) > 0
    long_short_positive = float(lgbm_long_short.cagr) > 0

    lines = [
        "# Frozen-2018 Weekly Aggregation Reliability Report",
        "",
        "协议：`weekly-frozen-2018-v1.0`",
        "",
        "## 1. 实验口径",
        "",
        f"- 原始 2018-08-17 NDX/OEX 并集：`{universe['source_universe_count']}` 个证券。",
        f"- 免费数据审计后可参与回测：`{universe['eligible_count']}` 个证券。",
        f"- 显式排除：`{universe['excluded_count']}` 个证券。",
        f"- 正式 paired OOS decisions：`{core['decisions']}`。",
        f"- OOS 时间：`{core['decision_start'][:10]}` 至 `{core['decision_end'][:10]}`。",
        f"- 每周有效横截面：`{core['minimum_cross_section']}` 至 `{core['maximum_cross_section']}`。",
        "- Primary：`future 5d cross-sectional excess + lightgbm_shallow`。",
        "- Linear baseline：`future 5d cross-sectional excess + ridge_alpha_1`。",
        "- 交易：周五收盘信号、下一交易日开盘、Top 10、双边 drift-aware turnover、10 bps。",
        "",
        "完整参与和排除清单：",
        "",
        f"- `{Path(args.inventory_md).resolve()}`",
        "",
        "## 2. Primary 结论门槛",
        "",
        f"- LightGBM Top-10 excess bootstrap CI 全部为正：`{'PASS' if top_ci_positive else 'FAIL'}`。",
        f"- LightGBM Top-10 excess 显著优于 Ridge：`{'PASS' if beats_ridge else 'FAIL'}`。",
        f"- LightGBM fixed-rank long-short CAGR 为正：`{'PASS' if long_short_positive else 'FAIL'}`。",
        "",
        f"LightGBM mean IC 为 `{float(lgbm_ic['mean']):.5f}`；mean Top-10 excess 为 `{100 * float(lgbm_top['mean']):.3f}%/week`。",
        f"Ridge mean Top-10 excess 为 `{100 * float(ridge_top['mean']):.3f}%/week`。",
        f"LightGBM minus Ridge Top-10 excess 为 `{100 * float(lgbm_vs_ridge['mean_difference']):.3f}%/week`，"
        f"95% CI 为 `[{100 * float(lgbm_vs_ridge['bootstrap_95_lower']):.3f}%, {100 * float(lgbm_vs_ridge['bootstrap_95_upper']):.3f}%]`。",
        "",
        "## 3. Cross-sectional IC",
        "",
        *_inference_table(inference, "spearman_ic"),
        "",
        "## 4. Top-10 excess",
        "",
        *_inference_table(inference, "top10_excess"),
        "",
        "## 5. Long-only portfolios",
        "",
        *_portfolio_table(portfolio, "long_only"),
        "",
        "## 6. Long-short portfolios",
        "",
        *_portfolio_table(portfolio, "long_short"),
        "",
        "## 7. Interpretation boundary",
        "",
        "本实验不再使用今天的指数成分回测 2018 年，但仍不是完全无幸存者偏差。免费行情源无法恢复部分退市、现金收购和复杂拆分证券，因此正式结果必须与 exclusion inventory 一起阅读。",
        "",
        "Frozen-2018 检验的是：在 2018 年当时已知的大盘股 cohort 中，pattern aggregation 是否能持续选出未来一周赢家。它不等价于每周重构 NDX/OEX 的生产指数策略。",
        "",
        "Ridge 只保留 `alpha=1`，没有在本次结果上重新搜索 alpha；LightGBM 也继续使用上一轮预先冻结的 Shallow 规格，因此本实验没有利用新资产池重新挑选模型。",
        "",
    ]
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text("\n".join(lines), encoding="utf-8")
    os.replace(temporary, output)


if __name__ == "__main__":
    main()
