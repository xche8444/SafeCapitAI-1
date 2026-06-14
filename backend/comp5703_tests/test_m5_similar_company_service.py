from __future__ import annotations

import json
import os
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.m5 import similar_company_service


class DummyOpenAIResponse:
    def __init__(self, output_text: str) -> None:
        self.output_text = output_text


@contextmanager
def similar_company_env(**updates: str | None):
    tracked_keys = (
        "M5_SIMILAR_COMPANY_SEARCH_LIMIT",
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


def target_detail() -> dict:
    return {
        "id": "united_states:AAPL",
        "name": "Apple Inc.",
        "countryId": "united_states",
        "country": "United States",
        "sector": "Technology",
        "snapshot": {"year": 2026, "assets": 350.0, "fragilityScore": 42},
        "riskState": "Stable",
        "fragilityScore": 42,
    }


def target_insight() -> dict:
    return {
        "summary": "Large technology company with recurring services exposure.",
        "topRiskDrivers": [{"label": "Liquidity", "value": "cash buffer remains strong"}],
    }


def candidate_rows() -> list[dict]:
    return [
        {
            "id": "united_states:MSFT",
            "name": "Microsoft Corporation",
            "countryId": "united_states",
            "country": "United States",
            "sector": "Technology",
            "riskState": "Stable",
            "snapshot": {"year": 2026, "assets": 330.0, "fragilityScore": 44},
        },
        {
            "id": "united_states:GOOG",
            "name": "Alphabet Inc.",
            "countryId": "united_states",
            "country": "United States",
            "sector": "Technology",
            "riskState": "Stable",
            "snapshot": {"year": 2026, "assets": 420.0, "fragilityScore": 40},
        },
        {
            "id": "united_states:JPM",
            "name": "JPMorgan Chase & Co.",
            "countryId": "united_states",
            "country": "United States",
            "sector": "Financial Services",
            "riskState": "Watch",
            "snapshot": {"year": 2026, "assets": 380.0, "fragilityScore": 41},
        },
    ]


class M5SimilarCompanyServiceTests(unittest.TestCase):
    def test_limit_defaults_to_ten_when_env_is_missing_or_invalid(self) -> None:
        with similar_company_env():
            self.assertEqual(similar_company_service.configured_similar_company_search_limit(), 10)

        with similar_company_env(M5_SIMILAR_COMPANY_SEARCH_LIMIT="7"):
            self.assertEqual(similar_company_service.configured_similar_company_search_limit(), 7)

        with similar_company_env(M5_SIMILAR_COMPANY_SEARCH_LIMIT="not-a-number"):
            self.assertEqual(similar_company_service.configured_similar_company_search_limit(), 10)

    def test_local_generation_returns_ranked_company_ids(self) -> None:
        with patch.object(
            similar_company_service.repository,
            "get_company_report_history",
            return_value=[{"year": 2025}, {"year": 2026}],
        ), patch.object(
            similar_company_service.repository,
            "get_company_detail",
            return_value=target_detail(),
        ), patch.object(
            similar_company_service.repository,
            "get_company_insight",
            return_value=target_insight(),
        ), patch.object(
            similar_company_service.repository,
            "list_companies",
            return_value=candidate_rows(),
        ) as list_companies:
            result = similar_company_service.generate_similar_company_ids_local("united_states:AAPL", 2)

        self.assertEqual(result, ["united_states:MSFT", "united_states:GOOG"])
        self.assertGreaterEqual(list_companies.call_count, 1)
        self.assertEqual(list_companies.call_args_list[0].kwargs["year"], 2026)
        self.assertEqual(list_companies.call_args_list[0].kwargs["sector"], "Technology")
        self.assertEqual(list_companies.call_args_list[0].kwargs["country_id"], "united_states")

    def test_openai_generation_uses_json_schema_and_filters_invalid_ids(self) -> None:
        openai_payload = {
            "company_ids": [
                "united_states:MSFT",
                "united_states:AAPL",
                "united_states:UNKNOWN",
                "united_states:GOOG",
            ]
        }
        with similar_company_env(OPENAI_API_KEY="sk-test"):
            with patch.object(
                similar_company_service.repository,
                "get_company_report_history",
                return_value=[{"year": 2026}],
            ), patch.object(
                similar_company_service.repository,
                "get_company_detail",
                return_value=target_detail(),
            ), patch.object(
                similar_company_service.repository,
                "get_company_insight",
                return_value=target_insight(),
            ), patch.object(
                similar_company_service.repository,
                "list_companies",
                return_value=candidate_rows(),
            ), patch(
                "app.m5.similar_company_service.OpenAI",
            ) as mocked_openai:
                mocked_openai.return_value.responses.create.return_value = DummyOpenAIResponse(json.dumps(openai_payload))
                result = similar_company_service.generate_similar_company_ids_openai("united_states:AAPL", 5)

        self.assertEqual(result, ["united_states:MSFT", "united_states:GOOG"])
        mocked_openai.assert_called_once_with()
        request_kwargs = mocked_openai.return_value.responses.create.call_args.kwargs
        self.assertEqual(request_kwargs["model"], "gpt-5.5")
        self.assertIn("Return at most 5 company_ids", request_kwargs["input"])
        self.assertEqual(request_kwargs["text"]["format"]["schema"]["properties"]["company_ids"]["maxItems"], 5)
        self.assertEqual(request_kwargs["text"]["format"]["strict"], True)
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

    def test_auto_generation_falls_back_to_local_when_openai_is_unavailable(self) -> None:
        with patch(
            "app.m5.similar_company_service.generate_similar_company_ids_openai",
            side_effect=similar_company_service.SimilarCompanySearchError("missing key"),
        ), patch(
            "app.m5.similar_company_service.generate_similar_company_ids_local",
            return_value=["united_states:MSFT"],
        ) as local_search:
            result = similar_company_service.generate_similar_company_ids("united_states:AAPL", 3)

        self.assertEqual(result, ["united_states:MSFT"])
        local_search.assert_called_once_with("united_states:AAPL", 3)


if __name__ == "__main__":
    unittest.main()
