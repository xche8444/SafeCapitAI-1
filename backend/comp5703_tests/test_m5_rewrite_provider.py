from __future__ import annotations

import os
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.m5.model_provider import local_llm, openai_api
from app.m5.schemas import CompanyInsightInput, ReasonTag
from app.m5.service import enrich_company_insight


class DummyResponse:
    def __init__(self, payload: dict, *, status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self.payload


class DummyOpenAIResponse:
    def __init__(self, output_text: str) -> None:
        self.output_text = output_text


@contextmanager
def provider_env(**updates: str | None):
    tracked_keys = (
        "OPENAI_API_KEY",
        "OPENAI_API",
        "OPENAI_BASE_URL",
        "OPENAI_MODEL",
        "OPENAI_TEXT_VERBOSITY",
        "OPENAI_REASONING_EFFORT",
        "OPENAI_REASONING_SUMMARY",
        "OPENAI_WEB_SEARCH_ENABLED",
        "OPENAI_SEARCH_CONTEXT_SIZE",
        "OPENAI_STORE",
        "OPENAI_INCLUDE",
        "OLLAMA_URL",
        "OLLAMA_MODEL",
    )
    original = {key: os.environ.get(key) for key in tracked_keys}

    try:
        for key in tracked_keys:
            os.environ.pop(key, None)
        for key, value in updates.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def sample_insight() -> CompanyInsightInput:
    return CompanyInsightInput(
        companyId="sample:ABC",
        companyName="ABC Ltd",
        year=2026,
        summary="liquidity pressure is rising",
        aiExplanation="",
        riskLevel="elevated",
        riskState="Under Pressure",
        confidenceLevel="High",
        reasonTags=[ReasonTag(label="Current ratio", value="0.82")],
        topRiskDrivers=[ReasonTag(label="Liquidity", value="cash buffer is thin")],
        evidenceLinks=[],
    )


class M5RewriteProviderTests(unittest.TestCase):
    def test_provider_modules_expose_matching_rewrite_entrypoint(self) -> None:
        self.assertEqual(openai_api.PROVIDER_NAME, "openai")
        self.assertEqual(local_llm.PROVIDER_NAME, "ollama-local")
        self.assertTrue(callable(openai_api.rewrite))
        self.assertTrue(callable(local_llm.rewrite))

    def test_rewrite_prefers_openai_when_api_key_exists(self) -> None:
        with provider_env(OPENAI_API_KEY="sk-test"):
            with patch(
                "app.m5.model_provider.openai_api.OpenAI",
            ) as mocked_openai:
                mocked_openai.return_value.responses.create.return_value = DummyOpenAIResponse("OpenAI rewrite.")
                result = enrich_company_insight(sample_insight(), enable_rewrite=True)

        self.assertEqual(result.aiExplanation, "OpenAI rewrite.")
        self.assertEqual(result.policyFlags["provider"], "openai")
        mocked_openai.assert_called_once_with()
        request_kwargs = mocked_openai.return_value.responses.create.call_args.kwargs
        self.assertEqual(request_kwargs["model"], "gpt-5.5")
        self.assertEqual(request_kwargs["text"], {"format": {"type": "text"}, "verbosity": "low"})
        self.assertEqual(request_kwargs["reasoning"], {"effort": "low", "summary": None})
        self.assertEqual(
            request_kwargs["tools"],
            [
                {
                    "type": "web_search",
                    "user_location": {"type": "approximate"},
                    "search_context_size": "low",
                }
            ],
        )
        self.assertTrue(request_kwargs["store"])
        self.assertEqual(
            request_kwargs["include"],
            ["reasoning.encrypted_content", "web_search_call.action.sources"],
        )

    def test_rewrite_uses_openai_legacy_env_alias(self) -> None:
        with provider_env(OPENAI_API="sk-legacy"):
            with patch(
                "app.m5.model_provider.openai_api.OpenAI",
            ) as mocked_openai:
                mocked_openai.return_value.responses.create.return_value = DummyOpenAIResponse("OpenAI alias rewrite.")
                result = enrich_company_insight(sample_insight(), enable_rewrite=True)

        self.assertEqual(result.aiExplanation, "OpenAI alias rewrite.")
        self.assertEqual(result.policyFlags["provider"], "openai")
        mocked_openai.assert_called_once_with(api_key="sk-legacy")

    def test_rewrite_falls_back_to_ollama_when_openai_fails(self) -> None:
        with provider_env(OPENAI_API_KEY="sk-test"):
            with patch(
                "app.m5.model_provider.openai_api.OpenAI",
            ) as mocked_openai:
                mocked_openai.return_value.responses.create.side_effect = RuntimeError("openai unavailable")
                with patch(
                    "app.m5.model_provider.local_llm.requests.post",
                    return_value=DummyResponse({"response": "Local rewrite."}),
                ) as mocked_local_post:
                    result = enrich_company_insight(sample_insight(), enable_rewrite=True)

        self.assertEqual(result.aiExplanation, "Local rewrite.")
        self.assertEqual(result.policyFlags["provider"], "ollama-local")
        mocked_openai.return_value.responses.create.assert_called_once()
        mocked_local_post.assert_called_once()
        self.assertEqual(mocked_local_post.call_args.args[0], "http://localhost:11434/api/generate")

    def test_rewrite_uses_ollama_when_openai_key_is_missing(self) -> None:
        with provider_env():
            with patch(
                "app.m5.model_provider.openai_api.OpenAI",
            ) as mocked_openai:
                with patch(
                    "app.m5.model_provider.local_llm.requests.post",
                    return_value=DummyResponse({"response": "Local rewrite."}),
                ) as mocked_local_post:
                    result = enrich_company_insight(sample_insight(), enable_rewrite=True)

        self.assertEqual(result.aiExplanation, "Local rewrite.")
        self.assertEqual(result.policyFlags["provider"], "ollama-local")
        mocked_openai.assert_not_called()
        mocked_local_post.assert_called_once()
        self.assertEqual(mocked_local_post.call_args.args[0], "http://localhost:11434/api/generate")

    def test_rewrite_disabled_stays_template_only(self) -> None:
        with provider_env(OPENAI_API_KEY="sk-test"):
            with patch(
                "app.m5.model_provider.openai_api.OpenAI",
            ) as mocked_openai:
                result = enrich_company_insight(sample_insight(), enable_rewrite=False)

        self.assertIn("This entity is currently assessed", result.aiExplanation)
        self.assertEqual(result.policyFlags["provider"], "template-only")
        mocked_openai.assert_not_called()


if __name__ == "__main__":
    unittest.main()
