# V1/V2 Pattern Signal Balanced-60 Backtest Report

## Executive Summary

This report compares the production V1 pattern signal with the V2 analytical and V2 actionable signals across 4-hour, one-trading-session, and five-trading-session horizons.

The balanced experiment contains approximately 60 consecutive holding periods per horizon and uses identical market data, decision times, execution prices, future-return labels, portfolio rules, and transaction-cost assumptions for V1 and V2.

The principal findings are:

1. V2 is consistently superior to V1 as a signal framework.
2. V1 does not demonstrate useful cross-sectional forecasting ability at any horizon.
3. V2 analytical retains weak positive cross-sectional IC at the 4-hour horizon.
4. V2 actionable identifies a sparse subset with encouraging active-only IC at the 4-hour and daily horizons.
5. Neither V1 nor V2 demonstrates credible weekly pattern alpha.
6. Positive long-only returns are substantially stronger than the corresponding IC and long-short results, indicating likely market, sector, momentum, or concentrated tail exposure.
7. Turnover is excessive. Most positive long-short gross returns disappear after a 10bps cost assumption.

The evidence therefore supports V2 as a materially better research architecture, but it does not yet establish V2 as a stable, directly tradable alpha signal.

## 1. Experiment Configuration

### 1.1 Runtime configuration

- Configuration version: `pattern-backtest-v2.0.0`
- Cache version: `pattern-backtest-v2.0.0-resumable-1`
- Maximum decision periods: `60`
- Worker processes: `8`
- Checkpoint size: `5` decision periods
- Reused pilot signal rows: `19,407`
- Signal execution errors: `0` for all horizons
- Total runtime: approximately three hours

The backtest used a resource-bounded, resumable runner. Each ticker and consecutive decision chunk was saved atomically, allowing interrupted work to resume without repeating completed pattern-detection calculations.

### 1.2 Effective samples

| Horizon | Source Tickers | Holding Periods | Decision Range |
|---|---:|---:|---|
| 4 hours | 112 | 60 | 15 June 2026 to 7 August 2026 |
| 1 trading session | 111 | 59 | 12 May 2026 to 5 August 2026 |
| 5 trading sessions | 112 | 59 | 13 June 2025 to 24 July 2026 |

The horizons have similar observation counts but different calendar spans. The 4-hour and daily samples remain concentrated in the recent 2026 market regime, while the weekly sample covers approximately 13 months.

## 2. Backtest Methodology

### 2.1 Signal variants

**V1** uses the current production pipeline:

```text
pattern runner -> scorer -> weighted aggregator -> normalized V1 score
```

**V2 analytical** retains the continuous aggregate view generated from formed, unexpired pattern candidates after AOI matching.

**V2 actionable** applies the aggregation gate. Signals that do not satisfy the confidence, evidence, and conflict requirements abstain and receive zero trading alpha.

### 2.2 Execution timing

- The signal uses only information available at the decision window.
- Entry occurs at the next available market open after the decision.
- Future return runs from that execution open to the next rebalance execution open.
- V1 and V2 share the same return label for every ticker and decision time.

### 2.3 Portfolios

**Long-only portfolio**

- Select the ten highest positive signals.
- Allocate 10% to each selected stock.
- Hold cash when fewer than ten stocks are eligible.

**Long-short portfolio**

- Allocate +5% to each of the ten highest positive signals.
- Allocate -5% to each of the ten lowest negative signals.
- Hold unused exposure when either side has fewer than ten eligible stocks.

Turnover is double-sided and measured relative to drifted pre-trade weights. Transaction cost is 10bps per unit of traded notional.

## 3. Information Coefficient Results

### 3.1 All-universe mean Spearman IC

| Horizon | V1 | V2 Analytical | V2 Actionable |
|---|---:|---:|---:|
| 4 hours | +0.0014 | **+0.0222** | -0.0073 |
| 1 session | -0.0305 | +0.0020 | **+0.0119** |
| 5 sessions | -0.0253 | -0.0172 | -0.0037 |

### 3.2 Active-only mean Spearman IC

| Horizon | V1 | V2 Analytical | V2 Actionable | Actionable IC Dates |
|---|---:|---:|---:|---:|
| 4 hours | +0.0012 | +0.0218 | **+0.0737** | 36/60 |
| 1 session | -0.0304 | +0.0032 | **+0.0805** | 30/59 |
| 5 sessions | -0.0232 | -0.0178 | -0.0023 | 56/59 |

### 3.3 Interpretation

V1 has no useful ranking ability. Its 4-hour IC is effectively zero, while its daily and weekly ICs are negative. Restricting the calculation to active V1 signals does not improve the result.

V2 analytical shows weak positive forecasting information at the 4-hour horizon. Its daily IC is approximately zero, and its weekly IC is negative.

The V2 actionable gate behaves differently by horizon. At the 4-hour and daily horizons, it produces sparse but materially stronger active-only IC. At the weekly horizon, it remains active on most dates but produces approximately zero IC.

This suggests that the gate may identify higher-quality short-horizon evidence, but does not support using the same gating parameters across all horizons. The short-horizon active-only samples remain too small for a firm statistical conclusion.

## 4. Portfolio Results

### 4.1 Long-only net cumulative return

| Horizon | V1 | V2 Analytical | V2 Actionable |
|---|---:|---:|---:|
| 4 hours | -17.10% | +3.08% | **+5.51%** |
| 1 session | -12.35% | **+17.53%** | +8.48% |
| 5 sessions | -8.82% | **+15.59%** | +4.92% |

### 4.2 Long-short gross and net cumulative return

| Horizon | Model | Gross Return | Net Return at 10bps |
|---|---|---:|---:|
| 4 hours | V1 | -3.93% | -9.98% |
| 4 hours | V2 analytical | +3.41% | -5.44% |
| 4 hours | V2 actionable | +3.00% | -1.96% |
| 1 session | V1 | -8.99% | -14.90% |
| 1 session | V2 analytical | +9.75% | +0.59% |
| 1 session | V2 actionable | +5.53% | +0.64% |
| 5 sessions | V1 | -10.03% | -15.47% |
| 5 sessions | V2 analytical | +6.99% | -1.87% |
| 5 sessions | V2 actionable | -1.98% | -8.38% |

## 5. Why Portfolio Returns and IC Diverge

V2 produces positive long-only returns even when its all-universe IC is weak. This does not establish broad cross-sectional forecasting ability.

The divergence may be explained by:

- positive market beta during the recent sample;
- concentration in technology, momentum, volatility, or other systematic exposures;
- useful ranking only in the extreme tails of the signal distribution;
- noisy ordering among the middle 80 to 90 stocks;
- a small number of stocks or dates contributing most of the return;
- survivorship bias from using a current stock universe.

The daily V2 analytical result illustrates this issue clearly. Long-only net return is `+17.53%`, but all-universe IC is only `+0.0020`. Its long-short gross return is `+9.75%`, but only `+0.59%` remains after the 10bps cost assumption.

The most appropriate current interpretation is possible tail-selection value, not a stable monotonic factor.

## 6. Turnover and Transaction Costs

### 6.1 Average double-sided long-only turnover

| Horizon | V1 | V2 Analytical | V2 Actionable |
|---|---:|---:|---:|
| 4 hours | 82.6% | 145.3% | 82.2% |
| 1 session | 93.0% | 146.7% | 90.3% |
| 5 sessions | 87.0% | 144.6% | 120.5% |

V2 analytical replaces approximately 145% of portfolio notional per rebalance period. Across the experiment, estimated long-only transaction costs are approximately:

- 8.72 percentage points at the 4-hour horizon;
- 8.65 percentage points at the daily horizon;
- 8.53 percentage points at the weekly horizon.

Long-short costs are similarly between approximately 8.6 and 9.0 percentage points.

The main portfolio-level issue is therefore not merely whether the pattern signal contains information, but whether that information is strong and persistent enough to cover the turnover required to capture it.

## 7. Horizon-Level Assessment

### 7.1 Four-hour horizon

- V1 is ineffective.
- V2 analytical retains weak positive IC.
- V2 actionable has encouraging but sparse active-only IC.
- Both V2 variants generate positive long-short gross returns, but negative net returns after costs.
- The current 30-minute Yahoo Finance sample does not satisfy a six-month client requirement.

The 4-hour horizon is the strongest candidate for continued pattern research, subject to better historical data and turnover control.

### 7.2 One-trading-session horizon

- V1 is clearly ineffective.
- V2 analytical has approximately zero all-universe IC.
- V2 actionable shows possible active-tail filtering ability.
- Both V2 variants retain only approximately 0.6% long-short net return after costs.
- Strong long-only performance likely contains substantial systematic exposure.

The daily signal may contain tail-selection information, but is not yet a validated cross-sectional factor.

### 7.3 Five-trading-session horizon

- V1 and V2 all-universe ICs are ineffective.
- V2 actionable active-only IC is also approximately zero.
- V2 analytical long-short gross return is positive but becomes negative after costs.
- V2 actionable is negative before transaction costs in the long-short portfolio.

There is currently no credible evidence of weekly pattern alpha. Positive long-only returns do not alter that conclusion.

## 8. Overall V1 Versus V2 Assessment

V2 is materially better than V1:

- V2 analytical has positive 4-hour IC while V1 is neutral.
- V2 actionable has positive daily IC while V1 is negative.
- V2 produces better long-only and long-short gross returns across the tested horizons.
- V2 explicitly represents AOI evidence, pattern lifecycle, matching, candidate confidence, and abstention.

However, V2 is not yet demonstrated to be a stable tradable alpha:

- absolute IC remains low;
- short-horizon actionable samples are sparse;
- the weekly signal is ineffective;
- long-only results may reflect market and factor exposure;
- most long-short gross return is consumed by turnover costs;
- the current universe introduces survivorship bias.

The appropriate conclusion is:

> V2 is a substantially more coherent and promising research signal than V1, but the current evidence does not yet support direct production trading.

## 9. Recommended Next Steps

### 9.1 Computation architecture

- Implement a point-in-time pivot event cache.
- Add AOI lifecycle caching.
- Store pattern formed, confirmed, invalidated, breakout, and expiry events.
- Use the balanced-60 outputs as an equivalence benchmark for the incremental engine.
- Replace repeated full-window detector replay with incremental updates for new bars.

### 9.2 Signal diagnostics

- Measure decile and quantile future returns.
- Report top-minus-bottom spread for every decision date.
- Calculate stock-level contribution and leave-one-stock-out sensitivity.
- Measure sector, beta, momentum, size, and volatility exposure.
- Add bootstrap confidence intervals for IC and portfolio return.
- Run cost sensitivity at 0, 5, 10, and 20bps.
- Test rank buffers, entry/exit hysteresis, minimum holding periods, and turnover penalties.

### 9.3 Horizon-specific design

- Continue validating the actionable gate for 4-hour and daily signals.
- Revisit pattern duration, expiry, and confidence rules for weekly signals.
- Do not assume one gate configuration should apply to every horizon.

## 10. Final Conclusions

1. V1 does not demonstrate useful forecasting ability at any tested horizon.
2. V2's improvement over V1 persists beyond the original 20-period pilot.
3. V2 analytical contains weak positive all-universe information at the 4-hour horizon.
4. V2 actionable may identify sparse short-horizon tail opportunities.
5. Neither V1 nor V2 demonstrates credible weekly pattern alpha.
6. Positive V2 long-only returns are not sufficient evidence of alpha.
7. Excessive turnover removes most of the positive long-short gross return.
8. The next stage should prioritize incremental event caching, longer-history testing, exposure analysis, and turnover-aware portfolio construction.
