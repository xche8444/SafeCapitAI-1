"""
aggregator.py — Aggregation + verdict
"""

def aggregate_scores(scores: list) -> dict:
    """
    Aggregate FinBERT sentiment scores for a group of news articles and return
    the final score (0~1) and bullish/bearish verdict.
    scores is a list of dicts returned by finbert_model.score_text().
    """
    if not scores:
        return {
            "total_score": 0.5000, 
            "final_label": "Neutral",
            "article_count": 0
        }
        
    total_pos = 0.0
    total_neg = 0.0
    
    # Accumulate positive_prob and negative_prob from all articles
    for s in scores:
        raw = s.get("raw_probs", {})
        total_pos += raw.get("positive", 0.0)
        total_neg += raw.get("negative", 0.0)
        
    # Compute average positive and negative probabilities
    avg_pos = total_pos / len(scores)
    avg_neg = total_neg / len(scores)
    
    # Map the probability difference to the [0, 1] range:
    net_sentiment = avg_pos - avg_neg
    
    # Because most words in news text are neutral, pos and neg tend to sit between 0.0 and 0.3.
    # Simple addition/subtraction causes scores to cluster around 0.5.
    # To amplify sentiment differences we multiply the net sentiment by a scale factor:
    SCALE_FACTOR = 3.5
    net_sentiment = net_sentiment * SCALE_FACTOR
    
    # Clamp to ensure extreme values do not exceed [-1.0, 1.0]
    net_sentiment = max(-1.0, min(1.0, net_sentiment))
    
    total_score = (net_sentiment + 1) / 2
    
    # Verdict rule (thresholds can be adjusted, e.g. >0.6 for Positive)
    if total_score > 0.55:
        final_label = "Positive"
    elif total_score < 0.45:
        final_label = "Negative"
    else:
        final_label = "Neutral"

    return {
        "total_score":   round(total_score, 4),
        "final_label":   final_label,
        "article_count": len(scores),
        "avg_pos":       round(avg_pos, 4),
        "avg_neg":       round(avg_neg, 4),
    }
