# Channel V2 Specification

## Market-state semantics

- A channel is confirmed when its causal pivots, parallel boundaries, trend, width,
  and containment pass validation.
- A channel does not require breakout to exist.
- Boundary interactions are separate events attached to the channel state.
- A valid closed-candle boundary break ends the current channel state.

## Ascending Channel

- Structural uptrend before the channel.
- Upper and lower slopes at least +0.02 ATR per candle.
- Direction while active: bullish market state.

## Descending Channel

- Structural downtrend before the channel.
- Upper and lower slopes at most -0.02 ATR per candle.
- Direction while active: bearish market state.

## Shared geometry

- Six to twelve causal pivots.
- At least three touches per side.
- Span: 15 to 200 candles.
- Minimum leg width: two candles.
- Parallel slope gap: no more than 0.03 ATR per candle.
- Boundary error: no more than 0.50 ATR.
- Width change: no more than 30%.
- Close containment: at least 80%.

## Events

- Inside channel
- Upper boundary test
- Lower boundary test
- Failed breakthrough and re-entry
- Upside breakout
- Downside breakdown

All parameters are initial versioned values and require baseline testing.
