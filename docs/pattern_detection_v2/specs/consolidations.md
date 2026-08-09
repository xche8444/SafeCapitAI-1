# Triangle and Rectangle V2 Specification

## Scope

This specification covers Ascending Triangle, Descending Triangle, Symmetrical
Triangle, and Rectangle. V1 detectors remain unchanged.

## Structure before direction

- Every shape is first represented as a neutral consolidation structure.
- A wick beyond a boundary is only a test.
- Actual direction is assigned by the first valid closed-candle breakthrough.
- Registry metadata must not replace the actual breakthrough direction.

## Shared geometry

- Six to ten alternating causal pivots.
- At least three high and three low touches.
- Pattern span: 12 to 160 candles.
- Every pivot leg: at least two candles.
- At least 80% of closes must remain inside the fitted structure.
- Sloped-boundary maximum error: 0.50 ATR.
- Triangle contraction: at least 20%.

## Ascending Triangle

- Horizontal resistance within 0.03 ATR per candle.
- Rising support of at least 0.02 ATR per candle.
- Structural uptrend is required before the consolidation.
- Expected breakthrough is bullish, but a bearish lower-boundary break is retained.

## Descending Triangle

- Falling resistance of at least 0.02 ATR per candle.
- Horizontal support within 0.03 ATR per candle.
- Structural downtrend is required before the consolidation.
- Expected breakthrough is bearish, but a bullish upper-boundary break is retained.

## Symmetrical Triangle

- Falling upper boundary and rising lower boundary.
- No fixed directional pre-trend requirement.
- Direction is entirely determined by actual breakthrough.

## Rectangle

- Horizontal support and resistance zones.
- Height between 0.75 and 8.00 ATR.
- No fixed direction before breakthrough.

## Lifecycle

- Structure complete: `awaiting_confirmation` with neutral direction.
- Valid upper close: `confirmed` bullish.
- Valid lower close: `confirmed` bearish.
- Rapid re-entry: `failed_breakout`.
- No breakthrough within 20 candles: `expired`.

All thresholds are initial versioned values and require baseline testing.
