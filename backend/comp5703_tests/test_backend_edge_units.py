from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class BackendEdgeUnitTests(unittest.TestCase):
    def test_enrichment_cache_invalid_legacy_db_and_merge_paths(self) -> None:
        from app.m5.report_generation import enrichment_cache
        from app.m5.report_generation.schemas import FragilityDomainSignal, SimilarCompanyCandidate, TimelineEvent

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            self.assertEqual(enrichment_cache._slugify("  **  "), "company")
            self.assertTrue(str(enrichment_cache.external_signals_cache_path(company_id="US:A/B", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir)).endswith("us-a-b-2026-lookback-30.json"))
            self.assertIsNone(enrichment_cache._read_cache_payload(cache_dir / "missing.json"))

            invalid_path = cache_dir / "invalid.json"
            invalid_path.write_text("{bad", encoding="utf-8")
            self.assertIsNone(enrichment_cache._read_cache_payload(invalid_path))
            list_path = cache_dir / "list.json"
            list_path.write_text("[]", encoding="utf-8")
            self.assertIsNone(enrichment_cache._read_cache_payload(list_path))
            old_version_path = cache_dir / "old.json"
            old_version_path.write_text(json.dumps({"version": 0}), encoding="utf-8")
            self.assertIsNone(enrichment_cache._read_cache_payload(old_version_path))

            with patch.object(enrichment_cache, "load_ai_enrichment_cache_payload_from_db", return_value=None):
                self.assertIsNone(enrichment_cache.load_cached_external_signals(company_id="us:ABC", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir))

            no_signal_payload = {
                "version": enrichment_cache.CACHE_VERSION,
                "company_id": "us:ABC",
                "fiscal_year": 2026,
                "lookback_days": 30,
            }
            no_signal_path = enrichment_cache.external_signals_cache_path(company_id="us:ABC", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir)
            no_signal_path.write_text(json.dumps(no_signal_payload), encoding="utf-8")
            self.assertIsNone(enrichment_cache.load_cached_external_signals(company_id="us:ABC", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir))

            legacy_payload = {
                "version": enrichment_cache.CACHE_VERSION,
                "domains": [
                    {
                        "domain": "Supplier concentration",
                        "focus": "Suppliers",
                        "severity": "moderate",
                        "summary": "Signal",
                        "evidence": "Evidence",
                        "source_name": "Source",
                        "source_url": "https://example.com",
                    },
                    "ignored",
                ],
            }
            legacy_path = enrichment_cache._legacy_domain_fragility_cache_path(company_id="us:LEGACY", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir)
            legacy_path.write_text(json.dumps(legacy_payload), encoding="utf-8")
            legacy_loaded = enrichment_cache.load_cached_domain_fragility_scan(company_id="us:LEGACY", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir)
            self.assertEqual(legacy_loaded[0].domain, "Supplier concentration")

            with patch.object(enrichment_cache, "load_ai_enrichment_cache_payload_from_db", return_value={"version": 1, "domain_fragility_signals": []}):
                missing_loaded = enrichment_cache.load_cached_domain_fragility_scan(company_id="us:XYZ", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir)
            self.assertEqual(missing_loaded, [])

            current_path = enrichment_cache.external_signals_cache_path(company_id="us:MERGE", fiscal_year=2026, lookback_days=30, cache_dir=cache_dir)
            current_path.write_text(json.dumps({"version": 1, "domain_fragility_signals": [{"domain": "Existing"}]}), encoding="utf-8")
            event = TimelineEvent(category="news", event_date="2026-01-01", title="Title", summary="Summary", impact_note="Impact", source_name="Wire", source_url="https://example.com")
            candidate = SimilarCompanyCandidate(ticker_name="MSFT", display_name="Microsoft", rationale="Peer")
            with patch.object(enrichment_cache, "upsert_ai_enrichment_cache_payload") as upsert:
                written_path = enrichment_cache.write_cached_external_signals(
                    company_id="us:MERGE",
                    ticker_name="MERGE",
                    display_name="Merge Co",
                    fiscal_year=2026,
                    lookback_days=30,
                    signal_summary="Summary",
                    events=[event],
                    similar_companies=[candidate],
                    cache_dir=cache_dir,
                )
            merged = json.loads(written_path.read_text(encoding="utf-8"))
            self.assertIn("domain_fragility_signals", merged)
            upsert.assert_called_once()

            domain_signal = FragilityDomainSignal(domain="Demand", focus="Demand", severity="low", summary="S", evidence="E", source_name="Source", source_url="https://example.com")
            with patch.object(enrichment_cache, "upsert_ai_enrichment_cache_payload") as upsert_domain:
                domain_path = enrichment_cache.write_cached_domain_fragility_scan(
                    company_id="us:MERGE",
                    ticker_name="MERGE",
                    display_name="Merge Co",
                    fiscal_year=2026,
                    lookback_days=30,
                    domain_signals=[domain_signal],
                    cache_dir=cache_dir,
                )
            domain_payload = json.loads(domain_path.read_text(encoding="utf-8"))
            self.assertEqual(domain_payload["domain_fragility_signals"][0]["domain"], "Demand")
            upsert_domain.assert_called_once()

    def test_metadata_fetch_fallbacks_and_twitter_image(self) -> None:
        from app.m5.report_generation import metadata

        self.assertEqual(metadata.extract_link_image_url(""), "")

        with patch.object(metadata.requests, "get", side_effect=RuntimeError("network")):
            self.assertEqual(metadata.extract_link_image_url("https://example.com"), "")

        non_html = MagicMock()
        non_html.headers = {"content-type": "application/json"}
        non_html.raise_for_status.return_value = None
        with patch.object(metadata.requests, "get", return_value=non_html):
            self.assertEqual(metadata.extract_link_image_url("https://example.com"), "")

        html = MagicMock()
        html.headers = {"content-type": "text/html"}
        html.text = '<html><head><meta name="twitter:image" content="/twitter.jpg"></head></html>'
        html.raise_for_status.return_value = None
        with patch.object(metadata.requests, "get", return_value=html):
            self.assertEqual(metadata.extract_link_image_url("https://example.com/page"), "https://example.com/twitter.jpg")

        with patch.object(metadata.requests, "get", return_value=html), patch.object(metadata._ImageMetadataParser, "feed", side_effect=RuntimeError("parse")):
            self.assertEqual(metadata.extract_link_image_url("https://example.com/page"), "")

    def test_icon_asset_error_paths(self) -> None:
        from app.m5.report_generation import icons

        self.assertEqual(icons._prefix_svg_ids('<svg id="x"></svg>', ""), '<svg id="x"></svg>')
        with tempfile.TemporaryDirectory() as tmpdir:
            icon_dir = Path(tmpdir)
            icons._load_raw_svg.cache_clear()
            with patch.object(icons, "ICON_DIR", icon_dir):
                with self.assertRaises(FileNotFoundError):
                    icons._load_raw_svg("missing")
                bad = icon_dir / "bad.svg"
                bad.write_text("not svg", encoding="utf-8")
                with self.assertRaises(ValueError):
                    icons._load_raw_svg("bad")
            icons._load_raw_svg.cache_clear()

    def test_peer_risk_constellation_easy_edge_paths(self) -> None:
        from app.services import peer_risk_constellation_service as service

        self.assertIsNone(service._finite_score(""))
        self.assertIsNone(service._finite_score("bad"))
        self.assertIsNone(service._finite_score(float("nan")))
        with self.assertRaises(ValueError):
            service._company_point({"companyId": "x", "categoryScores": {"liquidity": 1}}, x_axis="liquidity", y_axis="debt")
        self.assertEqual(
            service._known_unique_peer_snapshots(["base", "peer", "peer"], score_lookup={"peer": {"companyId": "peer"}}, selected_company_id="base"),
            [{"companyId": "peer"}],
        )
        self.assertIsNone(
            service.select_peer_constellation_axis_pair(
                selected_scores={"liquidity": 1, "debt": None, "refinancing": None},
                peer_scores=[{"liquidity": 1, "debt": 2, "refinancing": 3}],
            )
        )

        selected = {"companyId": "base", "ticker": "BASE", "name": "Base", "categoryScores": {"liquidity": 10, "debt": 20, "refinancing": None}}
        peers = {
            "base": selected,
            "peer1": {"companyId": "peer1", "ticker": "P1", "categoryScores": {"liquidity": 11, "debt": 21, "refinancing": None}},
            "peer2": {"companyId": "peer2", "ticker": "P2", "categoryScores": {"liquidity": 12, "debt": 22, "refinancing": None}},
            "peer3": {"companyId": "peer3", "ticker": "P3", "categoryScores": {"liquidity": 13, "debt": 23, "refinancing": None}},
        }
        with patch.object(service.repository, "get_company_category_score_snapshots", side_effect=lambda company_ids: {key: peers[key] for key in company_ids if key in peers}), patch.object(
            service,
            "generate_similar_company_ids",
            return_value=["peer1", "peer2", "peer3", "missing"],
        ):
            result = service.get_peer_risk_constellation(company_id="base", limit=4, provider="local")
        self.assertTrue(result["renderable"])
        self.assertEqual(result["preservedPeerCount"], 3)
        self.assertEqual(result["omittedPeerCount"], 1)

        with patch.object(service.repository, "get_company_category_score_snapshots", return_value={}):
            self.assertIsNone(service.get_peer_risk_constellation(company_id="missing", limit=3))

    def test_event_listener_loop_with_fake_pubsub(self) -> None:
        from app.orchestration import events

        class FakePubSub:
            def __init__(self) -> None:
                self.subscribed = None
                self.closed = False

            def subscribe(self, channel: str) -> None:
                self.subscribed = channel

            def listen(self):
                yield {"type": "subscribe", "data": "ignored"}
                yield {"type": "message", "data": "{}"}
                raise KeyboardInterrupt()

            def close(self) -> None:
                self.closed = True

        fake_pubsub = FakePubSub()
        with patch.object(events.redis_client, "pubsub", return_value=fake_pubsub), patch.object(events.EventConsumer, "_handle_event") as handle:
            consumer = events.EventConsumer()
            consumer.start_listening()
        self.assertEqual(fake_pubsub.subscribed, events.EventPublisher.REDIS_CHANNEL)
        self.assertTrue(fake_pubsub.closed)
        handle.assert_called_once_with("{}")

    def test_ai_enrichment_store_defensive_helpers_and_sync_skip_paths(self) -> None:
        import builtins

        from app.m5.report_generation import ai_enrichment_store as store

        real_import = builtins.__import__

        def blocked_db_import(name, *args, **kwargs):
            if name in {"app.db", "app.db.session"}:
                raise RuntimeError("db unavailable")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=blocked_db_import):
            self.assertIsNone(store._db_components(required=False))
            with self.assertRaises(RuntimeError):
                store._db_components(required=True)

        fake_session = types.SimpleNamespace(get_bind=lambda: None)
        store._ensure_cache_tables(fake_session)
        self.assertEqual(store._slugify(" ** "), "company")
        with self.assertRaises(ValueError):
            store._payload_key({"company_id": "", "fiscal_year": 2026, "lookback_days": 365})
        self.assertIsNone(store._parse_payload_written_at({}))
        self.assertIsNone(store._parse_payload_written_at({"created_at": "not a date"}))
        parsed = store._parse_payload_written_at({"created_at": "2026-05-01T12:00:00"})
        self.assertEqual(parsed.tzinfo, timezone.utc)
        self.assertIsNone(store._local_file_timestamp(Path("/path/that/does/not/exist.json")))
        self.assertIsNone(store._safe_payload_key({"company_id": ""}))
        self.assertEqual(store._payload_list({"events": "bad"}, "events"), [])
        self.assertEqual(store._payload_list({"events": [{"ok": True}, "bad"]}, "events"), [{"ok": True}])
        self.assertEqual(store._domain_payload_list({"domains": [{"domain": "Demand"}, "bad"]}), [{"domain": "Demand"}])

        payload = {
            "version": 1,
            "company_id": "us:ABC",
            "ticker_name": "ABC",
            "display_name": "ABC",
            "fiscal_year": 2026,
            "lookback_days": 365,
            "created_at": "2026-05-01T10:00:00Z",
            "events": [],
            "similar_companies": [],
            "domain_fragility_signals": [],
        }
        with patch.object(store, "_db_components", return_value=None):
            self.assertFalse(store.upsert_ai_enrichment_cache_payload(payload))
            self.assertIsNone(
                store.load_ai_enrichment_cache_payload_from_db(
                    company_id="us:ABC",
                    fiscal_year=2026,
                    lookback_days=365,
                    cache_dir=tempfile.gettempdir(),
                )
            )

        class SelectFake:
            def where(self, *args):
                return self

        class ScalarResult:
            def __init__(self, value) -> None:
                self.value = value

            def scalar_one_or_none(self):
                return self.value

        class Session:
            def __init__(self, value=None) -> None:
                self.value = value
                self.committed = False

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> bool:
                return False

            def get_bind(self):
                return None

            def execute(self, statement):
                return ScalarResult(self.value)

            def commit(self) -> None:
                self.committed = True

        class SessionFactory:
            def __init__(self, value=None) -> None:
                self.value = value

            def __call__(self):
                return Session(self.value)

        comparable = MagicMock()
        fake_model = types.SimpleNamespace(company_id=comparable, fiscal_year=comparable, lookback_days=comparable)
        with patch.object(store, "_db_components", return_value=(SessionFactory(None), fake_model, None, None, None)), patch.object(store, "select", return_value=SelectFake()):
            self.assertIsNone(
                store.load_ai_enrichment_cache_payload_from_db(
                    company_id="us:ABC",
                    fiscal_year=2026,
                    lookback_days=365,
                    cache_dir=tempfile.gettempdir(),
                )
            )
        with patch.object(
            store,
            "_db_components",
            return_value=(SessionFactory(types.SimpleNamespace(raw_payload=["bad"])), fake_model, None, None, None),
        ), patch.object(store, "select", return_value=SelectFake()):
            self.assertIsNone(
                store.load_ai_enrichment_cache_payload_from_db(
                    company_id="us:ABC",
                    fiscal_year=2026,
                    lookback_days=365,
                    cache_dir=tempfile.gettempdir(),
                )
            )
        with patch.object(
            store,
            "_db_components",
            return_value=(SessionFactory(types.SimpleNamespace(raw_payload=payload)), fake_model, None, None, None),
        ), patch.object(store, "select", return_value=SelectFake()), patch.object(store, "_write_payload_file") as write_payload:
            self.assertEqual(
                store.load_ai_enrichment_cache_payload_from_db(
                    company_id="us:ABC",
                    fiscal_year=2026,
                    lookback_days=365,
                    cache_dir=tempfile.gettempdir(),
                )["company_id"],
                "us:ABC",
            )
            write_payload.assert_called_once()

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "invalid.json").write_text("{bad", encoding="utf-8")
            (root / "bad-key.json").write_text(json.dumps({"version": 1}), encoding="utf-8")
            (root / "good.json").write_text(json.dumps(payload), encoding="utf-8")
            local_candidates = store._load_local_candidates(root)
        self.assertEqual(list(local_candidates), [("us:ABC", 2026, 365)])
        self.assertEqual(store._load_local_candidates("/missing/cache/root"), {})

        db_row = types.SimpleNamespace(
            raw_payload=payload,
            db_updated_at=datetime(2026, 5, 2, 10, 0, 0),
            payload_hash="",
            local_cache_path="cache.json",
        )

        class Scalars:
            def all(self):
                return [
                    types.SimpleNamespace(raw_payload=["bad"], db_updated_at=None, payload_hash="", local_cache_path=None),
                    db_row,
                ]

        class ExecuteRows:
            def scalars(self):
                return Scalars()

        rows_session = types.SimpleNamespace(execute=lambda statement: ExecuteRows())
        with patch.object(store, "_db_components", return_value=(None, fake_model, None, None, None)), patch.object(store, "select", return_value=SelectFake()):
            db_candidates = store._load_db_candidates(rows_session)
        self.assertEqual(list(db_candidates), [("us:ABC", 2026, 365)])
        self.assertEqual(db_candidates[("us:ABC", 2026, 365)].effective_timestamp.tzinfo, timezone.utc)

        with patch.object(store, "_db_components", return_value=(None, fake_model, None, None, None)), patch.object(store, "select", return_value=SelectFake()), patch.object(store, "_upsert_payload_in_session") as upsert:
            store._mark_db_sync_metadata(Session(None), payload=payload, local_cache_path="cache.json", sync_source="db")
            upsert.assert_called_once()

        cache_row = types.SimpleNamespace(last_synced_at=None, last_sync_source="", local_cache_path="")
        with patch.object(store, "_db_components", return_value=(None, fake_model, None, None, None)), patch.object(store, "select", return_value=SelectFake()):
            store._mark_db_sync_metadata(Session(cache_row), payload=payload, local_cache_path="cache.json", sync_source="unchanged")
        self.assertEqual(cache_row.last_sync_source, "unchanged")
        self.assertEqual(cache_row.local_cache_path, "cache.json")

        local_candidate = store._CacheCandidate(payload=payload, payload_hash="same", effective_timestamp=datetime(2026, 5, 1, tzinfo=timezone.utc), local_path=None)
        db_candidate = store._CacheCandidate(payload=payload, payload_hash="same", effective_timestamp=datetime(2026, 5, 1, tzinfo=timezone.utc), local_path=None)
        skipped_payload = {**payload, "company_id": "us:SKIP"}
        skipped_candidate = store._CacheCandidate(payload=skipped_payload, payload_hash="skip", effective_timestamp=datetime(2026, 5, 1, tzinfo=timezone.utc), local_path=None)
        with patch.object(store, "_db_components", return_value=(SessionFactory(None), fake_model, None, None, None)), patch.object(store, "_ensure_cache_tables"), patch.object(
            store,
            "_load_local_candidates",
            return_value={("us:ABC", 2026, 365): local_candidate, ("us:SKIP", 2026, 365): skipped_candidate},
        ), patch.object(store, "_load_db_candidates", return_value={("us:ABC", 2026, 365): db_candidate}), patch.object(store, "_write_payload_file", return_value=Path("cache.json")), patch.object(
            store,
            "_mark_db_sync_metadata",
        ), patch.object(store, "_upsert_payload_in_session", side_effect=ValueError("bad payload")):
            stats = store.sync_ai_enrichment_caches(tempfile.gettempdir())
        self.assertEqual(stats.unchanged, 1)
        self.assertEqual(stats.skipped, 1)

    def test_pdf_import_wait_and_browser_failure_paths(self) -> None:
        import builtins

        from app.m5.report_generation import pdf

        real_import = builtins.__import__

        def missing_playwright(name, *args, **kwargs):
            if name == "playwright.sync_api":
                raise ImportError("missing")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=missing_playwright):
            with self.assertRaisesRegex(RuntimeError, "Playwright is required"):
                pdf._get_sync_playwright()

        page = MagicMock()
        page.wait_for_load_state.side_effect = [None, RuntimeError("network idle timeout")]
        page.wait_for_function.side_effect = RuntimeError("images timeout")
        pdf._wait_for_page_ready(page)
        self.assertEqual(page.wait_for_load_state.call_count, 2)
        page.wait_for_function.assert_called_once()

        with self.assertRaises(ValueError):
            pdf._pdf_options("wide")

        class BrokenChromium:
            def launch(self, **kwargs):
                raise RuntimeError("browser missing")

        class BrokenPlaywright:
            chromium = BrokenChromium()

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> bool:
                return False

        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = Path(tmpdir) / "report.html"
            html_path.write_text("<html></html>", encoding="utf-8")
            with patch.object(pdf, "_get_sync_playwright", return_value=lambda: BrokenPlaywright()):
                with self.assertRaisesRegex(RuntimeError, "Chromium is not available"):
                    pdf.export_report_pdf(html_path=html_path)

    def test_report_service_helpers_error_paths_and_future_failures(self) -> None:
        from app.m5.report_generation import service
        from app.m5.report_generation.schemas import FragilityDomainSignal, ResolvedCompany, SimilarCompanyCandidate, TimelineEvent

        self.assertFalse(service._env_bool("MISSING_REPORT_BOOL", default=False))
        self.assertTrue(service._env_bool("MISSING_REPORT_BOOL", default=True))
        company = {"id": "us:ABC", "name": "Acme Bank", "snapshot": {"assets": 10}}
        self.assertEqual(service._match_rank(company, "ABC")[0], 0)
        self.assertEqual(service._match_rank(company, "Acme")[0], 1)
        self.assertEqual(service._match_rank(company, "Bank")[0], 2)
        self.assertEqual(service._match_rank(company, "Other")[0], 3)

        with patch.object(service.repository, "get_filters", return_value={"years": []}):
            with self.assertRaises(service.CompanyNotFoundError):
                service.resolve_company_request("ABC")

        event = TimelineEvent(category="news", event_date="2026-01-01", title="Event", summary="S", impact_note="I", source_name="Wire", source_url="https://example.com")
        duplicate_event = TimelineEvent(category="news", event_date="2026-01-02", title="Event", summary="S2", impact_note="I2", source_name="Wire", source_url="https://example.com")
        no_url_domain = FragilityDomainSignal(domain="Demand", focus="", severity="", summary="No url", evidence="", source_name="", source_url="")
        domain = FragilityDomainSignal(domain="Demand", focus="", severity="", summary="With url", evidence="", source_name="", source_url="https://example.com/domain")
        self.assertEqual(len(service._source_list([event, duplicate_event], [no_url_domain, domain])), 2)

        self.assertEqual(service._resolve_similar_companies([], base_company_id="base", fiscal_year=2026, required_score_fields=()), [])
        with patch.object(service, "resolve_company_request", side_effect=service.ReportGenerationError("missing")):
            self.assertEqual(
                service._resolve_similar_companies(
                    [SimilarCompanyCandidate(ticker_name="PEER", display_name="Peer", rationale="Peer")],
                    base_company_id="base",
                    fiscal_year=2026,
                    required_score_fields=("liquidity_score",),
                ),
                [],
            )
        resolved_peer = ResolvedCompany(
            company_id="peer",
            ticker_name="PEER",
            display_name="Peer",
            country="US",
            country_id="us",
            sector="Tech",
            fiscal_year=2026,
            assets=10.0,
        )
        missing_score_history = [
            {
                "year": 2026,
                "fragilityScore": 50,
                "confidenceScore": 80,
                "assets": 10.0,
                "totalDebt": 2.0,
                "currentRatio": 1.2,
                "leverage": 0.2,
                "liquidityScore": None,
                "debtScore": 30.0,
                "refinancingScore": 40.0,
            }
        ]
        with patch.object(service, "resolve_company_request", return_value=resolved_peer), patch.object(
            service.repository,
            "get_company_report_history",
            return_value=missing_score_history,
        ), patch.object(service.repository, "get_company_detail", return_value={"riskState": "Stable"}):
            self.assertEqual(
                service._resolve_similar_companies(
                    [SimilarCompanyCandidate(ticker_name="PEER", display_name="Peer", rationale="Peer")],
                    base_company_id="base",
                    fiscal_year=2026,
                    required_score_fields=("liquidity_score",),
                ),
                [],
            )

        class Future:
            def __init__(self, value=None, exc: Exception | None = None) -> None:
                self.value = value
                self.exc = exc

            def result(self):
                if self.exc is not None:
                    raise self.exc
                return self.value

        class Executor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> bool:
                return False

            def submit(self, fn, **kwargs):
                if fn is service._fetch_or_load_external_signals:
                    return Future(exc=service.ExternalSearchError("external failed"))
                return Future(([], True))

        resolved = ResolvedCompany(
            company_id="us:ABC",
            ticker_name="ABC",
            display_name="ABC",
            country="US",
            country_id="us",
            sector="Tech",
            fiscal_year=2026,
            assets=10.0,
        )
        detail = {
            "riskState": "Stable",
            "riskLevel": "stable",
            "confidenceLevel": "High",
            "fragilityScore": 40,
            "confidenceScore": 90,
            "snapshot": {},
        }
        insight = {"summary": "S", "topRiskDrivers": [], "reasonTags": []}
        history = [
            {
                "year": 2026,
                "fragilityScore": 40,
                "confidenceScore": 90,
                "assets": 10.0,
                "totalDebt": 2.0,
                "currentRatio": 1.5,
                "leverage": 0.2,
                "liquidityScore": 10.0,
                "debtScore": 20.0,
                "refinancingScore": 30.0,
            }
        ]
        with patch.object(service.repository, "get_company_detail", return_value=detail), patch.object(service.repository, "get_company_insight", return_value=insight), patch.object(
            service.repository,
            "get_company_balance_sheet",
            return_value={"assets": 10.0},
        ), patch.object(service.repository, "get_company_report_history", return_value=history), patch.object(service, "ThreadPoolExecutor", return_value=Executor()):
            with self.assertRaisesRegex(service.ExternalEnrichmentError, "external failed"):
                service._build_company_report_context_for_resolved(resolved, lookback_days=30)

        with patch.object(service, "build_company_report_context", return_value="context"), patch.object(service, "render_report_html", return_value="<html>"):
            self.assertEqual(service.render_company_report_html("ABC"), ("context", "<html>"))
        with patch.object(service, "build_company_report_context_for_company_id", return_value="context"), patch.object(service, "render_report_html", return_value="<html>"):
            self.assertEqual(service.render_company_report_html_for_company_id("us:ABC"), ("context", "<html>"))

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            (output_dir / "abc-2026-fragility-report.html").write_text("<html></html>", encoding="utf-8")
            with patch.object(service, "resolve_company_id_request", return_value=resolved), patch.object(service, "export_report_pdf") as export_pdf:
                result = service.ensure_company_report_pdf_for_company_id("us:ABC", output_dir=output_dir)
        self.assertTrue(result["created"])
        self.assertIsNone(result["context"])
        export_pdf.assert_called_once()

    def test_similar_company_provider_env_and_candidate_pool_branches(self) -> None:
        from app.m5 import similar_company_service as service

        with patch.object(service, "generate_similar_company_ids_local", return_value=["local"]) as local, patch.object(
            service,
            "generate_similar_company_ids_openai",
            return_value=["openai"],
        ) as openai:
            self.assertEqual(service.generate_similar_company_ids("base", 1, provider="local"), ["local"])
            self.assertEqual(service.generate_similar_company_ids("base", 1, provider="openai"), ["openai"])
        local.assert_called_once()
        openai.assert_called_once()

        with patch.object(service, "generate_similar_company_ids_openai", side_effect=service.SimilarCompanySearchError("live down")), patch.object(
            service,
            "generate_similar_company_ids_local",
            return_value=["fallback"],
        ):
            self.assertEqual(service.generate_similar_company_ids("base", 1, provider="auto"), ["fallback"])

        with patch.dict(os.environ, {service.SIMILAR_COMPANY_SEARCH_LIMIT_ENV: "-1"}, clear=False):
            self.assertEqual(service.configured_similar_company_search_limit(), service.DEFAULT_SIMILAR_COMPANY_SEARCH_LIMIT)
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "", "OPENAI_API": "legacy", "OPENAI_BASE_URL": "https://api.example.com", "OPENAI_WEB_SEARCH_ENABLED": "false", "OPENAI_REASONING_SUMMARY": "auto", "OPENAI_INCLUDE": "a, ,b"},
            clear=False,
        ), patch.object(service, "OpenAI") as openai_cls:
            self.assertIs(service._client(), openai_cls.return_value)
            self.assertEqual(service._tools(), [])
            self.assertEqual(service._reasoning_summary(), "auto")
            self.assertEqual(service._include(), ["a", "b"])
        openai_cls.assert_called_once_with(api_key="legacy", base_url="https://api.example.com")

        self.assertEqual(service._response_text({"output": ["bad", {"content": ["bad", {"text": " ok "}]}]}), "ok")

        target = service._CompanyProfile("base", "Base", "US", "us", "Tech", 2026, 100.0, 50, "Stable")
        rows = [
            {
                "id": f"peer:{index}",
                "name": f"Peer {index}",
                "country": "US",
                "countryId": "us",
                "sector": "Tech",
                "snapshot": {"year": 2026, "assets": float(index + 1), "fragilityScore": 50},
                "riskState": "Stable",
            }
            for index in range(130)
        ]
        with patch.object(service.repository, "list_companies", return_value=rows):
            candidates = service._candidate_pool(target, minimum_size=1)
        self.assertEqual(len(candidates), service.CANDIDATE_POOL_LIMIT)

    def test_api_route_remaining_error_branches_and_main_startup(self) -> None:
        import asyncio

        from fastapi import HTTPException

        from app.api import routes
        import app.main as main

        route_expectations = [
            (lambda: routes.market_detail("missing", year=2026, language="en"), "get_market_detail", None, 404),
            (lambda: routes.list_market_companies("missing", year=2026, search="", sector="All Industries", asset="All Sizes", language="en"), "load_market_companies", None, 404),
            (lambda: routes.company_insight("missing", year=2026, language="en"), "get_company_insight", None, 404),
            (lambda: routes.company_history("missing", from_year=None, to_year=None, language="en"), "get_company_history", None, 404),
            (lambda: routes.company_balance_sheet("missing", year=2026, language="en"), "get_company_balance_sheet", None, 404),
        ]
        for call, patch_name, return_value, status_code in route_expectations:
            with patch.object(routes, patch_name, return_value=return_value):
                with self.assertRaises(HTTPException) as raised:
                    call()
            self.assertEqual(raised.exception.status_code, status_code)

        with patch.object(routes, "get_peer_risk_constellation", side_effect=routes.SimilarCompanySearchError("live failed")):
            with self.assertRaises(HTTPException) as raised:
                routes.company_peer_risk_constellation("us:ABC", limit=3, provider="openai")
        self.assertEqual(raised.exception.status_code, 502)

        with patch.object(routes, "get_peer_risk_constellation", return_value=None):
            with self.assertRaises(HTTPException) as raised:
                routes.company_peer_risk_constellation("missing", limit=3, provider="local")
        self.assertEqual(raised.exception.status_code, 404)

        with patch.dict(os.environ, {"EXPOSE_STARTUP_STATUS_DETAIL": "no"}, clear=False):
            self.assertEqual(set(main.startup_status()["data"]), {"state", "ready"})
        response = asyncio.run(main.http_exception_handler(None, HTTPException(status_code=500, detail="boom")))
        self.assertEqual(response.status_code, 500)
        self.assertIn(b"HTTP_ERROR", response.body)

        async def run_failing_warmup() -> None:
            with patch.object(main, "list_markets", side_effect=RuntimeError("down")), patch.object(main, "get_filters", return_value={}), patch.object(
                main,
                "get_kpis",
                return_value={},
            ), patch.object(main, "get_dashboard_initial", return_value={}):
                await main._run_warmup()

        asyncio.run(run_failing_warmup())
        self.assertEqual(main._startup_status["state"], "degraded")

        async def wait_forever() -> None:
            await asyncio.sleep(60)

        async def run_startup_shutdown() -> None:
            with patch.object(main, "_sync_ai_enrichment_cache_copies", side_effect=RuntimeError("sync fail")), patch.object(main, "_run_warmup", new=wait_forever):
                await main.warm_dashboard_cache()
                await main.cancel_warmup_cache_task()
            main._warmup_task = None
            await main.cancel_warmup_cache_task()

        asyncio.run(run_startup_shutdown())

    def test_additional_easy_remaining_backend_branches(self) -> None:
        import asyncio

        from fastapi import HTTPException

        import app.main as main
        from app.m5 import similar_company_service
        from app.m5.report_generation import ai_enrichment_store as store
        from app.m5.report_generation import openai_search, service
        from app.m5.report_generation.schemas import FragilityDomainSignal, ResolvedCompany, SimilarCompanyCandidate
        from app.orchestration import events
        from app.services import mock_data

        self.assertIsNone(store._read_payload_file(Path("/missing/payload.json")))
        with tempfile.TemporaryDirectory() as tmpdir:
            list_payload = Path(tmpdir) / "list.json"
            list_payload.write_text("[]", encoding="utf-8")
            self.assertIsNone(store._read_payload_file(list_payload))
        self.assertEqual(store._domain_payload_list({"domain_fragility_signals": "bad"}), [])

        response_422 = asyncio.run(main.http_exception_handler(None, HTTPException(status_code=422, detail="bad query")))
        self.assertEqual(response_422.status_code, 422)
        self.assertIn(b"VALIDATION_ERROR", response_422.body)

        duplicate_domain = FragilityDomainSignal(
            domain="Demand",
            focus="",
            severity="",
            summary="Duplicate",
            evidence="",
            source_name="",
            source_url="https://example.com",
        )
        self.assertEqual(service._source_list([], [duplicate_domain, duplicate_domain])[0].source_name, "Source")
        self.assertEqual(service._slugify(" ** "), "report")

        blank_candidate = SimilarCompanyCandidate(ticker_name="", display_name="  ", rationale="blank")
        self.assertEqual(
            service._resolve_similar_companies(
                [blank_candidate],
                base_company_id="base",
                fiscal_year=2026,
                required_score_fields=("liquidity_score",),
            ),
            [],
        )

        resolved_peer = ResolvedCompany(
            company_id="peer",
            ticker_name="PEER",
            display_name="Peer",
            country="US",
            country_id="us",
            sector="Tech",
            fiscal_year=2026,
            assets=10.0,
        )
        candidate = SimilarCompanyCandidate(ticker_name="PEER", display_name="Peer", rationale="Peer")
        with patch.object(service, "resolve_company_request", return_value=resolved_peer):
            self.assertEqual(
                service._resolve_similar_companies(
                    [candidate],
                    base_company_id="peer",
                    fiscal_year=2026,
                    required_score_fields=("liquidity_score",),
                ),
                [],
            )
        with patch.object(service, "resolve_company_request", return_value=resolved_peer), patch.object(service.repository, "get_company_report_history", return_value=[]), patch.object(
            service.repository,
            "get_company_detail",
            return_value={"riskState": "Stable"},
        ):
            self.assertEqual(
                service._resolve_similar_companies(
                    [candidate],
                    base_company_id="base",
                    fiscal_year=2026,
                    required_score_fields=("liquidity_score",),
                ),
                [],
            )

        peer_history = [
            {
                "year": 2026,
                "fragilityScore": 50,
                "confidenceScore": 80,
                "assets": 10.0,
                "totalDebt": 2.0,
                "currentRatio": 1.2,
                "leverage": 0.2,
                "liquidityScore": 20.0,
                "debtScore": 30.0,
                "refinancingScore": 40.0,
            }
        ]
        resolved_peers = [
            ResolvedCompany(
                company_id=f"peer-{index}",
                ticker_name=f"P{index}",
                display_name=f"Peer {index}",
                country="US",
                country_id="us",
                sector="Tech",
                fiscal_year=2026,
                assets=10.0,
            )
            for index in range(6)
        ]
        with patch.object(service, "resolve_company_request", side_effect=resolved_peers), patch.object(service.repository, "get_company_report_history", return_value=peer_history), patch.object(
            service.repository,
            "get_company_detail",
            return_value={"riskState": "Stable"},
        ):
            similar = service._resolve_similar_companies(
                [SimilarCompanyCandidate(ticker_name=f"P{index}", display_name="", rationale="Peer") for index in range(6)],
                base_company_id="base",
                fiscal_year=2026,
                required_score_fields=("liquidity_score",),
            )
        self.assertEqual(len(similar), 5)

        class Future:
            def __init__(self, value=None, exc: Exception | None = None) -> None:
                self.value = value
                self.exc = exc

            def result(self):
                if self.exc is not None:
                    raise self.exc
                return self.value

        class DomainErrorExecutor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> bool:
                return False

            def submit(self, fn, **kwargs):
                if fn is service._fetch_or_load_domain_fragility_scan:
                    return Future(exc=service.ExternalSearchError("domain failed"))
                return Future(("summary", [], [], True))

        resolved = ResolvedCompany(
            company_id="us:ABC",
            ticker_name="ABC",
            display_name="ABC",
            country="US",
            country_id="us",
            sector="Tech",
            fiscal_year=2026,
            assets=10.0,
        )
        detail = {
            "riskState": "Stable",
            "riskLevel": "stable",
            "confidenceLevel": "High",
            "fragilityScore": 40,
            "confidenceScore": 90,
            "snapshot": {},
        }
        history = [
            {
                "year": 2026,
                "fragilityScore": 40,
                "confidenceScore": 90,
                "assets": 10.0,
                "totalDebt": 2.0,
                "currentRatio": 1.5,
                "leverage": 0.2,
                "liquidityScore": 10.0,
                "debtScore": 20.0,
                "refinancingScore": 30.0,
            }
        ]
        with patch.object(service.repository, "get_company_detail", return_value=detail), patch.object(service.repository, "get_company_insight", return_value={"summary": "S"}), patch.object(
            service.repository,
            "get_company_balance_sheet",
            return_value={"assets": 10.0},
        ), patch.object(service.repository, "get_company_report_history", return_value=history), patch.object(service, "ThreadPoolExecutor", return_value=DomainErrorExecutor()):
            with self.assertRaisesRegex(service.ExternalEnrichmentError, "domain failed"):
                service._build_company_report_context_for_resolved(resolved, lookback_days=30)

        class DumpResponse:
            def model_dump(self):
                return {"output": [{"content": [{"text": "dump"}]}]}

        self.assertEqual(similar_company_service._resolve_limit(None), similar_company_service.configured_similar_company_search_limit())
        self.assertEqual(similar_company_service._response_text(DumpResponse()), "dump")
        self.assertEqual(similar_company_service._response_text(object()), "")
        with patch.object(similar_company_service, "_load_company_profile", return_value=similar_company_service._CompanyProfile("base", "Base", "US", "us", "Tech", 2026, 10.0, 50, "Stable")), patch.object(
            similar_company_service,
            "_candidate_pool",
            return_value=[similar_company_service._CompanyProfile("peer", "Peer", "US", "us", "Tech", 2026, 9.0, 51, "Stable")],
        ), patch.object(similar_company_service, "_client", return_value=types.SimpleNamespace(responses=types.SimpleNamespace(create=MagicMock(return_value=types.SimpleNamespace(output_text=""))))), patch.object(
            similar_company_service,
            "_tools",
            return_value=[{"type": "web_search"}],
        ):
            with self.assertRaisesRegex(similar_company_service.SimilarCompanySearchError, "empty response"):
                similar_company_service.generate_similar_company_ids_openai("base", 1)

        with patch.dict(os.environ, {"OPENAI_API_KEY": "", "OPENAI_API": "legacy", "OPENAI_BASE_URL": "https://api.example.com"}, clear=False), patch.object(openai_search, "OpenAI") as openai_cls:
            self.assertIs(openai_search._client(), openai_cls.return_value)
        openai_cls.assert_called_once_with(api_key="legacy", base_url="https://api.example.com")
        with patch.dict(os.environ, {"OPENAI_WEB_SEARCH_ENABLED": "false", "OPENAI_REASONING_SUMMARY": "auto", "OPENAI_INCLUDE": "a, ,b"}, clear=False):
            self.assertEqual(openai_search._tools(), [])
            self.assertEqual(openai_search._reasoning_summary(), "auto")
            self.assertEqual(openai_search._include(), ["a", "b"])
        self.assertEqual(openai_search._response_text({"output": ["bad", {"content": ["bad", {"text": " ok "}]}]}), "ok")

        with patch.object(events.redis_client, "publish", side_effect=RuntimeError("redis down")):
            with self.assertRaises(RuntimeError):
                events.EventPublisher._publish_event(events.DataUpdateEvent(events.EventType.M2_DATA_UPDATED, country="australia"))
        with patch("app.orchestration.batch_analyze_country") as batch_task:
            batch_task.delay.side_effect = RuntimeError("queue down")
            events.EventConsumer._trigger_country_analysis("australia", metadata={"fiscal_years": [2026]})
        with patch("app.orchestration.trigger_all_countries_analysis") as all_task:
            all_task.delay.side_effect = RuntimeError("queue down")
            events.EventConsumer._trigger_all_countries_analysis(["australia"], metadata={"fiscal_years": [2026]})
        with patch.object(events, "EventConsumer") as consumer_cls:
            events.start_event_listener()
            consumer_cls.return_value.start_listening.assert_called_once()

        self.assertIsNone(mock_data._find_previous_record({"history": [{"year": 2026}]}, 2026))
        self.assertEqual(mock_data._filtered_companies(year=2026, country_id="missing"), [])
        self.assertEqual(mock_data._filtered_companies(year=2026, search="no match"), [])
        self.assertEqual(mock_data._filtered_companies(year=1900), [])
        self.assertEqual(mock_data._filtered_companies(year=2026, asset="Under $75B"), [])
        self.assertEqual(mock_data._filtered_companies(year=2026, fragility_min=100), [])
        self.assertIsNone(mock_data.get_market_detail(market_id="missing", year=2026))
        self.assertIsNone(mock_data.get_market_summary(market_id="missing", year=2026))


if __name__ == "__main__":
    unittest.main()
