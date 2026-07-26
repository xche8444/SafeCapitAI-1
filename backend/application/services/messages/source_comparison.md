# Source Sentiment Comparison Module

## Purpose

This module implements the first version of the source sentiment comparison core for the updated P88 direction.

It compares already-scored Message Intelligence feed items across:

- `news`
- `government`
- `social`

It does not recalculate sentiment. It does not call FinBERT, VADER, the database, API routes, or frontend logic. The module only compares scored feed item dictionaries that already exist upstream.

## Files Added

`backend/application/services/messages/source_comparison.py`

Contains the pure-function implementation for source sentiment comparison.

`backend/test_message_source_comparison.py`

Contains unit tests for the comparison logic.

## Position in the Pipeline

The current product direction can be understood as three layers:

- Layer 1: data ingestion / cleaning
- Layer 2: Message Intelligence scoring / feed item generation
- Layer 3: source sentiment comparison

This module belongs to Layer 3. It consumes feed item dictionaries produced by existing Message Intelligence logic, especially records compatible with `ScoredArticle.to_feed_item()`.

The module does not alter Layer 1 ingestion or Layer 2 scoring. It reuses their outputs.

## Input Shape

The main function accepts a list of dictionaries compatible with existing scored feed items.

Supported fields include:

- `message_module`
- `signed_sentiment`
- `sentiment_score`
- `sentiment_confidence`
- `confidence`
- `relevance_score`
- `relevance`
- `source_credibility`
- `canonical_asset`
- `asset_type`
- `published_at`
- `source`
- `domain`
- `module_metadata`

Field alias behavior:

- `signed_sentiment` is preferred over `sentiment_score`
- `sentiment_confidence` is preferred over `confidence`
- `relevance_score` is preferred over `relevance`

## Filtering Rules

Records are ignored if `message_module` is missing.

Records are also ignored if both sentiment fields are missing:

```text
signed_sentiment is None and sentiment_score is None
```

This is intended to safely ignore review-only or unscored feed items that may appear in some page outputs.

Unknown or unsupported source categories are ignored safely.

## Main Function

```python
compare_source_sentiment(
    records,
    *,
    source_weights=None,
    min_category_records=1,
    neutral_epsilon=0.05,
) -> dict
```

Arguments:

- `records`: a list of already-scored Message Intelligence feed item dictionaries.
- `source_weights`: optional configurable weights for `government`, `news`, and `social`.
- `min_category_records`: minimum scored records required for a source category to be treated as present.
- `neutral_epsilon`: threshold used to label sentiment as positive, neutral, or negative.

## Default Source Weights

```python
DEFAULT_SOURCE_WEIGHTS = {
    "government": 0.45,
    "news": 0.35,
    "social": 0.20,
}
```

These weights are configurable. They are Sprint implementation assumptions, not a final business model and not a client-approved scoring model.

## Algorithm Summary

The algorithm:

- groups records by `message_module`
- computes each category sentiment using a weighted average
- computes record weight from relevance, source credibility, and sentiment confidence
- computes consensus sentiment using source category weights
- computes pairwise disagreement across present source categories
- detects direction conflict when one category is positive and another is negative beyond the neutral threshold
- reports disagreement level as `low`, `medium`, `high`, or `unknown`

Record-level weight:

```text
record_weight =
  max(relevance_score or relevance, 0.15)
  * max(source_credibility, 0.30)
  * max(sentiment_confidence or confidence, 0.50)
```

Category-level sentiment:

```text
category_sentiment =
  sum(sentiment_i * record_weight_i) / sum(record_weight_i)
```

Consensus sentiment uses only categories that are present.

## Output Shape

Concise output structure:

```python
{
    "schema_version": "source_comparison.v1",
    "asset": {
        "canonical_asset": "AAPL",
        "asset_type": "stock",
    },
    "source_categories": {
        "government": {"record_count": 2, "average_sentiment": 0.12, "weight": 0.45, "coverage": "present"},
        "news": {"record_count": 4, "average_sentiment": 0.10, "weight": 0.35, "coverage": "present"},
        "social": {"record_count": 3, "average_sentiment": -0.20, "weight": 0.20, "coverage": "present"},
    },
    "consensus": {
        "sentiment_score": 0.047,
        "sentiment_label": "neutral",
        "weights_used": {"government": 0.45, "news": 0.35, "social": 0.20},
    },
    "disagreement": {
        "max_pairwise_sentiment_delta": 0.32,
        "direction_conflict": True,
        "level": "medium",
        "pairs": [],
    },
    "limitations": [],
    "review_signal": "cross-source sentiment disagreement",
}
```

## Safety and Terminology

This module does not output:

- `risk_score`
- `manipulation_score`
- `MIRS`
- `market_integrity_risk`
- buy / sell / hold recommendation
- proof of manipulation
- fraud or illegal activity claims

Safe wording includes:

- source comparison
- cross-source sentiment disagreement
- consensus sentiment
- partial source coverage
- review signal

## Testing

Tests are located in:

```text
backend/test_message_source_comparison.py
```

Covered scenarios:

- cross-source sentiment disagreement
- custom source weights
- record weighting by relevance / confidence / credibility
- partial source coverage
- `sentiment_score` alias fallback
- filtering unscored review items
- relevance alias fallback
- banned terminology check

Run:

```bash
python -m unittest backend.test_message_source_comparison
```

## Integration Notes for Member D

Member D can later expose this through an API by collecting existing scored feed items from news, government, and social Message Intelligence outputs, then passing them to:

```python
compare_source_sentiment(records)
```

This document does not implement or define a new API endpoint.

## Frontend Notes for Member E

Member E can display:

- consensus sentiment
- source category breakdown
- disagreement level
- direction conflict
- partial coverage limitations
- review signal

The UI should keep the wording descriptive and avoid presenting this output as a final risk score.

## Current Limitations

- This is a first-version pure-function core.
- It does not fetch data itself.
- It depends on upstream feed items already having sentiment fields.
- Real-data validation requires backend, database, and API data to be available.
- Final client-approved risk scoring is out of scope.
