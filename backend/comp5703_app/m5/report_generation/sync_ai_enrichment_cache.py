from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import func, select


def _find_project_root() -> Path:
    current = Path(__file__).resolve()
    for path in current.parents:
        if (path / "backend" / "app" / "m5" / "report_generation" / "service.py").exists():
            return path
        if (path / "app" / "m5" / "report_generation" / "service.py").exists() and path.name == "backend":
            return path.parent
    raise RuntimeError("Could not locate the project root from sync_ai_enrichment_cache.py")


PROJECT_ROOT = _find_project_root()
BACKEND_DIR = PROJECT_ROOT / "backend"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")

from comp5703_app.db.models import (  # noqa: E402
    ReportAIEnrichmentCache,
    ReportAIEnrichmentDomainSignal,
    ReportAIEnrichmentEvent,
    ReportAIEnrichmentSimilarCompany,
)
from comp5703_app.db.session import SessionLocal, init_db  # noqa: E402
from comp5703_app.m5.report_generation.ai_enrichment_store import sync_ai_enrichment_caches  # noqa: E402
from comp5703_app.m5.report_generation.enrichment_cache import DEFAULT_CACHE_DIR  # noqa: E402


def main() -> int:
    init_db()
    stats = sync_ai_enrichment_caches(DEFAULT_CACHE_DIR)
    with SessionLocal() as session:
        cache_rows = session.scalar(select(func.count()).select_from(ReportAIEnrichmentCache))
        event_rows = session.scalar(select(func.count()).select_from(ReportAIEnrichmentEvent))
        similar_rows = session.scalar(select(func.count()).select_from(ReportAIEnrichmentSimilarCompany))
        domain_rows = session.scalar(select(func.count()).select_from(ReportAIEnrichmentDomainSignal))

    print(
        "AI enrichment cache sync complete: "
        f"local_to_db={stats.local_to_db}, "
        f"db_to_local={stats.db_to_local}, "
        f"unchanged={stats.unchanged}, "
        f"skipped={stats.skipped}"
    )
    print(
        "Database rows: "
        f"caches={cache_rows}, "
        f"events={event_rows}, "
        f"similar_companies={similar_rows}, "
        f"domain_signals={domain_rows}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
