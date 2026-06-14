from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.models import (
    ReportAIEnrichmentCache,
    ReportAIEnrichmentDomainSignal,
    ReportAIEnrichmentEvent,
    ReportAIEnrichmentSimilarCompany,
)
from app.db.session import SessionLocal, engine
from app.m5.report_generation.ai_enrichment_store import (
    load_ai_enrichment_cache_payload_from_db,
    sync_ai_enrichment_caches,
    upsert_ai_enrichment_cache_payload,
)
from app.m5.report_generation.enrichment_cache import load_cached_external_signals


def _payload(*, created_at: str, signal_summary: str, event_title: str = "Supplier disruption") -> dict[str, object]:
    return {
        "version": 1,
        "created_at": created_at,
        "company_id": "united_states:AAPL",
        "ticker_name": "AAPL",
        "display_name": "Apple Inc.",
        "fiscal_year": 2026,
        "lookback_days": 365,
        "signal_summary": signal_summary,
        "events": [
            {
                "category": "news",
                "event_date": "2026-04-15",
                "title": event_title,
                "summary": "A supplier flagged output constraints.",
                "impact_note": "Could pressure working capital.",
                "source_name": "Example Wire",
                "source_url": "https://example.com/news",
                "image_url": "https://cdn.example.com/news.jpg",
            }
        ],
        "similar_companies": [
            {
                "ticker_name": "MSFT",
                "display_name": "Microsoft Corporation",
                "rationale": "Large-cap technology peer.",
            }
        ],
        "domain_fragility_signals": [
            {
                "domain": "Cybersecurity / data",
                "focus": "Identity systems and third-party security exposure",
                "severity": "moderate",
                "summary": "Cybersecurity exposure is monitored.",
                "evidence": "A recent disclosure described identity-system risk controls.",
                "source_name": "Example Security",
                "source_url": "https://example.com/security",
            }
        ],
    }


def _cache_path(cache_dir: str | Path) -> Path:
    return Path(cache_dir) / "united-states-aapl-2026-lookback-365.json"


def _write_local_payload(cache_dir: str | Path, payload: dict[str, object]) -> Path:
    path = _cache_path(cache_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


class AIEnrichmentStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        for table in (
            ReportAIEnrichmentDomainSignal.__table__,
            ReportAIEnrichmentSimilarCompany.__table__,
            ReportAIEnrichmentEvent.__table__,
            ReportAIEnrichmentCache.__table__,
        ):
            table.drop(bind=engine, checkfirst=True)
        for table in (
            ReportAIEnrichmentCache.__table__,
            ReportAIEnrichmentEvent.__table__,
            ReportAIEnrichmentSimilarCompany.__table__,
            ReportAIEnrichmentDomainSignal.__table__,
        ):
            table.create(bind=engine, checkfirst=True)

    def test_upsert_persists_raw_payload_and_replaces_normalized_rows(self) -> None:
        payload = _payload(created_at="2026-04-15T10:00:00Z", signal_summary="Cached summary.")
        upsert_ai_enrichment_cache_payload(payload, local_cache_path="/tmp/cache.json", required_db=True)

        replacement = {
            **payload,
            "created_at": "2026-04-16T10:00:00Z",
            "signal_summary": "Replacement summary.",
            "events": [
                {
                    **payload["events"][0],
                    "title": "Replacement event",
                }
            ],
            "similar_companies": [],
        }
        upsert_ai_enrichment_cache_payload(replacement, local_cache_path="/tmp/cache.json", required_db=True)

        with SessionLocal() as session:
            cache = session.query(ReportAIEnrichmentCache).one()
            events = session.query(ReportAIEnrichmentEvent).all()
            similar = session.query(ReportAIEnrichmentSimilarCompany).all()
            domains = session.query(ReportAIEnrichmentDomainSignal).all()

        self.assertEqual(cache.raw_payload["signal_summary"], "Replacement summary.")
        self.assertEqual(cache.event_count, 1)
        self.assertEqual(cache.similar_company_count, 0)
        self.assertEqual(cache.domain_signal_count, 1)
        self.assertEqual(events[0].title, "Replacement event")
        self.assertEqual(similar, [])
        self.assertEqual(domains[0].domain, "Cybersecurity / data")

    def test_public_cache_load_restores_db_payload_to_local_file(self) -> None:
        payload = _payload(created_at="2026-04-15T10:00:00Z", signal_summary="DB summary.")
        upsert_ai_enrichment_cache_payload(payload, required_db=True)

        with tempfile.TemporaryDirectory() as tmpdir:
            loaded = load_cached_external_signals(
                company_id="united_states:AAPL",
                fiscal_year=2026,
                lookback_days=365,
                cache_dir=tmpdir,
            )
            restored = json.loads(_cache_path(tmpdir).read_text(encoding="utf-8"))

        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertEqual(loaded[0], "DB summary.")
        self.assertEqual(restored["signal_summary"], "DB summary.")

    def test_sync_seeds_db_from_local_payload(self) -> None:
        local_payload = _payload(created_at="2026-04-15T10:00:00Z", signal_summary="Local summary.")
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_local_payload(tmpdir, local_payload)
            stats = sync_ai_enrichment_caches(tmpdir)

        with SessionLocal() as session:
            cache = session.query(ReportAIEnrichmentCache).one()

        self.assertEqual(stats.local_to_db, 1)
        self.assertEqual(cache.raw_payload["signal_summary"], "Local summary.")

    def test_sync_restores_local_file_from_db_payload(self) -> None:
        db_payload = _payload(created_at="2026-04-15T10:00:00Z", signal_summary="DB summary.")
        upsert_ai_enrichment_cache_payload(db_payload, required_db=True)

        with tempfile.TemporaryDirectory() as tmpdir:
            stats = sync_ai_enrichment_caches(tmpdir)
            restored = json.loads(_cache_path(tmpdir).read_text(encoding="utf-8"))

        self.assertEqual(stats.db_to_local, 1)
        self.assertEqual(restored["signal_summary"], "DB summary.")

    def test_sync_newer_local_payload_overwrites_db(self) -> None:
        db_payload = _payload(created_at="2026-04-15T10:00:00Z", signal_summary="Older DB summary.")
        local_payload = _payload(created_at="2026-04-16T10:00:00Z", signal_summary="Newer local summary.")
        upsert_ai_enrichment_cache_payload(db_payload, required_db=True)

        with tempfile.TemporaryDirectory() as tmpdir:
            _write_local_payload(tmpdir, local_payload)
            stats = sync_ai_enrichment_caches(tmpdir)

        with SessionLocal() as session:
            cache = session.query(ReportAIEnrichmentCache).one()

        self.assertEqual(stats.local_to_db, 1)
        self.assertEqual(cache.raw_payload["signal_summary"], "Newer local summary.")

    def test_sync_newer_db_payload_overwrites_local_file(self) -> None:
        db_payload = _payload(created_at="2026-04-16T10:00:00Z", signal_summary="Newer DB summary.")
        local_payload = _payload(created_at="2026-04-15T10:00:00Z", signal_summary="Older local summary.")
        upsert_ai_enrichment_cache_payload(db_payload, required_db=True)

        with tempfile.TemporaryDirectory() as tmpdir:
            _write_local_payload(tmpdir, local_payload)
            stats = sync_ai_enrichment_caches(tmpdir)
            restored = json.loads(_cache_path(tmpdir).read_text(encoding="utf-8"))

        loaded_from_db = load_ai_enrichment_cache_payload_from_db(
            company_id="united_states:AAPL",
            fiscal_year=2026,
            lookback_days=365,
            cache_dir=tempfile.gettempdir(),
            write_local=False,
        )

        self.assertEqual(stats.db_to_local, 1)
        self.assertEqual(restored["signal_summary"], "Newer DB summary.")
        self.assertIsNotNone(loaded_from_db)
        assert loaded_from_db is not None
        self.assertEqual(loaded_from_db["signal_summary"], "Newer DB summary.")


if __name__ == "__main__":
    unittest.main()
