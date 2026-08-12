"""Calibrate Multi-Horizon Timing V1 scores to cross-sectional percentiles.

This is a post-processing experiment. It reuses completed OOS component forecasts,
does not retrain any model, and does not rerun pattern detection. The calibrated
score means relative forecast strength in the current research universe; it is not
an estimated probability of a positive return.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from run_multi_horizon_timing_v1 import (
    COST_RATE,
    common_backtest_support,
    evaluate_score_ic,
    json_ready,
    load_market_data,
    performance_metrics,
    simulate_buy_hold,
    simulate_strategy,
    utc_now,
)


THRESHOLDS = {
    "loose_60_40": (60.0, 40.0),
    "base_70_50": (70.0, 50.0),
    "strict_80_60": (80.0, 60.0),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "full"), default="full")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--source-root", type=Path, default=None)
    parser.add_argument("--output-root", type=Path, default=None)
    return parser.parse_args()


def percentile_rank(values: pd.Series) -> pd.Series:
    valid = values.notna()
    result = pd.Series(np.nan, index=values.index, dtype=np.float64)
    count = int(valid.sum())
    if count == 0:
        return result
    if count == 1:
        result.loc[valid] = 50.0
        return result
    ranks = values.loc[valid].rank(method="average", ascending=True)
    result.loc[valid] = 100.0 * (ranks - 1.0) / (count - 1.0)
    return result


def calibrate_scores(raw_scores: pd.DataFrame) -> pd.DataFrame:
    scores = raw_scores.copy()
    scores["raw_score"] = pd.to_numeric(scores["score"], errors="coerce")
    scores["raw_signal_strength"] = pd.to_numeric(
        scores["signal_strength"], errors="coerce"
    )
    scores["score"] = scores.groupby(
        ["family", "decision_time"], group_keys=False
    )["raw_score"].transform(percentile_rank)
    scores["calibrated_score"] = scores["score"]
    scores["signal_strength"] = (scores["score"] - 50.0) / 50.0
    scores["calibration_universe_size"] = scores.groupby(
        ["family", "decision_time"]
    )["ticker"].transform("nunique")
    scores["calibration_method"] = "cross_sectional_percentile_v1"
    return scores


def score_distribution(scores: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for family, frame in scores.groupby("family"):
        for score_type, column in (
            ("raw_composite_score", "raw_score"),
            ("cross_sectional_percentile", "score"),
        ):
            values = frame[column].dropna()
            rows.append(
                {
                    "family": family,
                    "score_type": score_type,
                    "count": int(len(values)),
                    "mean": float(values.mean()),
                    "std": float(values.std(ddof=1)),
                    "min": float(values.min()),
                    "p01": float(values.quantile(0.01)),
                    "p05": float(values.quantile(0.05)),
                    "p10": float(values.quantile(0.10)),
                    "p25": float(values.quantile(0.25)),
                    "median": float(values.median()),
                    "p75": float(values.quantile(0.75)),
                    "p90": float(values.quantile(0.90)),
                    "p95": float(values.quantile(0.95)),
                    "p99": float(values.quantile(0.99)),
                    "max": float(values.max()),
                }
            )
    return pd.DataFrame(rows)


def conditional_distributions(
    scores: pd.DataFrame, labels: pd.DataFrame
) -> pd.DataFrame:
    merged = scores.merge(labels, on=["ticker", "decision_time"], how="left")
    rows = []
    for family, family_frame in merged.groupby("family"):
        for threshold_name, (entry, _) in THRESHOLDS.items():
            selected = family_frame.loc[family_frame["score"] >= entry]
            for horizon in ("4h", "1d", "5d", "10d"):
                values = selected[f"{horizon}_raw_return"].dropna()
                rows.append(
                    {
                        "family": family,
                        "threshold": threshold_name,
                        "future_horizon": horizon,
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

    def render(value):
        if pd.isna(value):
            return "NA"
        if isinstance(value, (float, np.floating)):
            return f"{float(value):.4f}"
        return str(value).replace("|", "\\|")

    header = "| " + " | ".join(subset.columns) + " |"
    separator = "| " + " | ".join("---" for _ in subset.columns) + " |"
    rows = [
        "| " + " | ".join(render(value) for value in row) + " |"
        for row in subset.itertuples(index=False, name=None)
    ]
    return "\n".join([header, separator, *rows])


def write_report(
    path: Path,
    mode: str,
    distributions: pd.DataFrame,
    performance: pd.DataFrame,
    old_performance: pd.DataFrame,
    score_ic: pd.DataFrame,
    conditional: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    ticker_count: int,
    runtime_seconds: float,
) -> None:
    raw_distribution = distributions.loc[
        distributions["score_type"].eq("raw_composite_score")
    ]
    calibrated_distribution = distributions.loc[
        distributions["score_type"].eq("cross_sectional_percentile")
    ]
    primary = performance.loc[
        performance["threshold"].isin(["base_70_50", "always_long"])
    ].sort_values(["threshold", "family"])
    old_primary = old_performance.loc[
        old_performance["threshold"].isin(["base_65_55", "always_long"]),
        ["family", "threshold", "average_exposure", "trade_count", "total_return_net"],
    ].rename(
        columns={
            "threshold": "old_threshold",
            "average_exposure": "old_average_exposure",
            "trade_count": "old_trade_count",
            "total_return_net": "old_total_return_net",
        }
    )
    new_primary = performance.loc[
        performance["threshold"].isin(["base_70_50", "always_long"]),
        ["family", "threshold", "average_exposure", "trade_count", "total_return_net"],
    ].rename(
        columns={
            "threshold": "new_threshold",
            "average_exposure": "new_average_exposure",
            "trade_count": "new_trade_count",
            "total_return_net": "new_total_return_net",
        }
    )
    comparison = old_primary.merge(new_primary, on="family", how="outer")
    primary_ic = score_ic.loc[
        score_ic["method"].eq("spearman")
        & score_ic["target"].isin(
            [
                "4h_raw_return",
                "1d_raw_return",
                "5d_raw_return",
                "10d_raw_return",
                "composite_target_z",
            ]
        )
    ]
    primary_conditional = conditional.loc[
        conditional["threshold"].eq("base_70_50")
    ]

    lines = [
        "# Cross-Sectional Percentile Calibration V1 报告",
        "",
        f"- 模式：`{mode}`",
        f"- 共同股票数：`{ticker_count}`",
        f"- 回测区间：`{start}` 至 `{end}`",
        f"- 运行耗时：`{runtime_seconds:.2f}` 秒",
        "- 状态：`research prototype / not probability calibrated`",
        "",
        "## 1. 为什么需要标准化",
        "",
        "原始 Ridge、LightGBM 和 Rule V2 综合分数具有不同的离散程度。相同的 65 分在三个模型中对应完全不同的极端程度，因此不能使用统一阈值，也不能直接向客户解释。",
        "",
        markdown_table(
            raw_distribution,
            ["family", "count", "mean", "std", "p05", "p25", "median", "p75", "p95", "p99", "max"],
        ),
        "",
        "## 2. 校准方法",
        "",
        "在每个 `family x decision_time` 内，对当前资产池的 raw composite score 做升序平均排名：",
        "",
        "`percentile_score = 100 * (rank - 1) / (valid_asset_count - 1)`",
        "",
        "并列值使用平均名次。计算只使用当前时点已经生成的 OOS 分数，不读取未来收益。最弱股票接近 0，最强股票接近 100，50 表示当前资产池中位数。",
        "",
        "这个结果是相对强度百分位，不是上涨概率。`80` 的准确含义是该股票的预测强度高于当前资产池约 80% 的股票，而不是未来上涨概率为 80%。",
        "",
        markdown_table(
            calibrated_distribution,
            ["family", "count", "mean", "std", "p05", "p25", "median", "p75", "p95", "max"],
        ),
        "",
        "## 3. 新策略阈值",
        "",
        "- 宽松：达到 60 买入，跌破 40 退出。",
        "- 主策略：达到 70 买入，跌破 50 退出。",
        "- 严格：达到 80 买入，跌破 60 退出。",
        "- 仍使用固定资金袖套、下一可交易 30m 开盘执行和 10bps 成本。",
        "",
        "主策略中的 70 不再是一个几乎不可能出现的原始值，而是明确表示进入预测强度前 30%。退出阈值 50 表示跌出资产池上半区。",
        "",
        "## 4. 暴露修正前后",
        "",
        markdown_table(
            comparison,
            [
                "family",
                "old_threshold",
                "old_average_exposure",
                "old_trade_count",
                "old_total_return_net",
                "new_threshold",
                "new_average_exposure",
                "new_trade_count",
                "new_total_return_net",
            ],
        ),
        "",
        "## 5. 校准后策略结果",
        "",
        markdown_table(
            primary,
            [
                "family",
                "threshold",
                "trading_days",
                "total_return_net",
                "sharpe_net",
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
        "18 个交易日仍不足以评价长期收益。这里首先检查暴露是否恢复到可解释范围，以及交易是否由明确的相对强度变化触发。",
        "",
        "## 6. 校准后 IC",
        "",
        markdown_table(
            primary_ic,
            ["family", "target", "scope", "pair_count", "group_count", "mean_ic", "median_ic", "positive_ratio"],
        ),
        "",
        "横截面百分位是单调变换，因此同一时点的横截面 Spearman 排序能力理论上不会改变；逐股票时间序列 IC 可能变化，因为分数现在表示该股票相对同期资产池的位置。",
        "",
        "## 7. 主阈值条件收益分布",
        "",
        markdown_table(
            primary_conditional,
            ["family", "future_horizon", "observations", "mean_return", "median_return", "hit_rate", "skewness", "excess_kurtosis"],
        ),
        "",
        "## 8. 必须向客户说明的限制",
        "",
        "- 百分位解决了显示尺度和统一阈值问题，但没有提升底层预测能力。",
        "- 每个时点总会存在高百分位股票，即使整个市场的绝对预期都为负。",
        "- 分数依赖资产池；更换股票池后，同一股票的分数可能变化。",
        "- 当前策略已经包含横截面含义，不能再称为纯粹的绝对择时策略。",
        "- 若客户最终需要表达绝对上涨概率，应另行开发 rolling probability calibration 或增加市场方向层。",
        "",
        "## 9. 建议的产品表述",
        "",
        "建议前端将分数命名为 `Relative Opportunity Score` 或 `Relative Bullish Strength`。例如：`82 = 当前模型认为该股票的多周期机会强度高于资产池中约 82% 的股票`。不要表述为 `82% chance of rising`。",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    started = time.perf_counter()
    repo_root = (
        args.repo_root.resolve()
        if args.repo_root
        else Path(__file__).resolve().parents[4]
    )
    source_root = (
        args.source_root.resolve()
        if args.source_root
        else repo_root
        / "artifacts/ml_aggregation/multi_horizon_timing_v1"
        / args.mode
    )
    output_root = (
        args.output_root.resolve()
        if args.output_root
        else repo_root
        / "artifacts/ml_aggregation/multi_horizon_timing_v1_percentile"
        / args.mode
    )
    output_root.mkdir(parents=True, exist_ok=True)
    print(f"Reading frozen OOS signals from {source_root}", flush=True)

    raw_scores = pd.read_csv(source_root / "composite_signals.csv.gz")
    raw_scores["decision_time"] = pd.to_datetime(
        raw_scores["decision_time"], utc=True, errors="coerce"
    )
    scores = calibrate_scores(raw_scores)
    tickers = tuple(sorted(scores["ticker"].dropna().unique()))
    data_root = repo_root / "artifacts/pattern_backtest/latest/data"
    market_4h = load_market_data(data_root, "4h", tickers)
    start, end, common_tickers = common_backtest_support(scores, market_4h, tickers)
    scores = scores.loc[
        scores["ticker"].isin(common_tickers)
        & scores["decision_time"].between(start, end)
    ].reset_index(drop=True)
    scores.to_csv(output_root / "calibrated_composite_signals.csv.gz", index=False)

    distributions = score_distribution(scores)
    distributions.to_csv(output_root / "score_distribution.csv", index=False)

    portfolio_outputs = []
    performance_rows = []
    for family in ("ridge", "lightgbm", "rule_v2"):
        family_scores = scores.loc[scores["family"].eq(family)]
        for threshold_name, (entry, exit_) in THRESHOLDS.items():
            simulation, auxiliary = simulate_strategy(
                family_scores,
                market_4h,
                common_tickers,
                start,
                end,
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
        market_4h, common_tickers, start, end, COST_RATE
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

    labels = pd.read_csv(source_root / "score_future_returns.csv.gz")
    labels["decision_time"] = pd.to_datetime(
        labels["decision_time"], utc=True, errors="coerce"
    )
    score_ic = evaluate_score_ic(scores, labels)
    score_ic.to_csv(output_root / "score_ic.csv", index=False)
    conditional = conditional_distributions(scores, labels)
    conditional.to_csv(output_root / "conditional_distributions.csv", index=False)
    old_performance = pd.read_csv(source_root / "performance_metrics.csv")

    runtime_seconds = time.perf_counter() - started
    manifest = {
        "version": "cross-sectional-percentile-calibration-v1",
        "completed_at_utc": utc_now(),
        "runtime_seconds": runtime_seconds,
        "mode": args.mode,
        "source_root": source_root,
        "output_root": output_root,
        "calibration": {
            "method": "cross_sectional_percentile",
            "group_keys": ["family", "decision_time"],
            "tie_method": "average",
            "formula": "100 * (rank - 1) / (valid_asset_count - 1)",
            "semantics": "relative strength, not probability",
        },
        "thresholds": THRESHOLDS,
        "cost_rate": COST_RATE,
        "common_tickers": len(common_tickers),
        "common_start": start,
        "common_end": end,
    }
    (output_root / "run_manifest.json").write_text(
        json.dumps(json_ready(manifest), indent=2, sort_keys=True), encoding="utf-8"
    )

    report_path = output_root / "cross_sectional_percentile_calibration_v1_report_zh.md"
    write_report(
        report_path,
        args.mode,
        distributions,
        performance,
        old_performance,
        score_ic,
        conditional,
        start,
        end,
        len(common_tickers),
        runtime_seconds,
    )
    if args.mode == "full":
        docs_report = (
            repo_root
            / "CS50_6/Safeguard/docs/pattern_detection_v2/reports/cross_sectional_percentile_calibration_v1_report_zh.md"
        )
        write_report(
            docs_report,
            args.mode,
            distributions,
            performance,
            old_performance,
            score_ic,
            conditional,
            start,
            end,
            len(common_tickers),
            runtime_seconds,
        )

    print("\nCalibrated strategy performance:", flush=True)
    print(
        performance[
            [
                "family",
                "threshold",
                "trading_days",
                "total_return_net",
                "sharpe_net",
                "max_drawdown_net",
                "average_exposure",
                "trade_count",
            ]
        ].to_string(index=False),
        flush=True,
    )
    print(f"Report: {report_path}", flush=True)
    print(f"Completed in {runtime_seconds:.2f} seconds", flush=True)


if __name__ == "__main__":
    main()
