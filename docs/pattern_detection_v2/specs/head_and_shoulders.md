# Head and Shoulders V2 Specification

## Scope

This specification covers bearish Head and Shoulders and bullish Inverse Head and
Shoulders. The V1 detectors remain unchanged.

## Causal pivot sequence

- Bearish: `High-Low-High-Low-High`
- Bullish inverse: `Low-High-Low-High-Low`
- Every pivot records occurrence and later fractal-confirmation time.
- The structure cannot be published before the right shoulder is confirmed.

## Required pre-trend

- Bearish H&S requires a continuous structural uptrend before the left shoulder.
- Inverse H&S requires a continuous structural downtrend before the left shoulder.
- The default pre-trend evidence contains four preceding market-structure points.
- A fixed-window slope may be added later as separate statistical evidence; it does
  not replace the swing-structure requirement.

## Geometry

- Pattern span: 8 to 120 candles.
- Every leg: at least 2 candles.
- Head prominence over both shoulders: at least 0.50 ATR.
- Shoulder difference: no more than 0.60 ATR.
- Left/right time symmetry: at least 0.35.
- Neckline absolute slope: no more than 0.15 ATR per candle.

## Lifecycle

- Confirmed right shoulder: `awaiting_confirmation`.
- Closed-candle neckline breakthrough of at least 0.05 ATR: `confirmed`.
- Close back inside within the configured failure window: `failed_breakout`.
- Close beyond the head before neckline confirmation: `invalidated`.
- No confirmation within 20 candles: `expired`.

## Direction

- Bearish H&S direction is bearish only after a bearish neckline breakthrough.
- Inverse H&S direction is bullish only after a bullish neckline breakthrough.
- Registry metadata must not overwrite detector direction.

## Explainability output

- LS, NL1, Head, NL2, and RS pivots
- Pivot occurrence and confirmation times
- Neckline equation and fit score
- Head prominence in ATR
- Shoulder difference in ATR
- Time symmetry
- Pre-trend structure labels
- Breakthrough candle, level, and ATR margin
- Invalidation level and measured-move target

## Initial confidence components

- Geometry: 35%
- Pivot quality: 15%
- Time symmetry: 15%
- Structural pre-trend alignment: 20%
- Breakthrough quality: 15%

These weights and thresholds are versioned initial values, not accepted production
parameters.
