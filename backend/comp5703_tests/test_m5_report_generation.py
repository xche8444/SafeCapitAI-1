from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.m5.report_generation.openai_search import (
    FRAGILITY_DOMAINS,
    ExternalSearchError,
    fetch_domain_fragility_scan,
    fetch_external_signals,
)
from app.m5.report_generation.icons import _prefix_svg_ids, render_icon_markup
from app.m5.report_generation.enrichment_cache import (
    load_cached_domain_fragility_scan,
    load_cached_external_signals,
    write_cached_domain_fragility_scan,
    write_cached_external_signals,
)
from app.m5.report_generation.metadata import extract_link_image_url
from app.m5.report_generation.pdf import export_report_pdf
from app.m5.report_generation.renderer import render_report_html
from app.m5.report_generation.visuals import render_similar_company_chart_svg
from app.m5.report_generation.schemas import (
    FragilityDomainSignal,
    ReportContext,
    ReportHistoryPoint,
    ReportScore,
    ResolvedCompany,
    SimilarCompanyCandidate,
    SimilarCompanyRadar,
    TimelineEvent,
)
from app.m5.report_generation.service import (
    AmbiguousCompanyMatchError,
    CompanyNotFoundError,
    build_company_report_context,
    ensure_company_report_pdf_for_company_id,
    resolve_company_id_request,
    resolve_company_request,
)


class DummyOpenAIResponse:
    def __init__(self, output_text: str) -> None:
        self.output_text = output_text


class DummyMetadataResponse:
    headers = {"content-type": "text/html; charset=utf-8"}
    text = """
    <html>
      <head>
        <meta name="twitter:image" content="/twitter.jpg" />
        <meta property="og:image" content="https://cdn.example.com/og.jpg" />
      </head>
    </html>
    """

    def raise_for_status(self) -> None:
        return None


class DummyPage:
    def __init__(self) -> None:
        self.goto_calls: list[tuple[str, str]] = []
        self.pdf_calls: list[dict[str, object]] = []
        self.wait_states: list[tuple[str, int | None]] = []
        self.wait_functions: list[tuple[str, int | None]] = []
        self.media_modes: list[str] = []
        self.evaluations: list[tuple[str, object]] = []

    def goto(self, url: str, wait_until: str = "load") -> None:
        self.goto_calls.append((url, wait_until))

    def evaluate(self, script: str, arg: object = None) -> None:
        self.evaluations.append((script, arg))

    def emulate_media(self, media: str) -> None:
        self.media_modes.append(media)

    def wait_for_load_state(self, state: str, timeout: int | None = None) -> None:
        self.wait_states.append((state, timeout))

    def wait_for_function(self, script: str, timeout: int | None = None) -> None:
        self.wait_functions.append((script, timeout))

    def pdf(self, **kwargs) -> None:
        self.pdf_calls.append(kwargs)
        Path(str(kwargs["path"])).write_bytes(b"%PDF-1.4\n%mock\n")


class DummyContext:
    def __init__(self) -> None:
        self.page = DummyPage()

    def new_page(self) -> DummyPage:
        return self.page


class DummyBrowser:
    def __init__(self) -> None:
        self.context = DummyContext()
        self.closed = False
        self.context_kwargs: list[dict[str, object]] = []

    def new_context(self, **kwargs) -> DummyContext:
        self.context_kwargs.append(kwargs)
        return self.context

    def close(self) -> None:
        self.closed = True


class DummyChromium:
    def __init__(self) -> None:
        self.browser = DummyBrowser()
        self.launch_kwargs: list[dict[str, object]] = []

    def launch(self, **kwargs) -> DummyBrowser:
        self.launch_kwargs.append(kwargs)
        return self.browser


class DummyPlaywrightContextManager:
    def __init__(self) -> None:
        self.chromium = DummyChromium()

    def __enter__(self) -> "DummyPlaywrightContextManager":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class ReportGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original_openai_env = {
            key: os.environ.get(key)
            for key in (
                "OPENAI_API_KEY",
                "OPENAI_API",
                "OPENAI_WEB_SEARCH_ENABLED",
                "OPENAI_MODEL",
                "REPORT_GENERATION_AI_CACHE_ENABLED",
                "REPORT_GENERATION_AI_CACHE_WRITE_ENABLED",
            )
        }
        os.environ["OPENAI_API_KEY"] = "sk-test"
        os.environ["OPENAI_WEB_SEARCH_ENABLED"] = "true"
        os.environ["REPORT_GENERATION_AI_CACHE_ENABLED"] = "false"
        os.environ["REPORT_GENERATION_AI_CACHE_WRITE_ENABLED"] = "false"

    def tearDown(self) -> None:
        for key, value in self.original_openai_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _minimal_report_context(
        self,
        *,
        current_company_radar: SimilarCompanyRadar | None,
        similar_companies: list[SimilarCompanyRadar],
    ) -> ReportContext:
        return ReportContext(
            company=ResolvedCompany(
                company_id="united_states:AAPL",
                ticker_name="AAPL",
                display_name="Apple Inc.",
                country="United States",
                country_id="united_states",
                sector="Technology",
                fiscal_year=2026,
                assets=350.0,
            ),
            generated_at="2026-04-30 10:00 UTC",
            lookback_days=365,
            risk_state="Under Pressure",
            risk_level="elevated",
            confidence_level="Solid",
            summary="Summary",
            ai_explanation="Narrative",
            scores=[
                ReportScore(key="fragility", label="Composite fragility", score=74),
                ReportScore(key="liquidity", label="Liquidity", score=66),
            ],
            history=[
                ReportHistoryPoint(
                    year=2026,
                    fragility_score=74,
                    confidence_score=81,
                    assets=350.0,
                    total_debt=98.0,
                    current_ratio=0.95,
                    leverage=0.56,
                    liquidity_score=current_company_radar.liquidity_score if current_company_radar else None,
                    debt_score=current_company_radar.debt_score if current_company_radar else None,
                    refinancing_score=current_company_radar.refinancing_score if current_company_radar else None,
                )
            ],
            trend_mode="table",
            balance_sheet={
                "assets": 350.0,
                "liabilities": 210.0,
                "equity": 140.0,
                "assetsBreakdown": {"cash": 62.0},
                "liabilitiesBreakdown": {"shortTermDebt": 28.0, "longTermDebt": 70.0},
            },
            detail_snapshot={"assets": 350.0, "totalDebt": 98.0, "currentRatio": 0.95, "leverage": 0.56},
            external_signal_summary="External signal summary.",
            current_company_radar=current_company_radar,
            similar_companies=similar_companies,
            timeline_events=[],
            regulatory_events=[],
            sources=[],
        )

    def test_resolve_company_request_uses_latest_available_year_for_ticker(self) -> None:
        with patch("app.m5.report_generation.service.repository.get_filters", return_value={"years": [2024, 2025, 2026]}):
            with patch(
                "app.m5.report_generation.service.repository.list_companies",
                side_effect=[
                    [
                        {
                            "id": "united_states:AAPL",
                            "name": "Apple Inc.",
                            "country": "United States",
                            "countryId": "united_states",
                            "sector": "Technology",
                            "snapshot": {"year": 2026, "assets": 350.0},
                        }
                    ]
                ],
            ):
                resolved = resolve_company_request("AAPL")

        self.assertEqual(resolved.ticker_name, "AAPL")
        self.assertEqual(resolved.display_name, "Apple Inc.")
        self.assertEqual(resolved.fiscal_year, 2026)
        self.assertEqual(resolved.country_id, "united_states")

    def test_resolve_company_id_request_uses_latest_available_company_year(self) -> None:
        detail = {
            "id": "united_states:AAPL",
            "name": "Apple Inc.",
            "country": "United States",
            "countryId": "united_states",
            "sector": "Technology",
            "snapshot": {"year": 2025, "assets": 350.0},
        }
        with patch(
            "app.m5.report_generation.service.repository.get_company_report_history",
            return_value=[{"year": 2024}, {"year": 2025}],
        ):
            with patch("app.m5.report_generation.service.repository.get_company_detail", return_value=detail) as detail_mock:
                resolved = resolve_company_id_request("united_states:AAPL")

        detail_mock.assert_called_once_with(company_id="united_states:AAPL", year=2025)
        self.assertEqual(resolved.ticker_name, "AAPL")
        self.assertEqual(resolved.display_name, "Apple Inc.")
        self.assertEqual(resolved.fiscal_year, 2025)
        self.assertEqual(resolved.country_id, "united_states")

    def test_ensure_company_report_pdf_for_company_id_reuses_existing_pdf(self) -> None:
        resolved = ResolvedCompany(
            company_id="united_states:AAPL",
            ticker_name="AAPL",
            display_name="Apple Inc.",
            country="United States",
            country_id="united_states",
            sector="Technology",
            fiscal_year=2025,
            assets=350.0,
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir)
            existing_pdf = output_dir / "aapl-2025-fragility-report.pdf"
            existing_pdf.write_bytes(b"%PDF-1.4\n%existing\n")

            with patch("app.m5.report_generation.service.resolve_company_id_request", return_value=resolved):
                with patch("app.m5.report_generation.service.generate_company_report_html_for_company_id") as generate_mock:
                    with patch("app.m5.report_generation.service.export_report_pdf") as export_mock:
                        result = ensure_company_report_pdf_for_company_id("united_states:AAPL", output_dir=output_dir)

        generate_mock.assert_not_called()
        export_mock.assert_not_called()
        self.assertFalse(result["created"])
        self.assertEqual(result["pdf_path"], str(existing_pdf.resolve()))
        self.assertEqual(result["download_filename"], "apple-inc-2025-fragility-report.pdf")

    def test_resolve_company_request_raises_on_ambiguous_best_match(self) -> None:
        with patch("app.m5.report_generation.service.repository.get_filters", return_value={"years": [2026]}):
            with patch(
                "app.m5.report_generation.service.repository.list_companies",
                return_value=[
                    {
                        "id": "united_states:ABC",
                        "name": "Acme Corp",
                        "country": "United States",
                        "countryId": "united_states",
                        "sector": "Industrials",
                        "snapshot": {"year": 2026, "assets": 200.0},
                    },
                    {
                        "id": "canada:ABC",
                        "name": "Acme Corp",
                        "country": "Canada",
                        "countryId": "canada",
                        "sector": "Industrials",
                        "snapshot": {"year": 2026, "assets": 150.0},
                    },
                ],
            ):
                with self.assertRaises(AmbiguousCompanyMatchError):
                    resolve_company_request("ABC")

    def test_resolve_company_request_raises_when_company_not_found(self) -> None:
        with patch("app.m5.report_generation.service.repository.get_filters", return_value={"years": [2026]}):
            with patch("app.m5.report_generation.service.repository.list_companies", return_value=[]):
                with self.assertRaises(CompanyNotFoundError):
                    resolve_company_request("ZZZZ")

    def test_build_company_report_context_combines_repo_data_and_enrichment(self) -> None:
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
        similar_resolved = ResolvedCompany(
            company_id="united_states:MSFT",
            ticker_name="MSFT",
            display_name="Microsoft Corporation",
            country="United States",
            country_id="united_states",
            sector="Technology",
            fiscal_year=2026,
            assets=500.0,
        )
        missing_score_resolved = ResolvedCompany(
            company_id="united_states:GOOG",
            ticker_name="GOOG",
            display_name="Alphabet Inc.",
            country="United States",
            country_id="united_states",
            sector="Technology",
            fiscal_year=2026,
            assets=420.0,
        )
        detail = {
            "riskState": "Under Pressure",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "fragilityScore": 74,
            "confidenceScore": 81,
            "snapshot": {"assets": 350.0, "totalDebt": 98.0, "currentRatio": 0.95, "leverage": 0.56},
        }
        similar_detail = {
            "riskState": "Resilient",
            "riskLevel": "guarded",
            "confidenceLevel": "High",
            "fragilityScore": 42,
            "confidenceScore": 88,
            "snapshot": {"assets": 500.0, "totalDebt": 70.0, "currentRatio": 1.25, "leverage": 0.34},
        }
        missing_score_detail = {
            "riskState": "Guarded",
            "riskLevel": "guarded",
            "confidenceLevel": "High",
            "fragilityScore": 46,
            "confidenceScore": 85,
            "snapshot": {"assets": 420.0, "totalDebt": 80.0, "currentRatio": 1.18, "leverage": 0.38},
        }
        insight = {
            "summary": "Refinancing pressure is rising as liquidity tightens.",
            "aiExplanation": "Refinancing pressure is rising as liquidity tightens.",
            "riskState": "Under Pressure",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "topRiskDrivers": [{"label": "Liquidity", "value": "Current ratio 0.95"}],
            "reasonTags": [{"label": "Confidence", "value": "81%"}],
        }
        balance_sheet = {
            "assets": 350.0,
            "liabilities": 210.0,
            "equity": 140.0,
            "assetsBreakdown": {"cash": 62.0},
            "liabilitiesBreakdown": {"shortTermDebt": 28.0, "longTermDebt": 70.0},
        }
        report_history = [
            {
                "year": 2024,
                "fragilityScore": 60,
                "confidenceScore": 78,
                "assets": 320.0,
                "totalDebt": 92.0,
                "currentRatio": 1.02,
                "leverage": 0.49,
                "liquidityScore": 48.0,
                "debtScore": 57.0,
                "refinancingScore": 52.0,
                "liquidityLabel": "guarded",
                "debtLabel": "guarded",
                "refinancingLabel": "guarded",
            },
            {
                "year": 2025,
                "fragilityScore": 68,
                "confidenceScore": 80,
                "assets": 338.0,
                "totalDebt": 96.0,
                "currentRatio": 0.98,
                "leverage": 0.53,
                "liquidityScore": 61.0,
                "debtScore": 64.0,
                "refinancingScore": 59.0,
                "liquidityLabel": "pressured",
                "debtLabel": "pressured",
                "refinancingLabel": "guarded",
            },
            {
                "year": 2026,
                "fragilityScore": 74,
                "confidenceScore": 81,
                "assets": 350.0,
                "totalDebt": 98.0,
                "currentRatio": 0.95,
                "leverage": 0.56,
                "liquidityScore": 66.0,
                "debtScore": 69.0,
                "refinancingScore": 71.0,
                "liquidityLabel": "pressured",
                "debtLabel": "pressured",
                "refinancingLabel": "pressured",
            },
        ]
        similar_history = [
            {
                "year": 2026,
                "fragilityScore": 42,
                "confidenceScore": 88,
                "assets": 500.0,
                "totalDebt": 70.0,
                "currentRatio": 1.25,
                "leverage": 0.34,
                "liquidityScore": 28.0,
                "debtScore": 36.0,
                "refinancingScore": 40.0,
                "liquidityLabel": "stable",
                "debtLabel": "guarded",
                "refinancingLabel": "guarded",
            },
        ]
        missing_score_history = [
            {
                "year": 2026,
                "fragilityScore": 46,
                "confidenceScore": 85,
                "assets": 420.0,
                "totalDebt": 80.0,
                "currentRatio": 1.18,
                "leverage": 0.38,
                "liquidityScore": 30.0,
                "debtScore": 41.0,
                "refinancingScore": None,
                "liquidityLabel": "guarded",
                "debtLabel": "guarded",
                "refinancingLabel": "",
            },
        ]
        events = [
            TimelineEvent(
                category="regulatory",
                event_date="2026-04-02",
                title="New chip export review",
                summary="Regulators opened a review affecting advanced chip shipments.",
                impact_note="Could tighten revenue visibility and liquidity planning.",
                source_name="Example News",
                source_url="https://example.com/regulatory",
            ),
            TimelineEvent(
                category="news",
                event_date="2026-04-15",
                title="Supplier disruption reported",
                summary="A major supplier flagged output constraints.",
                impact_note="Could pressure working capital and near-term financing needs.",
                source_name="Example Wire",
                source_url="https://example.com/news",
            ),
        ]
        similar_candidates = [
            SimilarCompanyCandidate(
                ticker_name="MSFT",
                display_name="Microsoft Corporation",
                rationale="Large-cap technology peer with similar enterprise customer exposure.",
            ),
            SimilarCompanyCandidate(
                ticker_name="GOOG",
                display_name="Alphabet Inc.",
                rationale="Large-cap technology peer missing one artifact category score.",
            )
        ]
        domain_signals = [
            FragilityDomainSignal(
                domain="Supplier concentration",
                focus="Single-source suppliers, limited vendors, critical components, scarce inputs",
                severity="elevated",
                summary="Supplier concentration remains a monitored exposure.",
                evidence="A supplier flagged output constraints.",
                source_name="Example Wire",
                source_url="https://example.com/supplier",
            )
        ]

        with patch(
            "app.m5.report_generation.service.resolve_company_request",
            side_effect=[resolved, similar_resolved, missing_score_resolved],
        ):
            with patch(
                "app.m5.report_generation.service.repository.get_company_detail",
                side_effect=[detail, similar_detail, missing_score_detail],
            ):
                with patch("app.m5.report_generation.service.repository.get_company_insight", return_value=insight):
                    with patch("app.m5.report_generation.service.repository.get_company_balance_sheet", return_value=balance_sheet):
                        with patch(
                            "app.m5.report_generation.service.repository.get_company_report_history",
                            side_effect=[report_history, similar_history, missing_score_history],
                        ):
                            with patch(
                                "app.m5.report_generation.service.fetch_external_signals",
                                return_value=("External signals remain mixed.", events, similar_candidates),
                            ):
                                with patch(
                                    "app.m5.report_generation.service.fetch_domain_fragility_scan",
                                    return_value=domain_signals,
                                ):
                                    with patch(
                                        "app.m5.report_generation.service.extract_link_image_url",
                                        return_value="https://cdn.example.com/news.jpg",
                                    ):
                                        context = build_company_report_context("AAPL")

        self.assertEqual(context.company.ticker_name, "AAPL")
        self.assertEqual(context.company.display_name, "Apple Inc.")
        self.assertEqual(context.trend_mode, "chart")
        self.assertEqual(len(context.scores), 5)
        self.assertEqual(len(context.regulatory_events), 1)
        self.assertIsNotNone(context.current_company_radar)
        self.assertEqual(context.current_company_radar.ticker_name, "AAPL")
        self.assertEqual(context.current_company_radar.liquidity_score, 66.0)
        self.assertEqual(len(context.similar_companies), 1)
        self.assertEqual(context.similar_companies[0].ticker_name, "MSFT")
        self.assertNotIn("GOOG", [item.ticker_name for item in context.similar_companies])
        self.assertFalse(hasattr(context.similar_companies[0], "fragility_score"))
        self.assertEqual(context.timeline_events[0].title, "Supplier disruption reported")
        self.assertEqual(context.timeline_events[0].image_url, "https://cdn.example.com/news.jpg")
        self.assertEqual(context.domain_fragility_signals[0].domain, "Supplier concentration")
        self.assertIn("Supplier concentration", [source.title.split(":", 1)[0] for source in context.sources])

    def test_build_company_report_context_uses_cached_external_signals_when_available(self) -> None:
        os.environ["REPORT_GENERATION_AI_CACHE_ENABLED"] = "true"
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
        detail = {
            "riskState": "Under Pressure",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "fragilityScore": 74,
            "confidenceScore": 81,
            "snapshot": {"assets": 350.0, "totalDebt": 98.0, "currentRatio": 0.95, "leverage": 0.56},
        }
        insight = {
            "summary": "Refinancing pressure is rising as liquidity tightens.",
            "aiExplanation": "Refinancing pressure is rising as liquidity tightens.",
            "riskState": "Under Pressure",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "topRiskDrivers": [],
            "reasonTags": [],
        }
        balance_sheet = {
            "assets": 350.0,
            "liabilities": 210.0,
            "equity": 140.0,
            "assetsBreakdown": {"cash": 62.0},
            "liabilitiesBreakdown": {"shortTermDebt": 28.0, "longTermDebt": 70.0},
        }
        report_history = [
            {
                "year": 2026,
                "fragilityScore": 74,
                "confidenceScore": 81,
                "assets": 350.0,
                "totalDebt": 98.0,
                "currentRatio": 0.95,
                "leverage": 0.56,
                "liquidityScore": 66.0,
                "debtScore": 69.0,
                "refinancingScore": 71.0,
            }
        ]
        cached_event = TimelineEvent(
            category="news",
            event_date="2026-04-15",
            title="Cached supplier disruption",
            summary="Cached event summary.",
            impact_note="Cached impact.",
            source_name="Cached Wire",
            source_url="https://example.com/cached-news",
            image_url="https://cdn.example.com/cached.jpg",
        )
        cached_domain = FragilityDomainSignal(
            domain="Demand fragility",
            focus="Cyclical demand, discretionary spend, replacement cycles, channel inventory, churn",
            severity="moderate",
            summary="Demand risk is monitored from cache.",
            evidence="Cached demand evidence.",
            source_name="Cached Source",
            source_url="https://example.com/cached-domain",
        )

        with patch("app.m5.report_generation.service.resolve_company_request", return_value=resolved):
            with patch("app.m5.report_generation.service.repository.get_company_detail", return_value=detail):
                with patch("app.m5.report_generation.service.repository.get_company_insight", return_value=insight):
                    with patch("app.m5.report_generation.service.repository.get_company_balance_sheet", return_value=balance_sheet):
                        with patch(
                            "app.m5.report_generation.service.repository.get_company_report_history",
                            return_value=report_history,
                        ):
                            with patch(
                                "app.m5.report_generation.service.load_cached_external_signals",
                                return_value=("Cached external summary.", [cached_event], []),
                            ):
                                with patch(
                                    "app.m5.report_generation.service.load_cached_domain_fragility_scan",
                                    return_value=[cached_domain],
                                ):
                                    with patch(
                                        "app.m5.report_generation.service.fetch_external_signals",
                                        side_effect=AssertionError("live OpenAI should not be called when cache exists"),
                                    ):
                                        with patch(
                                            "app.m5.report_generation.service.fetch_domain_fragility_scan",
                                            side_effect=AssertionError("live OpenAI should not be called when cache exists"),
                                        ):
                                            context = build_company_report_context("AAPL")

        self.assertEqual(context.external_signal_summary, "Cached external summary.")
        self.assertEqual(context.timeline_events[0].title, "Cached supplier disruption")
        self.assertEqual(context.domain_fragility_signals[0].domain, "Demand fragility")

    def test_build_company_report_context_writes_live_enrichment_cache_after_oai_requests(self) -> None:
        os.environ["REPORT_GENERATION_AI_CACHE_ENABLED"] = "false"
        os.environ["REPORT_GENERATION_AI_CACHE_WRITE_ENABLED"] = "true"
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
        detail = {
            "riskState": "Under Pressure",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "fragilityScore": 74,
            "confidenceScore": 81,
            "snapshot": {"assets": 350.0, "totalDebt": 98.0, "currentRatio": 0.95, "leverage": 0.56},
        }
        insight = {
            "summary": "Refinancing pressure is rising as liquidity tightens.",
            "aiExplanation": "Refinancing pressure is rising as liquidity tightens.",
            "riskState": "Under Pressure",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "topRiskDrivers": [],
            "reasonTags": [],
        }
        balance_sheet = {
            "assets": 350.0,
            "liabilities": 210.0,
            "equity": 140.0,
            "assetsBreakdown": {"cash": 62.0},
            "liabilitiesBreakdown": {"shortTermDebt": 28.0, "longTermDebt": 70.0},
        }
        report_history = [
            {
                "year": 2026,
                "fragilityScore": 74,
                "confidenceScore": 81,
                "assets": 350.0,
                "totalDebt": 98.0,
                "currentRatio": 0.95,
                "leverage": 0.56,
                "liquidityScore": 66.0,
                "debtScore": 69.0,
                "refinancingScore": 71.0,
            }
        ]
        event = TimelineEvent(
            category="news",
            event_date="2026-04-15",
            title="Live supplier disruption",
            summary="A supplier flagged output constraints.",
            impact_note="Could pressure working capital.",
            source_name="Example Wire",
            source_url="https://example.com/news",
            image_url="https://cdn.example.com/news.jpg",
        )
        domain_signal = FragilityDomainSignal(
            domain="Supplier concentration",
            focus="Single-source suppliers, limited vendors, critical components, scarce inputs",
            severity="elevated",
            summary="Supplier concentration remains a monitored exposure.",
            evidence="A supplier flagged output constraints.",
            source_name="Example Wire",
            source_url="https://example.com/supplier",
        )

        with (
            patch("app.m5.report_generation.service.resolve_company_request", return_value=resolved),
            patch("app.m5.report_generation.service.repository.get_company_detail", return_value=detail),
            patch("app.m5.report_generation.service.repository.get_company_insight", return_value=insight),
            patch("app.m5.report_generation.service.repository.get_company_balance_sheet", return_value=balance_sheet),
            patch("app.m5.report_generation.service.repository.get_company_report_history", return_value=report_history),
            patch("app.m5.report_generation.service.load_cached_external_signals", return_value=None),
            patch("app.m5.report_generation.service.load_cached_domain_fragility_scan", return_value=None),
            patch(
                "app.m5.report_generation.service.fetch_external_signals",
                return_value=("Live external summary.", [event], []),
            ),
            patch(
                "app.m5.report_generation.service.fetch_domain_fragility_scan",
                return_value=[domain_signal],
            ),
            patch("app.m5.report_generation.service.write_cached_external_signals") as write_external,
            patch("app.m5.report_generation.service.write_cached_domain_fragility_scan") as write_domain,
        ):
            context = build_company_report_context("AAPL")

        self.assertEqual(context.external_signal_summary, "Live external summary.")
        self.assertEqual(context.domain_fragility_signals[0].domain, "Supplier concentration")
        write_external.assert_called_once()
        write_domain.assert_called_once()
        self.assertEqual(write_external.call_args.kwargs["company_id"], "united_states:AAPL")
        self.assertEqual(write_external.call_args.kwargs["events"][0].title, "Live supplier disruption")
        self.assertEqual(write_domain.call_args.kwargs["company_id"], "united_states:AAPL")
        self.assertEqual(write_domain.call_args.kwargs["domain_signals"][0].domain, "Supplier concentration")

    def test_fetch_external_signals_uses_json_schema_response_format(self) -> None:
        response_text = """
        {
          "signal_summary": "Signals remain mixed.",
          "events": [
            {
              "category": "news",
              "event_date": "2026-04-12",
              "title": "Headline",
              "summary": "Summary",
              "impact_note": "Impact",
              "source_name": "Example",
              "source_url": "https://example.com/item",
              "image_url": "https://cdn.example.com/item.jpg"
            }
          ],
          "similar_companies": [
            {
              "ticker_name": "MSFT",
              "display_name": "Microsoft Corporation",
              "rationale": "Large-cap technology peer."
            }
          ]
        }
        """
        with patch("app.m5.report_generation.openai_search.OpenAI") as mocked_openai:
            mocked_openai.return_value.responses.create.return_value = DummyOpenAIResponse(response_text)
            summary, events, similar_companies = fetch_external_signals(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                country="United States",
                sector="Technology",
                fiscal_year=2026,
                risk_state="Under Pressure",
                summary="Internal summary",
                top_risk_drivers=[{"label": "Liquidity", "value": "0.95"}],
                lookback_days=365,
            )

        self.assertEqual(summary, "Signals remain mixed.")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].image_url, "https://cdn.example.com/item.jpg")
        self.assertEqual(similar_companies[0].ticker_name, "MSFT")
        request_kwargs = mocked_openai.return_value.responses.create.call_args.kwargs
        self.assertEqual(request_kwargs["text"]["format"]["type"], "json_schema")
        self.assertEqual(request_kwargs["tools"][0]["type"], "web_search")
        self.assertIn("Return 7 similar_companies", request_kwargs["input"])

    def test_fetch_domain_fragility_scan_uses_json_schema_response_format(self) -> None:
        response_text = """
        {
          "domains": [
            {
              "domain": "Revenue concentration",
              "focus": "Dependence on one product, customer, geography, channel, subscription stream, or pricing model",
              "severity": "elevated",
              "summary": "Revenue remains concentrated in a core product family.",
              "evidence": "Recent reporting highlights reliance on a core product family.",
              "source_name": "Example",
              "source_url": "https://example.com/revenue"
            },
            {
              "domain": "Supplier concentration",
              "focus": "Single-source suppliers, limited vendors, critical components, scarce inputs",
              "severity": "moderate",
              "summary": "Supplier risk is plausible but partly mitigated.",
              "evidence": "A supplier update flagged capacity constraints.",
              "source_name": "Example Wire",
              "source_url": "https://example.com/supplier"
            }
          ]
        }
        """
        with patch("app.m5.report_generation.openai_search.OpenAI") as mocked_openai:
            mocked_openai.return_value.responses.create.return_value = DummyOpenAIResponse(response_text)
            domains = fetch_domain_fragility_scan(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                country="United States",
                sector="Technology",
                fiscal_year=2026,
                risk_state="Under Pressure",
                summary="Internal summary",
                top_risk_drivers=[{"label": "Liquidity", "value": "0.95"}],
                lookback_days=365,
            )

        self.assertEqual(len(domains), len(FRAGILITY_DOMAINS))
        self.assertEqual(domains[0].domain, "Revenue concentration")
        self.assertEqual(domains[0].severity, "elevated")
        self.assertEqual(domains[2].domain, "Supplier concentration")
        self.assertEqual(domains[3].severity, "unknown")
        request_kwargs = mocked_openai.return_value.responses.create.call_args.kwargs
        self.assertEqual(request_kwargs["text"]["format"]["name"], "company_fragility_domain_scan")
        self.assertEqual(request_kwargs["tools"][0]["type"], "web_search")
        self.assertIn("Return exactly one row for each listed domain", request_kwargs["input"])

    def test_fetch_external_signals_raises_when_web_search_is_disabled(self) -> None:
        os.environ["OPENAI_WEB_SEARCH_ENABLED"] = "false"
        with self.assertRaises(ExternalSearchError):
            fetch_external_signals(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                country="United States",
                sector="Technology",
                fiscal_year=2026,
                risk_state="Under Pressure",
                summary="Internal summary",
                top_risk_drivers=[],
                lookback_days=365,
            )
        with self.assertRaises(ExternalSearchError):
            fetch_domain_fragility_scan(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                country="United States",
                sector="Technology",
                fiscal_year=2026,
                risk_state="Under Pressure",
                summary="Internal summary",
                top_risk_drivers=[],
                lookback_days=365,
            )

    def test_render_report_html_includes_timeline_and_trend_sections(self) -> None:
        context = ReportContext(
            company=ResolvedCompany(
                company_id="united_states:AAPL",
                ticker_name="AAPL",
                display_name="Apple Inc.",
                country="United States",
                country_id="united_states",
                sector="Technology",
                fiscal_year=2026,
                assets=350.0,
            ),
            generated_at="2026-04-30 10:00 UTC",
            lookback_days=365,
            risk_state="Under Pressure",
            risk_level="elevated",
            confidence_level="Solid",
            summary="Summary",
            ai_explanation="Narrative",
            scores=[
                ReportScore(key="fragility", label="Composite fragility", score=74),
                ReportScore(key="liquidity", label="Liquidity", score=66),
            ],
            history=[
                ReportHistoryPoint(
                    year=2024,
                    fragility_score=60,
                    confidence_score=78,
                    assets=320.0,
                    total_debt=92.0,
                    current_ratio=1.02,
                    leverage=0.49,
                    liquidity_score=48.0,
                    debt_score=57.0,
                    refinancing_score=52.0,
                ),
                ReportHistoryPoint(
                    year=2025,
                    fragility_score=68,
                    confidence_score=80,
                    assets=338.0,
                    total_debt=96.0,
                    current_ratio=0.98,
                    leverage=0.53,
                    liquidity_score=61.0,
                    debt_score=64.0,
                    refinancing_score=59.0,
                ),
                ReportHistoryPoint(
                    year=2026,
                    fragility_score=74,
                    confidence_score=81,
                    assets=350.0,
                    total_debt=98.0,
                    current_ratio=0.95,
                    leverage=0.56,
                    liquidity_score=66.0,
                    debt_score=69.0,
                    refinancing_score=71.0,
                ),
            ],
            trend_mode="chart",
            balance_sheet={
                "assets": 350.0,
                "liabilities": 210.0,
                "equity": 140.0,
                "assetsBreakdown": {"cash": 62.0},
                "liabilitiesBreakdown": {"shortTermDebt": 28.0, "longTermDebt": 70.0},
            },
            detail_snapshot={"assets": 350.0, "totalDebt": 98.0, "currentRatio": 0.95, "leverage": 0.56},
            external_signal_summary="External signal summary.",
            domain_fragility_signals=[
                FragilityDomainSignal(
                    domain="Supplier concentration",
                    focus="Single-source suppliers, limited vendors, critical components, scarce inputs",
                    severity="elevated",
                    summary="Supplier concentration remains a monitored exposure.",
                    evidence="A supplier flagged output constraints.",
                    source_name="Example Wire",
                    source_url="https://example.com/supplier",
                )
            ],
            current_company_radar=SimilarCompanyRadar(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                rationale="Current company",
                risk_state="Under Pressure",
                liquidity_score=66,
                debt_score=69,
                refinancing_score=71,
            ),
            similar_companies=[
                SimilarCompanyRadar(
                    ticker_name="MSFT",
                    display_name="Microsoft Corporation",
                    rationale="Large-cap technology peer.",
                    risk_state="Resilient",
                    liquidity_score=28,
                    debt_score=36,
                    refinancing_score=40,
                )
            ],
            timeline_events=[
                TimelineEvent(
                    category="news",
                    event_date="2026-04-15",
                    title="Supplier disruption reported",
                    summary="A major supplier flagged output constraints.",
                    impact_note="Could pressure working capital.",
                    source_name="Example Wire",
                    source_url="https://example.com/news",
                    image_url="https://cdn.example.com/news.jpg",
                )
            ],
            regulatory_events=[],
            sources=[],
        )

        html = render_report_html(context)

        self.assertIn("AAPL Fragility Report", html)
        self.assertIn("Apple Inc.", html)
        self.assertIn("Fragility and component trajectory", html)
        self.assertIn("Supplier disruption reported", html)
        self.assertIn("https://cdn.example.com/news.jpg", html)
        self.assertIn("Liquidity, debt, and refinancing radar", html)
        self.assertIn("Liquidity debt refinancing radar", html)
        self.assertIn("AAPL (current)", html)
        self.assertIn("MSFT", html)
        self.assertIn("similar-section", html)
        self.assertIn("Historical fragility trend chart", html)
        self.assertIn("heading-with-icon", html)
        self.assertIn("score-card-header", html)
        self.assertIn("Online intelligence fragility scan", html)
        self.assertIn("Supplier concentration", html)
        self.assertIn("domain-table", html)
        self.assertIn("Asset attribution", html)
        self.assertIn("Free icons from Streamline", html)

    def test_render_report_html_uses_scatter_for_two_available_similarity_scores(self) -> None:
        context = self._minimal_report_context(
            current_company_radar=SimilarCompanyRadar(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                rationale="Current company",
                risk_state="Under Pressure",
                liquidity_score=66,
                debt_score=69,
                refinancing_score=None,
            ),
            similar_companies=[
                SimilarCompanyRadar(
                    ticker_name="MSFT",
                    display_name="Microsoft Corporation",
                    rationale="Large-cap technology peer.",
                    risk_state="Resilient",
                    liquidity_score=28,
                    debt_score=36,
                    refinancing_score=None,
                )
            ],
        )

        html = render_report_html(context)

        self.assertIn("Liquidity vs Debt peer scatter", html)
        self.assertIn("similar-chart-scatter", html)
        self.assertIn("Liquidity versus Debt peer scatter", html)

    def test_render_report_html_uses_bar_chart_for_one_available_similarity_score(self) -> None:
        context = self._minimal_report_context(
            current_company_radar=SimilarCompanyRadar(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                rationale="Current company",
                risk_state="Under Pressure",
                liquidity_score=66,
                debt_score=None,
                refinancing_score=None,
            ),
            similar_companies=[
                SimilarCompanyRadar(
                    ticker_name="MSFT",
                    display_name="Microsoft Corporation",
                    rationale="Large-cap technology peer.",
                    risk_state="Resilient",
                    liquidity_score=28,
                    debt_score=None,
                    refinancing_score=None,
                )
            ],
        )

        html = render_report_html(context)

        self.assertIn("Liquidity peer bar chart", html)
        self.assertIn("similar-chart-bar", html)

    def test_render_report_html_hides_similar_section_when_no_peer_has_required_scores(self) -> None:
        context = self._minimal_report_context(
            current_company_radar=SimilarCompanyRadar(
                ticker_name="AAPL",
                display_name="Apple Inc.",
                rationale="Current company",
                risk_state="Under Pressure",
                liquidity_score=66,
                debt_score=69,
                refinancing_score=71,
            ),
            similar_companies=[
                SimilarCompanyRadar(
                    ticker_name="GOOG",
                    display_name="Alphabet Inc.",
                    rationale="Large-cap technology peer missing refinancing.",
                    risk_state="Guarded",
                    liquidity_score=30,
                    debt_score=41,
                    refinancing_score=None,
                )
            ],
        )

        html = render_report_html(context)

        self.assertNotIn("Similar Company", html)
        self.assertNotIn('<div class="panel similar-panel">', html)

    def test_similar_company_charts_use_inverse_visual_extent_for_fragility_scores(self) -> None:
        high_fragility = SimilarCompanyRadar(
            ticker_name="HIGH",
            display_name="High Fragility",
            rationale="Current company",
            risk_state="Fragile",
            liquidity_score=100,
            debt_score=100,
            refinancing_score=100,
        )
        low_fragility = SimilarCompanyRadar(
            ticker_name="LOW",
            display_name="Low Fragility",
            rationale="Peer",
            risk_state="Stable",
            liquidity_score=0,
            debt_score=0,
            refinancing_score=0,
        )

        radar_svg = render_similar_company_chart_svg(
            [high_fragility, low_fragility],
            (
                ("liquidity_score", "Liquidity"),
                ("debt_score", "Debt"),
                ("refinancing_score", "Refinancing"),
            ),
        )
        scatter_svg = render_similar_company_chart_svg(
            [high_fragility, low_fragility],
            (("liquidity_score", "Liquidity"), ("debt_score", "Debt")),
        )
        bar_svg = render_similar_company_chart_svg(
            [high_fragility, low_fragility],
            (("liquidity_score", "Liquidity"),),
        )

        self.assertIn('points="200.00,158.00 200.00,158.00 200.00,158.00"', radar_svg)
        self.assertIn('points="200.00,50.00 293.53,212.00 106.47,212.00"', radar_svg)
        self.assertIn('cx="58.00" cy="280.00"', scatter_svg)
        self.assertIn('cx="314.00" cy="32.00"', scatter_svg)
        self.assertIn('width="0.00" height="18"', bar_svg)
        self.assertIn('width="294.00" height="18"', bar_svg)

    def test_prefix_svg_ids_updates_url_and_aria_references(self) -> None:
        svg = (
            '<svg aria-labelledby="title desc">'
            '<defs><linearGradient id="paint0"></linearGradient></defs>'
            '<title id="title">Icon</title>'
            '<desc id="desc">Description</desc>'
            '<path fill="url(#paint0)" />'
            '<use href="#paint0" xlink:href="#paint0" />'
            "</svg>"
        )

        prefixed = _prefix_svg_ids(svg, "summary-test")

        self.assertIn('id="summary-test-paint0"', prefixed)
        self.assertIn('url(#summary-test-paint0)', prefixed)
        self.assertIn('aria-labelledby="summary-test-title summary-test-desc"', prefixed)
        self.assertIn('href="#summary-test-paint0"', prefixed)

    def test_render_icon_markup_returns_local_svg_asset(self) -> None:
        svg = render_icon_markup("summary", instance_id="summary-instance")
        self.assertIn("<svg", svg)
        self.assertIn('fill="#e8f0f7"', svg)

    def test_external_signal_cache_round_trips_structured_ai_output(self) -> None:
        event = TimelineEvent(
            category="news",
            event_date="2026-04-15",
            title="Supplier disruption reported",
            summary="A supplier flagged output constraints.",
            impact_note="Could pressure working capital.",
            source_name="Example Wire",
            source_url="https://example.com/news",
            image_url="https://cdn.example.com/news.jpg",
        )
        peer = SimilarCompanyCandidate(
            ticker_name="MSFT",
            display_name="Microsoft Corporation",
            rationale="Large-cap technology peer.",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = write_cached_external_signals(
                company_id="united_states:AAPL",
                ticker_name="AAPL",
                display_name="Apple Inc.",
                fiscal_year=2026,
                lookback_days=365,
                signal_summary="Cached summary.",
                events=[event],
                similar_companies=[peer],
                cache_dir=tmpdir,
            )
            loaded = load_cached_external_signals(
                company_id="united_states:AAPL",
                fiscal_year=2026,
                lookback_days=365,
                cache_dir=tmpdir,
            )

        self.assertTrue(cache_path.name.endswith("-2026-lookback-365.json"))
        self.assertIsNotNone(loaded)
        assert loaded is not None
        signal_summary, events, similar_companies = loaded
        self.assertEqual(signal_summary, "Cached summary.")
        self.assertEqual(events[0].title, "Supplier disruption reported")
        self.assertEqual(similar_companies[0].ticker_name, "MSFT")

    def test_domain_fragility_cache_round_trips_structured_ai_output(self) -> None:
        event = TimelineEvent(
            category="news",
            event_date="2026-04-15",
            title="Supplier disruption reported",
            summary="A supplier flagged output constraints.",
            impact_note="Could pressure working capital.",
            source_name="Example Wire",
            source_url="https://example.com/news",
            image_url="https://cdn.example.com/news.jpg",
        )
        peer = SimilarCompanyCandidate(
            ticker_name="MSFT",
            display_name="Microsoft Corporation",
            rationale="Large-cap technology peer.",
        )
        domain_signal = FragilityDomainSignal(
            domain="Cybersecurity / data",
            focus="Breaches, vulnerabilities, third-party SaaS exposure, identity systems, privacy violations",
            severity="moderate",
            summary="Cybersecurity exposure is monitored.",
            evidence="A recent disclosure described identity-system risk controls.",
            source_name="Example Security",
            source_url="https://example.com/security",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            external_cache_path = write_cached_external_signals(
                company_id="united_states:AAPL",
                ticker_name="AAPL",
                display_name="Apple Inc.",
                fiscal_year=2026,
                lookback_days=365,
                signal_summary="Cached summary.",
                events=[event],
                similar_companies=[peer],
                cache_dir=tmpdir,
            )
            cache_path = write_cached_domain_fragility_scan(
                company_id="united_states:AAPL",
                ticker_name="AAPL",
                display_name="Apple Inc.",
                fiscal_year=2026,
                lookback_days=365,
                domain_signals=[domain_signal],
                cache_dir=tmpdir,
            )
            loaded = load_cached_domain_fragility_scan(
                company_id="united_states:AAPL",
                fiscal_year=2026,
                lookback_days=365,
                cache_dir=tmpdir,
            )
            external_loaded = load_cached_external_signals(
                company_id="united_states:AAPL",
                fiscal_year=2026,
                lookback_days=365,
                cache_dir=tmpdir,
            )

        self.assertEqual(cache_path, external_cache_path)
        self.assertTrue(cache_path.name.endswith("-2026-lookback-365.json"))
        self.assertIsNotNone(loaded)
        self.assertIsNotNone(external_loaded)
        assert loaded is not None
        assert external_loaded is not None
        self.assertEqual(loaded[0].domain, "Cybersecurity / data")
        self.assertEqual(loaded[0].source_url, "https://example.com/security")
        self.assertEqual(external_loaded[0], "Cached summary.")

    def test_extract_link_image_url_prefers_og_image_metadata(self) -> None:
        with patch("app.m5.report_generation.metadata.requests.get", return_value=DummyMetadataResponse()):
            image_url = extract_link_image_url("https://example.com/article")

        self.assertEqual(image_url, "https://cdn.example.com/og.jpg")

    def test_export_report_pdf_writes_pdf_via_playwright(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = Path(tmpdir) / "report.html"
            html_path.write_text("<html></html>", encoding="utf-8")
            dummy_playwright = DummyPlaywrightContextManager()

            with patch("app.m5.report_generation.pdf._get_sync_playwright", return_value=lambda: dummy_playwright):
                payload = export_report_pdf(html_path=html_path)
            self.assertTrue(Path(payload["pdfPath"]).exists())

        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["renderer"], "playwright-chromium")
        self.assertEqual(payload["layout"], "dense")
        self.assertEqual(payload["media"], "print")
        self.assertTrue(str(payload["pdfPath"]).endswith(".pdf"))
        self.assertEqual(dummy_playwright.chromium.launch_kwargs[0]["headless"], True)
        self.assertEqual(dummy_playwright.chromium.browser.context.page.media_modes, ["print"])
        self.assertEqual(dummy_playwright.chromium.browser.context.page.evaluations[0][1], "dense")
        self.assertEqual(
            dummy_playwright.chromium.browser.context_kwargs[0]["viewport"],
            {"width": 1180, "height": 1800},
        )
        self.assertEqual(
            dummy_playwright.chromium.browser.context.page.pdf_calls[0]["prefer_css_page_size"],
            True,
        )

    def test_export_report_pdf_can_use_print_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = Path(tmpdir) / "report.html"
            html_path.write_text("<html></html>", encoding="utf-8")
            dummy_playwright = DummyPlaywrightContextManager()

            with patch("app.m5.report_generation.pdf._get_sync_playwright", return_value=lambda: dummy_playwright):
                payload = export_report_pdf(html_path=html_path, layout="print")

        self.assertEqual(payload["layout"], "print")
        self.assertEqual(payload["media"], "print")
        self.assertEqual(dummy_playwright.chromium.browser.context.page.media_modes, ["print"])
        self.assertEqual(
            dummy_playwright.chromium.browser.context.page.pdf_calls[0]["prefer_css_page_size"],
            True,
        )

    def test_export_report_pdf_raises_for_missing_html(self) -> None:
        with self.assertRaises(FileNotFoundError):
            export_report_pdf(html_path="does-not-exist.html")


if __name__ == "__main__":
    unittest.main()
