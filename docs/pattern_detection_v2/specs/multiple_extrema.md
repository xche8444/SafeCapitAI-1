# Double and Triple Top/Bottom V2 Specification

## Scope

This specification covers Double Top, Double Bottom, Triple Top, and Triple Bottom.
V1 detectors remain unchanged.

## Causal structures

- Double Top: `High-Low-High`
- Double Bottom: `Low-High-Low`
- Triple Top: `High-Low-High-Low-High`
- Triple Bottom: `Low-High-Low-High-Low`
- Every pivot must be fractal-confirmed before it can enter the structure.

## Required pre-trend

- Top patterns require structural uptrend evidence before the first top.
- Bottom patterns require structural downtrend evidence before the first bottom.
- Four preceding market-structure points are used by default.

## Repeated-extrema zone

- The repeated tops or bottoms form an ATR-normalized zone, not one exact price.
- The default maximum deviation from the median zone level is 0.50 ATR.
- Touches must be separated by alternating retracement pivots.
- Every leg must span at least two candles.

## Retracement and spacing

- Every intermediate retracement must reach at least 0.75 ATR.
- Double-pattern span must be at least 6 candles.
- Triple-pattern span must be at least 12 candles.
- Maximum pattern span is 160 candles.
- Minimum time symmetry is 0.30.

## Neckline

- Double patterns use the single intermediate retracement as a horizontal neckline.
- Triple patterns fit a line through both intermediate retracements.
- Maximum triple-pattern neckline slope is 0.15 ATR per candle.

## Lifecycle

- Final repeated extreme confirmed: `awaiting_confirmation`.
- Closed-candle neckline breakthrough: `confirmed`.
- Rapid close back through the neckline: `failed_breakout`.
- Close beyond the repeated-extrema invalidation level first: `invalidated`.
- No confirmation within 20 candles: `expired`.

## Explainability output

- Labelled tops/bottoms and intermediate peaks/troughs
- Repeated-extrema zone and ATR deviation
- Neckline equation
- Independent leg widths and time symmetry
- Retracement depths in ATR
- Structural pre-trend sequence
- Breakthrough evidence, invalidation, and measured target

## Initial confidence components

- Geometry and retracement quality: 35%
- Pivot quality: 15%
- Time symmetry: 15%
- Structural pre-trend alignment: 20%
- Breakthrough quality: 15%

All thresholds and weights are initial versioned values and require baseline testing.
