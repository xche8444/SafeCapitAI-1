# Frozen-2018 Weekly Aggregation Reliability Report

协议：`weekly-frozen-2018-v1.0`

## 1. 实验口径

- 原始 2018-08-17 NDX/OEX 并集：`177` 个证券。
- 免费数据审计后可参与回测：`158` 个证券。
- 显式排除：`19` 个证券。
- 正式 paired OOS decisions：`415`。
- OOS 时间：`2018-08-17` 至 `2026-07-24`。
- 每周有效横截面：`157` 至 `158`。
- Primary：`future 5d cross-sectional excess + lightgbm_shallow`。
- Linear baseline：`future 5d cross-sectional excess + ridge_alpha_1`。
- 交易：周五收盘信号、下一交易日开盘、Top 10、双边 drift-aware turnover、10 bps。

完整参与和排除清单：

- `C:\Users\17866\OneDrive\桌面\Ltq\求职\澳洲求职\quantanalysis_intelligence_system\FactorMachineLearning\PatternDetectionMethod\SafeCapitAI-1\CS50_6\Safeguard\docs\pattern_detection_v2\reports\frozen_2018_participant_inventory.md`

## 2. Primary 结论门槛

- LightGBM Top-10 excess bootstrap CI 全部为正：`FAIL`。
- LightGBM Top-10 excess 显著优于 Ridge：`FAIL`。
- LightGBM fixed-rank long-short CAGR 为正：`FAIL`。

LightGBM mean IC 为 `-0.00099`；mean Top-10 excess 为 `0.100%/week`。
Ridge mean Top-10 excess 为 `-0.031%/week`。
LightGBM minus Ridge Top-10 excess 为 `0.131%/week`，95% CI 为 `[-0.041%, 0.308%]`。

## 3. Cross-sectional IC

| Model | Observations | Mean | HAC t-stat | Bootstrap 95% CI |
|---|---:|---:|---:|---:|
| lightgbm_shallow | 415 | -0.00099 | -0.208 | [-0.00996, 0.00828] |
| ridge_alpha_1 | 415 | -0.00516 | -1.129 | [-0.01438, 0.00408] |
| momentum_20d | 415 | -0.01518 | -1.658 | [-0.03103, 0.00074] |
| v2_actionable | 415 | -0.00097 | -0.266 | [-0.00771, 0.00540] |
| v2_analytical | 415 | -0.00330 | -0.703 | [-0.01201, 0.00566] |

## 4. Top-10 excess

| Model | Observations | Mean | HAC t-stat | Bootstrap 95% CI |
|---|---:|---:|---:|---:|
| lightgbm_shallow | 415 | 0.10% | 1.232 | [-0.06%, 0.26%] |
| ridge_alpha_1 | 415 | -0.03% | -0.453 | [-0.17%, 0.11%] |
| momentum_20d | 415 | 0.03% | 0.215 | [-0.22%, 0.28%] |
| v2_actionable | 415 | -0.03% | -0.385 | [-0.16%, 0.11%] |
| v2_analytical | 415 | -0.02% | -0.289 | [-0.16%, 0.12%] |

## 5. Long-only portfolios

| Model | Periods | Net total | CAGR | Sharpe | Max drawdown | Avg turnover |
|---|---:|---:|---:|---:|---:|---:|
| lightgbm_shallow | 415 | 179.58% | 13.30% | 0.654 | -39.42% | 1.182 |
| ridge_alpha_1 | 415 | 66.77% | 6.41% | 0.404 | -42.68% | 1.231 |
| momentum_20d | 415 | 123.62% | 10.27% | 0.531 | -42.41% | 0.971 |
| equal_weight_universe | 415 | 224.13% | 15.35% | 0.874 | -33.64% | 0.031 |
| v2_actionable | 415 | 50.08% | 5.05% | 0.345 | -32.22% | 1.558 |
| v2_analytical | 415 | 56.60% | 5.60% | 0.370 | -31.36% | 1.517 |

## 6. Long-short portfolios

| Model | Periods | Net total | CAGR | Sharpe | Max drawdown | Avg turnover |
|---|---:|---:|---:|---:|---:|---:|
| lightgbm_shallow | 415 | -18.71% | -2.48% | -0.261 | -26.23% | 1.267 |
| ridge_alpha_1 | 415 | -45.15% | -7.03% | -1.040 | -47.00% | 1.213 |
| momentum_20d | 415 | -58.40% | -10.10% | -0.642 | -67.65% | 1.007 |
| v2_actionable | 415 | -49.43% | -7.95% | -1.246 | -50.75% | 1.573 |
| v2_analytical | 415 | -50.10% | -8.10% | -1.203 | -51.57% | 1.546 |

## 7. Interpretation boundary

本实验不再使用今天的指数成分回测 2018 年，但仍不是完全无幸存者偏差。免费行情源无法恢复部分退市、现金收购和复杂拆分证券，因此正式结果必须与 exclusion inventory 一起阅读。

Frozen-2018 检验的是：在 2018 年当时已知的大盘股 cohort 中，pattern aggregation 是否能持续选出未来一周赢家。它不等价于每周重构 NDX/OEX 的生产指数策略。

Ridge 只保留 `alpha=1`，没有在本次结果上重新搜索 alpha；LightGBM 也继续使用上一轮预先冻结的 Shallow 规格，因此本实验没有利用新资产池重新挑选模型。
