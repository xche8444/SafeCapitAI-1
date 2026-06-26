"""Prompt templates for the three agent scorers.

All scorers return the same JSON shape so downstream code (bridge.py,
backfill, evaluation) can treat them uniformly:

    {
      "score":       float in [-1, 1],   # -1 strongly bearish, +1 strongly bullish
      "confidence":  float in [0, 1],    # how sure the agent is
      "key_drivers": list[str],          # up to 3 short bullet points
      "reasoning":   str                 # one short sentence explaining the score
    }

Prompts are version-stamped (V1) so we can iterate without overwriting
historical scores in the DB (which key on `model_name='claude_agent_v1'`).
"""
from __future__ import annotations

PROMPT_VERSION = "v1"

# Shared instruction tail enforcing the JSON contract.
_JSON_CONTRACT = """
Return ONLY a JSON object with this exact shape (no prose, no markdown):
{
  "score": <float between -1 and 1>,
  "confidence": <float between 0 and 1>,
  "key_drivers": [<short string>, ...],
  "reasoning": "<one short sentence>"
}

Scoring guide:
  score = +1.0   strongly bullish (clear, material positive catalyst)
  score = +0.5   moderately bullish
  score =  0.0   genuinely neutral / mixed
  score = -0.5   moderately bearish
  score = -1.0   strongly bearish (clear, material negative catalyst)

Confidence reflects evidence strength, NOT direction.
  confidence = 0.9+   multiple strong, consistent signals
  confidence = 0.5-0.7   some signal but noisy or mixed
  confidence = 0.1-0.3   very thin evidence
"""


# ── News scorer prompt ────────────────────────────────────────────────────────
NEWS_SYSTEM_PROMPT = (
    "You are a buy-side equity analyst. Read recent news headlines and "
    "excerpts about a single company and produce a structured sentiment score. "
    "Focus on material catalysts (earnings, guidance, M&A, regulatory action, "
    "analyst rating changes, product launches). Ignore generic market commentary "
    "and ads. Bias toward neutral when evidence is weak."
    + _JSON_CONTRACT
)


def build_news_user_prompt(ticker: str, articles: list[dict]) -> str:
    """articles: list of {title, content?, source?, published_at?}."""
    if not articles:
        return f"Ticker: {ticker}\n\nNo articles available."
    lines = [f"Ticker: {ticker}", f"Articles ({len(articles)}):", ""]
    for i, a in enumerate(articles, 1):
        title = (a.get("title") or "").strip()
        content = (a.get("content") or "").strip()
        source = (a.get("source") or "").strip()
        pub = (a.get("published_at") or "").strip() if isinstance(a.get("published_at"), str) else str(a.get("published_at") or "")
        snippet = content[:400].rstrip()
        block = f"[{i}] {title}"
        if source:
            block += f"  ({source})"
        if pub:
            block += f"  {pub}"
        if snippet and snippet != title:
            block += f"\n    {snippet}"
        lines.append(block)
    return "\n".join(lines)


# ── Social scorer prompt ──────────────────────────────────────────────────────
SOCIAL_SYSTEM_PROMPT = (
    "You are a buy-side trader monitoring retail / social chatter about a "
    "single ticker. Read posts from Reddit and StockTwits and produce a "
    "structured sentiment score. Distinguish substantive discussion (positions, "
    "options flow, news reactions) from low-signal hype/spam. Heavily downweight "
    "single-poster bombast. When a post carries a user-self-labeled "
    "'Bullish'/'Bearish' tag, treat it as a strong signal from that author "
    "(but still aggregate across the full set)."
    + _JSON_CONTRACT
)


def build_social_user_prompt(ticker: str, posts: list[dict]) -> str:
    """posts: list of {source, body, label?, score?, comments?}.

    source in {"reddit", "stocktwits"}. label is the StockTwits self-label.
    """
    if not posts:
        return f"Ticker: {ticker}\n\nNo posts available."
    lines = [f"Ticker: {ticker}", f"Posts ({len(posts)}):", ""]
    for i, p in enumerate(posts, 1):
        source = (p.get("source") or "?").upper()
        body = (p.get("body") or "").strip().replace("\n", " ")
        body = body[:300]
        label = p.get("label")
        meta = [source]
        if label:
            meta.append(f"self-label={label}")
        if "score" in p and p["score"] is not None:
            meta.append(f"upvotes={p['score']}")
        if "comments" in p and p["comments"] is not None:
            meta.append(f"comments={p['comments']}")
        lines.append(f"[{i}] {' | '.join(meta)}: {body}")
    return "\n".join(lines)


# ── Fundamentals scorer prompt ────────────────────────────────────────────────
FUNDAMENTALS_SYSTEM_PROMPT = (
    "You are a buy-side equity analyst. Given a company's recent fundamental "
    "metrics (P/E, EPS, ROE, debt, revenue growth, etc.) plus its summary "
    "report, produce a structured score reflecting fundamental strength "
    "relative to typical large-cap US equity norms. Heavily penalize negative "
    "earnings, deteriorating margins, or worsening leverage. Bias toward "
    "neutral when key metrics are missing."
    + _JSON_CONTRACT
)


def build_fundamentals_user_prompt(ticker: str, metrics: dict, summary: str | None = None) -> str:
    """metrics: dict of fundamental key→value. summary: optional report text."""
    lines = [f"Ticker: {ticker}", "", "Metrics:"]
    if not metrics:
        lines.append("  (none available)")
    else:
        for k, v in metrics.items():
            lines.append(f"  {k}: {v}")
    if summary:
        s = summary.strip()
        if len(s) > 1500:
            s = s[:1500] + "…"
        lines += ["", "Summary report:", s]
    return "\n".join(lines)
