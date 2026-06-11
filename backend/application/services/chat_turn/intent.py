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


# Greetings / chit-chat openers — answered conversationally (deterministic,
# zero LLM cost), multilingual.
_GREETINGS = (
    "hi", "hii", "hello", "hey", "heya", "hiya", "yo", "sup", "wassup",
    "howdy", "hello there", "hey there", "good morning", "good afternoon",
    "good evening", "morning", "greetings", "thanks", "thank you", "thx",
    "你好", "您好", "嗨", "哈喽", "哈啰", "你好啊", "在吗", "在不在",
    "早", "早上好", "中午好", "下午好", "晚上好", "谢谢", "多谢",
)


def _has_cjk(text: str) -> bool:
    return any("一" <= ch <= "鿿" for ch in text)


def is_greeting(message: str) -> bool:
    cleaned = re.sub(r"[\s?!.,;:'\"~]+", "", (message or "").lower()).strip()
    if not cleaned:
        return False
    normalized = (message or "").strip().lower().rstrip("?!.,;: ")
    return normalized in _GREETINGS or cleaned in {re.sub(r"\s+", "", g) for g in _GREETINGS}


def greeting_reply(message: str) -> str:
    if _has_cjk(message or ""):
        return (
            "你好!我是你的市场 Copilot —— 把实时行情、新闻与社交情感、whale 动向和宏观信号"
            "汇成一个带出处的回答。问我任意资产(比如「比特币怎么样」「对比 BTC 和 ETH」)"
            "或大盘都可以。"
        )
    return (
        "Hi! I'm your market copilot — I pull live prices, news & social sentiment, "
        "whale activity and macro signals into one sourced answer. Ask me about any "
        "asset (e.g. \"how is Bitcoin\", \"compare BTC and ETH\") or the market."
    )


def greeting_suggestions(message: str) -> list:
    if _has_cjk(message or ""):
        return ["比特币现在怎么样?", "对比 BTC 和 ETH,哪个风险更高?", "今天大盘/宏观如何?"]
    return ["How is Bitcoin doing today?", "Compare BTC and ETH — which is riskier?", "What's the macro picture today?"]
