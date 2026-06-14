from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.m5.api import router as m5_router
from app.m5.generator import build_long_explanation
from app.m5.guardrails import contains_forbidden_language
from app.m5.rewrite_optional import rewrite_with_available_model
from app.m5.schemas import CompanyInsightInput, ReasonTag
from app.m5.service import enrich_company_insight


def _enabled(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _openai_key_configured() -> bool:
    key = (os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API") or "").strip()
    return bool(key and not key.startswith("<"))


def _live_skip_reason() -> str | None:
    if not _enabled(os.getenv("RUN_OPENAI_LIVE_TESTS")):
        return "set RUN_OPENAI_LIVE_TESTS=1 to run paid/networked OpenAI integration tests"
    if not _openai_key_configured():
        return "set OPENAI_API_KEY or OPENAI_API to run live OpenAI integration tests"
    return None


LIVE_SKIP_REASON = _live_skip_reason()


def sample_insight() -> CompanyInsightInput:
    return CompanyInsightInput(
        companyId="live-openai:aurora-grid-components",
        companyName="Aurora Grid Components",
        year=2026,
        summary="Current liabilities rose faster than the liquid asset buffer.",
        aiExplanation="",
        riskLevel="elevated",
        riskState="Under Pressure",
        confidenceLevel="High",
        previousFiscalYear=2025,
        previousYearAssets=184.4,
        previousYearLiabilities=102.8,
        previousYearEquity=81.6,
        reasonTags=[
            ReasonTag(label="Current ratio", value="0.82"),
            ReasonTag(label="Leverage", value="68%"),
        ],
        topRiskDrivers=[
            ReasonTag(label="Liquidity pressure", value="cash buffer is thin"),
            ReasonTag(label="Debt maturity load", value="near-term obligations increased"),
        ],
        evidenceLinks=[],
    )


def sample_rewrite_payload() -> dict:
    insight = sample_insight()
    draft = build_long_explanation(insight)
    return {
        "companyName": insight.companyName,
        "fiscalYear": insight.year,
        "riskState": insight.riskState,
        "riskLevel": insight.riskLevel,
        "confidenceLevel": insight.confidenceLevel,
        "previousFiscalYear": insight.previousFiscalYear,
        "previousYearAssets": insight.previousYearAssets,
        "previousYearLiabilities": insight.previousYearLiabilities,
        "previousYearEquity": insight.previousYearEquity,
        "summary": insight.summary,
        "topRiskDrivers": [d.model_dump() for d in insight.topRiskDrivers],
        "draft_explanation": draft,
    }


@unittest.skipIf(LIVE_SKIP_REASON is not None, LIVE_SKIP_REASON or "")
class M5LiveOpenAIIntegrationTests(unittest.TestCase):
    def test_live_provider_rewrites_payload_with_openai(self) -> None:
        payload = sample_rewrite_payload()

        result = rewrite_with_available_model(payload, enabled=True)

        self.assertEqual(result.provider, "openai")
        self.assertGreater(len(result.text), 80)
        self.assertNotEqual(result.text, payload["draft_explanation"])
        self.assertFalse(contains_forbidden_language(result.text))

    def test_live_service_optional_rewrite_uses_openai_provider(self) -> None:
        insight = sample_insight()

        result = enrich_company_insight(insight, enable_rewrite=True)

        self.assertTrue(result.policyFlags["rewriteEnabled"])
        self.assertEqual(result.policyFlags["provider"], "openai")
        self.assertGreater(len(result.aiExplanation or ""), 80)
        self.assertNotEqual(result.aiExplanation, build_long_explanation(insight))
        self.assertFalse(result.policyFlags["forbiddenLanguageDetected"])

    def test_live_endpoint_rewrite_query_uses_openai_provider(self) -> None:
        app = FastAPI()
        app.include_router(m5_router, prefix="/api")
        client = TestClient(app)

        response = client.post(
            "/api/m5/explain",
            params={"rewrite": "true"},
            json=sample_insight().model_dump(),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["policyFlags"]["provider"], "openai")
        self.assertTrue(payload["policyFlags"]["rewriteEnabled"])
        self.assertGreater(len(payload["aiExplanation"]), 80)


if __name__ == "__main__":
    unittest.main(verbosity=2)
