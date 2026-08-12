# Cross-Sectional Percentile Calibration V1 报告

- 模式：`full`
- 共同股票数：`110`
- 回测区间：`2026-07-10 15:30:00+00:00` 至 `2026-08-04 19:30:00+00:00`
- 运行耗时：`7.50` 秒
- 状态：`research prototype / not probability calibrated`

## 1. 为什么需要标准化

原始 Ridge、LightGBM 和 Rule V2 综合分数具有不同的离散程度。相同的 65 分在三个模型中对应完全不同的极端程度，因此不能使用统一阈值，也不能直接向客户解释。

| family | count | mean | std | p05 | p25 | median | p75 | p95 | p99 | max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| lightgbm | 5280 | 54.2841 | 2.7522 | 49.8177 | 52.8320 | 54.2633 | 55.6298 | 58.7778 | 62.4626 | 70.2027 |
| ridge | 5280 | 53.8278 | 5.0118 | 45.5772 | 51.3033 | 54.1434 | 56.8716 | 61.0215 | 64.6693 | 73.9499 |
| rule_v2 | 5170 | 50.1448 | 8.3038 | 36.0317 | 47.0509 | 50.0088 | 53.5940 | 63.8641 | 75.9915 | 86.0117 |

## 2. 校准方法

在每个 `family x decision_time` 内，对当前资产池的 raw composite score 做升序平均排名：

`percentile_score = 100 * (rank - 1) / (valid_asset_count - 1)`

并列值使用平均名次。计算只使用当前时点已经生成的 OOS 分数，不读取未来收益。最弱股票接近 0，最强股票接近 100，50 表示当前资产池中位数。

这个结果是相对强度百分位，不是上涨概率。`80` 的准确含义是该股票的预测强度高于当前资产池约 80% 的股票，而不是未来上涨概率为 80%。

| family | count | mean | std | p05 | p25 | median | p75 | p95 | max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| lightgbm | 5280 | 50.0000 | 29.1339 | 4.5872 | 24.7706 | 50.0000 | 75.2294 | 95.4128 | 100.0000 |
| ridge | 5280 | 50.0000 | 29.1339 | 4.5872 | 24.7706 | 50.0000 | 75.2294 | 95.4128 | 100.0000 |
| rule_v2 | 5170 | 50.0000 | 29.1319 | 4.5872 | 24.7706 | 49.7706 | 75.2294 | 95.4128 | 100.0000 |

## 3. 新策略阈值

- 宽松：达到 60 买入，跌破 40 退出。
- 主策略：达到 70 买入，跌破 50 退出。
- 严格：达到 80 买入，跌破 60 退出。
- 仍使用固定资金袖套、下一可交易 30m 开盘执行和 10bps 成本。

主策略中的 70 不再是一个几乎不可能出现的原始值，而是明确表示进入预测强度前 30%。退出阈值 50 表示跌出资产池上半区。

## 4. 暴露修正前后

| family | old_threshold | old_average_exposure | old_trade_count | old_total_return_net | new_threshold | new_average_exposure | new_trade_count | new_total_return_net |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| equal_weight_buy_hold | always_long | 1.0000 | 110 | 0.0267 | always_long | 1.0000 | 110 | 0.0267 |
| lightgbm | base_65_55 | 0.0169 | 3 | 0.0002 | base_70_50 | 0.3908 | 468 | 0.0116 |
| ridge | base_65_55 | 0.0455 | 12 | 0.0010 | base_70_50 | 0.3934 | 358 | 0.0099 |
| rule_v2 | base_65_55 | 0.0663 | 30 | 0.0050 | base_70_50 | 0.3844 | 376 | 0.0045 |

## 5. 校准后策略结果

| family | threshold | trading_days | total_return_net | sharpe_net | max_drawdown_net | average_exposure | trade_count | total_two_sided_turnover | daily_skewness | daily_excess_kurtosis | daily_cvar_5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| equal_weight_buy_hold | always_long | 18 | 0.0267 | 2.8005 | -0.0305 | 1.0000 | 110 | 1.0000 | 0.7016 | 1.2904 | -0.0128 |
| lightgbm | base_70_50 | 18 | 0.0116 | 2.5598 | -0.0150 | 0.3908 | 468 | 4.2545 | 1.0419 | 1.1033 | -0.0044 |
| ridge | base_70_50 | 18 | 0.0099 | 1.9639 | -0.0144 | 0.3934 | 358 | 3.2545 | 1.4510 | 2.6355 | -0.0051 |
| rule_v2 | base_70_50 | 18 | 0.0045 | 1.1106 | -0.0178 | 0.3844 | 376 | 3.4182 | 0.2752 | 0.6757 | -0.0072 |

18 个交易日仍不足以评价长期收益。这里首先检查暴露是否恢复到可解释范围，以及交易是否由明确的相对强度变化触发。

## 6. 校准后 IC

| family | target | scope | pair_count | group_count | mean_ic | median_ic | positive_ratio |
| --- | --- | --- | --- | --- | --- | --- | --- |
| lightgbm | 4h_raw_return | time_series_by_ticker | 5278 | 110 | 0.0125 | -0.0006 | 0.4909 |
| lightgbm | 4h_raw_return | cross_section_by_decision | 5278 | 48 | -0.0120 | -0.0086 | 0.4792 |
| lightgbm | 1d_raw_return | time_series_by_ticker | 5277 | 110 | 0.0136 | -0.0001 | 0.5000 |
| lightgbm | 1d_raw_return | cross_section_by_decision | 5277 | 48 | -0.0020 | 0.0009 | 0.5000 |
| lightgbm | 5d_raw_return | time_series_by_ticker | 4612 | 110 | 0.0462 | 0.0365 | 0.5545 |
| lightgbm | 5d_raw_return | cross_section_by_decision | 4612 | 42 | -0.0188 | -0.0542 | 0.3571 |
| lightgbm | 10d_raw_return | time_series_by_ticker | 3073 | 110 | -0.0060 | -0.0275 | 0.4818 |
| lightgbm | 10d_raw_return | cross_section_by_decision | 3073 | 28 | -0.0762 | -0.0837 | 0.2857 |
| lightgbm | composite_target_z | time_series_by_ticker | 3073 | 110 | 0.0530 | 0.0901 | 0.6091 |
| lightgbm | composite_target_z | cross_section_by_decision | 3073 | 28 | -0.0424 | -0.0620 | 0.2500 |
| ridge | 4h_raw_return | time_series_by_ticker | 5278 | 110 | 0.0197 | 0.0253 | 0.5455 |
| ridge | 4h_raw_return | cross_section_by_decision | 5278 | 48 | -0.0197 | -0.0134 | 0.4583 |
| ridge | 1d_raw_return | time_series_by_ticker | 5277 | 110 | 0.0207 | 0.0272 | 0.5455 |
| ridge | 1d_raw_return | cross_section_by_decision | 5277 | 48 | -0.0075 | -0.0250 | 0.4792 |
| ridge | 5d_raw_return | time_series_by_ticker | 4612 | 110 | -0.0480 | -0.0431 | 0.4727 |
| ridge | 5d_raw_return | cross_section_by_decision | 4612 | 42 | -0.0542 | -0.0572 | 0.2381 |
| ridge | 10d_raw_return | time_series_by_ticker | 3073 | 110 | -0.0263 | -0.0721 | 0.4273 |
| ridge | 10d_raw_return | cross_section_by_decision | 3073 | 28 | -0.0488 | -0.0286 | 0.3571 |
| ridge | composite_target_z | time_series_by_ticker | 3073 | 110 | 0.0088 | -0.0232 | 0.4909 |
| ridge | composite_target_z | cross_section_by_decision | 3073 | 28 | -0.0417 | -0.0564 | 0.2500 |
| rule_v2 | 4h_raw_return | time_series_by_ticker | 5168 | 110 | 0.0183 | 0.0284 | 0.6091 |
| rule_v2 | 4h_raw_return | cross_section_by_decision | 5168 | 47 | -0.0052 | -0.0106 | 0.4043 |
| rule_v2 | 1d_raw_return | time_series_by_ticker | 5167 | 110 | 0.0140 | 0.0159 | 0.5455 |
| rule_v2 | 1d_raw_return | cross_section_by_decision | 5167 | 47 | 0.0015 | 0.0069 | 0.5319 |
| rule_v2 | 5d_raw_return | time_series_by_ticker | 4612 | 110 | 0.0457 | 0.0806 | 0.5545 |
| rule_v2 | 5d_raw_return | cross_section_by_decision | 4612 | 42 | 0.0315 | 0.0431 | 0.6905 |
| rule_v2 | 10d_raw_return | time_series_by_ticker | 3073 | 110 | 0.0431 | 0.0039 | 0.5000 |
| rule_v2 | 10d_raw_return | cross_section_by_decision | 3073 | 28 | -0.0037 | -0.0105 | 0.4643 |
| rule_v2 | composite_target_z | time_series_by_ticker | 3073 | 110 | 0.0231 | 0.0142 | 0.5182 |
| rule_v2 | composite_target_z | cross_section_by_decision | 3073 | 28 | 0.0131 | -0.0045 | 0.4643 |

横截面百分位是单调变换，因此同一时点的横截面 Spearman 排序能力理论上不会改变；逐股票时间序列 IC 可能变化，因为分数现在表示该股票相对同期资产池的位置。

## 7. 主阈值条件收益分布

| family | future_horizon | observations | mean_return | median_return | hit_rate | skewness | excess_kurtosis |
| --- | --- | --- | --- | --- | --- | --- | --- |
| lightgbm | 4h | 1582 | 0.0012 | 0.0001 | 0.5044 | 0.0630 | 4.3168 |
| lightgbm | 1d | 1581 | 0.0025 | 0.0000 | 0.5009 | -0.0618 | 3.8161 |
| lightgbm | 5d | 1378 | 0.0098 | 0.0056 | 0.5530 | 0.2160 | 2.1754 |
| lightgbm | 10d | 917 | 0.0105 | 0.0129 | 0.5736 | -0.0013 | 1.6067 |
| ridge | 4h | 1582 | 0.0004 | -0.0005 | 0.4918 | 0.5295 | 8.0114 |
| ridge | 1d | 1581 | 0.0018 | -0.0002 | 0.4908 | 0.2809 | 6.1053 |
| ridge | 5d | 1378 | 0.0009 | 0.0002 | 0.5022 | 0.0980 | 2.1671 |
| ridge | 10d | 923 | 0.0016 | 0.0074 | 0.5298 | -0.1083 | 1.2118 |
| rule_v2 | 4h | 1551 | 0.0003 | -0.0002 | 0.4965 | 0.6573 | 8.8169 |
| rule_v2 | 1d | 1551 | 0.0014 | -0.0004 | 0.4907 | 1.1048 | 11.0609 |
| rule_v2 | 5d | 1386 | 0.0105 | 0.0055 | 0.5375 | 0.5669 | 2.6317 |
| rule_v2 | 10d | 924 | 0.0121 | 0.0125 | 0.5530 | 0.2861 | 1.5967 |

## 8. 必须向客户说明的限制

- 百分位解决了显示尺度和统一阈值问题，但没有提升底层预测能力。
- 每个时点总会存在高百分位股票，即使整个市场的绝对预期都为负。
- 分数依赖资产池；更换股票池后，同一股票的分数可能变化。
- 当前策略已经包含横截面含义，不能再称为纯粹的绝对择时策略。
- 若客户最终需要表达绝对上涨概率，应另行开发 rolling probability calibration 或增加市场方向层。

## 9. 建议的产品表述

建议前端将分数命名为 `Relative Opportunity Score` 或 `Relative Bullish Strength`。例如：`82 = 当前模型认为该股票的多周期机会强度高于资产池中约 82% 的股票`。不要表述为 `82% chance of rising`。
