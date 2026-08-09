# Harmonic Patterns V2 Specification

## Shared lifecycle

- A candidate requires five alternating, causally confirmed pivots.
- Pattern span is 20 to 600 candles.
- Passing Fibonacci ratios creates an `AWAITING_CONFIRMATION` structure, not a
  trading signal.
- The terminal Fibonacci rule defines a Potential Reversal Zone (PRZ).
- Confirmation requires a closed candle beyond the terminal candle extreme by
  0.05 ATR within 10 candles.
- A close through the far side of the PRZ by 0.10 ATR invalidates the candidate.

## Initial ratio ranges

| Pattern | Required ratios |
| --- | --- |
| Gartley | AB/XA 0.568-0.668; BC/AB 0.382-0.886; CD/BC 1.272-1.618; AD/XA 0.736-0.836 |
| Bat | AB/XA 0.382-0.500; BC/AB 0.382-0.886; CD/BC 1.618-2.618; AD/XA 0.836-0.936 |
| Butterfly | AB/XA 0.706-0.866; BC/AB 0.382-0.886; CD/BC 1.618-2.240; AD/XA 1.270-1.618 |
| Crab | AB/XA 0.382-0.618; BC/AB 0.382-0.886; CD/BC 2.240-3.618; AD/XA 1.518-1.718 |
| Cypher | AB/XA 0.382-0.618; XC/XA 1.272-1.414; CD/XC 0.736-0.836 |
| Shark | XB/XA 1.130-1.618; OC/OX 0.826-0.946 |

Butterfly and Crab CD ranges are intentionally separated from the broader V1
ranges. All values are initial versioned hypotheses and require baseline testing.

## Known limitations

- PRZ currently uses the terminal completion ratio plus ATR padding, not an
  intersection of several independent Fibonacci projections.
- Shark preserves the project's existing five-point compatibility convention and
  needs domain validation before production use.
- Volume, AOI confluence, and post-confirmation retests are not included.
- Harmonic results are isolated from persistence, APIs, and final-signal aggregation.
