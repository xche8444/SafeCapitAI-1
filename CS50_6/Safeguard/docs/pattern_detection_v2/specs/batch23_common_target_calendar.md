# Batch 23: Common Target Evaluation Calendar

## Problem

Each target originally selected its final 60 label-available decisions. Longer
targets lose more observations at the end of the frozen dataset, so the 4h, 1d,
2d or 1d, 5d, 10d experiments covered shifted market dates. Same-target model
comparisons remained valid, but cross-target strategy comparisons were not exact.

## Alignment method

This batch does not refit any model. It loads the completed point-in-time
predictions and takes the intersection of decision timestamps across all targets
within each horizon. IC and portfolio metrics are then recomputed on that shared
calendar.

This is statistically valid because selecting the reporting calendar did not
participate in fitting a model for a given historical decision. Every retained
prediction already used only labels available before that decision.

## Preserved inputs

- Candidate snapshots are unchanged.
- The 49,330-row feature panel is unchanged.
- Model coefficients and LightGBM trees are unchanged.
- Original 60-decision outputs remain available for same-target audits.
- Trading cost, turnover, long/short counts, and default holding returns are unchanged.

## Next step for an exact common 60

The aligned intersection is expected to contain approximately 58 decisions. An
exact 60-decision panel should use an explicit calendar ending at the last decision
with the longest target available, then backfill only the missing early predictions
for shorter targets. Prediction caching should key each observation by model,
target, horizon, and decision time so this backfill never refits existing points.
