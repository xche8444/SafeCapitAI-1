# Pattern and Factor Attribution V1 Development Record

## Scope completed

- Verified the customer-priority list directly against pages 30-31 of `technical analysis.pdf`.
- Confirmed that the frozen feature schema contains 41 pattern groups, not 36, with 11 identity features per pattern and 553 total model features.
- Added a point-in-time rolling attribution runner that reuses cached features, targets and prior baseline signals.
- Added gain, split, OOS TreeSHAP, group permutation, prevalence and rolling-selection outputs.
- Added representative LightGBM tree snapshots every 13 decisions.
- Added three frozen LightGBM configurations: `all_patterns`, `client_priority_9` and `rolling_selected_12`.
- Preserved `ridge_alpha_1` as a reference signal without introducing additional linear hyperparameter searches.
- Added classic-factor exposure diagnostics for momentum, reversal, volatility, beta, drawdown, distance from high and volume surprise.
- Added paired portfolio, IC, turnover, annual stability and signal-correlation evaluation outputs.
- Added a report generator and a pre-run frozen protocol.

## Files added

- `research/ml_aggregation/run_pattern_attribution_v1.py`
- `research/ml_aggregation/evaluate_pattern_attribution_v1.py`
- `research/ml_aggregation/write_pattern_attribution_v1_report.py`
- `docs/pattern_detection_v2/specs/pattern_attribution_v1_protocol.md`
- `docs/pattern_detection_v2/development/pattern_attribution_v1_development.md`

## Existing components deliberately unchanged

- Pattern detectors and their parameters.
- Candidate lifecycle rules.
- Pattern-AOI matcher.
- Candidate snapshots.
- Feature Builder implementation.
- Future-five-session target.
- Frozen LightGBM hyperparameters.
- Weekly portfolio and 10 bps cost assumptions.
- Previous reliability experiment artifacts.

## Important semantic choice

V1 hides named `pattern__*` identity blocks while retaining shared AOI, lifecycle, family and global context. This gives a controlled and computationally practical first test of whether particular pattern identities add information to the aggregation engine.

It is not yet a claim that excluded detectors have no influence anywhere in the feature row. Candidate-level ablation is intentionally deferred until V1 narrows the hypotheses, at which point cached snapshots can be filtered and re-aggregated without rerunning pattern detection.

## Execution status

Implementation is complete. Full experiment execution is a separate resource-intensive step and should write only to a new `artifacts/ml_aggregation/pattern_attribution_v1` directory.
