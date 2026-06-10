from __future__ import annotations

import os

from openai import OpenAI

from .base import SYSTEM_RULES, build_rewrite_prompt

DEFAULT_OPENAI_MODEL = "gpt-5.5"
DEFAULT_TEXT_VERBOSITY = "low"
DEFAULT_REASONING_EFFORT = "low"
DEFAULT_SEARCH_CONTEXT_SIZE = "low"
DEFAULT_INCLUDE = [
    "reasoning.encrypted_content",
    "web_search_call.action.sources",
]
PROVIDER_NAME = "openai"


def _model() -> str:
    return os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)


def _api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API")


def _client() -> OpenAI | None:
    api_key = _api_key()
    if not api_key:
        return None

    kwargs = {}
    if not os.getenv("OPENAI_API_KEY"):
        kwargs["api_key"] = api_key
    if os.getenv("OPENAI_BASE_URL"):
        kwargs["base_url"] = os.getenv("OPENAI_BASE_URL")
    return OpenAI(**kwargs)


def _env_bool(name: str, *, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _reasoning_summary() -> str | None:
    value = os.getenv("OPENAI_REASONING_SUMMARY", "null").strip()
    if not value or value.lower() == "null":
        return None
    return value


def _include() -> list[str]:
    raw = os.getenv("OPENAI_INCLUDE")
    if raw is None:
        return list(DEFAULT_INCLUDE)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _tools() -> list[dict]:
    if not _env_bool("OPENAI_WEB_SEARCH_ENABLED", default=True):
        return []
    return [
        {
            "type": "web_search",
            "user_location": {
                "type": "approximate",
            },
            "search_context_size": os.getenv("OPENAI_SEARCH_CONTEXT_SIZE", DEFAULT_SEARCH_CONTEXT_SIZE),
        }
    ]


def _extract_text(response: object) -> str:
    text = getattr(response, "output_text", None)
    if isinstance(text, str):
        return text.strip()

    if hasattr(response, "model_dump"):
        data = response.model_dump()
    elif isinstance(response, dict):
        data = response
    else:
        data = {}

    output_chunks = []
    for item in data.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if not isinstance(content, dict):
                continue
            content_text = content.get("text")
            if isinstance(content_text, str):
                output_chunks.append(content_text)
    return "".join(output_chunks).strip()


def rewrite(payload: dict) -> str | None:
    client = _client()
    if client is None:
        return None

    try:
        response = client.responses.create(
            model=_model(),
            instructions=SYSTEM_RULES,
            input=build_rewrite_prompt(payload),
            text={
                "format": {
                    "type": "text",
                },
                "verbosity": os.getenv("OPENAI_TEXT_VERBOSITY", DEFAULT_TEXT_VERBOSITY),
            },
            reasoning={
                "effort": os.getenv("OPENAI_REASONING_EFFORT", DEFAULT_REASONING_EFFORT),
                "summary": _reasoning_summary(),
            },
            tools=_tools(),
            store=_env_bool("OPENAI_STORE", default=True),
            include=_include(),
        )
        text = _extract_text(response)
        return text or None
    except Exception:
        return None
