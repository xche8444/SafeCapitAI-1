# Weekly Frozen-2018 Reliability Protocol v1

Protocol ID: `weekly-frozen-2018-v1.0`

## 1. Research question

Does the frozen Pattern-AOI-Candidate feature set contain reliable future-one-week stock-selection information when the opportunity set is chosen using only index membership known at the start of the backtest?

## 2. Frozen source universe

```text
U0 = Nasdaq-100 constituents at 2018-08-17
   union S&P 100/OEX constituents at 2018-08-17
```

- NDX immutable revision anchor: `852699124`.
- OEX immutable revision anchor: `852593046`.
- NDX securities: 103.
- OEX securities: 102.
- Overlap: 28.
- Deduplicated source securities: 177.
- The source cohort is never replenished with securities added after 2018-08-17.
- Securities may naturally leave the tradable panel after a terminal corporate action.
- Missing histories and complex successor relationships must be reported, never silently dropped.

## 3. Data qualification

- Daily OHLCV begins no later than the detector warm-up required at the snapshot date.
- At least 252 valid daily bars must exist no later than 2018-08-17.
- The security must have traded within seven calendar days of the snapshot close.
- Existing Yahoo-adjusted files are reused without modification.
- New Yahoo files use dividend/split-adjusted OHLC and raw volume.
- Simple ticker changes and defensible single-security lineage mappings are permitted and documented.
- Cash acquisitions, duplicate merger legs, and multi-company separations are excluded when the original series cannot be recovered.
- Every exclusion remains in `excluded_universe.csv` and the participant inventory.

## 4. Timing and target

- Signal time: final regular-session close of each week.
- Execution time: next trading-session open.
- Strategy holding/rebalance horizon: five trading sessions.
- ML target: future five-session cross-sectional excess return.
- Labels may enter a rolling fit only after their target end time is earlier than the prediction decision.

## 5. Frozen models

| Role | Model |
|---|---|
| Primary nonlinear aggregation | `lightgbm_shallow` |
| Linear aggregation baseline | `ridge_alpha_1` |
| Human-rule references | `v2_analytical`, `v2_actionable` |
| Price-only signal baseline | 20-session momentum |
| Universe baseline | Equal-weight data-qualified universe |
| Market benchmarks | QQQ and SPY buy-and-hold |

No Elastic Net, OLS, Lasso, alternative Ridge alpha, Balanced LightGBM, or Interaction LightGBM is tested in this protocol.

Ridge and LightGBM are both retrained through strict past-only rolling windows because changing the cross-section changes training observations, target demeaning, imputation, scaling, and weekly rankings. Their hyperparameters are not retuned on the Frozen-2018 results.

## 6. Rolling fit

- Maximum rolling training history: 104 weekly decisions.
- Minimum training history: 52 weekly decisions.
- Linear preprocessing: median imputation plus StandardScaler plus Ridge `alpha=1`.
- LightGBM preprocessing and parameters remain identical to the previously frozen Shallow specification.
- Candidate feature schema remains the existing 553-column schema.

## 7. Portfolio rules

- Long-only: equal-weight top 10 names.
- Long-short: 50% gross long top 10 and 50% gross short bottom 10.
- Rebalance every five trading sessions.
- Turnover: double-sided drift-aware turnover.
- Cost: 10 bps multiplied by double-sided turnover.
- No stop loss or separate risk-management overlay.

## 8. Primary evidence

- Mean weekly Spearman IC.
- Mean Top-10 excess return over the same-week universe.
- Top-10 minus bottom-10 spread.
- Decile monotonicity.
- Long-only and long-short net performance.
- HAC t-statistics with lag 4.
- Circular 13-week block-bootstrap confidence intervals with 10,000 repetitions.
- Paired LightGBM-minus-Ridge and LightGBM-minus-momentum tests.
- Calendar-year and rolling-52-week stability.

## 9. Decision rules

The frozen LightGBM signal receives strong support only if all of the following hold:

- Top-10 excess block-bootstrap 95% confidence interval is above zero.
- Paired LightGBM-minus-Ridge Top-10 excess confidence interval is above zero.
- Fixed-rank long-short performance is positive after 10 bps costs.
- Positive evidence is not isolated to one short calendar regime.

Failure does not invalidate the detector architecture. It means the current aggregation target/model does not yet establish stable weekly alpha under this frozen cohort.

## 10. Interpretation boundary

This protocol materially reduces the current-constituent survivorship bias in the prior experiment, but free price coverage prevents a claim of a fully survivorship-bias-free test. The experiment is a fixed-cohort stock-selection study, not a point-in-time weekly index-reconstitution strategy.
