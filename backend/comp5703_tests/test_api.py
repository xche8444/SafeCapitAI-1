from __future__ import annotations

import importlib
import os
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if "openai" not in sys.modules:
    openai_stub = types.ModuleType("openai")

    class _OpenAIStub:
        def __init__(self, *args, **kwargs) -> None:
            pass

    openai_stub.OpenAI = _OpenAIStub
    sys.modules["openai"] = openai_stub

from app.main import app
from app.schemas import (
    DashboardInitialResponse,
    KpisResponse,
    MarketCompaniesResponse,
    MarketDetailResponse,
)
from fastapi.testclient import TestClient

EXPECTED_LANGUAGES = [
    {"code": "en", "name": "English"},
    {"code": "tr", "name": "Turkish"},
    {"code": "zh", "name": "Chinese"},
    {"code": "ar", "name": "Arabic"},
    {"code": "ru", "name": "Russian"},
    {"code": "de", "name": "German"},
    {"code": "es", "name": "Spanish"},
    {"code": "pt", "name": "Portuguese"},
]


@contextmanager
def app_client_with_env(**env_overrides: str | None):
    import app.main as main_module

    tracked_keys = (
        "DATABASE_URL",
        "APP_ENV",
        "ENABLE_API_DOCS",
        "EXPOSE_STARTUP_STATUS_DETAIL",
    )
    original_env = {key: os.environ.get(key) for key in tracked_keys}

    try:
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        for key in tracked_keys:
            if key == "DATABASE_URL":
                continue
            if key in env_overrides:
                value = env_overrides[key]
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            else:
                os.environ.pop(key, None)

        main_module = importlib.reload(main_module)
        with TestClient(main_module.app) as client:
            yield client
    finally:
        for key, value in original_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        importlib.reload(main_module)


class DeliveryApiTests(unittest.TestCase):
    def test_healthcheck_returns_ok(self) -> None:
        response = TestClient(app).get("/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_markets_endpoint_returns_seeded_markets(self) -> None:
        mock_markets = [{"id": "germany", "name": "Germany", "lat": 51.1657, "lon": 10.4515, "companyCount": 3}]
        with patch("app.api.routes.load_markets", return_value=mock_markets):
            response = TestClient(app).get("/api/markets", params={"language": "Turkish"})
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertIn("data", payload)
        self.assertIn("meta", payload)
        self.assertEqual(payload["meta"]["count"], 1)
        self.assertEqual(payload["meta"]["language"], "tr")
        self.assertEqual(len(payload["data"]), payload["meta"]["count"])

    def test_languages_endpoint_returns_supported_languages(self) -> None:
        response = TestClient(app).get("/api/languages")
        payload = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["data"], EXPECTED_LANGUAGES)
        self.assertEqual(payload["meta"]["default"], "en")

    def test_market_detail_endpoint_matches_response_schema(self) -> None:
        detail = {
            "id": "germany",
            "name": "Germany",
            "lat": 51.1657,
            "lon": 10.4515,
            "companyCount": 3,
            "averageFragility": 66,
            "averageConfidence": 76,
            "highFragilityCount": 1,
            "summary": "Germany summary",
        }
        with patch("app.api.routes.get_market_detail", return_value=detail):
            response = TestClient(app).get("/api/markets/germany", params={"year": 2026, "language": "en"})
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        validated = MarketDetailResponse.model_validate(payload)
        self.assertEqual(validated.data.id, "germany")
        self.assertEqual(validated.data.companyCount, 3)

    def test_dashboard_kpis_endpoint_matches_response_schema(self) -> None:
        kpis = {
            "year": 2026,
            "companyCount": 6,
            "highFragilityCount": 1,
            "highFragilityThreshold": 80,
            "averageConfidence": 76,
        }
        with patch("app.api.routes.get_kpis", return_value=kpis):
            response = TestClient(app).get(
                "/api/dashboard/kpis",
                params={"year": 2026, "fragilityMin": 0, "countryId": "germany", "language": "en"},
            )
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        validated = KpisResponse.model_validate(payload)
        self.assertEqual(validated.data.year, 2026)
        self.assertEqual(validated.data.companyCount, 6)

    def test_dashboard_overview_returns_frontend_bootstrap_payload(self) -> None:
        overview = {
            "year": 2026,
            "defaultMarketId": "germany",
            "defaultCompanyId": "germany-rheinwerk-industrial",
            "kpis": {"year": 2026, "companyCount": 6, "highFragilityCount": 1, "highFragilityThreshold": 80, "averageConfidence": 76},
            "filters": {"years": [2026], "sectors": ["Manufacturing"], "assetBuckets": ["All Sizes"]},
            "marketSummary": {"id": "germany", "name": "Germany", "companyCount": 3, "averageFragility": 66, "averageConfidence": 76, "highFragilityCount": 1, "summary": "Summary"},
            "companies": [
                {
                    "id": "germany-rheinwerk-industrial",
                    "name": "Rheinwerk Industrial",
                    "countryId": "germany",
                    "country": "Germany",
                    "sector": "Manufacturing",
                    "riskLevel": "elevated",
                    "riskState": "Under Pressure",
                    "snapshot": {"year": 2026, "assets": 128.0, "fragility": 79, "fragilityScore": 79, "confidence": 73, "confidenceScore": 73},
                    "sparklineYears": [2022, 2023, 2024, 2025, 2026],
                    "sparklineFragility": [64, 65, 60, 60, 79],
                }
            ],
            "companyDetail": {
                "id": "germany-rheinwerk-industrial",
                "name": "Rheinwerk Industrial",
                "countryId": "germany",
                "country": "Germany",
                "sector": "Manufacturing",
                "snapshot": {"year": 2026, "assets": 128.0, "fragility": 79, "fragilityScore": 79, "confidence": 73, "confidenceScore": 73},
                "confidenceLevel": "Solid",
                "riskLevel": "elevated",
                "riskState": "Under Pressure",
                "fragilityScore": 79,
                "confidenceScore": 73,
            },
            "companyInsight": {
                "companyId": "germany-rheinwerk-industrial",
                "year": 2026,
                "summary": "Summary",
                "aiExplanation": "Summary",
                "riskLevel": "elevated",
                "riskState": "Under Pressure",
                "confidenceLevel": "Solid",
                "reasonTags": [{"label": "Debt pressure", "value": "+78%"}],
                "topRiskDrivers": [{"label": "Debt pressure", "value": "+78%"}],
            },
            "companyHistory": [{"year": 2026, "fragility": 79, "confidence": 73, "assets": 128.0, "totalDebt": 65.4, "currentRatio": 0.78, "leverage": 0.684}],
            "companyBalanceSheet": {
                "companyId": "germany-rheinwerk-industrial",
                "year": 2026,
                "assets": 128.0,
                "liabilities": 87.5,
                "equity": 40.6,
                "assetsBreakdown": {"cash": 15.2},
                "liabilitiesBreakdown": {"shortTermDebt": 29.0},
                "equityBreakdown": {"commonEquity": 18.5},
            },
        }
        with patch("app.api.routes.get_dashboard_overview", return_value=overview):
            response = TestClient(app).get("/api/dashboard/overview", params={"year": 2026})
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["defaultMarketId"], "germany")
        self.assertEqual(payload["defaultCompanyId"], "germany-rheinwerk-industrial")
        self.assertIn("companies", payload)
        self.assertIn("companyDetail", payload)
        self.assertIn("companyInsight", payload)
        self.assertIn("companyHistory", payload)
        self.assertIn("companyBalanceSheet", payload)

    def test_dashboard_initial_endpoint_matches_response_schema(self) -> None:
        initial = {
            "year": 2026,
            "defaultMarketId": "germany",
            "defaultCompanyId": "germany-rheinwerk-industrial",
            "kpis": {"year": 2026, "companyCount": 6, "highFragilityCount": 1, "highFragilityThreshold": 80, "averageConfidence": 76},
            "filters": {"years": [2026], "sectors": ["Manufacturing"], "assetBuckets": ["All Sizes"]},
            "marketSummary": {"id": "germany", "name": "Germany", "companyCount": 3, "averageFragility": 66, "averageConfidence": 76, "highFragilityCount": 1, "summary": "Summary"},
            "companies": [
                {
                    "id": "germany-rheinwerk-industrial",
                    "name": "Rheinwerk Industrial",
                    "countryId": "germany",
                    "country": "Germany",
                    "sector": "Manufacturing",
                    "riskLevel": "elevated",
                    "riskState": "Under Pressure",
                    "snapshot": {"year": 2026, "assets": 128.0, "fragility": 79, "fragilityScore": 79, "confidence": 73, "confidenceScore": 73},
                    "sparklineYears": [2022, 2023, 2024, 2025, 2026],
                    "sparklineFragility": [64, 65, 60, 60, 79],
                }
            ],
        }
        with patch("app.api.routes.get_dashboard_initial", return_value=initial):
            response = TestClient(app).get("/api/dashboard/initial", params={"year": 2026})
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        validated = DashboardInitialResponse.model_validate(payload)
        self.assertEqual(validated.data.defaultMarketId, "germany")
        self.assertEqual(len(validated.data.companies), 1)

    def test_companies_endpoint_supports_filter_and_meta(self) -> None:
        items = [
            {
                "id": "germany-rheinwerk-industrial",
                "name": "Rheinwerk Industrial",
                "countryId": "germany",
                "country": "Germany",
                "sector": "Manufacturing",
                "riskLevel": "elevated",
                "riskState": "Under Pressure",
                "snapshot": {"year": 2026, "assets": 128.0, "fragility": 79, "fragilityScore": 79, "confidence": 73, "confidenceScore": 73},
                "sparklineYears": [2022, 2023, 2024, 2025, 2026],
                "sparklineFragility": [64, 65, 60, 60, 79],
            }
        ]
        with patch("app.api.routes.load_companies", return_value=items):
            response = TestClient(app).get(
                "/api/companies",
                params={"year": 2026, "sector": "Manufacturing", "sort": "fragility_desc", "limit": 3, "offset": 0},
            )
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["meta"]["limit"], 3)
        self.assertLessEqual(len(payload["data"]), 3)
        if payload["data"]:
            self.assertIn("snapshot", payload["data"][0])

    def test_market_companies_endpoint_matches_response_schema(self) -> None:
        items = [
            {
                "id": "germany-rheinwerk-industrial",
                "name": "Rheinwerk Industrial",
                "sector": "Manufacturing",
                "riskLevel": "elevated",
                "riskState": "Under Pressure",
                "snapshot": {"year": 2026, "assets": 128.0, "fragility": 79, "fragilityScore": 79, "confidence": 73, "confidenceScore": 73},
            }
        ]
        with patch("app.api.routes.load_market_companies", return_value=items):
            response = TestClient(app).get(
                "/api/markets/germany/companies",
                params={"year": 2026, "search": "", "sector": "Manufacturing", "asset": "All Sizes"},
            )
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        validated = MarketCompaniesResponse.model_validate(payload)
        self.assertEqual(validated.meta["marketId"], "germany")
        self.assertEqual(validated.data[0].name, "Rheinwerk Industrial")

    def test_company_detail_endpoint_returns_expected_fields(self) -> None:
        detail = {
            "id": "germany-rheinwerk-industrial",
            "name": "Rheinwerk Industrial",
            "countryId": "germany",
            "country": "Germany",
            "sector": "Manufacturing",
            "snapshot": {"year": 2026, "assets": 128.0, "fragility": 79, "fragilityScore": 79, "confidence": 73, "confidenceScore": 73},
            "confidenceLevel": "Solid",
            "riskLevel": "elevated",
            "riskState": "Under Pressure",
            "fragilityScore": 79,
            "confidenceScore": 73,
        }
        with patch("app.api.routes.get_company_detail", return_value=detail):
            response = TestClient(app).get("/api/companies/germany-rheinwerk-industrial", params={"year": 2026})
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["name"], "Rheinwerk Industrial")
        self.assertEqual(payload["countryId"], "germany")
        self.assertIn("riskState", payload)

    def test_company_insight_endpoint_returns_risk_drivers(self) -> None:
        insight = {
            "companyId": "germany-rheinwerk-industrial",
            "year": 2026,
            "summary": "Summary",
            "aiExplanation": "Summary",
            "riskLevel": "elevated",
            "riskState": "Under Pressure",
            "confidenceLevel": "Solid",
            "reasonTags": [{"label": "Debt pressure", "value": "+78%"}],
            "topRiskDrivers": [{"label": "Debt pressure", "value": "+78%"}],
        }
        with patch("app.api.routes.get_company_insight", return_value=insight):
            response = TestClient(app).get("/api/companies/germany-rheinwerk-industrial/insight", params={"year": 2026})
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["companyId"], "germany-rheinwerk-industrial")
        self.assertIsInstance(payload["topRiskDrivers"], list)

    def test_company_history_endpoint_returns_filtered_range(self) -> None:
        history = [
            {"year": 2024, "fragility": 60, "confidence": 74, "assets": 123.7, "totalDebt": 60.8, "currentRatio": 0.92, "leverage": 0.49},
            {"year": 2025, "fragility": 60, "confidence": 73, "assets": 124.9, "totalDebt": 64.3, "currentRatio": 0.86, "leverage": 0.51},
            {"year": 2026, "fragility": 79, "confidence": 73, "assets": 128.0, "totalDebt": 65.4, "currentRatio": 0.78, "leverage": 0.684},
        ]
        with patch("app.api.routes.get_company_history", return_value=history):
            response = TestClient(app).get(
                "/api/companies/germany-rheinwerk-industrial/history",
                params={"fromYear": 2024, "toYear": 2026},
            )
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["meta"]["count"], 3)
        self.assertEqual([item["year"] for item in payload["data"]], [2024, 2025, 2026])

    def test_company_scoring_trends_endpoint_returns_category_payload(self) -> None:
        trends = {
            "companyId": "germany:ABC",
            "asOf": "2026",
            "categories": [
                {
                    "id": "liquidity",
                    "label": "Liquidity",
                    "currentScore": 59.0,
                    "history": [
                        {"period": "2025", "score": 57.0},
                        {"period": "2026", "score": 59.0},
                    ],
                    "rules": [
                        {
                            "id": "rule_1_liquidity",
                            "label": "Original liquidity rule",
                            "description": "",
                            "currentScore": 90.67,
                            "history": [
                                {"period": "2025", "score": 75.0},
                                {"period": "2026", "score": 90.67},
                            ],
                        }
                    ],
                }
            ],
        }
        with patch("app.api.routes.get_company_scoring_trends", return_value=trends):
            response = TestClient(app).get("/api/companies/germany:ABC/scoring-trends")
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["companyId"], "germany:ABC")
        self.assertIn("categories", payload)
        self.assertEqual(payload["categories"][0]["id"], "liquidity")
        self.assertEqual(payload["categories"][0]["rules"][0]["currentScore"], 90.67)

    def test_company_scoring_trends_endpoint_returns_empty_categories_without_error(self) -> None:
        trends = {"companyId": "germany:no-trends", "asOf": None, "categories": []}
        with patch("app.api.routes.get_company_scoring_trends", return_value=trends):
            response = TestClient(app).get("/api/companies/germany:no-trends/scoring-trends")
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["companyId"], "germany:no-trends")
        self.assertEqual(payload["categories"], [])

    def test_peer_risk_constellation_endpoint_returns_renderable_peer_payload(self) -> None:
        snapshots = {
            "united_states:AAPL": {
                "companyId": "united_states:AAPL",
                "ticker": "AAPL",
                "name": "Apple Inc.",
                "categoryScores": {"liquidity": 15.19, "debt": 8, "refinancing": 24},
            },
            "united_states:MSFT": {
                "companyId": "united_states:MSFT",
                "ticker": "MSFT",
                "name": "Microsoft Corporation",
                "categoryScores": {"liquidity": 22.1, "debt": 12.4, "refinancing": 31},
            },
            "united_states:GOOGL": {
                "companyId": "united_states:GOOGL",
                "ticker": "GOOGL",
                "name": "Alphabet Inc.",
                "categoryScores": {"liquidity": 18, "debt": 11, "refinancing": None},
            },
            "united_states:AMZN": {
                "companyId": "united_states:AMZN",
                "ticker": "AMZN",
                "name": "Amazon.com Inc.",
                "categoryScores": {"liquidity": 25, "debt": 19, "refinancing": None},
            },
            "united_states:TSLA": {
                "companyId": "united_states:TSLA",
                "ticker": "TSLA",
                "name": "Tesla Inc.",
                "categoryScores": {"liquidity": 40, "debt": None, "refinancing": 50},
            },
        }
        similar_ids = [
            "united_states:MSFT",
            "united_states:GOOGL",
            "united_states:AMZN",
            "united_states:TSLA",
            "united_states:UNKNOWN",
        ]

        def score_lookup(*, company_ids: list[str]) -> dict:
            return {company_id: snapshots[company_id] for company_id in company_ids if company_id in snapshots}

        with patch(
            "app.services.peer_risk_constellation_service.repository.get_company_category_score_snapshots",
            side_effect=score_lookup,
        ), patch(
            "app.services.peer_risk_constellation_service.generate_similar_company_ids",
            return_value=similar_ids,
        ) as mocked_similar:
            response = TestClient(app).get(
                "/api/companies/united_states:AAPL/peer-risk-constellation",
                params={"limit": 5, "provider": "local"},
            )
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        for key in (
            "companyId",
            "renderable",
            "candidateCount",
            "preservedPeerCount",
            "omittedPeerCount",
            "axisPair",
            "peers",
        ):
            self.assertIn(key, payload)
        self.assertTrue(payload["renderable"])
        self.assertEqual(payload["companyId"], "united_states:AAPL")
        self.assertEqual(payload["candidateCount"], 5)
        self.assertEqual(payload["preservedPeerCount"], 3)
        self.assertEqual(payload["omittedPeerCount"], 2)
        self.assertEqual(payload["axisPair"]["x"]["id"], "liquidity")
        self.assertEqual(payload["axisPair"]["y"]["id"], "debt")
        self.assertIsNotNone(payload["selected"])
        self.assertGreaterEqual(len(payload["peers"]), 3)
        self.assertTrue(all(isinstance(peer["x"], (int, float)) for peer in payload["peers"]))
        self.assertTrue(all(isinstance(peer["y"], (int, float)) for peer in payload["peers"]))
        mocked_similar.assert_called_once_with("united_states:AAPL", n=5, provider="local")

    def test_peer_risk_constellation_endpoint_returns_false_when_too_few_peers_survive(self) -> None:
        snapshots = {
            "united_states:AAPL": {
                "companyId": "united_states:AAPL",
                "ticker": "AAPL",
                "name": "Apple Inc.",
                "categoryScores": {"liquidity": 15.19, "debt": 8, "refinancing": None},
            },
            "united_states:MSFT": {
                "companyId": "united_states:MSFT",
                "ticker": "MSFT",
                "name": "Microsoft Corporation",
                "categoryScores": {"liquidity": 22.1, "debt": 12.4, "refinancing": None},
            },
            "united_states:GOOGL": {
                "companyId": "united_states:GOOGL",
                "ticker": "GOOGL",
                "name": "Alphabet Inc.",
                "categoryScores": {"liquidity": 18, "debt": 11, "refinancing": None},
            },
            "united_states:AMZN": {
                "companyId": "united_states:AMZN",
                "ticker": "AMZN",
                "name": "Amazon.com Inc.",
                "categoryScores": {"liquidity": 25, "debt": None, "refinancing": None},
            },
        }
        similar_ids = ["united_states:MSFT", "united_states:GOOGL", "united_states:AMZN"]

        def score_lookup(*, company_ids: list[str]) -> dict:
            return {company_id: snapshots[company_id] for company_id in company_ids if company_id in snapshots}

        with patch(
            "app.services.peer_risk_constellation_service.repository.get_company_category_score_snapshots",
            side_effect=score_lookup,
        ), patch(
            "app.services.peer_risk_constellation_service.generate_similar_company_ids",
            return_value=similar_ids,
        ):
            response = TestClient(app).get("/api/companies/united_states:AAPL/peer-risk-constellation")
            payload = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(payload["renderable"])
        self.assertEqual(payload["reason"], "insufficient_peer_scores")
        self.assertEqual(payload["candidateCount"], 3)
        self.assertEqual(payload["preservedPeerCount"], 0)
        self.assertEqual(payload["omittedPeerCount"], 3)
        self.assertIsNone(payload["axisPair"])
        self.assertIsNone(payload["selected"])
        self.assertEqual(payload["peers"], [])

    def test_company_balance_sheet_endpoint_returns_breakdowns(self) -> None:
        balance = {
            "companyId": "germany-rheinwerk-industrial",
            "year": 2026,
            "assets": 128.0,
            "liabilities": 87.5,
            "equity": 40.6,
            "assetsBreakdown": {"cash": 15.2},
            "liabilitiesBreakdown": {"shortTermDebt": 29.0},
            "equityBreakdown": {"commonEquity": 18.5},
        }
        with patch("app.api.routes.get_company_balance_sheet", return_value=balance):
            response = TestClient(app).get("/api/companies/germany-rheinwerk-industrial/balance-sheet", params={"year": 2026})
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["companyId"], "germany-rheinwerk-industrial")
        self.assertIn("assetsBreakdown", payload)

    def test_filters_endpoint_returns_filter_options(self) -> None:
        filters = {"years": [2026], "sectors": ["Manufacturing"], "assetBuckets": ["All Sizes"]}
        with patch("app.api.routes.get_filters", return_value=filters):
            response = TestClient(app).get("/api/filters")
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertIn("years", payload)
        self.assertIn("sectors", payload)
        self.assertIn("assetBuckets", payload)

    def test_missing_company_returns_standard_404_payload(self) -> None:
        with patch("app.api.routes.get_company_detail", return_value=None):
            response = TestClient(app).get("/api/companies/not-a-real-company", params={"year": 2026})
            payload = response.json()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(payload["error"]["code"], "NOT_FOUND")

    def test_invalid_fragility_min_returns_validation_error_payload(self) -> None:
        response = TestClient(app).get("/api/companies", params={"fragilityMin": 999})
        payload = response.json()

        self.assertEqual(response.status_code, 422)
        self.assertEqual(payload["error"]["code"], "VALIDATION_ERROR")

    def test_invalid_language_returns_validation_error_payload(self) -> None:
        response = TestClient(app).get("/api/markets", params={"language": "Klingon"})
        payload = response.json()

        self.assertEqual(response.status_code, 422)
        self.assertEqual(payload["error"]["code"], "VALIDATION_ERROR")

    def test_docs_and_openapi_are_hidden_in_production_mode(self) -> None:
        with app_client_with_env(APP_ENV="production") as client:
            docs_response = client.get("/docs")
            openapi_response = client.get("/openapi.json")

        self.assertEqual(docs_response.status_code, 404)
        self.assertEqual(openapi_response.status_code, 404)

    def test_startup_status_is_minimal_in_production_mode(self) -> None:
        with app_client_with_env(APP_ENV="production") as client:
            response = client.get("/api/startup-status")
            payload = response.json()["data"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(payload.keys()), {"state", "ready"})
        self.assertIsInstance(payload["ready"], bool)


if __name__ == "__main__":
    unittest.main()
