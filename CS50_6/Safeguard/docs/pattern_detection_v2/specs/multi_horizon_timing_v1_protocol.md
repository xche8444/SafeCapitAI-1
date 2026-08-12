# Multi-Horizon Timing V1 Protocol

## 1. Research question

Construct one absolute, customer-facing timing score from short-, medium-, and long-horizon PatternSignalCandidateV2 information, then simulate how a retail user could act on that score without imposing a fixed rebalance frequency.

This protocol is isolated from the production signal path. It does not replace the weekly cross-sectional LightGBM experiment and does not modify the frontend or API.

## 2. Frozen horizon definitions

| Component | Source feature clock | Target | Rolling train window | Minimum decisions | Retrain interval | Weight |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 4h | 30m / every 8 bars | Future 8 x 30m bars | 48 decisions | 30 | 8 decisions | 1/6 |
| 1d | 1h / session close | Future 7 x 1h bars | 126 decisions | 80 | 5 decisions | 1/6 |
| 5d | Daily / week close | Future 5 sessions | 156 decisions | 104 | 4 decisions | 1/3 |
| 10d | Daily / week close | Future 10 sessions | 260 decisions | 156 | 4 decisions | 1/3 |

Each model predicts an absolute future return divided by ex-ante realized volatility for the same holding horizon. The normalized target is clipped to `[-5, 5]`.

## 3. Point-in-time controls

- Every prediction is out of sample.
- A training row is eligible only when `target_end_time < current_decision_time`.
- Volatility uses bars available no later than the decision time.
- Models are pooled across tickers but ticker identity is not a feature.
- Ridge and shallow LightGBM are trained independently. There is no learned second-stage ensemble.
- Pattern detection and AOI matching are not recomputed; cached candidate feature panels are reused.

## 4. Composite score

For component `h`, define `e_h = tanh(predicted_z_h)`.

`score = 50 + 50 * (1/6*e_4h + 1/6*e_1d + 1/3*e_5d + 1/3*e_10d)`

The score exists only when all four component predictions exist and are fresh. Maximum calendar staleness is 4 days for 4h/1d and 14 days for 5d/10d.

The existing V2 analytical rule score is aggregated with the same weights as a frozen rule-based baseline. Its weekly score supplies both the 5d and 10d components because the old rule engine has no separate 10d target.

## 5. Simulated user strategy

- One fixed equal-capital sleeve per ticker.
- Long/cash only; no cross-sectional ranking and no redistribution from inactive sleeves.
- Primary hysteresis: enter at score `>= 65`, exit below `55`.
- Sensitivity: `60/50` and `70/60`.
- Execute at the next available 30m bar open.
- Charge 10bps on every absolute position change; entries and exits both count toward two-sided turnover.
- Compare Ridge composite, LightGBM composite, V2 rule composite, and fixed-sleeve equal-weight buy-and-hold.

## 6. Evaluation

Primary signal evaluation is per-ticker time-series IC against future 4h, 1d, 5d, and 10d returns. Cross-sectional IC is diagnostic only.

Report:

- Spearman and Pearson IC mean, median, positive ratio, and group count.
- Component-level and final-composite IC.
- Net/gross return, drawdown, daily Sharpe and Sortino.
- Exposure, trade count, two-sided turnover, and modeled costs.
- Daily skewness, excess kurtosis, 5% VaR, and 5% CVaR.
- Conditional future-return distribution above each entry threshold.

## 7. Interpretation boundary

The common strategy interval is bounded by the short 4h free-data cache. Long weekly history improves training of 5d/10d models but cannot lengthen a four-component strategy test. Results are prototype evidence only and must not be treated as production validation.
