# Pattern and Factor Attribution V1 Report

Protocol: `pattern-attribution-v1.0`

## 1. Frozen experiment

- OOS decisions: `415`.
- OOS period: `2018-08-17` to `2026-07-24`.
- Tickers: `158`.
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
| all_patterns | long_only | 179.58% | 13.30% | 0.654 | -39.42% | 1.182 |
| all_patterns | long_short | -18.71% | -2.48% | -0.261 | -26.23% | 1.267 |
| client_priority_9 | long_only | 96.87% | 8.57% | 0.495 | -38.02% | 1.381 |
| client_priority_9 | long_short | -29.89% | -4.22% | -0.551 | -36.02% | 1.408 |
| ridge_alpha_1 | long_only | 66.77% | 6.41% | 0.404 | -42.68% | 1.231 |
| ridge_alpha_1 | long_short | -45.15% | -7.03% | -1.040 | -47.00% | 1.213 |
| rolling_selected_12 | long_only | 153.26% | 11.95% | 0.616 | -38.19% | 1.221 |
| rolling_selected_12 | long_short | -22.85% | -3.10% | -0.356 | -29.78% | 1.300 |

## 4. Predictive diagnostics

| Model | Metric | Mean | HAC t-stat | Bootstrap 95% CI |
|---|---|---:|---:|---:|
| all_patterns | spearman_ic | -0.0010 | -0.208 | [-0.0100, 0.0083] |
| all_patterns | top10_excess | 0.0010 | 1.232 | [-0.0006, 0.0026] |
| all_patterns | top10_bottom10_spread | 0.0017 | 1.572 | [-0.0005, 0.0038] |
| client_priority_9 | spearman_ic | 0.0050 | 1.136 | [-0.0035, 0.0136] |
| client_priority_9 | top10_excess | 0.0003 | 0.386 | [-0.0011, 0.0016] |
| client_priority_9 | top10_bottom10_spread | 0.0012 | 1.271 | [-0.0008, 0.0032] |
| ridge_alpha_1 | spearman_ic | -0.0052 | -1.129 | [-0.0144, 0.0041] |
| ridge_alpha_1 | top10_excess | -0.0003 | -0.453 | [-0.0017, 0.0011] |
| ridge_alpha_1 | top10_bottom10_spread | -0.0004 | -0.408 | [-0.0022, 0.0014] |
| rolling_selected_12 | spearman_ic | 0.0001 | 0.021 | [-0.0087, 0.0091] |
| rolling_selected_12 | top10_excess | 0.0008 | 0.996 | [-0.0007, 0.0022] |
| rolling_selected_12 | top10_bottom10_spread | 0.0015 | 1.409 | [-0.0006, 0.0036] |

## 5. Pattern attribution

| Pattern | Gain share | SHAP share | Permutation IC drop | Prevalence | Rolling selected | Client priority |
|---|---:|---:|---:|---:|---:|---:|
| doji | 8.03% | 6.19% | 0.0006 | 99.73% | 95.42% | yes |
| bearish_engulfing | 5.84% | 6.51% | 0.0005 | 92.86% | 90.36% | yes |
| bullish_pennant | 0.16% | 0.15% | 0.0003 | 2.41% | 0.00% | no |
| shooting_star | 4.92% | 5.33% | 0.0003 | 92.20% | 78.31% | yes |
| inverted_hammer | 5.45% | 5.57% | 0.0002 | 86.27% | 83.86% | no |
| bullish_engulfing | 5.82% | 5.53% | 0.0002 | 82.24% | 85.54% | yes |
| evening_star | 1.83% | 1.89% | 0.0001 | 53.30% | 17.11% | yes |
| ascending_channel | 0.53% | 0.55% | 0.0001 | 16.17% | 0.48% | no |
| triple_bottom | 0.44% | 0.53% | 0.0000 | 9.31% | 2.17% | no |
| megaphone | 1.46% | 1.71% | 0.0000 | 28.37% | 15.42% | no |
| rectangle | 0.40% | 0.71% | 0.0000 | 5.45% | 4.82% | no |
| descending_triangle | 0.01% | 0.02% | 0.0000 | 3.52% | 0.00% | no |
| inverse_head_and_shoulders | 0.15% | 0.29% | 0.0000 | 11.64% | 0.00% | yes |
| cup_and_handle | 0.01% | 0.00% | 0.0000 | 4.72% | 0.00% | no |
| bearish_rejection_candle | 10.87% | 10.86% | 0.0000 | 96.67% | 93.01% | no |

## 6. Classic factor exposure of all-pattern LightGBM

| Factor | Mean Spearman exposure | Mean absolute exposure | HAC t-stat | Bootstrap 95% CI |
|---|---:|---:|---:|---:|
| momentum_120d | 0.0526 | 0.1375 | 3.146 | [0.0031, 0.1032] |
| momentum_60d | 0.0470 | 0.1316 | 3.017 | [0.0005, 0.0917] |
| market_beta_60d | 0.0358 | 0.0932 | 3.587 | [0.0099, 0.0631] |
| volatility_60d | 0.0339 | 0.0975 | 3.171 | [0.0036, 0.0626] |
| volatility_20d | 0.0311 | 0.0965 | 3.065 | [0.0027, 0.0586] |
| relative_momentum_20d | 0.0252 | 0.1005 | 2.386 | [-0.0029, 0.0532] |
| momentum_20d | 0.0252 | 0.1005 | 2.386 | [-0.0029, 0.0532] |
| reversal_5d | 0.0162 | 0.0849 | 2.933 | [0.0048, 0.0277] |
| distance_252d_high | 0.0128 | 0.1347 | 0.765 | [-0.0365, 0.0626] |
| drawdown_60d | -0.0021 | 0.1092 | -0.159 | [-0.0403, 0.0347] |
| volume_surprise_20d | -0.0007 | 0.0637 | -0.170 | [-0.0093, 0.0073] |

## 7. Signal correlations

| Left | Right | Mean Spearman | Bootstrap 95% CI |
|---|---|---:|---:|
| all_patterns | client_priority_9 | 0.7564 | [0.7361, 0.7767] |
| all_patterns | ridge_alpha_1 | 0.3515 | [0.3352, 0.3679] |
| all_patterns | rolling_selected_12 | 0.9450 | [0.9386, 0.9510] |
| client_priority_9 | ridge_alpha_1 | 0.2692 | [0.2472, 0.2909] |
| client_priority_9 | rolling_selected_12 | 0.7564 | [0.7342, 0.7780] |
| ridge_alpha_1 | rolling_selected_12 | 0.3266 | [0.3109, 0.3423] |

## 8. Interpretation boundary

This experiment evaluates named pattern identity blocks conditional on the same shared AOI, lifecycle, family and global context. It does not claim that unselected detectors were physically removed from candidate generation.

The rolling-selected model is point-in-time: every selector and final model uses only labels mature before its prediction decision. Full-sample attribution may be used for interpretation, but not for retroactive OOS selection.

A pattern should be considered removable only when low gain, low OOS SHAP, non-positive group permutation contribution and low rolling selection frequency agree across years. A single importance ranking is insufficient.
