# Cross-Sectional Percentile Calibration V1

## 1. Client-facing purpose

The raw multi-horizon aggregation score is a model output, not a percentage. Ridge, LightGBM, and the V2 rule engine produce different score dispersions, so the same displayed number does not have the same meaning across models.

Calibration V1 converts the raw composite score into a stable 0-100 relative-strength scale.

## 2. Formula

At each decision time, scores are ranked separately within each model family across all valid assets:

`percentile_score = 100 * (rank - 1) / (valid_asset_count - 1)`

- Ranking is ascending: the weakest forecast approaches 0 and the strongest approaches 100.
- Ties receive the average rank.
- Missing assets are excluded from that decision's denominator.
- Only current OOS forecasts are used. Future returns are never used in calibration.

## 3. Exact interpretation

An asset with score 82 has a stronger current multi-horizon forecast than approximately 82% of the valid research universe.

It does not mean:

- an 82% probability of a price increase;
- an expected return of 82%;
- that the asset has strong absolute expected performance;
- that the score is comparable after changing the asset universe.

Recommended product names are `Relative Opportunity Score` or `Relative Bullish Strength`.

## 4. Why this simple method is useful

- Deterministic and easy to explain.
- No additional trainable parameters.
- No future-data leakage.
- Invariant to monotonic rescaling of the raw model output.
- Gives Ridge, LightGBM, and rule scores a common threshold language.
- Preserves same-date cross-sectional ordering and Spearman IC.

## 5. Important limitation

The method always creates high-ranked assets. If every stock has a negative absolute forecast, one stock still receives a score near 100. The score therefore supports relative selection or relative-strength gating, not pure market timing.

If the client later requires an absolute investment signal, add one of the following without replacing this relative score:

- rolling probability calibration for positive future return;
- a market-direction or regime overlay;
- a separate absolute expected-return score;
- a two-axis display containing both absolute direction and relative opportunity.

## 6. Strategy thresholds after calibration

| Variant | Entry | Exit | Interpretation |
| --- | ---: | ---: | --- |
| Loose | 60 | 40 | Enter top 40%; exit bottom 40% |
| Primary | 70 | 50 | Enter top 30%; exit below median |
| Strict | 80 | 60 | Enter top 20%; exit below top 40% |

All strategies retain fixed per-ticker capital sleeves, next-tradable-bar execution, and 10bps costs. Thresholds are chosen from score semantics rather than optimized against the short test return.

## 7. Data fields

The calibrated signal artifact preserves:

- `raw_score`
- `raw_signal_strength`
- `calibrated_score`
- `score`
- `calibration_universe_size`
- `calibration_method`

This keeps research reproducible and prevents the display transform from being mistaken for improved alpha.
