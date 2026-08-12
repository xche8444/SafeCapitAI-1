# Pattern and Factor Attribution V1 Report

Protocol: `pattern-attribution-v1.0`

## 1. Frozen experiment

- OOS decisions: `2`.
- OOS period: `2026-07-17` to `2026-07-24`.
- Tickers: `157`.
- Full feature count: `553`.
- Pattern groups: `41`.
- Rolling selection: top `12` using a `13`-decision history.
- Shared AOI, lifecycle, family and global context is retained in all three models.
- Transaction cost remains 10 bps times drift-aware double-sided turnover.

## 2. Customer priority list

`bullish_engulfing`, `bearish_engulfing`, `doji`, `head_and_shoulders`, `inverse_head_and_shoulders`, `shooting_star`, `evening_star`, `double_top`, `double_bottom`

## 3. Portfolio comparison

| Model | Strategy | Net total | CAGR | Sharpe | Max drawdown | Avg turnover |
|---|---|---:|---:|---:|---:|---:|
| all_patterns | long_only | 2.40% | 81.69% | 3.633 | -0.46% | 1.105 |
| all_patterns | long_short | -2.58% | -48.27% | -2.435 | -3.87% | 1.204 |
| client_priority_9 | long_only | 2.65% | 93.31% | 3.355 | -0.66% | 1.110 |
| client_priority_9 | long_short | -1.67% | -34.56% | -1.405 | -3.64% | 1.107 |
| ridge_alpha_1 | long_only | 1.48% | 44.74% | 1.998 | -1.14% | 1.206 |
| ridge_alpha_1 | long_short | -2.09% | -41.23% | -3.645 | -2.47% | 1.214 |
| rolling_selected_12 | long_only | 1.24% | 36.25% | 2.677 | -0.54% | 1.106 |
| rolling_selected_12 | long_short | -2.32% | -44.70% | -3.045 | -3.05% | 1.204 |

## 4. Predictive diagnostics

| Model | Metric | Mean | HAC t-stat | Bootstrap 95% CI |
|---|---|---:|---:|---:|
| all_patterns | spearman_ic | -0.0346 | -0.692 | [-0.0346, -0.0346] |
| all_patterns | top10_excess | 0.0027 | 0.360 | [0.0027, 0.0027] |
| all_patterns | top10_bottom10_spread | -0.0229 | -1.399 | [-0.0229, -0.0229] |
| client_priority_9 | spearman_ic | -0.0396 | -0.843 | [-0.0396, -0.0396] |
| client_priority_9 | top10_excess | 0.0040 | 0.469 | [0.0040, 0.0040] |
| client_priority_9 | top10_bottom10_spread | -0.0137 | -0.765 | [-0.0137, -0.0137] |
| ridge_alpha_1 | spearman_ic | -0.1185 | -2.712 | [-0.1185, -0.1185] |
| ridge_alpha_1 | top10_excess | -0.0017 | -0.207 | [-0.0017, -0.0017] |
| ridge_alpha_1 | top10_bottom10_spread | -0.0183 | -2.059 | [-0.0183, -0.0183] |
| rolling_selected_12 | spearman_ic | -0.0323 | -0.696 | [-0.0323, -0.0323] |
| rolling_selected_12 | top10_excess | -0.0031 | -0.525 | [-0.0031, -0.0031] |
| rolling_selected_12 | top10_bottom10_spread | -0.0206 | -1.736 | [-0.0206, -0.0206] |

## 5. Pattern attribution

| Pattern | Gain share | SHAP share | Permutation IC drop | Prevalence | Rolling selected | Client priority |
|---|---:|---:|---:|---:|---:|---:|
| bullish_rejection_candle | 8.93% | 8.75% | 0.0295 | 99.04% | 100.00% | no |
| spinning_top | 7.51% | 3.11% | 0.0176 | 100.00% | 100.00% | no |
| bearish_engulfing | 15.12% | 15.57% | 0.0148 | 84.08% | 100.00% | yes |
| bullish_flag | 1.07% | 3.40% | 0.0112 | 10.51% | 0.00% | no |
| hammer | 2.45% | 4.80% | 0.0070 | 82.48% | 0.00% | no |
| triple_top | 1.62% | 3.03% | 0.0065 | 9.87% | 0.00% | no |
| bearish_harami | 3.43% | 3.40% | 0.0061 | 73.89% | 100.00% | no |
| bearish_rejection_candle | 6.53% | 2.80% | 0.0020 | 96.50% | 100.00% | no |
| diamond_bottom | 0.09% | 0.10% | 0.0006 | 39.17% | 0.00% | no |
| bullish_engulfing | 1.80% | 1.58% | 0.0006 | 83.12% | 0.00% | yes |
| ascending_triangle | 0.00% | 0.00% | 0.0000 | 4.78% | 0.00% | no |
| bat | 0.00% | 0.00% | 0.0000 | 3.82% | 0.00% | no |
| bearish_flag | 0.00% | 0.00% | 0.0000 | 9.55% | 0.00% | no |
| bearish_pennant | 0.00% | 0.00% | 0.0000 | 1.27% | 0.00% | no |
| bullish_pennant | 0.00% | 0.00% | 0.0000 | 0.00% | 0.00% | no |

## 6. Classic factor exposure of all-pattern LightGBM

| Factor | Mean Spearman exposure | Mean absolute exposure | HAC t-stat | Bootstrap 95% CI |
|---|---:|---:|---:|---:|
| momentum_120d | 0.3454 | 0.3454 | 102.621 | [0.3454, 0.3454] |
| momentum_60d | 0.2657 | 0.2657 | 95.800 | [0.2657, 0.2657] |
| distance_252d_high | 0.1684 | 0.1684 | 12.376 | [0.1684, 0.1684] |
| market_beta_60d | 0.1599 | 0.1599 | 503.251 | [0.1599, 0.1599] |
| volatility_60d | 0.0739 | 0.0739 | 6.425 | [0.0739, 0.0739] |
| relative_momentum_20d | -0.0693 | 0.0693 | -8.581 | [-0.0693, -0.0693] |
| momentum_20d | -0.0693 | 0.0693 | -8.581 | [-0.0693, -0.0693] |
| drawdown_60d | 0.0382 | 0.0382 | 4.175 | [0.0382, 0.0382] |
| volatility_20d | 0.0307 | 0.0656 | 1.478 | [0.0307, 0.0307] |
| reversal_5d | -0.0218 | 0.1108 | -0.623 | [-0.0218, -0.0218] |
| volume_surprise_20d | -0.0110 | 0.1048 | -0.331 | [-0.0110, -0.0110] |

## 7. Signal correlations

| Left | Right | Mean Spearman | Bootstrap 95% CI |
|---|---|---:|---:|
| all_patterns | client_priority_9 | 0.8640 | [0.8640, 0.8640] |
| all_patterns | ridge_alpha_1 | 0.5221 | [0.5221, 0.5221] |
| all_patterns | rolling_selected_12 | 0.9400 | [0.9400, 0.9400] |
| client_priority_9 | ridge_alpha_1 | 0.4523 | [0.4523, 0.4523] |
| client_priority_9 | rolling_selected_12 | 0.9227 | [0.9227, 0.9227] |
| ridge_alpha_1 | rolling_selected_12 | 0.4823 | [0.4823, 0.4823] |

## 8. Interpretation boundary

This experiment evaluates named pattern identity blocks conditional on the same shared AOI, lifecycle, family and global context. It does not claim that unselected detectors were physically removed from candidate generation.

The rolling-selected model is point-in-time: every selector and final model uses only labels mature before its prediction decision. Full-sample attribution may be used for interpretation, but not for retroactive OOS selection.

A pattern should be considered removable only when low gain, low OOS SHAP, non-positive group permutation contribution and low rolling selection frequency agree across years. A single importance ranking is insufficient.
