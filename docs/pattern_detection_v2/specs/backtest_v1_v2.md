# V1/V2 Pattern Signal Backtest Specification

## Scope

- Compare V1's actual `runner -> scorer -> aggregate_results` signal with V2's
  analytical and AOI-gated aggregation scores.
- Test cross-sectional IC plus Top-10 long-only and Top/Bottom-10 long-short.
- Exclude stop-loss, take-profit, intraperiod invalidation exits, and risk overlays.

## Timing

- Signals use only candles closed at the decision timestamp.
- 4h uses every eight valid 30-minute bars and executes at the next 30-minute open.
- Daily signals use the session close and execute at the next session open.
- Weekly signals use the last session close of each ISO week and execute at the next
  session open.
- Future returns are execution-open to the following rebalance execution-open.

## Costs and holdings

- Double-sided turnover is `sum(abs(target_weight - drifted_pretrade_weight))`.
- Every unit of traded notional costs 10 bps.
- Long-only assigns 10% to each available Top-10 name and leaves unused weight cash.
- Long-short assigns +5% to each Top-10 and -5% to each Bottom-10 name.

## Data

- One immutable adjusted yfinance snapshot is shared by V1 and V2.
- BRK.B is mapped to Yahoo's BRK-B symbol.
- Missing history, missing next opens, and unavailable forward endpoints are skipped.
- The supplied static universe introduces survivorship bias and is suitable only for
  controlled V1/V2 comparison.

## Outputs

- Data availability manifest
- Per-ticker per-decision signals and future returns
- All-universe and active-only Spearman/Pearson IC
- Drift-aware portfolio periods, turnover, costs, equity, and drawdown
- JSON metrics and Markdown comparison report
