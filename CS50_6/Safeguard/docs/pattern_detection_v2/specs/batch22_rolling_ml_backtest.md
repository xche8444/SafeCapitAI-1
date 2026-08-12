# Batch 22: Rolling ML Aggregation Backtest

## Objective

Replace only the rule-based aggregation layer with point-in-time fitted models.
Pattern detection, AOI evidence, matching, and candidate construction remain frozen.

## Target grid

Targets use the first permitted open after the decision and a later bar open:

- 4h decisions: future 4h, 1 trading day, and 2 trading days.
- Daily decisions: future 4h, 1 trading day, and 2 trading days.
- Weekly decisions: future 1 day, 5 days, and 10 days.

The default target is cross-sectional excess return. Absolute-return and rank
targets are explicit experiment options.

## Leakage controls

- A label enters training only when its target end is strictly earlier than the
  prediction decision.
- Target clipping quantiles are fitted independently inside each rolling window.
- Feature imputation and scaling are fitted inside each estimator pipeline.
- Fixed model variants are registered before the evaluation run.
- Evaluation decisions are the final decisions and never enter their own training.

## Evaluation separation

Predictive IC uses the future-return interval belonging to each model target.
Portfolio evaluation always uses the unchanged rebalance-horizon return. This
prevents a 10-day target from being misreported as a weekly realizable return.

## Rolling defaults

- 4h: 40 training decisions, minimum 20.
- Daily: 126 training decisions, minimum 60.
- Weekly: 104 training decisions, minimum 52.
- Evaluation: final 60 decisions for every horizon.

The candidate snapshot panel must therefore contain pre-evaluation history in
addition to the final 60 evaluation decisions.

## Models

The fixed grid contains Ridge, Elastic Net, and LightGBM variants. Linear models
remain mandatory baselines even when LightGBM is the expected production choice.

## Cache audit correction

Snapshot recovery now counts candidates and detector/candidate errors stored in
reused snapshots. A resumed manifest no longer reports historical detector errors
as zero merely because no new detector call was made during recovery.
