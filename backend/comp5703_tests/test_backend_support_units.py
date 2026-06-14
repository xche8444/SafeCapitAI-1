from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class BackendSupportUnitTests(unittest.TestCase):
    def test_mock_data_and_repository_wrappers_return_frontend_payloads(self) -> None:
        from app.repositories import mock_repository
        from app.services import mock_data

        markets = mock_repository.list_markets()
        self.assertGreater(len(markets), 1)
        self.assertEqual(mock_repository.get_market_detail(market_id="missing", year=2026), None)
        self.assertEqual(mock_repository.get_market_detail(market_id="germany", year=2026)["name"], "Germany")
        self.assertEqual(mock_repository.list_market_companies(market_id="missing", year=2026, search="", sector="All Industries", asset="All Sizes"), None)
        self.assertGreaterEqual(
            mock_repository.get_kpis(
                year=2026,
                search="",
                sector="All Industries",
                asset="All Sizes",
                fragility_min=70,
                confidence_min=0,
                risk_level="All Risk Levels",
                country_id=None,
            )["companyCount"],
            1,
        )
        companies = mock_repository.list_companies(
            year=2026,
            search="finance",
            sector="Finance",
            asset="Over $150B",
            fragility_min=0,
            confidence_min=0,
            risk_level="All Risk Levels",
            country_id=None,
            sort="confidence_desc",
            limit=2,
            offset=0,
        )
        self.assertTrue(all(company["sector"] == "Finance" for company in companies))
        default_id = mock_data.get_dashboard_overview(year=2026)["defaultCompanyId"]
        self.assertIsNotNone(mock_repository.get_company_detail(company_id=default_id, year=2026))
        self.assertIsNotNone(mock_repository.get_company_insight(company_id=default_id, year=2026))
        self.assertIsNotNone(mock_repository.get_company_history(company_id=default_id, from_year=2024, to_year=2026))
        self.assertIsNotNone(mock_repository.get_company_balance_sheet(company_id=default_id, year=2026))
        self.assertIn("assetBuckets", mock_repository.get_filters())
        self.assertIn("companyBalanceSheet", mock_repository.get_dashboard_overview(year=2026))

        self.assertEqual(mock_data._asset_bucket(20), "Under $75B")
        self.assertEqual(mock_data._asset_bucket(100), "$75B-$150B")
        self.assertEqual(mock_data._asset_bucket(200), "Over $150B")
        self.assertEqual(mock_data._risk_level(90), "high")
        self.assertEqual(mock_data._risk_level(70), "elevated")
        self.assertEqual(mock_data._risk_level(45), "watch")
        self.assertEqual(mock_data._risk_level(10), "stable")
        self.assertEqual(mock_data._risk_state(90), "Fragile")
        self.assertEqual(mock_data._risk_state(70), "Under Pressure")
        self.assertEqual(mock_data._risk_state(20), "Resilient")
        self.assertEqual(mock_data._confidence_level(90), "High")
        self.assertEqual(mock_data._confidence_level(75), "Solid")
        self.assertEqual(mock_data._confidence_level(55), "Moderate")
        self.assertEqual(mock_data._confidence_level(10), "Low")
        self.assertIsNone(mock_data.get_company_detail(company_id="missing", year=2026))
        self.assertIsNone(mock_data.get_company_detail(company_id=default_id, year=1900))
        self.assertIsNone(mock_data.get_company_insight(company_id="missing", year=2026))
        self.assertIsNone(mock_data.get_company_history(company_id="missing", from_year=None, to_year=None))
        self.assertIsNone(mock_data.get_company_balance_sheet(company_id="missing", year=2026))
        self.assertEqual(mock_data.get_market_summary(market_id="germany", year=1900)["companyCount"], 0)

    def test_event_system_publishes_consumes_and_handles_errors(self) -> None:
        from app.orchestration import events

        event = events.DataUpdateEvent(
            events.EventType.M2_DATA_UPDATED,
            country="australia",
            timestamp="2026-05-18T00:00:00",
            metadata={"fiscal_years": [2026]},
        )
        self.assertEqual(events.DataUpdateEvent.from_dict(event.to_dict()).country, "australia")

        fake_redis = MagicMock()
        with patch.object(events, "redis_client", fake_redis):
            events.EventPublisher.publish_m2_update("australia", {"rows": 2})
            events.EventPublisher.publish_m2_batch_completed(["australia", "germany"], {"fiscal_years": [2026]})
        self.assertEqual(fake_redis.publish.call_count, 2)
        self.assertEqual(fake_redis.xadd.call_count, 2)

        with patch("app.orchestration.batch_analyze_country") as batch_task:
            batch_task.delay.return_value.id = "task-1"
            events.EventConsumer._handle_event(event.to_json())
            batch_task.delay.assert_called_once_with("australia", [2026])

        batch_event = events.DataUpdateEvent(
            events.EventType.M2_BATCH_COMPLETED,
            countries=["australia"],
            metadata={"fiscal_years": [2025, 2026]},
        )
        with patch("app.orchestration.trigger_all_countries_analysis") as all_task:
            all_task.delay.return_value.id = "task-2"
            events.EventConsumer._handle_event(batch_event.to_json())
            all_task.delay.assert_called_once_with(["australia"], [2025, 2026])

        events.EventConsumer._handle_event("{bad-json")
        with patch.object(events.EventConsumer, "_trigger_country_analysis", side_effect=RuntimeError("boom")):
            events.EventConsumer._handle_event(event.to_json())

    def test_event_listener_main_exit_paths(self) -> None:
        import app.orchestration.start_event_listener as listener

        consumer = MagicMock()
        consumer.start_listening.side_effect = KeyboardInterrupt()
        with patch.object(listener, "EventConsumer", return_value=consumer), self.assertRaises(SystemExit) as stopped:
            listener.main()
        self.assertEqual(stopped.exception.code, 0)

        consumer = MagicMock()
        consumer.start_listening.side_effect = RuntimeError("fatal")
        with patch.object(listener, "EventConsumer", return_value=consumer), self.assertRaises(SystemExit) as failed:
            listener.main()
        self.assertEqual(failed.exception.code, 1)

    def test_data_collection_shim_paths(self) -> None:
        import app.dataCollection as shim

        self.assertIn("dataCollection", shim.__path__[0])
        with self.assertRaises(AttributeError):
            getattr(shim, "missing")

    def test_db_client_session_commit_rollback_and_ping(self) -> None:
        from sqlalchemy.exc import SQLAlchemyError

        from app.db.db_client import M4DatabaseClient

        class FakeSession:
            def __init__(self) -> None:
                self.committed = False
                self.rolled_back = False
                self.closed = False

            def commit(self) -> None:
                self.committed = True

            def rollback(self) -> None:
                self.rolled_back = True

            def close(self) -> None:
                self.closed = True

        class FakeFactory:
            bind = None
            kw = {"bind": MagicMock()}

            def __init__(self) -> None:
                self.last_session: FakeSession | None = None

            def __call__(self) -> FakeSession:
                self.last_session = FakeSession()
                return self.last_session

        factory = FakeFactory()
        client = M4DatabaseClient(session_factory=factory)
        with client.session_scope() as session:
            self.assertIs(session, factory.last_session)
        self.assertTrue(factory.last_session.committed)
        self.assertTrue(factory.last_session.closed)

        with self.assertRaises(RuntimeError):
            with client.session_scope():
                raise RuntimeError("rollback")
        self.assertTrue(factory.last_session.rolled_back)
        self.assertTrue(factory.last_session.closed)

        ok_connection = MagicMock()
        ok_connection.__enter__.return_value.execute.return_value = None
        client.engine.connect.return_value = ok_connection
        self.assertTrue(client.ping())
        client.engine.connect.side_effect = SQLAlchemyError("down")
        self.assertFalse(client.ping())
        self.assertIsNotNone(client.get_session())

    def test_dashboard_service_cache_wrappers_delegate_to_repository(self) -> None:
        from app.services import dashboard_service

        def call_factory(key, ttl, factory):
            return {"key": key, "ttl": ttl, "value": factory()}

        with patch.object(dashboard_service.cache, "get_or_set", side_effect=call_factory), patch.object(
            dashboard_service.repository,
            "list_markets",
            return_value=["markets"],
        ), patch.object(dashboard_service.repository, "get_market_detail", return_value={"market": "detail"}), patch.object(
            dashboard_service.repository,
            "list_market_companies",
            return_value=["market-company"],
        ), patch.object(dashboard_service.repository, "get_kpis", return_value={"kpi": 1}), patch.object(
            dashboard_service.repository,
            "list_companies",
            return_value=["company"],
        ), patch.object(dashboard_service.repository, "get_company_detail", return_value={"company": "detail"}), patch.object(
            dashboard_service.repository,
            "get_company_insight",
            return_value={"insight": "detail"},
        ), patch.object(dashboard_service.repository, "get_company_history", return_value=["history"]), patch.object(
            dashboard_service.repository,
            "get_company_scoring_trends",
            return_value={"trends": []},
        ), patch.object(dashboard_service.repository, "get_company_balance_sheet", return_value={"balance": "sheet"}), patch.object(
            dashboard_service.repository,
            "get_filters",
            return_value={"years": [2026]},
        ), patch.object(dashboard_service.repository, "get_dashboard_overview", return_value={"overview": True}), patch.object(
            dashboard_service.repository,
            "get_dashboard_initial",
            return_value={"initial": True},
        ):
            self.assertEqual(dashboard_service.list_markets()["value"], ["markets"])
            self.assertEqual(dashboard_service.get_market_detail(market_id="germany", year=2026)["value"]["market"], "detail")
            self.assertEqual(
                dashboard_service.list_market_companies(market_id="germany", year=2026, search="", sector="All", asset="All")["value"],
                ["market-company"],
            )
            self.assertEqual(
                dashboard_service.get_kpis(
                    year=2026,
                    search="",
                    sector="All",
                    asset="All",
                    fragility_min=0,
                    confidence_min=0,
                    risk_level="All",
                    country_id=None,
                )["value"]["kpi"],
                1,
            )
            self.assertEqual(
                dashboard_service.list_companies(
                    year=2026,
                    search="",
                    sector="All",
                    asset="All",
                    fragility_min=0,
                    confidence_min=0,
                    risk_level="All",
                    country_id=None,
                    sort="assets_desc",
                    limit=1,
                    offset=0,
                )["value"],
                ["company"],
            )
            self.assertEqual(dashboard_service.get_company_detail(company_id="germany:ABC", year=2026)["value"]["company"], "detail")
            self.assertEqual(dashboard_service.get_company_insight(company_id="germany:ABC", year=2026)["value"]["insight"], "detail")
            self.assertEqual(dashboard_service.get_company_history(company_id="germany:ABC", from_year=None, to_year=None)["value"], ["history"])
            self.assertEqual(dashboard_service.get_company_scoring_trends(company_id="germany:ABC")["value"]["trends"], [])
            self.assertEqual(dashboard_service.get_company_balance_sheet(company_id="germany:ABC", year=2026)["value"]["balance"], "sheet")
            self.assertEqual(dashboard_service.get_filters()["value"]["years"], [2026])
            self.assertTrue(dashboard_service.get_dashboard_overview(year=2026)["value"]["overview"])
            self.assertTrue(dashboard_service.get_dashboard_initial(year=2026)["value"]["initial"])

    def test_m5_api_routes_and_artifact_service_branches(self) -> None:
        from fastapi import HTTPException

        from app.m5 import api as m5_api
        from app.m5.report_generation import CompanyNotFoundError, ExternalEnrichmentError, ReportGenerationError
        from app.m5.schemas import CompanyInsightInput, ReasonTag
        from app.services import m4_artifact_service

        payload = CompanyInsightInput(
            companyId="sample:ABC",
            companyName="ABC Ltd",
            year=2026,
            summary="Summary",
            aiExplanation="",
            riskLevel="elevated",
            riskState="Under Pressure",
            confidenceLevel="Solid",
            reasonTags=[ReasonTag(label="Debt", value="High")],
            topRiskDrivers=[],
            evidenceLinks=[],
        )
        with patch.object(m5_api, "enrich_company_insight") as enrich:
            enrich.return_value = "output"
            self.assertEqual(m5_api.explain_company_insight(payload, rewrite=True), "output")
            enrich.assert_called_once_with(payload, enable_rewrite=True)

        report = {
            "pdf_path": "/tmp/report.pdf",
            "download_filename": "report.pdf",
            "created": False,
            "company": types.SimpleNamespace(fiscal_year=2026),
        }
        with patch.object(m5_api, "ensure_company_report_pdf_for_company_id", return_value=report):
            response = m5_api.download_latest_company_report(company_id="us:ABC", lookback_days=365)
        self.assertEqual(response.headers["X-Report-Cache"], "hit")
        self.assertEqual(response.headers["X-Report-Fiscal-Year"], "2026")

        for exc, status_code in (
            (CompanyNotFoundError("missing"), 404),
            (ExternalEnrichmentError("upstream"), 502),
            (ReportGenerationError("failed"), 500),
            (RuntimeError("runtime"), 500),
        ):
            with patch.object(m5_api, "ensure_company_report_pdf_for_company_id", side_effect=exc):
                with self.assertRaises(HTTPException) as raised:
                    m5_api.download_latest_company_report(company_id="us:ABC", lookback_days=365)
            self.assertEqual(raised.exception.status_code, status_code)

        with patch.object(m4_artifact_service._artifact_store, "persist_artifact", return_value={"status": "ok"}) as persist:
            self.assertEqual(m4_artifact_service.persist_m4_artifact(company="ABC", fiscal_year=2026, country="germany"), {"status": "ok"})
            persist.assert_called_once_with(company="ABC", fiscal_year=2026, country="germany")

    def test_generator_list_formatting_branches(self) -> None:
        from app.m5 import generator
        from app.m5.schemas import CompanyInsightInput, ReasonTag

        self.assertEqual(generator._item_label({"label": "Dictionary label"}), "Dictionary label")
        self.assertEqual(generator._item_value({"value": "Dictionary value"}), "Dictionary value")
        self.assertEqual(generator._format_driver_labels([{"label": "No value"}]), "No value")
        self.assertEqual(
            generator._format_reason_tags([ReasonTag(label="low_liquidity", value=""), ReasonTag(label="custom_tag", value="")]),
            "liquidity weakness and custom tag",
        )

        two_drivers = CompanyInsightInput(
            companyId="sample:TWO",
            companyName="Two Ltd",
            year=2026,
            summary="",
            aiExplanation="",
            riskLevel="",
            riskState="Resilient",
            confidenceLevel="High",
            reasonTags=[],
            topRiskDrivers=[ReasonTag(label="Liquidity", value="Strong"), ReasonTag(label="Debt", value="Low")],
            evidenceLinks=[],
        )
        self.assertIn("Liquidity (Strong) and Debt (Low)", generator.build_short_explanation(two_drivers))
        three_tags = CompanyInsightInput(
            companyId="sample:THREE",
            companyName="Three Ltd",
            year=2026,
            summary="",
            aiExplanation="",
            riskLevel="",
            riskState="Fragile",
            confidenceLevel="Low",
            reasonTags=[
                ReasonTag(label="low_liquidity", value=""),
                ReasonTag(label="high_debt_pressure", value=""),
                ReasonTag(label="custom_tag", value=""),
            ],
            topRiskDrivers=[],
            evidenceLinks=[],
        )
        self.assertIn("liquidity weakness, debt-service pressure, and custom tag", generator.build_short_explanation(three_tags))

    def test_report_generation_scripts_are_unit_testable_with_mocks(self) -> None:
        import app.m5.report_generation.cache_ai_output as cache_script
        import app.m5.report_generation.generate_apple_pdf as pdf_script
        import app.m5.report_generation.sync_ai_enrichment_cache as sync_script
        from app.m5.report_generation.schemas import FragilityDomainSignal, ResolvedCompany, SimilarCompanyCandidate, TimelineEvent

        resolved = ResolvedCompany(
            company_id="united_states:AAPL",
            ticker_name="AAPL",
            display_name="Apple Inc.",
            country="United States",
            country_id="united_states",
            sector="Technology",
            fiscal_year=2026,
            assets=350.0,
        )
        with tempfile.TemporaryDirectory() as tmpdir, patch.object(cache_script, "resolve_company_request", return_value=resolved), patch.object(
            cache_script.repository,
            "get_company_detail",
            return_value={"riskState": "Under Pressure"},
        ), patch.object(
            cache_script.repository,
            "get_company_insight",
            return_value={"summary": "Summary", "topRiskDrivers": [{"label": "Debt", "value": "High"}]},
        ), patch.object(
            cache_script,
            "fetch_external_signals",
            return_value=("summary", [TimelineEvent(category="news", event_date="2026-01-01", title="Event", summary="S", impact_note="I", source_name="Wire", source_url="https://example.com")], [SimilarCompanyCandidate(ticker_name="MSFT", display_name="Microsoft", rationale="Peer")]),
        ), patch.object(
            cache_script,
            "fetch_domain_fragility_scan",
            return_value=[FragilityDomainSignal(domain="Cybersecurity", focus="Identity", severity="moderate", summary="Signal", evidence="Evidence", source_name="Wire", source_url="https://example.com")],
        ), patch.object(cache_script, "write_cached_external_signals", return_value=Path(tmpdir) / "cache.json"), patch.object(
            cache_script,
            "write_cached_domain_fragility_scan",
            return_value=Path(tmpdir) / "domain.json",
        ):
            self.assertEqual(cache_script.main(["AAPL", "--fiscal-year", "2026", "--cache-dir", tmpdir]), 0)

        with patch.object(cache_script, "resolve_company_request", return_value=resolved), patch.object(
            cache_script.repository,
            "get_company_detail",
            return_value=None,
        ), self.assertRaises(cache_script.ReportGenerationError):
            cache_script.main(["AAPL"])

        html_path = Path(tempfile.gettempdir()) / "apple-test.html"
        with patch.object(pdf_script, "generate_company_report_html", return_value={"output_path": str(html_path), "context": types.SimpleNamespace(company=resolved)}), patch.object(
            pdf_script,
            "export_report_pdf",
            return_value={"pdfPath": "/tmp/apple-test.pdf"},
        ):
            self.assertEqual(pdf_script.main(), 0)

        stats = types.SimpleNamespace(local_to_db=1, db_to_local=2, unchanged=3, skipped=4)
        with patch.object(sync_script, "init_db") as init_db, patch.object(sync_script, "sync_ai_enrichment_caches", return_value=stats), patch.object(
            sync_script,
            "SessionLocal",
        ) as session_factory:
            session = MagicMock()
            session.__enter__.return_value.scalar.side_effect = [1, 2, 3, 4]
            session_factory.return_value = session
            self.assertEqual(sync_script.main(), 0)
            init_db.assert_called_once()


if __name__ == "__main__":
    unittest.main()
