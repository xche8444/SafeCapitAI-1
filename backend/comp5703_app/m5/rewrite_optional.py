from .model_provider import (
    LOCAL_LLM_PROVIDER_NAME,
    OPENAI_PROVIDER_NAME,
    RewriteResult,
    rewrite_with_local_llm,
    rewrite_with_openai_api,
)


def rewrite_with_available_model(payload: dict, enabled: bool = False) -> RewriteResult:
    draft = payload.get("draft_explanation", "")

    if not enabled:
        return RewriteResult(text=draft, provider="template-only")

    openai_text = rewrite_with_openai_api(payload)
    if openai_text:
        return RewriteResult(text=openai_text, provider=OPENAI_PROVIDER_NAME)

    ollama_text = rewrite_with_local_llm(payload)
    if ollama_text:
        return RewriteResult(text=ollama_text, provider=LOCAL_LLM_PROVIDER_NAME)

    return RewriteResult(text=draft, provider="template-only")


def rewrite_with_open_source_model(payload: dict, enabled: bool = False) -> str:
    draft = payload.get("draft_explanation", "")

    if not enabled:
        return draft

    return rewrite_with_local_llm(payload) or draft
