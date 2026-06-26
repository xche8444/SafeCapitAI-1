"""Text cleaning + dedup normalization shared across social fetchers.

Extracted from x_pipeline.py so reddit_pipeline and stocktwits_pipeline
don't need to depend on the X (paid) module.
"""
from __future__ import annotations

import re


def clean_text(text: str | None) -> str:
    """Clean text for sentiment analysis.

    Keep meaningful financial words. Remove URLs, mentions, hashtags,
    emojis, and non-ASCII noise.
    """
    if text is None:
        return ""

    text = str(text)
    text = re.sub(r"http\S+|www\S+", "", text)
    text = re.sub(r"@\w+", "", text)
    text = re.sub(r"#", "", text)
    text = re.sub(r"\$(\w+)", r"\1", text)        # $AAPL -> AAPL
    text = text.encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_for_dedup(text: str | None) -> str:
    """Stricter normalization for duplicate detection (lowercase, drop RT/via)."""
    cleaned = clean_text(text).lower()
    cleaned = re.sub(r"\b(rt|via)\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned
