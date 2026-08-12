# 周频 LightGBM Aggregation 长历史可靠性实验报告

协议：`weekly-lgbm-reliability-v1.0`

## 1. 实验结论

冻结的 Primary 模型 `lightgbm_shallow + future 5d` 没有通过周频信号可靠性标准。

长历史结果显示：LightGBM 确实比随机选择更容易命中未来 top-decile 股票，
但优势很小，且没有稳定转化为显著的 top-10 excess return、全横截面 IC 或
可盈利的 fixed-rank long-short alpha。它的 long-only 收益主要发生在 SPY 上行、
低波动和非深度回撤阶段，并伴随约 1.10 的 SPY beta。

此前 60 周样本中约 77% 的 long-only 净收益没有在 415 周历史中保持。完整历史
下 Shallow long-only 仍然赚钱，但落后于 20 日动量与等权股票池，并经历约 50%
最大回撤。该结果更符合高 beta、牛市 winner participation，而不是稳定的独立
pattern alpha。

## 2. 数据与回测范围

| 项目 | 结果 |
|---|---:|
| 冻结周频 candidate decisions | 470 |
| 正式 paired OOS decisions | 415 |
| 正式开始 | 2018-08-17 |
| 正式结束 | 2026-07-24 |
| 股票总数 | 112 |
| 每周最小有效截面 | 100 |
| 每周最大有效截面 | 112 |
| Paired stock-decision rows | 44,277 |
| 固定 ML 特征 | 553 |
| Candidate snapshots | 49,803 |
| 原始 candidates | 6,358,257 |
| Candidate errors | 0 |
| 成本 | 双边换手率 10 bps |

信号在周末最后收盘后形成，下一交易日开盘执行。模型标签只有在完整 target end
早于 prediction decision 时才能进入训练。LightGBM、Rule V2 和 20 日动量使用
完全相同的 decision timestamps 与股票截面。

## 3. Primary predictive evidence

### 3.1 Shallow LightGBM

| 指标 | 周均值 | HAC t-stat | 13 周 block-bootstrap 95% CI |
|---|---:|---:|---:|
| Spearman IC | -0.00169 | -0.29 | [-0.01255, 0.00952] |
| Top-10 excess | 0.0678% | 0.71 | [-0.1108%, 0.2607%] |
| Top-10 minus bottom-10 | 0.1011% | 0.78 | [-0.1639%, 0.3757%] |
| Top-decile spread | 0.0657% | 0.51 | [-0.1897%, 0.3342%] |

所有收益排序区间都跨越零。完整横截面 IC 也接近零。

### 3.2 Winner-hit edge

| 指标 | 实际比例 | 随机基准 | 超额 | HAC t-stat | 95% CI of excess |
|---|---:|---:|---:|---:|---:|
| Predicted top-10 命中实际 top quartile | 26.53% | 25% | 1.53pp | 2.07 | [0.16pp, 2.95pp] |
| Predicted top-10 命中实际 top decile | 11.66% | 10% | 1.66pp | 3.36 | [0.67pp, 2.67pp] |

这是本次实验唯一稳定的正向证据。模型每周 top 10 平均比随机多命中约 0.17 只
实际 top-decile 股票。不过，这个分类命中优势没有产生显著 top-tail return
spread，说明命中股票的收益幅度、漏掉的赢家或错误选择的损失抵消了该优势。

### 3.3 Decile monotonicity

| Predicted decile | 平均未来周收益 |
|---:|---:|
| 1 | 0.461% |
| 2 | 0.576% |
| 3 | 0.324% |
| 4 | 0.486% |
| 5 | 0.454% |
| 6 | 0.396% |
| 7 | 0.370% |
| 8 | 0.401% |
| 9 | 0.566% |
| 10 | 0.530% |

Decile returns 不单调。第 2 和第 9 decile 均接近或高于第 10 decile，进一步说明
模型不是稳定的全截面排序器。

## 4. Fixed-rank portfolio results

### 4.1 Long-only

| 模型 | 净累计收益 | CAGR | Sharpe | Max drawdown | 平均双边换手率 |
|---|---:|---:|---:|---:|---:|
| LightGBM Shallow | 330.15% | 19.39% | 0.854 | -50.28% | 1.138 |
| LightGBM Balanced | 407.34% | 21.80% | 0.931 | -35.07% | 1.288 |
| LightGBM Interaction | 482.00% | 23.85% | 0.967 | -33.56% | 1.260 |
| 20d Momentum | 479.63% | 23.79% | 0.870 | -49.43% | not primary |
| Equal-weight universe | 451.34% | 23.04% | 1.126 | -29.92% | low |
| V2 Actionable fixed-rank | 230.37% | 15.62% | 0.762 | -32.67% | not comparable gate |
| V2 Analytical fixed-rank | 170.49% | 12.85% | 0.659 | -33.65% | not comparable gate |
| QQQ buy-and-hold | 310.69% | 18.72% | 0.879 | -36.40% | 0 |
| SPY buy-and-hold | 202.37% | 14.38% | 0.831 | -31.62% | 0 |

Shallow 没有跑赢动量或等权池。Interaction 的 long-only CAGR 略高于动量与等权，
但它是预登记 robustness variant，且 tail excess 区间仍跨零，不能在结果出现后
替换 Primary 模型。

### 4.2 Long-short

| 模型 | 净累计收益 | CAGR | Sharpe | Max drawdown |
|---|---:|---:|---:|---:|
| LightGBM Shallow | -27.92% | -3.90% | -0.417 | -44.58% |
| LightGBM Balanced | -23.05% | -3.13% | -0.309 | -37.91% |
| LightGBM Interaction | -24.37% | -3.34% | -0.322 | -42.87% |
| 20d Momentum | -41.81% | -6.37% | -0.324 | -57.76% |
| V2 Actionable | -47.35% | -7.49% | -0.992 | -47.77% |
| V2 Analytical | -41.48% | -6.30% | -0.776 | -45.97% |

所有 fixed-rank long-short 都失败。LightGBM 的 short side 没有提供稳定负向预测，
因此 long-only 收益不能被解释为对称的 cross-sectional alpha。

## 5. LightGBM versus 20d momentum

### 5.1 Signal relationship

| 指标 | 结果 |
|---|---:|
| Weekly score-rank Spearman | 0.0338 |
| Top-10 平均重合股票 | 1.29 / 10 |
| Top-10 Jaccard similarity | 0.0728 |

LightGBM 并不是简单复制 20 日动量。但“不相同”不代表“更有效”。

### 5.2 Paired LightGBM-minus-momentum tests

| Paired metric | 周均差异 | HAC t-stat | 95% block-bootstrap CI |
|---|---:|---:|---:|
| Spearman IC | 0.00795 | 0.80 | [-0.00980, 0.02560] |
| Top-10 excess | -0.0778% | -0.48 | [-0.3887%, 0.2260%] |
| Top-bottom spread | 0.1201% | 0.53 | [-0.2634%, 0.4864%] |
| Decile spread | 0.0948% | 0.44 | [-0.2633%, 0.4440%] |
| Long-only net return | -0.1000% | -0.62 | [-0.4111%, 0.2057%] |
| Long-short net return | 0.0328% | 0.29 | [-0.1598%, 0.2167%] |

没有一项 paired comparison 显著。Primary hypothesis 要求 LightGBM 明确优于 momentum，
因此该假设不成立。

## 6. Robustness variants

| 模型 | Mean IC | Top-10 excess | HAC t-stat | 95% CI |
|---|---:|---:|---:|---:|
| Shallow | -0.00169 | 0.0678% | 0.71 | [-0.1108%, 0.2607%] |
| Balanced | 0.00034 | 0.1234% | 1.34 | [-0.0292%, 0.2917%] |
| Interaction | 0.00041 | 0.1594% | 1.62 | [-0.0021%, 0.3303%] |

Interaction 接近正向统计边界，但 bootstrap 下界仍略低于零，而且该变体不能在
看到结果后晋升为 Primary。它可以成为未来新协议中的候选模型，但当前协议结论
仍由 Shallow 决定。

## 7. Residual signal

Shallow score 被逐周残差化，控制：

- 20 日动量。
- 60 日动量。
- 20 日实现波动率。
- 60 日 rolling SPY beta。

| Residual result | Long-only | Long-short |
|---|---:|---:|
| 净累计收益 | 298.44% | -43.30% |
| CAGR | 18.28% | -6.66% |
| Sharpe | 0.861 | -0.832 |
| Max drawdown | -43.03% | -51.54% |

Residual mean IC 为 -0.0010，top-10 excess 为 0.0439%/周，top-bottom spread 为
-0.0135%/周。去除常见 style controls 后没有出现独立 long-short alpha。

历史 point-in-time sector 数据不可用，因此没有用今天的 sector 标签反向填充历史。

## 8. Market exposure

| Strategy | Benchmark | Beta | Linear annualized alpha | R-squared |
|---|---|---:|---:|---:|
| Shallow long-only | SPY | 1.096 | 4.11% | 0.678 |
| Shallow long-only | QQQ | 0.885 | 3.25% | 0.671 |
| Shallow long-short | SPY | -0.001 | -3.58% | 0.000 |
| Shallow long-short | QQQ | 0.019 | -3.98% | 0.002 |

Long-only 是高市场暴露组合。市场中性后的 long-short alpha 为负。回归 alpha 没有
在本实验中单独做显著性晋升判定，而且等权池本身 CAGR 更高，因此不能把 4.11%
线性 alpha 解释为已验证的 pattern alpha。

## 9. Regime dependence

### Tail evidence

| SPY regime | 周数 | Mean IC | Mean top-10 excess |
|---|---:|---:|---:|
| Above SMA200 | 329 | 0.0028 | 0.1827% |
| Below SMA200 | 86 | -0.0190 | -0.3717% |
| SPY 20d positive | 284 | 0.0071 | 0.2478% |
| SPY 20d negative | 131 | -0.0207 | -0.3225% |
| Low volatility | 198 | 0.0147 | 0.3450% |
| High volatility | 217 | -0.0167 | -0.1852% |
| Drawdown above -10% | 345 | 0.0017 | 0.1328% |
| Drawdown below -10% | 70 | -0.0185 | -0.2528% |

模型只在上涨、低波动、非深度回撤环境中表现为正。该结构与“在赢家吸血市场挑中
部分赢家”的解释高度一致。

### Calendar-year instability

| Year | Mean IC | Mean top-10 excess | Long-only return | Long-short return |
|---:|---:|---:|---:|---:|
| 2019 | 0.0031 | -0.0300% | 28.06% | -1.03% |
| 2020 | -0.0151 | -0.1707% | 31.12% | -11.32% |
| 2021 | 0.0331 | 0.2498% | 29.20% | 1.86% |
| 2022 | -0.0339 | -0.4100% | -38.25% | -23.83% |
| 2023 | -0.0127 | 0.0763% | 40.01% | -6.97% |
| 2024 | -0.0070 | 0.1012% | 30.71% | 0.32% |
| 2025 | -0.0061 | 0.2207% | 34.94% | -2.99% |
| 2026 partial | 0.0232 | 0.7320% | 35.67% | 16.05% |

最近短样本优势主要来自 2025 至 2026，尤其 2026 partial。它不是全历史常态。

## 10. P&L concentration

Shallow long-only 最大正贡献股票为 AMD、FTNT、MRVL、MU、NVDA。前五只占所有
正贡献约 23.9%。移除这些 ex-post 赢家后的压力测试：

| Removed | Long-only CAGR | Sharpe | Long-short CAGR | Long-short Sharpe |
|---|---:|---:|---:|---:|
| None | 19.39% | 0.854 | -3.90% | -0.417 |
| AMD | 17.91% | 0.805 | -4.44% | -0.490 |
| AMD, FTNT, MRVL | 16.40% | 0.756 | -5.02% | -0.574 |
| AMD, FTNT, MRVL, MU, NVDA | 14.63% | 0.699 | -5.47% | -0.650 |

收益并非完全由一只股票产生，但赢家集中显著提高了 long-only 结果。移除头部贡献者
后仍有正 CAGR，主要因为组合继续保持市场 beta；long-short 反而进一步恶化。

## 11. Actionable-gated diagnostic

| 模型 | Long-only CAGR | Sharpe | Avg gross exposure | Long-short CAGR |
|---|---:|---:|---:|---:|
| Shallow gated | 21.09% | 0.973 | 0.873 | -3.44% |
| Momentum gated | 22.63% | 0.839 | 0.991 | -6.22% |
| V2 Actionable gated | 14.78% | 0.915 | 0.701 | -2.40% |

Shallow gate 改善了风险调整收益，但仍没有形成正 long-short alpha。V2 Actionable 的
收益较低，但 gross exposure 和 drawdown 更低，说明它更像防御性 exposure gate，
不是高收益排序器。

## 12. Frozen decision rules

| Protocol support condition | Result |
|---|---|
| Top-10 excess CI 稳定为正 | Fail |
| 显著优于 20d momentum | Fail |
| Fixed-rank long-short 10 bps 后为正 | Fail |
| Tail spread 跨年份稳定 | Fail |
| 去除 momentum/beta 后仍有 alpha | Fail |
| P&L 不依赖少数股票 | Partial pass |

Primary weekly signal 不被当前长历史实验支持。

## 13. 研究含义

当前 Pattern-AOI-Candidate 特征并非完全没有信息。Top-decile hit rate 的小幅稳定提升
说明模型学到了某种 winner classification clue。但现有回归 target 和横截面排序方式
没有把这个 clue 转化为可交易的 return magnitude ranking。

可以保留的研究方向是：

1. 将问题从全截面 return regression 改为 top-decile classification 或 learning-to-rank。
2. 将 Interaction 作为新协议候选，而不是事后替换本协议 Shallow champion。
3. 对市场状态做预先定义的 conditional model，但必须重新冻结协议并避免事后择时。
4. 分开研究 long winner-selection 与 short loser-selection，不再假设信号对称。
5. 引入 point-in-time sector controls 后重新检验 residual tail edge。
6. 使用未来 prospective paper-trading 作为真正未见样本。

在进入这些新实验前，不应直接聚合 1d/5d/10d targets。首先需要决定研究目标是
“预测全截面收益排序”还是“识别少量未来赢家”。本实验更支持后者，但经济强度仍弱。

## 14. 主要数据文件

- `artifacts/ml_aggregation/weekly_reliability_v1/panel/panel_manifest.json`
- `artifacts/ml_aggregation/weekly_reliability_v1/core_evaluation/core_evaluation_manifest.json`
- `artifacts/ml_aggregation/weekly_reliability_v1/core_evaluation/inference_summary.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/core_evaluation/portfolio_summary.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/core_evaluation/yearly_metrics.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/core_evaluation/rolling_52_week_metrics.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/diagnostics/paired_difference_tests.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/diagnostics/residual_portfolio_summary.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/diagnostics/regime_metrics.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/diagnostics/market_regressions.csv`
- `artifacts/ml_aggregation/weekly_reliability_v1/diagnostics/concentration_stress.csv`
