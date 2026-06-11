"""Deterministic intent classification — keyword/regex only, no LLM.

Topics drive the evidence fan-out matrix in evidence.py. `overview` expands to
every source relevant for the asset's market.
"""

import re
from typing import Any, Dict, List

# Topic keyword tables. First match wins per topic; multiple topics can fire.
_TOPIC_KEYWORDS = {
    "price": (
        "price", "worth", "cost", "trading at", "how much", "high", "low",
        "volume", "rsi", "chart", "technical", "indicator", "support",
        "resistance", "moving average", "macd", "多少钱", "价格", "行情",
    ),
    "news": (
        "news", "headline", "article", "report", "why did", "why is",
        "what happened", "happening", "drop", "fall", "fell", "crash",
        "surge", "rally", "pump", "dump", "新闻", "为什么",
    ),
    "social": (
        "social", "reddit", "twitter", "youtube", "people saying",
        "community", "buzz", "hype", "discussion", "社交", "舆情", "讨论",
    ),
    "whale": (
        "whale", "large transaction", "big transfer", "on-chain",
        "onchain", "巨鲸", "大额",
    ),
    "macro": (
        "economy", "economic", "inflation", "interest rate", "rates", "fed",
        "central bank", "gdp", "unemployment", "government", "policy",
        "macro", "宏观", "央行", "利率", "通胀", "经济",
    ),
    "shake": (
        "volatility", "volatile", "shake", "spike", "swing", "turbulence",
        "risk event", "震荡", "波动",
    ),
}

_RISK_WORDS = ("risk", "risky", "safe", "should i", "buy", "sell", "enter", "exit", "风险", "该不该", "能不能买")


def classify(message: str) -> Dict[str, Any]:
    """Returns {"type": str, "topics": [..], "confidence": float}.

    type: asset_overview | asset_focus | macro_overview | risk_check
    topics: subset of price/news/social/whale/macro/shake, or ["overview"]
    """
    lowered = (message or "").lower()

    topics: List[str] = []
    for topic, keywords in _TOPIC_KEYWORDS.items():
        if any(k in lowered for k in keywords):
            topics.append(topic)

    is_risk = any(k in lowered for k in _RISK_WORDS)

    if is_risk:
        # Risk questions want the full evidence picture.
        intent_type = "risk_check"
        topics = ["overview"]
        confidence = 0.85
    elif not topics:
        intent_type = "asset_overview"
        topics = ["overview"]
        confidence = 0.6
    elif topics == ["macro"]:
        intent_type = "macro_overview"
        confidence = 0.8
    elif len(topics) == 1:
        intent_type = "asset_focus"
        confidence = 0.9
    else:
        intent_type = "asset_overview"
        confidence = 0.75

    return {"type": intent_type, "topics": topics, "confidence": confidence}


_CLARIFY_RE = re.compile(r"^[\s?!.,;:'\"-]*$")


def is_empty_or_noise(message: str) -> bool:
    return bool(_CLARIFY_RE.match(message or ""))
