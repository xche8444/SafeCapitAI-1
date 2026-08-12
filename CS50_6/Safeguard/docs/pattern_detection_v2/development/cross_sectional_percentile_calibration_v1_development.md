# Cross-Sectional Percentile Calibration V1 Development Record

## Scope

This batch adds a post-model score standardization and reruns the simulated strategy with thresholds that have clear percentile semantics. It does not retrain aggregation models, rerun pattern detection, or change production/frontend code.

## Completed design

- Preserved the original multi-horizon raw score.
- Added same-time, same-family cross-sectional average-rank percentiles.
- Added explicit calibration method and universe-size metadata.
- Replaced raw thresholds `60/50`, `65/55`, and `70/60` with percentile thresholds `60/40`, `70/50`, and `80/60`.
- Recomputed strategy returns, costs, exposure, turnover, IC, and conditional future-return distributions.
- Kept the original uncalibrated artifacts for direct comparison.
- Added a client-facing explanation that distinguishes relative strength from probability.

## Runner

`CS50_6/Safeguard/research/ml_aggregation/run_cross_sectional_percentile_calibration_v1.py`

```powershell
.\.venv\Scripts\python.exe CS50_6\Safeguard\research\ml_aggregation\run_cross_sectional_percentile_calibration_v1.py --mode smoke

.\.venv\Scripts\python.exe CS50_6\Safeguard\research\ml_aggregation\run_cross_sectional_percentile_calibration_v1.py --mode full
```

## Output

Artifacts are written to `artifacts/ml_aggregation/multi_horizon_timing_v1_percentile/{mode}` so the original uncalibrated experiment remains unchanged.
