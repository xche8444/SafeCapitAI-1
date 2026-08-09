# V1/V2 Pattern Signal Balanced-60 回测总结

## 1. 报告定位

本报告总结 V1、V2 analytical 与 V2 actionable 在三个 horizon 上的 balanced-60 对照回测。

本轮结果比此前 19–20 期 pilot 更有参考价值，但仍属于中等规模研究样本，不能直接作为生产策略或长期有效性的证明。尤其需要区分：

- 全截面预测能力；
- 极端尾部选股能力；
- long-only 市场暴露；
- 交易成本后的可实现收益。

## 2. 运行与样本

### 2.1 计算框架

- Config version：`pattern-backtest-v2.0.0`
- Cache version：`pattern-backtest-v2.0.0-resumable-1`
- 最大决策期：`60`
- Worker：`8`
- Checkpoint：每 `5` 个决策期
- 复用旧 pilot 信号：`19,407` 行
- Signal errors：三个 horizon 均为 `0`
- 总运行时间：约 3 小时

### 2.2 实际样本

| Horizon | 股票数 | 有效持有期 | 决策区间 |
|---|---:|---:|---|
| 4h | 112 | 60 | 2026-06-15 至 2026-08-07 |
| 1 trading session | 111 | 59 | 2026-05-12 至 2026-08-05 |
| 5 trading sessions | 112 | 59 | 2025-06-13 至 2026-07-24 |

三个 horizon 的观察数量基本一致，但 calendar span 不一致。4h 与日频仍集中在 2026 年近期市场，周频覆盖约 13 个月。

## 3. IC 结果

### 3.1 全截面 Mean Spearman IC

| Horizon | V1 | V2 analytical | V2 actionable |
|---|---:|---:|---:|
| 4h | +0.0014 | **+0.0222** | -0.0073 |
| 1 session | -0.0305 | +0.0020 | **+0.0119** |
| 5 sessions | -0.0253 | -0.0172 | -0.0037 |

### 3.2 Active-only Mean Spearman IC

| Horizon | V1 | V2 analytical | V2 actionable | Actionable 有效截面 |
|---|---:|---:|---:|---:|
| 4h | +0.0012 | +0.0218 | **+0.0737** | 36/60 |
| 1 session | -0.0304 | +0.0032 | **+0.0805** | 30/59 |
| 5 sessions | -0.0232 | -0.0178 | -0.0023 | 56/59 |

### 3.3 IC 解读

#### V1

V1 在三个 horizon 均没有有效的排序能力：

- 4h IC 几乎严格等于零；
- 日频与周频 IC 为负；
- active-only 结果没有改善。

balanced-60 进一步确认客户现有 V1 聚合信号不适合作为稳定的横截面选股因子。

#### V2 analytical

- 4h 保留了约 `+0.022` 的弱正 IC，说明可能存在少量短周期预测信息；
- 日频 IC 约为零，不能视为有效全截面因子；
- 周频 IC 为负，当前 pattern 生命周期与聚合规则没有显示周频预测能力。

#### V2 actionable

Actionable gate 的表现具有明显 horizon 差异：

- 在 4h 和日频，仅保留较稀疏的 active 截面，但 active-only IC 分别达到 `+0.0737` 和 `+0.0805`；
- 在周频，gate 几乎每周都有足够 active 股票，但 IC 仍接近零。

因此不能再简单认为 actionable gate 无效。更准确的结论是：

> Gate 在短周期可能识别出更高质量但更稀疏的信号；在周频没有识别能力，且可能需要独立的 horizon 参数。

不过 4h 与日频 active-only IC 分别只有 36 和 30 个有效时间截面，仍需更长样本确认。

## 4. 组合结果

### 4.1 Long-only 净累计收益

| Horizon | V1 | V2 analytical | V2 actionable |
|---|---:|---:|---:|
| 4h | -17.10% | +3.08% | **+5.51%** |
| 1 session | -12.35% | **+17.53%** | +8.48% |
| 5 sessions | -8.82% | **+15.59%** | +4.92% |

### 4.2 Long-short 收益

| Horizon | Model | Gross | Net after 10bps |
|---|---|---:|---:|
| 4h | V1 | -3.93% | -9.98% |
| 4h | V2 analytical | +3.41% | -5.44% |
| 4h | V2 actionable | +3.00% | -1.96% |
| 1 session | V1 | -8.99% | -14.90% |
| 1 session | V2 analytical | +9.75% | +0.59% |
| 1 session | V2 actionable | +5.53% | +0.64% |
| 5 sessions | V1 | -10.03% | -15.47% |
| 5 sessions | V2 analytical | +6.99% | -1.87% |
| 5 sessions | V2 actionable | -1.98% | -8.38% |

## 5. 收益与 IC 为什么不一致

V2 long-only 收益明显为正，但全截面 IC 很弱，且 long-short 在成本后大多接近零或为负。这说明 long-only 收益不能直接解释为 pattern alpha。

可能来源包括：

- 2026 年市场整体上涨；
- top-ranked 股票集中在强势科技、高 beta 或 momentum 股票；
- 信号只在极端尾部有效，中间约 80–90 只股票排序混乱；
- 少数股票或少数日期贡献大部分收益；
- 当前股票池带有 survivorship bias。

日频 V2 analytical 是最典型的例子：

- Long-only 净收益为 `+17.53%`；
- Long-short 毛收益为 `+9.75%`；
- 但全截面 IC 只有 `+0.0020`；
- 10bps 后 long-short 只剩 `+0.59%`。

这更像是尾部选择或风险暴露，而不是稳定的单调横截面因子。

## 6. 换手率与交易成本

### 6.1 平均双边换手率

| Horizon | V1 Long-only | V2 analytical Long-only | V2 actionable Long-only |
|---|---:|---:|---:|
| 4h | 82.6% | 145.3% | 82.2% |
| 1 session | 93.0% | 146.7% | 90.3% |
| 5 sessions | 87.0% | 144.6% | 120.5% |

V2 analytical 几乎每期替换约 145% 的组合名义权重。60 期累计交易成本约为：

- 4h long-only：`8.72%`；
- 日频 long-only：`8.65%`；
- 周频 long-only：`8.53%`。

Long-short 成本同样约为 `8.6%–9.0%`。

因此，当前 V2 即使包含弱预测信息，也难以通过直接 top-10 全量调仓兑现。高换手是当前组合层最明确的问题之一。

## 7. 分 horizon 结论

### 7.1 4h

- V1 完全失效；
- V2 analytical 有弱正 IC；
- Actionable active-only IC 较好，但信号稀疏；
- V2 long-short 毛收益为正，成本后为负；
- 当前 30min 数据不足客户所说的半年范围。

4h 是最值得继续研究的 pattern horizon，但必须解决数据长度与换手问题。

### 7.2 1 trading session

- V1 明显失效；
- V2 analytical 全截面 IC 约为零；
- V2 actionable active-only IC 显示潜在过滤能力；
- Long-short 成本后仅约 `+0.6%`，经济优势很弱；
- Long-only 高收益很可能包含较强市场和行业暴露。

日频可能存在尾部信号，但尚不能认为是稳定因子。

### 7.3 5 trading sessions

- V1 和 V2 的全截面 IC 全部无效；
- V2 actionable active-only IC 仍约为零；
- V2 analytical long-short 毛收益为正，但成本后为负；
- V2 actionable long-short 在毛收益阶段已经为负。

周频目前没有可信的 pattern alpha。Long-only 正收益不能改变这一判断。

## 8. 对 V1 与 V2 的总体评价

### 8.1 V2 是否优于 V1

是。V2 在工程结构和回测表现上均明显优于 V1：

- 4h V2 analytical IC 为正，而 V1 为零；
- 日频 V2 actionable IC 为正，而 V1 为负；
- V2 在三个 horizon 的 long-only 与 long-short 毛收益均优于 V1；
- V2 的 AOI、Matcher、Candidate 生命周期和 gate 至少能够表达更合理的金融结构。

### 8.2 V2 是否已经有效

还不能这样判断：

- IC 绝对值仍低；
- 短周期 active-only 样本不足；
- 周频无效；
- long-only 收益可能包含市场暴露；
- long-short 收益大多无法覆盖成本；
- 仍存在当前成分股带来的 survivorship bias。

更准确的结论是：

> V2 已证明是比 V1 更合理、更有研究价值的信号框架，但尚未证明是可以直接交易的稳定 alpha。

## 9. 下一轮实验建议

### 9.1 首要工程任务

- 开发 point-in-time pivot event cache；
- 开发 AOI lifecycle cache；
- 开发 pattern formed/confirmed/invalidated/expired event store；
- 保留现有 balanced-60 结果作为增量引擎的一致性基准；
- 将一次完整 detector replay 改为新增 bar 的增量更新。

### 9.2 首要研究诊断

- Decile/quantile future returns；
- Top-minus-bottom spread by date；
- 个股收益贡献与 leave-one-stock-out；
- 行业、beta、momentum 与 volatility exposure；
- IC 和组合收益的 bootstrap confidence interval；
- 0/5/10/20bps 成本敏感性；
- Turnover buffer、rank hysteresis 与 minimum holding period。

### 9.3 Horizon 参数

- 4h 与日频 gate 可以继续验证；
- 周频需要单独设置 pattern duration、expiry 与 confidence 参数；
- 在更长历史确认前，不应将同一套 gate 参数直接跨 horizon 使用。

## 10. 最终结论

1. V1 在三个 horizon 均未表现出有效预测能力。
2. V2 相对 V1 的改善是真实且一致的，不再只是 20 期 pilot 的偶然现象。
3. V2 analytical 在 4h 有弱正全截面 IC。
4. V2 actionable 在 4h 和日频显示潜在的稀疏尾部过滤能力。
5. 周频 V1/V2 均未显示有效 pattern alpha。
6. V2 的 long-only 高收益不能单独作为有效性证据。
7. 高换手使大部分 long-short 毛收益在 10bps 后消失。
8. 下一阶段应优先完成增量事件缓存、更长历史回测以及尾部与风险暴露诊断。
