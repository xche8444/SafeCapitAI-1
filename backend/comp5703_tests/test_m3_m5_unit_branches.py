from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@contextmanager
def patched_env(**updates: str | None):
    original = {key: os.environ.get(key) for key in updates}
    try:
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


class M3OrchestrationUnitTests(unittest.TestCase):
    def test_orchestrator_error_and_summary_branches(self) -> None:
        from app import orchestration

        class Store:
            engine = types.SimpleNamespace(dialect=types.SimpleNamespace(name="sqlite"))

            def persist_artifact(self, **kwargs):
                if kwargs["company"] == "ERR":
                    raise RuntimeError("persist failed")
                return {"created": kwargs["company"] == "NEW", "artifact": {"fragility_score": 82}}

        orchestrator = orchestration.M3Orchestrator(artifact_store=Store())
        self.assertEqual(orchestrator._normalize_int_filter([2026, "2025", None, "", 2026]), [2025, 2026])
        with self.assertRaises(ValueError):
            orchestrator._normalize_country("  ")
        with patch.object(orchestrator, "available_source_countries", return_value=[]):
            missing = orchestrator.reconcile_country_artifacts("Australia")
        self.assertEqual(missing["status"], "failed")

        source_rows = [{"company_code": "NEW", "fiscal_year": 2026}, {"company_code": "ERR", "fiscal_year": 2026}]
        with patch.object(orchestrator, "available_source_countries", return_value=["australia"]), patch.object(
            orchestrator,
            "_list_source_company_years",
            return_value=source_rows,
        ):
            result = orchestrator.reconcile_country_artifacts("Australia")
        self.assertEqual(result["status"], "completed_with_errors")
        self.assertEqual(result["summary"]["created_count"], 1)
        self.assertEqual(result["summary"]["failed_count"], 1)
        self.assertIn("persist failed", result["summary"]["failures"][0]["error"])

        with patch.object(orchestrator, "reconcile_country_artifacts", return_value={"status": "completed"}):
            self.assertEqual(orchestrator.trigger_batch_analysis("Australia")["status"], "completed")
        with patch.object(
            orchestrator,
            "reconcile_country_artifacts",
            side_effect=[{"status": "completed"}, {"status": "completed_with_errors"}, {"status": "failed"}],
        ):
            summary = orchestrator.reconcile_countries(["A", "B", "C"], fiscal_years=[2026])
        self.assertEqual(summary["status"], "completed_with_errors")
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["completed_with_errors"], 1)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(orchestration.M3Orchestrator._get_risk_state(10), "Resilient")
        self.assertEqual(orchestration.M3Orchestrator._get_risk_state(50), "Under Pressure")
        self.assertEqual(orchestration.M3Orchestrator._get_risk_state(90), "Fragile")

    def test_celery_task_functions_handle_success_retry_and_queueing(self) -> None:
        from app import orchestration

        class RetryStub:
            def retry(self, exc):
                raise RuntimeError(f"retry: {exc}") from exc

        with patch.object(orchestration, "M3Orchestrator") as orchestrator_cls:
            orchestrator_cls.return_value.trigger_m4_analysis.return_value = {"status": "success"}
            self.assertEqual(
                orchestration.analyze_company_year.run("australia", "ABC", 2026)["status"],
                "success",
            )
            orchestrator_cls.return_value.trigger_m4_analysis.return_value = {"status": "failed", "error": "bad"}
            with patch.object(orchestration.analyze_company_year, "retry", side_effect=RuntimeError("retry: bad")):
                with self.assertRaisesRegex(RuntimeError, "retry: bad"):
                    orchestration.analyze_company_year.run("australia", "ABC", 2026)

        with patch.object(orchestration, "M3Orchestrator") as orchestrator_cls:
            orchestrator_cls.return_value.reconcile_country_artifacts.return_value = {"status": "completed_with_errors"}
            self.assertEqual(orchestration.batch_analyze_country.run("australia", [2026])["status"], "completed_with_errors")
            orchestrator_cls.return_value.reconcile_country_artifacts.return_value = {"status": "failed", "error": "bad"}
            with patch.object(orchestration.batch_analyze_country, "retry", side_effect=RuntimeError("retry: bad")):
                with self.assertRaisesRegex(RuntimeError, "retry: bad"):
                    orchestration.batch_analyze_country.run("australia", [2026])

        with patch.object(orchestration.batch_analyze_country, "delay", side_effect=[types.SimpleNamespace(id="1"), types.SimpleNamespace(id="2")]):
            queued = orchestration.trigger_all_countries_analysis.run(["Australia", "Germany"], ["2026", None])
        self.assertEqual(queued["task_count"], 2)
        self.assertEqual(queued["countries"], ["australia", "germany"])


class M5BranchUnitTests(unittest.TestCase):
    def test_generator_guardrails_and_optional_rewrite_branches(self) -> None:
        from app.m5 import generator, guardrails, rewrite_optional
        from app.m5.schemas import CompanyInsightInput, ReasonTag

        insight = CompanyInsightInput(
            companyId="sample:ABC",
            companyName="ABC Ltd",
            year=2026,
            summary="Summary fallback.",
            aiExplanation="",
            riskLevel="elevated",
            riskState="Custom State",
            confidenceLevel="Custom Confidence",
            reasonTags=[ReasonTag(label="low_liquidity", value="")],
            topRiskDrivers=[],
            evidenceLinks=["https://example.com"],
        )
        self.assertIn("liquidity weakness", generator.build_short_explanation(insight))
        self.assertIn("custom confidence", generator.build_long_explanation(insight))

        no_signal = CompanyInsightInput(
            companyId="sample:XYZ",
            companyName="XYZ Ltd",
            year=2026,
            summary="Only a summary.",
            aiExplanation="",
            riskLevel="",
            riskState=None,
            confidenceLevel=None,
            reasonTags=[],
            topRiskDrivers=[],
            evidenceLinks=[],
        )
        self.assertIn("under pressure", generator.build_short_explanation(no_signal))
        self.assertIn("Summary signal", generator.build_long_explanation(no_signal))
        self.assertTrue(guardrails.contains_forbidden_language("This is a buy recommendation."))
        self.assertIn("does not constitute", guardrails.enforce_non_advisory("Buy this stock"))
        self.assertEqual(guardrails.enforce_non_advisory("Descriptive only."), "Descriptive only.")

        payload = {"draft_explanation": "Draft"}
        self.assertEqual(rewrite_optional.rewrite_with_open_source_model(payload, enabled=False), "Draft")
        with patch("app.m5.rewrite_optional.rewrite_with_local_llm", return_value="Local"):
            self.assertEqual(rewrite_optional.rewrite_with_open_source_model(payload, enabled=True), "Local")
        with patch("app.m5.rewrite_optional.rewrite_with_openai_api", return_value=None), patch(
            "app.m5.rewrite_optional.rewrite_with_local_llm",
            return_value=None,
        ):
            result = rewrite_optional.rewrite_with_available_model(payload, enabled=True)
        self.assertEqual(result.provider, "template-only")

    def test_model_provider_openai_env_and_response_fallbacks(self) -> None:
        from app.m5.model_provider import openai_api

        class DumpResponse:
            def model_dump(self):
                return {"output": [{"content": [{"text": "chunk 1"}, {"text": " chunk 2"}]}]}

        self.assertEqual(openai_api._extract_text(DumpResponse()), "chunk 1 chunk 2")
        self.assertEqual(openai_api._extract_text({"output": [{"content": [{"text": "dict"}]}]}), "dict")
        self.assertEqual(openai_api._extract_text(object()), "")
        with patched_env(
            OPENAI_API_KEY=None,
            OPENAI_API="legacy",
            OPENAI_BASE_URL="https://api.example.com",
            OPENAI_WEB_SEARCH_ENABLED="false",
            OPENAI_INCLUDE="",
            OPENAI_REASONING_SUMMARY="auto",
        ), patch.object(openai_api, "OpenAI") as openai_cls:
            openai_cls.return_value.responses.create.return_value = DumpResponse()
            self.assertEqual(openai_api.rewrite({"draft_explanation": "Draft"}), "chunk 1 chunk 2")
        openai_cls.assert_called_once_with(api_key="legacy", base_url="https://api.example.com")
        request = openai_cls.return_value.responses.create.call_args.kwargs
        self.assertEqual(request["tools"], [])
        self.assertEqual(request["include"], [])
        self.assertEqual(request["reasoning"]["summary"], "auto")
        with patched_env(OPENAI_API_KEY="sk-test"), patch.object(openai_api, "OpenAI") as openai_cls:
            openai_cls.return_value.responses.create.side_effect = RuntimeError("down")
            self.assertIsNone(openai_api.rewrite({"draft_explanation": "Draft"}))

    def test_similar_company_error_branches_and_helpers(self) -> None:
        from app.m5 import similar_company_service as service

        with self.assertRaises(ValueError):
            service.generate_similar_company_ids("united_states:AAPL", 0)
        with patched_env(OPENAI_WEB_SEARCH_ENABLED="false"):
            with self.assertRaises(service.SimilarCompanySearchError):
                service.generate_similar_company_ids_openai("united_states:AAPL", 1)
        with patched_env(OPENAI_WEB_SEARCH_ENABLED="true", OPENAI_API_KEY=None, OPENAI_API=None):
            with self.assertRaises(service.SimilarCompanySearchError):
                service.generate_similar_company_ids_openai("united_states:AAPL", 1)

        target = service._CompanyProfile("base", "Base", "US", "us", "Tech", 2026, 100.0, 50, "Stable")
        self.assertIn("No specific driver", service._openai_prompt(target=target, candidates=[], limit=2))
        self.assertEqual(
            service._valid_company_ids(["base", "", "peer", "unknown", "peer2"], target_company_id="base", candidates=[
                service._CompanyProfile("peer", "Peer", "US", "us", "Tech", 2026, 80.0, 52, "Stable"),
                service._CompanyProfile("peer2", "Peer 2", "US", "us", "Tech", 2026, 90.0, 55, "Stable"),
            ], limit=1),
            ["peer"],
        )
        self.assertEqual(service._response_text({"output": [{"content": [{"text": "payload"}]}]}), "payload")

        with patch.object(service.repository, "get_company_report_history", side_effect=ValueError("bad")):
            with self.assertRaisesRegex(service.SimilarCompanySearchError, "Invalid company id"):
                service._latest_fiscal_year("bad-id")
        with patch.object(service.repository, "get_company_report_history", return_value=[]):
            with self.assertRaisesRegex(service.SimilarCompanySearchError, "was not found"):
                service._latest_fiscal_year("missing")
        with patch.object(service.repository, "get_company_report_history", return_value=[{"year": 2026}]), patch.object(
            service.repository,
            "get_company_detail",
            return_value=None,
        ):
            with self.assertRaisesRegex(service.SimilarCompanySearchError, "was not found for fiscal year"):
                service._load_company_profile("missing")

        detail = {
            "id": "base",
            "name": "Base",
            "country": "US",
            "countryId": "us",
            "sector": "Tech",
            "snapshot": {"year": 2026, "assets": 100.0, "fragilityScore": 50},
            "riskState": "Stable",
            "fragilityScore": 50,
        }
        with patched_env(OPENAI_WEB_SEARCH_ENABLED="true", OPENAI_API_KEY="sk-test"), patch.object(service, "_client", return_value=MagicMock()), patch.object(
            service.repository,
            "get_company_report_history",
            return_value=[{"year": 2026}],
        ), patch.object(service.repository, "get_company_detail", return_value=detail), patch.object(
            service.repository,
            "get_company_insight",
            return_value={"summary": "S", "topRiskDrivers": [{"label": "L"}]},
        ), patch.object(service.repository, "list_companies", return_value=[]):
            self.assertEqual(service.generate_similar_company_ids_openai("base", 2), [])

        with patched_env(OPENAI_WEB_SEARCH_ENABLED="true", OPENAI_API_KEY="sk-test"), patch.object(
            service,
            "_load_company_profile",
            return_value=target,
        ), patch.object(
            service,
            "_candidate_pool",
            return_value=[service._CompanyProfile("peer", "Peer", "US", "us", "Tech", 2026, 80.0, 52, "Stable")],
        ), patch.object(service, "OpenAI") as openai_cls:
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text="not json")
            with self.assertRaisesRegex(service.SimilarCompanySearchError, "valid JSON"):
                service.generate_similar_company_ids_openai("base", 1)
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text=json.dumps({"company_ids": "peer"}))
            with self.assertRaisesRegex(service.SimilarCompanySearchError, "invalid company_ids"):
                service.generate_similar_company_ids_openai("base", 1)
            openai_cls.return_value.responses.create.side_effect = RuntimeError("api down")
            with self.assertRaisesRegex(service.SimilarCompanySearchError, "failed"):
                service.generate_similar_company_ids_openai("base", 1)

    def test_openai_search_error_branches_and_fallbacks(self) -> None:
        from app.m5.report_generation import openai_search

        self.assertEqual(openai_search._response_text({"output": [{"content": [{"text": "text"}]}]}), "text")
        self.assertEqual(openai_search._response_text(object()), "")
        self.assertEqual(openai_search._normalize_domain_severity("High"), "high")
        self.assertEqual(openai_search._normalize_domain_severity("not-known"), "unknown")
        with patched_env(OPENAI_API_KEY=None, OPENAI_API=None):
            with self.assertRaises(openai_search.ExternalSearchError):
                openai_search._client()
        with patched_env(OPENAI_WEB_SEARCH_ENABLED="false"):
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "WEB_SEARCH"):
                openai_search.fetch_external_signals(
                    ticker_name="AAPL",
                    display_name="Apple",
                    country="US",
                    sector="Tech",
                    fiscal_year=2026,
                    risk_state="Stable",
                    summary="S",
                    top_risk_drivers=[],
                    lookback_days=365,
                )

        kwargs = {
            "ticker_name": "AAPL",
            "display_name": "Apple",
            "country": "US",
            "sector": "Tech",
            "fiscal_year": 2026,
            "risk_state": "Stable",
            "summary": "S",
            "top_risk_drivers": [{"label": "L", "value": "V"}],
            "lookback_days": 365,
        }
        with patched_env(OPENAI_WEB_SEARCH_ENABLED="true", OPENAI_API_KEY="sk-test"), patch.object(openai_search, "OpenAI") as openai_cls:
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text="")
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "empty"):
                openai_search.fetch_external_signals(**kwargs)
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text="not json")
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "valid JSON"):
                openai_search.fetch_external_signals(**kwargs)
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text=json.dumps({"events": []}))
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "no usable events"):
                openai_search.fetch_external_signals(**kwargs)
            openai_cls.return_value.responses.create.side_effect = RuntimeError("api down")
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "failed"):
                openai_search.fetch_external_signals(**kwargs)

        domain_payload = {
            "domains": [
                {
                    "domain": openai_search.FRAGILITY_DOMAINS[0][0],
                    "focus": "",
                    "severity": "Moderate",
                    "summary": "Signal",
                    "evidence": "Evidence",
                    "source_name": "Source",
                    "source_url": "https://example.com",
                },
                {"domain": "Unknown", "summary": "ignored"},
                "bad",
            ]
        }
        with patched_env(OPENAI_WEB_SEARCH_ENABLED="true", OPENAI_API_KEY="sk-test"), patch.object(openai_search, "OpenAI") as openai_cls:
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text=json.dumps(domain_payload))
            signals = openai_search.fetch_domain_fragility_scan(**kwargs)
            self.assertEqual(len(signals), len(openai_search.FRAGILITY_DOMAINS))
            self.assertEqual(signals[0].severity, "moderate")
            self.assertEqual(signals[1].severity, "unknown")
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text="")
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "empty"):
                openai_search.fetch_domain_fragility_scan(**kwargs)
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text="not json")
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "valid JSON"):
                openai_search.fetch_domain_fragility_scan(**kwargs)
            openai_cls.return_value.responses.create.return_value = types.SimpleNamespace(output_text=json.dumps({"domains": []}))
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "no usable"):
                openai_search.fetch_domain_fragility_scan(**kwargs)
            openai_cls.return_value.responses.create.side_effect = RuntimeError("api down")
            with self.assertRaisesRegex(openai_search.ExternalSearchError, "failed"):
                openai_search.fetch_domain_fragility_scan(**kwargs)

    def test_report_service_generation_error_paths_and_file_outputs(self) -> None:
        from app.m5.report_generation import service
        from app.m5.report_generation.schemas import ResolvedCompany

        with self.assertRaises(service.CompanyNotFoundError):
            service.resolve_company_request("  ")
        with self.assertRaises(service.CompanyNotFoundError):
            service.resolve_company_id_request("bad-id")
        with patch.object(service.repository, "get_company_report_history", return_value=[]):
            with self.assertRaises(service.CompanyNotFoundError):
                service.resolve_company_id_request("us:ABC")
        with patch.object(service.repository, "get_company_detail", return_value=None):
            with self.assertRaises(service.CompanyNotFoundError):
                service.resolve_company_id_request("us:ABC", fiscal_year=2026)

        resolved = ResolvedCompany("us:ABC", "ABC", "ABC Corp", "US", "us", "Tech", 2026, 100.0)
        with patch.object(service.repository, "get_company_detail", return_value=None), patch.object(
            service.repository,
            "get_company_insight",
            return_value={},
        ), patch.object(service.repository, "get_company_balance_sheet", return_value={}), patch.object(
            service.repository,
            "get_company_report_history",
            return_value=[],
        ):
            with self.assertRaises(service.ReportGenerationError):
                service._build_company_report_context_for_resolved(resolved, lookback_days=30)

        with patch.object(service, "resolve_company_id_request", return_value=resolved), patch.object(
            service,
            "generate_company_report_html_for_company_id",
            return_value={"context": "ctx"},
        ) as generate_html, patch.object(service, "export_report_pdf", return_value={"pdfPath": "pdf"}) as export_pdf:
            with tempfile.TemporaryDirectory() as tmpdir:
                result = service.ensure_company_report_pdf_for_company_id("us:ABC", output_dir=tmpdir)
        self.assertTrue(result["created"])
        generate_html.assert_called_once()
        export_pdf.assert_called_once()

        with patch.object(service, "render_company_report_html", return_value=(types.SimpleNamespace(company=resolved), "<html></html>")):
            with tempfile.TemporaryDirectory() as tmpdir:
                output = service.generate_company_report_html("ABC", output_dir=tmpdir, filename="custom.html")
                self.assertTrue(Path(output["output_path"]).exists())
        with patch.object(service, "render_company_report_html_for_company_id", return_value=(types.SimpleNamespace(company=resolved), "<html></html>")):
            with tempfile.TemporaryDirectory() as tmpdir:
                output = service.generate_company_report_html_for_company_id("us:ABC", output_dir=tmpdir)
                self.assertTrue(Path(output["output_path"]).exists())


if __name__ == "__main__":
    unittest.main()
