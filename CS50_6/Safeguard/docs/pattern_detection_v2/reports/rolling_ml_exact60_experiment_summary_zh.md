# Pattern Aggregation ML Exact-60 Experiment Summary

## 1. Executive summary

This experiment replaces only the V2 rule-based aggregation engine. Pattern
detection, AOI evidence, Pattern-AOI matching, candidate generation, transaction
cost, portfolio construction, and execution timing remain unchanged.

The final comparable experiment contains:

- 112-universe target stocks, subject to data availability by horizon.
- 49,330 reusable candidate-level feature rows.
- Eight fixed model variants: three Ridge, two Elastic Net, and three LightGBM.
- Three future-return targets per decision horizon.
- Exactly 60 common evaluation decisions for every target within a horizon.
- Next-open execution, double-sided drift-aware turnover, and 10 bps cost.
- Separate predictive-IC and default-rebalance portfolio evaluations.

The strongest statistical result is daily `future_2d` with Balanced Elastic Net:
mean Spearman IC 0.0323, ICIR 0.3071, and positive IC in 63.3% of decisions. This
is directionally encouraging but not sufficient evidence of a stable factor due to
the short 60-session test.

Weekly LightGBM produces much stronger long-only returns than V2 rule aggregation,
but its best mean IC is only 0.0068. The weekly result therefore supports further
tail-selection research, not a conclusion that broad cross-sectional prediction is
already effective.

## 2. Exact evaluation calendars

| Horizon | Decisions | Start | End | Models | Targets |
|---|---:|---|---|---:|---:|
| 1 trading session | 60 | 2026-05-08 | 2026-08-04 | 8 | 3 |
| 5 trading sessions | 60 | 2025-05-30 | 2026-07-17 | 8 | 3 |

The common calendars are selected from decisions for which every target label is
observable. Existing predictions were retained and only missing early decisions
were fitted:

| Horizon | Short target | Middle target | Long target |
|---|---:|---:|---:|
| Daily | 2 backfilled | 1 backfilled | 0 backfilled |
| Weekly | 2 backfilled | 1 backfilled | 0 backfilled |

This reduced the alignment run from hours to approximately 7.5 minutes.

## 3. Predictive IC results

### 3.1 Daily horizon

| Prediction target | Best variant | Mean Spearman IC | ICIR | Positive ratio |
|---|---|---:|---:|---:|
| Future 4h | Elastic Net Balanced | 0.0106 | 0.0791 | 50.0% |
| Future 1d | Elastic Net Balanced | 0.0230 | 0.2231 | 53.3% |
| Future 2d | Elastic Net Balanced | **0.0323** | **0.3071** | **63.3%** |

The ordering is economically plausible: the V2 candidate evidence appears too slow
for a four-hour target, while one- and two-day labels provide more time for pattern
information to resolve. However, the result covers only 60 sessions and may be
specific to the recent market regime.

### 3.2 Weekly horizon

| Prediction target | Best variant | Mean Spearman IC | ICIR | Positive ratio |
|---|---|---:|---:|---:|
| Future 1d | Elastic Net Sparse | -0.00095 | -0.0082 | 50.0% |
| Future 5d | LightGBM Shallow | 0.00451 | 0.0321 | 51.7% |
| Future 10d | LightGBM Interaction | **0.00680** | 0.0451 | 53.3% |

These IC values are economically close to zero. LightGBM being the best weekly
family is consistent with the hypothesis that long-horizon pattern interactions are
nonlinear, but the absolute magnitude does not establish a general ranking signal.

## 4. Portfolio results

### 4.1 Best long-only result by target

| Horizon | Target | Best variant | Net return | Sharpe | Avg turnover |
|---|---|---|---:|---:|---:|
| Daily | Future 4h | LightGBM Balanced | 21.43% | 4.08 | 1.369 |
| Daily | Future 1d | LightGBM Balanced | 16.66% | 2.89 | 1.167 |
| Daily | Future 2d | Elastic Net Balanced | 27.90% | 6.17 | 0.818 |
| Weekly | Future 1d | LightGBM Balanced | 43.35% | 1.64 | 1.238 |
| Weekly | Future 5d | LightGBM Shallow | 76.93% | 2.04 | 0.859 |
| Weekly | Future 10d | LightGBM Shallow | 74.74% | 1.84 | 0.768 |

The daily Sharpes should not be interpreted literally as long-run expected Sharpes.
They annualize approximately three months of evaluation returns and are highly
sensitive to the recent US equity regime.

### 4.2 Best long-short result by target

| Horizon | Target | Best variant | Net return | Sharpe |
|---|---|---|---:|---:|
| Daily | Future 4h | LightGBM Balanced | 5.10% | 2.03 |
| Daily | Future 1d | LightGBM Shallow | -0.55% | -0.11 |
| Daily | Future 2d | Elastic Net Balanced | 8.86% | 3.94 |
| Weekly | Future 1d | Ridge alpha 1 | 3.41% | 0.36 |
| Weekly | Future 5d | LightGBM Shallow | 16.33% | 1.05 |
| Weekly | Future 10d | LightGBM Shallow | 10.97% | 0.69 |

Long-short results are materially weaker than long-only results, especially weekly.
This indicates that a substantial part of long-only performance may come from market,
sector, style, or concentrated winner exposure rather than a symmetric pattern alpha.

## 5. Why weekly LightGBM can earn money with near-zero IC

Mean cross-sectional IC measures monotonic ranking quality across the full universe.
The portfolio uses only the top and bottom tails. Therefore low IC and positive
portfolio return can coexist when:

1. The model identifies a small top tail but ranks the middle of the universe poorly.
2. A few concentrated winners dominate the long portfolio.
3. The score carries market, sector, size, momentum, or volatility exposure.
4. Short predictions are weak while long selections participate in a rising market.
5. The observed winner is selected from many model-target combinations and benefits
   from multiple-testing luck.

The exact-60 results are consistent with one or more of these mechanisms. They do
not yet distinguish among them.

## 6. Rule-based V2 reference

The earlier V2 reference used a nearby but not identical 60-decision calendar, so
the comparison below is directional rather than a strict paired test.

| Horizon | V2 output | Mean IC | Long-only net | Long-short net |
|---|---|---:|---:|---:|
| Daily | Actionable | 0.0119 | 8.48% | 0.64% |
| Daily | Analytical | 0.0020 | 17.53% | 0.59% |
| Weekly | Actionable | -0.0037 | 4.92% | -8.38% |
| Weekly | Analytical | -0.0172 | 15.59% | -1.87% |

ML aggregation improves the best observed daily and weekly portfolios and produces
a stronger daily two-day IC. Weekly broad-ranking IC, however, remains effectively
zero. The experiment therefore supports replacing fixed human aggregation weights
for continued research, but not yet production promotion.

## 7. 4h status

The frozen Yahoo 30-minute dataset supplies 97 schedule points. After the required
260-bar detector warm-up, only about 65 decision points have valid candidate
features. Holding out 60 evaluation decisions leaves fewer than the minimum 20
rolling-training decisions.

A formal 4h ML backtest under the same 60-decision protocol is therefore not
statistically or operationally available from this dataset. Reducing the evaluation
set would produce an exploratory result, not a comparable formal result. Longer
intraday data is the preferred solution.

## 8. Reliability limitations

- Daily evaluation covers only 60 sessions in a recent market regime.
- Weekly evaluation covers 60 weekly decisions, but only one broad regime path.
- The universe is current and may contain survivorship bias.
- Yahoo data is adjusted and convenient, not institutional execution data.
- No sector, beta, size, momentum, or volatility neutralization is applied.
- No confidence intervals, block bootstrap, or multiple-testing correction is applied.
- Model variants are fixed, but selecting the best among 24 combinations per horizon
  still creates selection bias.
- Risk management and stop-loss logic remain intentionally absent.

## 9. Data artifacts

- `artifacts/ml_aggregation/rolling_exact60/exact60_model_comparison.csv`
- `artifacts/ml_aggregation/rolling_exact60/backfill_manifest.json`
- `artifacts/ml_aggregation/rolling_exact60/1_session/exact_ml_signals.csv.gz`
- `artifacts/ml_aggregation/rolling_exact60/5_sessions/exact_ml_signals.csv.gz`
- `artifacts/ml_aggregation/rolling_exact60/*/predictive_ic_by_timestamp.csv`
- `artifacts/ml_aggregation/rolling_exact60/*/strategy_evaluation/metrics.json`

## 10. Interpretation boundary

The defensible conclusion is not that LightGBM has solved weekly prediction. The
defensible conclusion is:

- ML aggregation is operationally feasible using cached V2 candidates.
- Daily two-day aggregation contains the clearest preliminary ranking evidence.
- Weekly LightGBM has potentially useful tail-selection behaviour.
- Weekly full-universe ranking remains unproven.
- Longer data and exposure diagnostics are required before choosing a production
  model or designing multi-target aggregation.
