"""Write the Chinese Pattern Attribution V1 research report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def _percent(value: float) -> str:
    return f"{100.0 * float(value):.2f}%"


def _number(value: float) -> str:
    return f"{float(value):.4f}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-manifest", required=True)
    parser.add_argument("--evaluation-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    run = json.loads(Path(args.run_manifest).read_text(encoding="utf-8"))
    root = Path(args.evaluation_root)
    evaluation = json.loads((root / "evaluation_manifest.json").read_text(encoding="utf-8"))
    portfolios = pd.read_csv(root / "portfolio_summary.csv")
    inference = pd.read_csv(root / "inference_summary.csv")
    attribution = pd.read_csv(root / "pattern_attribution_summary.csv")
    exposures = pd.read_csv(root / "factor_exposure_summary.csv")
    correlations = pd.read_csv(root / "signal_correlation_summary.csv")

    lines = [
        "# Pattern and Factor Attribution V1 Report",
        "",
        f"Protocol: `{run['protocol_id']}`",
        "",
        "## 1. Frozen experiment",
        "",
        f"- OOS decisions: `{evaluation['decisions']}`.",
        f"- OOS period: `{evaluation['decision_start'][:10]}` to `{evaluation['decision_end'][:10]}`.",
        f"- Tickers: `{evaluation['tickers']}`.",
        f"- Full feature count: `{run['feature_count_all']}`.",
        f"- Pattern groups: `{run['pattern_group_count']}`.",
        f"- Rolling selection: top `{run['rolling_pattern_count']}` using a `{run['stability_lookback']}`-decision history.",
        "- Shared AOI, lifecycle, family and global context is retained in all three models.",
        "- Transaction cost remains 10 bps times drift-aware double-sided turnover.",
        "",
        "## 2. Customer priority list",
        "",
        ", ".join(f"`{name}`" for name in run["client_priority_patterns"]),
        "",
        "## 3. Portfolio comparison",
        "",
        "| Model | Strategy | Net total | CAGR | Sharpe | Max drawdown | Avg turnover |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    selected_portfolios = portfolios.loc[portfolios["model"].isin(evaluation["models"])]
    for row in selected_portfolios.itertuples(index=False):
        lines.append(
            f"| {row.model} | {row.strategy} | {_percent(row.net_total_return)} | "
            f"{_percent(row.cagr)} | {row.sharpe:.3f} | {_percent(row.max_drawdown)} | "
            f"{row.average_turnover:.3f} |"
        )

    lines.extend([
        "",
        "## 4. Predictive diagnostics",
        "",
        "| Model | Metric | Mean | HAC t-stat | Bootstrap 95% CI |",
        "|---|---|---:|---:|---:|",
    ])
    diagnostics = inference.loc[
        inference["model"].isin(evaluation["models"])
        & inference["metric"].isin(["spearman_ic", "top10_excess", "top10_bottom10_spread"])
    ]
    for row in diagnostics.itertuples(index=False):
        lines.append(
            f"| {row.model} | {row.metric} | {_number(row.mean)} | {row.hac_t_stat:.3f} | "
            f"[{_number(row.bootstrap_95_lower)}, {_number(row.bootstrap_95_upper)}] |"
        )

    top_patterns = attribution.sort_values(
        ["mean_permutation_ic_drop", "mean_shap_share", "mean_gain_share"], ascending=False
    ).head(15)
    lines.extend([
        "",
        "## 5. Pattern attribution",
        "",
        "| Pattern | Gain share | SHAP share | Permutation IC drop | Prevalence | Rolling selected | Client priority |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for row in top_patterns.itertuples(index=False):
        lines.append(
            f"| {row.pattern} | {_percent(row.mean_gain_share)} | {_percent(row.mean_shap_share)} | "
            f"{_number(row.mean_permutation_ic_drop)} | {_percent(row.mean_prevalence)} | "
            f"{_percent(row.rolling_selection_frequency)} | {'yes' if row.client_priority else 'no'} |"
        )

    all_exposure = exposures.loc[exposures["model"] == "all_patterns"].copy()
    all_exposure["absolute"] = all_exposure["mean_spearman_exposure"].abs()
    all_exposure = all_exposure.sort_values("absolute", ascending=False)
    lines.extend([
        "",
        "## 6. Classic factor exposure of all-pattern LightGBM",
        "",
        "| Factor | Mean Spearman exposure | Mean absolute exposure | HAC t-stat | Bootstrap 95% CI |",
        "|---|---:|---:|---:|---:|",
    ])
    for row in all_exposure.itertuples(index=False):
        lines.append(
            f"| {row.factor} | {_number(row.mean_spearman_exposure)} | "
            f"{_number(row.mean_absolute_exposure)} | {row.hac_t_stat:.3f} | "
            f"[{_number(row.bootstrap_95_lower)}, {_number(row.bootstrap_95_upper)}] |"
        )

    lines.extend([
        "",
        "## 7. Signal correlations",
        "",
        "| Left | Right | Mean Spearman | Bootstrap 95% CI |",
        "|---|---|---:|---:|",
    ])
    for row in correlations.itertuples(index=False):
        lines.append(
            f"| {row.left_model} | {row.right_model} | {_number(row.mean_spearman_correlation)} | "
            f"[{_number(row.bootstrap_95_lower)}, {_number(row.bootstrap_95_upper)}] |"
        )

    lines.extend([
        "",
        "## 8. Interpretation boundary",
        "",
        "This experiment evaluates named pattern identity blocks conditional on the same shared AOI, lifecycle, family and global context. It does not claim that unselected detectors were physically removed from candidate generation.",
        "",
        "The rolling-selected model is point-in-time: every selector and final model uses only labels mature before its prediction decision. Full-sample attribution may be used for interpretation, but not for retroactive OOS selection.",
        "",
        "A pattern should be considered removable only when low gain, low OOS SHAP, non-positive group permutation contribution and low rolling selection frequency agree across years. A single importance ranking is insufficient.",
        "",
    ])
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
