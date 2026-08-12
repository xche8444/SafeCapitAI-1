# Batch 26: Weekly Protocol Model Scope

The rolling backtest runner now supports an explicit target-label allowlist. This
prevents the frozen reliability protocol from silently expanding robustness models
to target combinations that were not pre-registered.

For `weekly-lgbm-reliability-v1.0`:

- `lightgbm_shallow` is fitted to future 1d, 5d, and 10d targets.
- `lightgbm_balanced` is fitted only to future 5d.
- `lightgbm_interaction` is fitted only to future 5d.

The future-5d shallow result remains the sole primary hypothesis. Every other output
is labelled diagnostic or robustness evidence.
