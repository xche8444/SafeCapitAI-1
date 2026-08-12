# Batch 27: Weekly Reliability Core Evaluation

This batch implements the frozen primary comparison layer for
`weekly-lgbm-reliability-v1.0`.

It builds one paired stock-decision panel shared by:

- LightGBM Shallow, Balanced, and Interaction future-5d signals.
- V2 Analytical and V2 Actionable rule signals.
- Twenty-day cross-sectional momentum.

Primary portfolios always hold a fixed top 10 or top/bottom 10. The existing score
gate is not used. Returns use next-open execution, drift-aware double-sided turnover,
and 10 bps cost.

The core output includes full-ranking IC, tail spreads, realized top-tail hit rates,
decile returns, portfolio metrics, rolling and yearly metrics, LightGBM-momentum
score/holding overlap, Newey-West lag-4 inference, and 13-week moving-block bootstrap
confidence intervals with 10,000 repetitions.

SPY, QQQ, and the weekly rebalanced equal-weight eligible universe are included as
reference returns. Exposure residualization, concentration stress, and regime
attribution remain a separate diagnostic batch so they cannot alter the primary
paired sample.
