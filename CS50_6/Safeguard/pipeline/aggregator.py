"""
pipeline/aggregator.py — Signal Aggregation Layer
Responsibility: Receive the pattern list returned by runner.py, and calculate the overall direction based on weighted pattern_family values.
"""
from pipeline.config import FAMILY_WEIGHTS, normalize_score_to_1_100


def aggregate_results(results: list) -> dict:
    """
    Weight by pattern family: candlestick=1, harmonic=2, chart=3.
    Each result dict comes from pipeline/runner.py and has 'direction' + 'pattern_family'.

    Returns:
        {
            "final":   "bullish" | "bearish" | "neutral",
            "score":   int,
            "details": list[str]
        }
    """
    raw_score = 0
    details = []

    for r in results:
        w = FAMILY_WEIGHTS.get(r.get("pattern_family", "candlestick"), 1)
        direction = r.get("direction", "neutral")

        if direction == "bullish":
            raw_score += w
            details.append(f"+{w} ({r['pattern_name']})")
        elif direction == "bearish":
            raw_score -= w
            details.append(f"-{w} ({r['pattern_name']})")

    if raw_score > 0:
        final = "bullish"
    elif raw_score < 0:
        final = "bearish"
    else:
        final = "neutral"

    normalized_score = normalize_score_to_1_100(raw_score)

    return {
        "final": final,
        "score": normalized_score,
        "details": details,
    }
