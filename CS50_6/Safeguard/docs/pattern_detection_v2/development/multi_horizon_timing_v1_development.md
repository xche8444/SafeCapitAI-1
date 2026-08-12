# Multi-Horizon Timing V1 Development Record

## Scope

This batch adds an isolated research implementation for a customer-style, always-available multi-horizon timing signal. No production backend, API, frontend, or deployed signal selector is changed.

## Implemented

- Reused the complete cached PatternSignalCandidateV2 feature schema instead of rerunning 36 pattern detectors.
- Reused the expanded 2017-2026 weekly candidate feature panel for 5d and 10d model training.
- Added point-in-time volatility-adjusted targets for 4h, 1d, 5d, and 10d.
- Added shared rolling Ridge and shallow LightGBM aggregation models with strict target-maturity filtering.
- Added a fixed-weight four-horizon score with explicit freshness gates.
- Added an equivalent four-horizon V2 analytical rule baseline.
- Added an event-driven long/cash simulator with next-bar execution, hysteresis, fixed capital sleeves, and 10bps costs.
- Added time-series IC, diagnostic cross-sectional IC, conditional return distributions, skewness, kurtosis, VaR, CVaR, exposure, turnover, and portfolio metrics.
- Added machine-readable artifacts and an automatically generated Chinese Markdown report.

## Main runner

`CS50_6/Safeguard/research/ml_aggregation/run_multi_horizon_timing_v1.py`

Smoke run:

```powershell
.\.venv\Scripts\python.exe CS50_6\Safeguard\research\ml_aggregation\run_multi_horizon_timing_v1.py --mode smoke
```

Full run:

```powershell
.\.venv\Scripts\python.exe CS50_6\Safeguard\research\ml_aggregation\run_multi_horizon_timing_v1.py --mode full
```

## Artifact contract

The runner writes under `artifacts/ml_aggregation/multi_horizon_timing_v1/{mode}`:

- `component_*_predictions.csv.gz`
- `component_predictions.csv.gz`
- `composite_signals.csv.gz`
- `portfolio_timeseries.csv.gz`
- `performance_metrics.csv`
- `component_ic.csv`
- `score_ic.csv`
- `conditional_distributions.csv`
- `score_distribution.csv`
- `prediction_support.csv`
- `score_future_returns.csv.gz`
- `run_manifest.json`
- `multi_horizon_timing_v1_report_zh.md`

## Known constraint

The 4h yfinance cache has only about 60 trading days. It determines the final common strategy interval even though the weekly feature history is much longer. The generated report must therefore lead with sample length and IC rather than annualized performance.
