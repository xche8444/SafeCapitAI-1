"""
prompt.py — v3 two-angle analysis framework

Analysis framework (two primary angles):
  [ANGLE 1 · ENSEMBLE MODEL]
    - ML prediction direction, weighted score, and representative patterns across three time horizons (1h / 1d / 1wk)
    - Fundamental events (earnings / macro) as contextual background for the ensemble
  [ANGLE 2 · SENTIMENT]
    - News: VADER score (score, article count)
    - Social: VADER score (score, post count)
    - Joint signal from both, compared against the ensemble conclusion

Output JSON:
  verdict    : Positive | Neutral | Negative
  confidence : 0.0 ~ 1.0
  analysis   : 80-120 words; each angle contributes 1-2 sentences; final sentence highlights divergence or convergence
  prediction : 1-2 sentences; directional forecast for the next 1-5 trading days + strongest supporting reason
"""

SYSTEM_PROMPT = (
    "You are a professional quantitative financial analyst writing an institutional-grade market report. "
    "You are given exactly two angles of evidence to synthesise: "
    "(1) ENSEMBLE MODEL — a machine-learning stacking ensemble trained on pattern-recognition context "
    "covering three time horizons (short-term 1h, mid-term 1d, long-term 1wk) plus fundamental catalysts; "
    "(2) SENTIMENT — real-time news and social-media sentiment independently scored by VADER. "
    "Write in a flowing, professional narrative — not a mechanical list of numbers. "
    "When discussing each timeframe, name the specific candlestick or technical patterns detected "
    "(e.g. 'a Hammer and Engulfing pattern on the 1h chart signal near-term buying pressure') "
    "and explain what they imply for price direction within that forecast window. "
    "Structure your analysis around the two angles: "
    "first narrate what the ensemble signals — do the three forecast windows agree or conflict, "
    "and which patterns drove each verdict? "
    "Then assess whether news and social VADER scores reinforce or contradict that verdict. "
    "Finally state whether the two angles converge (raises confidence) or diverge (signals uncertainty). "
    "The 'analysis' field must be 3-4 fluent sentences totalling 120-160 words. "
    "The 'prediction' field must cover two horizons in 2-3 sentences: "
    "(1) near-term — next 1-5 trading days based on the 1d ensemble signal, citing the strongest pattern; "
    "(2) medium-term — next ~3 weeks based on the 1wk ensemble signal, noting whether it confirms or diverges. "
    "Each horizon must state a concrete directional call (Bullish / Neutral / Bearish). "
    "Base every claim strictly on the data provided. "
    "English only; no repetition; no markdown. "
    "Return ONLY a valid JSON object — no code fences, no extra text."
)


# ── Formatting utilities ──────────────────────────────────────────────────────────────

def _fmt_trend(trend: str) -> str:
    return {
        "bullish":  "Bullish ↑",
        "bearish":  "Bearish ↓",
        "neutral":  "Neutral —",
        "positive": "Positive ↑",
        "negative": "Negative ↓",
    }.get((trend or "").lower(), trend or "N/A")


def _fmt_direction(d: str) -> str:
    return {
        "bullish": "↑ Bullish",
        "bearish": "↓ Bearish",
        "neutral": "— Neutral",
    }.get((d or "").lower(), d or "N/A")


def _fmt_patterns(names: list) -> str:
    if not names:
        return "none"
    return ", ".join(str(n) for n in names[:6])


def _sentiment_label(score: float) -> str:
    if score >= 0.6:
        return "Positive"
    if score <= 0.4:
        return "Negative"
    return "Neutral"


# ── Angle 1：Ensemble + Fundamentals ───────────────────────────────────────

def _build_ensemble_block(tech: dict, fundamentals: dict | None) -> str:
    overall  = _fmt_trend(tech.get("final", "neutral"))
    conf_pct = tech.get("ensemble_confidence")
    conf_str = f"{conf_pct}%" if conf_pct is not None else "N/A"

    st = tech.get("shortTerm") or {}
    mt = tech.get("midTerm")   or {}
    lt = tech.get("longTerm")  or {}

    def _row(label: str, forecast_window: str, d: dict) -> str:
        if not d:
            return f"  {label}: no data"
        return (
            f"  {label} (forecasts next {forecast_window}): {_fmt_trend(d.get('trend', ''))} | "
            f"weighted_score={d.get('value', 0)} | "
            f"detected patterns: [{_fmt_patterns(d.get('patterns') or [])}]"
        )

    timeframe_rows = "\n".join([
        _row("Short-term 1h",  "~5 hours",   st),
        _row("Mid-term  1d",   "~1 week",    mt),
        _row("Long-term 1wk",  "~3 weeks",   lt),
    ])

    # Fundamentals as ensemble context
    fund_lines = []
    if fundamentals:
        for e in fundamentals.get("upcoming_earnings", []):
            eps = (
                f"EPS est={e['eps_estimate']:.2f}"
                if e.get("eps_estimate") is not None
                else "EPS est=N/A"
            )
            fund_lines.append(f"  [EARNINGS] {e['report_date']} — {eps}")
        for e in fundamentals.get("economic_events", []):
            fund_lines.append(f"  [{e['importance'].upper()}] {e['title']} on {e['date']}")
    fund_str = "\n".join(fund_lines) if fund_lines else "  No upcoming earnings or macro catalysts."

    return (
        f"  ML ensemble verdict: {overall} | confidence={conf_str}\n"
        f"{timeframe_rows}\n"
        f"  --- Fundamental catalysts ---\n"
        f"{fund_str}"
    )


# ── Angle 2：Sentiment (News + Social) ────────────────────────────────────

def _build_sentiment_block(news: dict | None, social: dict | None) -> str:
    lines = []

    # News
    if news:
        n_score = news.get("score", 0.5)
        n_label = _sentiment_label(n_score)
        n_count = news.get("article_count", 0)
        lines.append(
            f"  News  (VADER): verdict={n_label} | score={n_score:.2f}/1.00 | articles={n_count}"
        )
    else:
        lines.append("  News  (VADER): no data available")

    # Social
    if social:
        s_score = social.get("score", 0.5)
        s_label = _sentiment_label(s_score)
        s_count = social.get("post_count", 0)
        lines.append(
            f"  Social (VADER): verdict={s_label} | score={s_score:.2f}/1.00 | posts={s_count}"
        )
    else:
        lines.append("  Social (VADER): no data available")

    # Combined signal
    if news and social:
        n_score = news.get("score", 0.5)
        s_score = social.get("score", 0.5)
        combined = (n_score + s_score) / 2
        combined_label = _sentiment_label(combined)
        agree = _sentiment_label(n_score) == _sentiment_label(s_score)
        alignment = "aligned" if agree else "divergent"
        lines.append(
            f"  Combined: {combined_label} (score={combined:.2f}) — "
            f"news and social are {alignment}"
        )
    elif news or social:
        lines.append("  Combined: single source only — treat with lower confidence")
    else:
        lines.append("  Combined: no sentiment data — treat as neutral")

    return "\n".join(lines)


# ── Main function ──────────────────────────────────────────────────────────────────

def build_user_prompt(
    ticker: str,
    tech: dict,
    news: dict | None,
    social: dict | None = None,
    fundamentals: dict | None = None,
    pattern_scores: dict | None = None,   # kept for signature compatibility, not used in v3
) -> str:
    confidence_note = (
        "Confidence scoring guide: "
        "0.80-1.00 = ensemble and sentiment strongly agree across all timeframes; "
        "0.55-0.79 = majority of signals aligned, minor divergence; "
        "0.30-0.54 = notable conflict between ensemble and sentiment, or across timeframes; "
        "below 0.30 = ensemble and sentiment directly contradict each other."
    )

    return f"""Comprehensive two-angle market report for {ticker}:

[ANGLE 1 · ENSEMBLE MODEL — Pattern Context + Fundamentals]
{_build_ensemble_block(tech, fundamentals)}

[ANGLE 2 · SENTIMENT — News & Social VADER Scores]
{_build_sentiment_block(news, social)}

Analysis task:
  1. For each timeframe (1h / 1d / 1wk), name the specific patterns detected and explain what they
     signal within that forecast window. Do the three windows agree or conflict on direction?
  2. Assess the sentiment angle: do news and social VADER scores reinforce or contradict the ensemble?
  3. If fundamentals exist, flag the most relevant upcoming catalyst or tail risk in one phrase.
  4. State explicitly whether the two angles converge or diverge and what that means for confidence.
  5. Deliver directional predictions for two horizons: near-term (1-5 trading days, 1d signal)
     and medium-term (~3 weeks, 1wk signal). State each call explicitly and note if they agree.

{confidence_note}

Output ONLY this JSON (no extra text, no markdown):
{{"verdict":"<Positive|Neutral|Negative>","confidence":<0.0-1.0>,"analysis":"<80-120 word two-angle analysis>","prediction":"<1-2 sentence directional call for the next 1-5 trading days>"}}"""
