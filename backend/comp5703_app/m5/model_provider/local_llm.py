from __future__ import annotations

import os

import requests

from .base import SYSTEM_RULES, build_rewrite_prompt

DEFAULT_OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_OLLAMA_MODEL = "phi3:mini"
PROVIDER_NAME = "ollama-local"


def _api_url() -> str:
    return os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL)


def _model() -> str:
    return os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)


def rewrite(payload: dict) -> str | None:
    prompt = f"{SYSTEM_RULES}\n\n{build_rewrite_prompt(payload)}"

    try:
        response = requests.post(
            _api_url(),
            json={
                "model": _model(),
                "prompt": prompt,
                "stream": False,
            },
            timeout=40,
        )
        response.raise_for_status()
        data = response.json()
        text = data.get("response", "").strip()
        return text or None
    except Exception:
        return None
