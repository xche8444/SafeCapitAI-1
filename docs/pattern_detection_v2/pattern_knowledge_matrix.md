# Pattern Knowledge V2 - Customer Editable Settings

The runtime source of truth is
`CS50_6/Safeguard/pipeline/v2/pattern_knowledge_v2.json`.

## Source labels

| Label | Meaning |
| --- | --- |
| `client_document` | Explicit financial requirement in the supplied PDF |
| `initial_assumption` | Transparent first rule requiring backtest calibration |
| `engineering_override` | Software design decision, not a financial claim |

## Client financial rules retained

- Closed candles only.
- Valid AOI required before an entry decision.
- H4 for analysis/confirmation and M30 for entry refinement.
- Daily AOI as primary reference and Weekly AOI as higher-timeframe context.
- Forex AOI width up to 60 pips and stop buffer of 5-10 pips.

## Engineering override

- The legacy latest 3-5 pattern restriction is disabled.
- Every pattern occurrence has a stable candidate ID and explicit lifecycle.
- Aggregation will use all candidates active at the evaluation timestamp.

## Initial profile settings

| Profile | Duration | Structure | Confirmation | AOI | Trend |
| --- | --- | ---: | ---: | ---: | ---: |
| Directional candlestick | 1-5 bars | 0.35 | 0.15 | 0.35 | 0.15 |
| Neutral candlestick | 1-3 bars | 0.40 | 0.10 | 0.30 | 0.20 |
| Chart reversal | 0.25-1.00 formation span | 0.35 | 0.35 | 0.15 | 0.15 |
| Continuation | 0.50-2.00 formation span | 0.30 | 0.35 | 0.15 | 0.20 |
| Consolidation breakout | 0.20-0.75 formation span | 0.30 | 0.40 | 0.10 | 0.20 |
| Harmonic | 0.20-0.75 formation span | 0.40 | 0.25 | 0.25 | 0.10 |
| Market state | Until invalidation/breakout | 0.55 | 0.10 | 0.10 | 0.25 |

All duration multipliers, weights, bonuses, penalties, and safety caps are initial
assumptions rather than validated profitability parameters. Change the JSON version
whenever settings are changed so historical results remain reproducible.
