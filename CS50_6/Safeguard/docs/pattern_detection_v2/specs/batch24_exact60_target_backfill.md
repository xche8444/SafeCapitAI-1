# Batch 24: Exact-60 Target Calendar Backfill

## Objective

Produce exactly 60 shared evaluation decisions for every daily and weekly target
without repeating existing rolling fits.

## Method

The exact calendar is the final 60 decision timestamps for which every target has
an observable label. Existing predictions on that calendar are retained. A model
is fitted again only when its target lacks a prediction for one of those explicit
timestamps.

Expected work per horizon:

- Longest target: retain all 60 predictions.
- Middle target: retain 59 and backfill one early decision.
- Shortest target: retain 58 and backfill two early decisions.

Thus only three target-decision fits per model are added, rather than repeating
180 target-decision fits per model.

## Controls

- Training and label-availability rules are unchanged.
- The explicit evaluation calendar does not enter model fitting.
- Existing model-target-decision predictions are never overwritten.
- Every final model must cover exactly 60 unique decision timestamps.
- IC and strategy metrics are regenerated from the exact shared calendar.

## 4h limitation

The frozen 30-minute Yahoo dataset contains 97 schedule points, but only about 65
remain after the 260-bar detector warm-up. Keeping 60 evaluation decisions leaves
too little point-in-time training history. A formal 4h ML result therefore requires
longer intraday data or a separately labelled smaller exploratory evaluation set.
