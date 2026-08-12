# Weekly LightGBM Reliability Protocol v1.0

## Status

Frozen before the long-history experiment.

Protocol ID: `weekly-lgbm-reliability-v1.0`

Any later change to model parameters, target definitions, portfolio construction,
universe rules, costs, or primary metrics must create a new protocol version and
must not overwrite the v1.0 results.

## 1. Research objective

Test whether weekly LightGBM aggregation provides stable and economically useful
winner-selection information beyond the V2 rule-based signal and a simple 20-day
cross-sectional momentum baseline.

The experiment is designed to challenge, rather than confirm, the current result.
It must distinguish broad ranking power, top-tail selection, momentum replication,
market exposure, and concentrated-winner effects.

## 2. Frozen hypotheses

### Primary hypothesis

`lightgbm_shallow` trained on future five-trading-day cross-sectional excess return
produces a higher net top-10 excess return than 20-day cross-sectional momentum over
the available weekly history.

### Secondary hypothesis

The LightGBM signal retains positive top-tail spread and portfolio performance after
accounting for 20-day momentum and broad market exposure.

### Tail hypothesis

LightGBM may identify a profitable top tail without producing a strong monotonic
ranking over the full universe. Low full-universe IC does not reject this hypothesis,
but positive tail metrics must be persistent across subperiods and not driven by a
small number of stocks.

## 3. Data and universe

| Item | Frozen definition |
|---|---|
| Price interval | Adjusted daily OHLCV |
| Maximum history | All available frozen daily history, approximately ten years |
| Decision frequency | Weekly |
| Decision timestamp | Last market close of each trading week |
| Execution timestamp | First available market open strictly after the decision |
| Exit | Next weekly rebalance open for strategy returns |
| Universe | Existing composite pool built from Nasdaq and S&P 500 constituents across eras |
| Minimum cross-section | 30 eligible stocks |
| Missing observations | No forward filling of price, feature, target, or signal values |
| New listings | Enter only after all detector and model warm-up requirements are satisfied |

The composite universe reduces, but does not eliminate, survivorship and historical
membership bias. Results must be labelled retrospective robustness evidence rather
than a fully point-in-time constituent backtest.

Every paired comparison must use the same decision timestamps and the same eligible
stock cross-section. A model or baseline may not gain an advantage from evaluating a
different set of assets.

## 4. Pattern feature production

Only the weekly V2 pattern pipeline is computed for the long-history extension.

| Component | Rule |
|---|---|
| Detector | Existing frozen V2 detector versions |
| AOI evidence | Existing frozen V2 AOI implementation |
| Pattern-AOI matcher | Existing frozen matcher |
| Candidate engine | Existing `PatternSignalCandidateV2` |
| Detector warm-up | Existing 252-bar minimum and 282-bar rolling window |
| Feature vocabulary | Static, versioned pattern and family vocabulary from the frozen code |
| Feature fitting | No target-dependent feature selection |
| Cache identity | Horizon, ticker, decision time, source version, and pipeline versions |

The feature schema may not be inferred from future target outcomes. Pattern and
family columns are fixed from the known detector ontology before fitting models.

## 5. Models and targets

### Primary model

| Item | Frozen value |
|---|---|
| Variant | `lightgbm_shallow` |
| Target | Future 5-trading-day cross-sectional excess return |
| Training window | Most recent 104 eligible weekly decisions |
| Minimum training history | 52 eligible weekly decisions |
| Retraining | Every weekly decision |
| Random seed | 5703 |
| Hyperparameters | Existing `ml-model-grid-v1` shallow parameters |

### Secondary model diagnostics

| Variant or target | Role |
|---|---|
| `lightgbm_balanced`, future 5d | Robustness variant |
| `lightgbm_interaction`, future 5d | Robustness variant |
| `lightgbm_shallow`, future 1d | Target-duration diagnostic |
| `lightgbm_shallow`, future 10d | Target-duration diagnostic |

Secondary results are exploratory and may not replace the primary model after the
results are observed. Ridge and Elastic Net are not rerun as primary competitors in
this reliability experiment.

Target labels can enter a rolling training set only when their complete target end
is strictly earlier than the prediction decision. Training clipping, imputation, and
all fitted transformations use only the rolling training window.

## 6. Frozen baselines

### V2 rule-based baselines

- V2 Analytical aggregation.
- V2 Actionable aggregation.

These summaries are reconstructed from the same candidate snapshots and evaluated
on exactly the same dates and eligible assets as LightGBM.

### Primary tradable baseline

Twenty-trading-day cross-sectional momentum:

```text
momentum_20d(t) = adjusted_close(t) / adjusted_close(t - 20 sessions) - 1
```

Momentum is observed at the weekly decision close, ranked across the eligible
cross-section, and traded at the next market open.

### Market and universe references

- Weekly rebalanced equal-weight eligible universe.
- SPY buy-and-hold return over the same strategy dates.
- QQQ buy-and-hold return over the same strategy dates.

SPY and QQQ are attribution references, not alternative model-selection candidates.

## 7. Portfolio definitions

### Primary fixed-rank portfolios

| Portfolio | Construction |
|---|---|
| Long-only | Fully invested, equal-weight top 10 |
| Long-short | 50% equal-weight top 10 and 50% equal-weight bottom 10 short |
| Rebalance | Every weekly execution timestamp |
| Weight drift | Drift holdings by realized asset returns before measuring turnover |
| Cost | 10 bps multiplied by double-sided L1 turnover |

No score-sign gate is used in the primary portfolio. This isolates ranking and tail
selection from exposure timing.

### Secondary actionable portfolio

The existing positive-score long and negative-score short gates are retained as a
production-style diagnostic. Its changing gross exposure must be reported and may
not replace the fixed-rank primary result.

Gross performance and net performance after 10 bps are reported. No alternative
cost rate is used for primary conclusions.

## 8. Primary metrics

### Primary predictive metric

Mean weekly top-10 return minus the equal-weight eligible-universe return, net of
the incremental portfolio turnover cost.

### Primary strategy metric

Net fixed-rank long-short Sharpe and cumulative return versus the 20-day momentum
long-short portfolio on paired weekly observations.

### Required tail metrics

- Top-10 minus universe mean return and cumulative return.
- Top-decile minus universe spread.
- Top-decile minus bottom-decile spread.
- Fraction of predicted top 10 entering the realized top quartile.
- Fraction of predicted top 10 entering the realized top decile.
- Bottom-10 realized underperformance.
- Decile-return monotonicity.

### Required full-ranking metrics

- Mean Spearman IC.
- Median Spearman IC.
- ICIR.
- IC positive ratio.
- Pearson IC.
- Rolling 52-week IC.
- Calendar-year IC.

## 9. Portfolio reliability metrics

- Gross and net cumulative return.
- CAGR.
- Annual volatility.
- Sharpe and Sortino ratios.
- Maximum drawdown and Calmar ratio.
- Win rate and worst week.
- Average and total double-sided turnover.
- Total estimated cost.
- Average gross and net exposure.
- Average number of positions.
- Consecutive losing periods.
- Tracking error and information ratio versus SPY and QQQ.

Annualized statistics must always be accompanied by sample length and non-annualized
cumulative results.

## 10. Statistical inference

| Test | Frozen setting |
|---|---|
| Paired comparisons | Same weekly decisions and eligible cross-sections |
| HAC inference | Newey-West with lag 4 |
| Bootstrap | Moving-block bootstrap |
| Bootstrap block length | 13 weeks |
| Bootstrap repetitions | 10,000 |
| Confidence level | 95% |
| Regime minimum | At least 26 weekly observations before reporting a regime metric |

Confidence intervals are required for mean IC, top-10 excess return, long-short mean
return, and the LightGBM-minus-momentum paired return difference.

Secondary model and target results are labelled exploratory. The primary hypothesis
is evaluated only with `lightgbm_shallow` and the future-5d target.

## 11. Return-source diagnostics

### Momentum relationship

- Weekly Spearman correlation between LightGBM score and 20-day momentum rank.
- Top-10 overlap count and Jaccard similarity.
- Paired return difference between LightGBM and momentum portfolios.

### Residual signal

Run a diagnostic cross-sectional residualization of LightGBM scores against
available point-in-time controls:

- 20-day momentum.
- 60-day momentum.
- Realized volatility.
- Rolling market beta where history is sufficient.
- Sector indicators only when historically available without lookahead.

The residual strategy is diagnostic and does not replace the frozen primary signal.

### Concentration

- Contribution of the top 1, top 3, top 5, and top 10 stocks to total P&L.
- Performance after removing the ex-post top 1, top 3, and top 5 contributors,
  explicitly labelled as a concentration stress test rather than a tradable result.
- Number of distinct stocks contributing positively by year.
- Maximum single-name contribution.

### Market and regime exposure

- SPY and QQQ beta and alpha regressions.
- Performance when SPY is above or below its 200-day moving average.
- Performance when SPY 20-day return is positive or negative.
- High- and low-realized-volatility periods.
- Market drawdown periods.
- Calendar-year and rolling 52-week results.

Every regime variable must be observable at the decision timestamp.

## 12. Lookahead and integrity checks

- Signal features include data no later than the weekly decision close.
- Trades occur only at the first later market open.
- Future-return labels never enter a fit before their target end.
- Corporate-action-adjusted prices are used consistently.
- No missing prices or features are forward-filled.
- Baselines and models share the same eligible cross-section.
- Duplicate model-ticker-decision predictions are forbidden.
- Every output records source-data, feature, model, target, and protocol versions.
- Resumed calculations reuse only version-compatible snapshots and predictions.

## 13. Interpretation rules

The primary weekly signal is considered supported only if all conditions hold:

1. Net top-10 excess return is positive with a 95% block-bootstrap interval that
   does not materially depend on a few weeks.
2. LightGBM beats 20-day momentum on paired returns with stable subperiod behaviour.
3. Fixed-rank long-short results remain economically positive after 10 bps cost.
4. Tail spreads are positive across multiple calendar subperiods.
5. Performance does not disappear after basic momentum and market-exposure diagnostics.
6. P&L is not overwhelmingly explained by a small number of stocks.

Strong long-only return alone is insufficient. Near-zero full-universe IC is
acceptable only when persistent and statistically supported tail-selection metrics
confirm the stated tail hypothesis.

## 14. Known limitations

- The composite historical-index universe reduces but does not eliminate survivorship bias.
- Historical constituent entry and exit dates are not fully point-in-time verified.
- Yahoo adjusted prices are research data rather than institutional execution data.
- The final 60-week period has already influenced the choice of the primary model.
- The long-history run is retrospective robustness evidence, not untouched prospective OOS evidence.
- Risk management and stop-loss logic remain outside this signal-isolation experiment.

The next genuine untouched test is prospective paper trading after this protocol is frozen.
