# Message Intelligence News Scoring Logic

## 1. Scope of This Document

This document explains only the **scoring logic** used by the Message Intelligence News system. It is written to match the actual API fields returned by the backend, especially the article-level fields returned by `/api/messages/news/feed` and the aggregated fields returned by `/api/messages/news/summary`.

The document focuses on:

- how each article is scored
- how those scores are calibrated
- how multiple article scores are aggregated into one asset-level result
- how FinBERT is used
- how the prediction fields are generated

It does **not** focus on page layout, refresh UX, or other frontend behavior.

---

## 2. What the API Actually Returns

The backend exposes article-level scoring results through the news feed API. For each article, the API returns fields such as:

- `relevance`
- `title_component`
- `lead_component`
- `body_component`
- `mention_density_component`
- `matched_aliases`
- `mention_count`
- `positive`
- `negative`
- `neutral`
- `signed_sentiment`
- `confidence`
- `positive_event_score`
- `negative_event_score`
- `event_strength`
- `event_direction`
- `freshness_score`
- `source_credibility`
- `magnitude_raw`
- `signed_raw`
- `classification_raw`
- `magnitude_calibrated`
- `signed_calibrated`
- `classification_calibrated`
- `calibrated_confidence`
- `prediction_reliability`
- `expected_next_day_move`
- `predicted_move_interval_low`
- `predicted_move_interval_high`
- `prediction_interval_confidence_level`
- `regression_beta`
- `regression_intercept`
- `regression_r2`
- `regression_direction_accuracy`
- `regression_sample_count`
- `ret_24h`
- `scoring_status`
- `price_response_status`
- `calibration_status`

At the summary level, the API returns aggregated fields such as:

- `average_sentiment`
- `average_raw_impact`
- `average_calibrated_impact`
- `average_expected_next_day_move`
- `average_predicted_move_interval_low`
- `average_predicted_move_interval_high`
- `average_prediction_reliability`
- `impact_label`
- `coverage_status`
- `scoring_status`
- `price_response_status`
- `calibration_status`

This document explains where these fields come from.

---

## 3. Article-Level Scoring Overview

Each article is scored in layers. The system does not assign one single sentiment value directly. Instead, it computes:

1. **Relevance**: how strongly the article is about the selected asset
2. **Sentiment**: the emotional direction of the article text
3. **Event strength**: how inherently market-moving the article’s event type is
4. **Freshness**: how recent the article is
5. **Source credibility**: how trustworthy the source is
6. **Raw impact**: a combined score from the layers above
7. **Calibration output**: an expected market move based on historical price reaction

The most important idea is that the system separates:

- “what the text says”
- from “how markets historically reacted to similar messages”

That is why the pipeline includes both raw impact and calibrated prediction fields.

---

## 4. Relevance Scoring

### 4.1 Purpose

Relevance scoring determines whether a news article is truly about the selected asset, instead of merely mentioning it in passing.

This is especially important because many articles mention a company, ticker, or market term only briefly. If those articles were treated as equally important, the system would become noisy and misleading.

### 4.2 Inputs used for relevance

For each selected asset, the backend creates a canonical asset definition that includes:

- a canonical symbol
- a list of aliases
- a list of ambiguous aliases
- a list of context terms

For example, an asset may be matched by:

- ticker
- full company name
- brand name
- common short forms

Ambiguous aliases are checked more carefully. If an alias is ambiguous, the system requires supporting context before treating it as a valid match.

### 4.3 Relevance components

The relevance score uses four visible API fields:

- `title_component`
- `lead_component`
- `body_component`
- `mention_density_component`

The formula is:

```text
relevance =
0.40 * title_component +
0.25 * lead_component +
0.20 * body_component +
0.15 * mention_density_component +
context_bonus
```

Where:

- `title_component` measures alias matches in the title
- `lead_component` measures alias matches near the beginning of the article
- `body_component` measures alias matches in the body
- `mention_density_component` measures how densely the asset appears across the full text
- `context_bonus` is a small extra score used when asset-specific context terms appear

### 4.4 Supporting fields

The API also returns:

- `matched_aliases`
- `mention_count`

These fields make the score interpretable. They show which aliases actually triggered the match and how many times the asset was mentioned.

### 4.5 Thresholding

After relevance is computed, the system filters out weak matches below the relevance threshold for the main feed. This prevents weak incidental mentions from being treated as real asset news.

This means that relevance is not just descriptive. It also controls which articles are considered strong enough to contribute to the main asset-level analysis.

---

## 5. Sentiment Scoring with FinBERT

### 5.1 Purpose

Sentiment scoring estimates whether the text of the article is directionally positive, negative, or neutral in financial terms.

### 5.2 Why FinBERT is used

The system uses **FinBERT** as the primary sentiment model because financial text behaves differently from general text.

A generic sentiment model may not correctly interpret phrases such as:

- “guidance cut”
- “beats estimates”
- “downgraded”
- “investigation”

FinBERT is more suitable because it is specifically designed for finance-related text.

### 5.3 Model and backend behavior

The default model is:

```text
ProsusAI/finbert
```

The backend loads the model with PyTorch and automatically selects the device:

- `cuda` if CUDA is available
- `cpu` otherwise

The model is not reloaded for every article. It is cached as a singleton in the backend process.

### 5.4 Batch inference

The system scores multiple articles in batches instead of one at a time. This reduces overhead and is especially important when GPU is available.

The scoring pipeline:

- truncates long article text before tokenization
- tokenizes in batches
- runs batched inference
- applies softmax to obtain probabilities

### 5.5 Sentiment outputs

FinBERT returns three probabilities:

- `positive`
- `negative`
- `neutral`

From these, the system computes:

```text
signed_sentiment = positive - negative
confidence = max(positive, negative, neutral)
```

These are exposed through API fields:

- `positive`
- `negative`
- `neutral`
- `signed_sentiment`
- `confidence`
- `backend`
- `sentiment`
- `sentiment_label`

### 5.6 Fallback behavior

If FinBERT cannot load or inference fails, the system falls back to a deterministic heuristic sentiment scorer. However, FinBERT is the intended primary path.

---

## 6. Event Strength Scoring

### 6.1 Purpose

Event strength captures how inherently market-moving the article is, regardless of tone alone.

This matters because some events are structurally more important than others. For example:

- an earnings beat
- a guidance cut
- a fraud investigation
- an ETF approval

These are not just emotional phrases. They are event types that markets often react to strongly.

### 6.2 Event detection method

The current implementation uses a rule-based finance event lexicon. It scans the title and body for positive and negative event phrases.

Title matches receive an extra multiplier because title-level matches are stronger evidence that the event is central to the article.

### 6.3 Event outputs

The API returns:

- `positive_event_score`
- `negative_event_score`
- `event_strength`
- `event_direction`
- `matched_positive_events`
- `matched_negative_events`

Interpretation:

- `event_strength` measures how strong the event type is
- `event_direction` shows whether the event is positive, negative, or mixed

---

## 7. Freshness Score

### 7.1 Purpose

Freshness measures how recent the article is.

The same article has less influence as it becomes older, so recency must affect the score.

### 7.2 Current implementation

Freshness is calculated using smooth exponential decay from the publication time.

Conceptually:

```text
freshness = exp(-ln(2) * age_hours / half_life_hours)
```

The backend uses a fixed half-life so that the score decreases smoothly over time instead of dropping sharply at one cutoff point.

### 7.3 Missing timestamps

If publication time is missing, the system does not assign zero. Instead, it uses a conservative fallback value so the article can still participate in scoring.

### 7.4 API field

This layer is returned as:

- `freshness_score`

---

## 8. Source Credibility Score

### 8.1 Purpose

Source credibility measures how trustworthy the publisher is.

This helps distinguish between highly trusted financial outlets and weaker or unknown sources.

### 8.2 Current implementation

The backend uses a source credibility mapping based on known domains and source names. It also supports subdomain matching.

If the source is unknown, the system applies a conservative default value rather than failing.

### 8.3 API field

This layer is returned as:

- `source_credibility`

---

## 9. Raw Impact Formula

After relevance, sentiment, event strength, freshness, and source credibility are available, the system computes the article’s raw impact.

### 9.1 Magnitude

The raw impact magnitude is:

```text
impact_magnitude_raw =
100 * relevance *
(
  0.50 * abs(signed_sentiment) +
  0.25 * event_strength +
  0.15 * freshness +
  0.10 * source_credibility
)
```

Interpretation:

- relevance gates the whole expression
- sentiment strength carries the largest weight
- event strength is the second-largest component
- freshness and source credibility provide additional moderation

### 9.2 Direction

The directional component is:

```text
signed_direction_raw =
0.70 * signed_sentiment +
0.30 * (event_direction * event_strength)
```

This means sentiment is the dominant directional signal, while event direction refines it.

### 9.3 Signed raw impact

The final raw signed impact is:

```text
signed_impact_raw =
impact_magnitude_raw * clip(signed_direction_raw, -1, 1)
```

The API exposes:

- `magnitude_raw`
- `signed_raw`
- `impact`
- `score`
- `classification_raw`

### 9.4 Raw classification

The current raw classification thresholds are:

- `signed_impact_raw >= 12` → bullish
- `signed_impact_raw <= -12` → bearish
- otherwise → neutral

---

## 10. How Calibration Works

Raw impact is not yet a market-move prediction. It is a text-derived impact signal.

Calibration is the step that translates raw news impact into an expected future price move using historical evidence.

### 10.1 Training data for calibration

The calibration model uses historical records where both of the following exist:

- `signed_impact_raw`
- `ret_24h`

In other words, calibration learns from examples where the system knows:

1. what the article’s raw impact score was
2. what the market actually did afterward

### 10.2 Model type

The current implementation uses:

- `SimpleImputer(strategy="mean")`
- `LinearRegression`

The target is future return expressed in percent:

```text
future_return_percent ≈ intercept + beta * signed_impact_raw
```

So the calibration model estimates:

- `beta`
- `intercept`

These are returned via the API as:

- `regression_beta`
- `regression_intercept`

### 10.3 Mean imputation

The system uses mean imputation for missing values in the regression fitting stage. This is a practical design choice that keeps the model usable even when some values are incomplete.

### 10.4 Scope hierarchy

The system attempts calibration in a fallback hierarchy:

1. symbol-specific model
2. asset-type model
3. pooled global model

This means the system first tries to learn an asset-specific mapping if enough history exists. If not, it falls back to broader historical groups.

### 10.5 Calibration statuses

The calibration stage returns status values such as:

- `complete`
- `pending`
- `insufficient_history`
- `unavailable`

These statuses are surfaced through:

- `calibration_status`

and also influence the summary-level status fields.

---

## 11. Predicted Move

The article-level `expected_next_day_move` field is the calibrated prediction.

It is generated as:

```text
predicted_move = intercept + beta * signed_impact_raw
```

The value is then clipped to prevent extreme outputs.

This field is returned as:

- `expected_next_day_move`

Depending on the asset class, the frontend labels the horizon as:

- `rolling 24h`
- or `next trading day close`

However, the article-level API field itself is the same prediction output.

---

## 12. Predicted Range (80% Band)

The system does not only return a point prediction. It also returns an uncertainty band.

The interval is built from:

- regression residual standard deviation
- sample count
- the input point’s distance from the historical mean
- the configured confidence level

The backend computes:

- `predicted_move_interval_low`
- `predicted_move_interval_high`
- `prediction_interval_confidence_level`

The current interval confidence level is set to an 80% band by default.

This range is intended to communicate uncertainty in the expected move rather than pretending the prediction is exact.

---

## 13. Prediction Reliability

Prediction reliability is designed to describe how trustworthy the current calibration model is.

It is not the same as FinBERT confidence.

The backend combines:

- regression goodness-of-fit (`r2`)
- directional hit rate (`direction_accuracy`)

using:

```text
prediction_reliability =
0.55 * r2 +
0.45 * direction_accuracy
```

This result is returned through:

- `prediction_reliability`
- `calibrated_confidence`

In the current backend mapping, `prediction_reliability` is exposed using the calibrated confidence field.

Related diagnostic API fields include:

- `regression_r2`
- `regression_direction_accuracy`
- `regression_sample_count`

---

## 14. Realized Price Response

The calibration model needs a real target. That target is the realized market move after the news event.

The backend returns:

- `ret_24h`
- `realized_response`
- `price_response_status`
- `price_response_market_session`
- `price_response_timing_confidence`
- `price_response_source`

These fields describe:

- what the realized move was
- whether the label is ready
- how confident the timing alignment is
- where the price response data came from

This is the “ground truth” side of the calibration pipeline.

---

## 15. How Article Scores Are Aggregated into Asset-Level Scores

The summary endpoint does not simply average article values equally. It uses a **relevance-weighted average**.

### 15.1 Weight definition

For aggregation, each article weight is:

```text
weight = max(relevance_score, 0.15)
```

This ensures that:

- more relevant articles have more influence
- but every article in the matched set still has at least a minimum weight

### 15.2 Average sentiment

The summary field `average_sentiment` is computed as:

```text
average_sentiment =
Σ(signed_sentiment_i * weight_i) / Σ(weight_i)
```

Only articles with valid sentiment values are included.

### 15.3 Average raw impact

The summary field `average_raw_impact` is computed as:

```text
average_raw_impact =
Σ(signed_impact_raw_i * weight_i) / Σ(weight_i)
```

### 15.4 Average calibrated move

The summary field `average_expected_next_day_move` is computed as:

```text
average_expected_next_day_move =
Σ(expected_next_day_move_i * weight_i) / Σ(weight_i)
```

The backend also exposes this value as:

- `average_calibrated_impact`

### 15.5 Average predicted interval

The summary interval fields are computed in the same way:

```text
average_predicted_move_interval_low =
Σ(low_i * weight_i) / Σ(weight_i)

average_predicted_move_interval_high =
Σ(high_i * weight_i) / Σ(weight_i)
```

### 15.6 Average prediction reliability

The summary reliability field is:

```text
average_prediction_reliability =
Σ(prediction_reliability_i * weight_i) / Σ(weight_i)
```

So the asset-level result is a weighted combination of article-level outputs rather than a single-article decision.

---

## 16. Coverage and Status Fields

The summary endpoint also reports status fields that explain whether the scoring and calibration pipeline is fully ready.

These include:

- `coverage_status`
- `scoring_status`
- `price_response_status`
- `calibration_status`

### 16.1 Coverage status

The backend uses:

- `insufficient_data` when no matched articles exist
- `low_coverage` when article count is low or source coverage is weak
- `ok` when coverage is strong enough

### 16.2 Summary status roll-up

At the summary level:

- if no articles exist, scoring and calibration are generally `pending`
- if some articles are not fully processed yet, `scoring_status` may be `partial`
- if any article is still waiting for price response labeling, `price_response_status` can remain `pending`
- if history is too small for calibration, `calibration_status` becomes `insufficient_history`

These status fields are important because they tell the user whether a low or missing value comes from weak evidence, incomplete processing, or genuinely neutral scoring.

---

## 17. Interpretation of the Main Score Families

The scoring system produces three different families of outputs:

### 17.1 Text-based matching outputs

These explain why the article is considered relevant:

- `relevance`
- `title_component`
- `lead_component`
- `body_component`
- `mention_density_component`
- `matched_aliases`
- `mention_count`

### 17.2 Text-and-event impact outputs

These describe what the article implies before looking at market history:

- `positive`
- `negative`
- `neutral`
- `signed_sentiment`
- `confidence`
- `positive_event_score`
- `negative_event_score`
- `event_strength`
- `event_direction`
- `freshness_score`
- `source_credibility`
- `magnitude_raw`
- `signed_raw`
- `classification_raw`

### 17.3 Market-reaction outputs

These translate raw impact into predicted market behavior:

- `expected_next_day_move`
- `predicted_move_interval_low`
- `predicted_move_interval_high`
- `prediction_reliability`
- `regression_beta`
- `regression_intercept`
- `regression_r2`
- `regression_direction_accuracy`
- `regression_sample_count`
- `ret_24h`

This separation is important because it makes the system explainable:

- first it explains why the article is about the asset
- then it explains what the text implies
- then it explains how similar cases historically affected price

---

## 18. Summary

The Message Intelligence News scoring system works in the following order:

1. determine whether the article is truly about the selected asset
2. run FinBERT to measure financial sentiment
3. detect positive and negative financial event types
4. incorporate freshness and source credibility
5. combine these signals into raw impact
6. use historical realized price response to calibrate raw impact into predicted market move
7. aggregate multiple relevant articles into one asset-level summary using relevance-weighted averages

In short:

- **Relevance** explains why an article belongs to the asset
- **FinBERT sentiment** explains the article’s directional tone
- **Event strength** explains whether the event is inherently market-moving
- **Raw impact** combines text and event information
- **Calibration** converts that raw impact into a predicted market move
- **Aggregation** combines multiple article-level outputs into the final asset-level scores shown in the API and the page

This is the full scoring logic currently used by the system, aligned with the actual backend interfaces.
