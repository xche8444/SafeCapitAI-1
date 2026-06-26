"""Shared LLM client for agent scoring.

Reuses the same Groq + Llama 3.3-70B configuration as Layer3_model
so we have a single API key / provider to manage. Decoupled into its
own module so callers don't import Layer3_model (which has heavier
dependencies for report generation).
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from dotenv import load_dotenv
from openai import OpenAI

# Best-effort .env load — don't override if env was already populated by caller.
_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

logger = logging.getLogger(__name__)

# Defaults for scoring (low-latency Llama 3.3 70B via Groq, free tier).
_DEFAULT_MODEL = "llama-3.3-70b-versatile"
_DEFAULT_LIGHT_MODEL = "llama-3.1-8b-instant"
_DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
_DEFAULT_TIMEOUT = 30.0


def get_light_model_name() -> str:
    """Smaller / cheaper model for high-frequency structured calls (scoring, translation).
    Has its own Groq TPD budget separate from the main 70B model."""
    return os.getenv("GROQ_LIGHT_MODEL", _DEFAULT_LIGHT_MODEL)


def build_scoring_client(
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: float = _DEFAULT_TIMEOUT,
) -> tuple[OpenAI, str]:
    """Construct an OpenAI-compatible client and return (client, model_name).

    Defaults to Groq + Llama 3.3-70B. Caller can override via env vars
    LLM_PROVIDER=ollama or by passing explicit args.
    """
    provider = os.getenv("LLM_PROVIDER", "groq").lower()

    if provider == "ollama":
        client = OpenAI(
            api_key=api_key or "ollama",
            base_url=base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            timeout=timeout,
        )
        return client, model or os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

    key = api_key or os.getenv("GROQ_API_KEY", "")
    if not key:
        raise RuntimeError(
            "GROQ_API_KEY is not set in .env. Cannot build scoring client."
        )
    client = OpenAI(
        api_key=key,
        base_url=base_url or _DEFAULT_BASE_URL,
        timeout=timeout,
    )
    return client, model or _DEFAULT_MODEL
