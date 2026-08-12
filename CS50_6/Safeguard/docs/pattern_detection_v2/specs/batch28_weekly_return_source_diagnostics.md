# Batch 28: Weekly Return-Source Diagnostics

This batch preserves the paired core sample and adds diagnostics required by
`weekly-lgbm-reliability-v1.0`.

The LightGBM residual score removes contemporaneous cross-sectional relationships
with 20-day momentum, 60-day momentum, 20-day realized volatility, and rolling
60-day SPY beta. Point-in-time sector history is unavailable and is explicitly
reported rather than approximated with current sectors.

Additional outputs include paired LightGBM-minus-baseline HAC/bootstrap tests,
random-rate-adjusted top-tail hit tests, score-gated portfolio diagnostics, ticker
P&L concentration, removal of the ex-post top 1/3/5 contributors as a non-tradable
stress test, SPY decision-time regimes, and SPY/QQQ alpha-beta regressions.

These diagnostics cannot replace or redefine the frozen primary LightGBM Shallow
future-5d hypothesis.
