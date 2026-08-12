# Pattern and Factor Attribution V1 Protocol

Status: frozen before running the experiment.

## Objective

Determine which named pattern groups contribute stable incremental information to the frozen weekly LightGBM aggregation engine, then compare a complete pattern model, the customer's priority list and a point-in-time rolling selector without changing the detector, target, portfolio construction or transaction-cost assumptions.

## Existing baseline

- Universe: the 2018-08-17 frozen Nasdaq-100 and S&P 100 union after the documented free-data audit.
- Eligible securities: 158.
- Target: future five-session cross-sectional excess return.
- Training: 104 rolling decisions, minimum 52 mature decisions, retrain every decision.
- Model: the previously frozen `lightgbm_shallow` specification.
- Trading: Friday close signal, next-session open execution, Top 10 and Bottom 10, drift-aware double-sided turnover, 10 bps.
- Feature schema: 553 numeric features, including 41 named pattern groups with 11 features per group.

## Customer-priority definition

The list is taken from pages 30-31 of `technical analysis.pdf` and is not selected from backtest results:

1. Bullish Engulfing
2. Bearish Engulfing
3. Doji
4. Head and Shoulders
5. Inverse Head and Shoulders
6. Shooting Star
7. Evening Star
8. Double Top
9. Double Bottom

## Three LightGBM experiments

### `all_patterns`

The existing 553-feature production-research baseline. Its predictions are reused from the frozen weekly reliability experiment to avoid numerical drift.

### `client_priority_9`

Retains the nine customer-priority `pattern__*` identity blocks. Named blocks for the other 32 patterns are hidden. Shared AOI, lifecycle, family and global summary features remain available.

### `rolling_selected_12`

At each decision:

1. Fit a selector LightGBM using only labels available before that decision.
2. Aggregate selector gain by the 41 named pattern groups.
3. Use the current and previous 12 point-in-time selector records.
4. Rank groups by median normalized gain adjusted by non-zero-use frequency.
5. Retain the top 12 named pattern blocks.
6. Retrain the final frozen LightGBM using the selected identity blocks plus the same shared context.

The selection count of 12 and stability lookback of 13 are frozen before results are observed. They are not tuned on this experiment.

## Attribution outputs

For every OOS decision and pattern group:

- LightGBM gain and split count.
- OOS mean absolute TreeSHAP contribution.
- Cross-sectional group permutation IC drop with five deterministic repetitions.
- Pattern prevalence and mean candidate count.
- Rolling-selection state and customer-priority state.

Feature-level attribution is also retained. Representative full tree structures are saved every 13 decisions plus the first and final fit; saving all 415 complete boosters would add storage without improving the primary stability analysis.

## Classic-factor exposure diagnostics

Classic factors are diagnostics only in V1 and are not aggregation inputs:

- 5-day reversal.
- 20-, 60- and 120-day momentum.
- 20-day momentum relative to SPY.
- 20- and 60-day realized volatility.
- 60-day beta to SPY.
- 60-day drawdown.
- Distance from the 252-day high.
- 20-day volume surprise.

All factors use data available at or before the signal decision. Exposure is the weekly cross-sectional Spearman correlation between the model score and each factor.

## Decision rules

No pattern is removed from the production detector based on one importance table. A removal candidate must show, across time:

- Low or unstable gain share.
- Low OOS SHAP share.
- Non-positive group permutation IC contribution.
- Low rolling-selection frequency.
- No material deterioration when hidden in the controlled strategy comparison.

## Interpretation boundary

This is a pattern identity-block experiment, not physical detector ablation. Shared aggregate context can still summarize the full candidate population without exposing every pattern name. A second-stage candidate-level ablation can rebuild filtered snapshots from the existing cache after V1 identifies a small set of defensible hypotheses; detector execution is still unnecessary.
