# Candlestick V2 Specification

## Scope

This specification covers the eleven core closed-candle detectors plus a contextual
Rejection Candle interface. V1 detectors remain unchanged.

## Shared rules

- Only closed candles may be evaluated.
- Tiny candles below 0.10 ATR range are ignored.
- Directional reversal patterns require continuous structural pre-trend.
- Doji and Spinning Top remain neutral.
- Pattern direction is never overwritten by registry metadata.
- Gap rules are not mandatory because Crypto and Forex trade differently from
  exchange-session equities.

## Directional patterns

- Bullish Engulfing: downtrend, bearish body, bullish body fully engulfs it.
- Bearish Engulfing: mirrored uptrend structure.
- Hammer: downtrend, small upper body, dominant lower shadow.
- Inverted Hammer: downtrend, small lower body, dominant upper shadow.
- Shooting Star: uptrend, same geometry as Inverted Hammer but bearish context.
- Morning Star: downtrend, strong bearish, small middle, strong bullish penetration.
- Evening Star: mirrored uptrend structure.
- Bullish Harami: downtrend and bullish body inside a strong bearish body.
- Bearish Harami: uptrend and bearish body inside a strong bullish body.

## Neutral patterns

- Doji: body no more than 10% of candle range.
- Spinning Top: body no more than 35% with both shadows at least 20% of range.
- Neutral patterns report context but do not emit bullish or bearish direction.

## Rejection Candle

- Rejection Candle requires an external support or resistance zone.
- A bullish rejection must touch support and close above the zone.
- A bearish rejection must touch resistance and close below the zone.
- The zone may later come from AOI, support/resistance, or another validated source.
- This detector does not discover or select AOIs.

## Initial parameters

- Minimum candle range: 0.10 ATR
- Minimum directional body: 0.20 ATR
- Strong body: 55% of candle range
- Small body: 35% of candle range
- Doji body: 10% of candle range
- Long shadow: 2 times body
- Opposite shadow maximum: 15% of range
- Star penetration: 50% of first body
- Harami inner body maximum: 60% of first body
- Required pre-trend structure points: 4

All thresholds are initial versioned values and require baseline testing.
