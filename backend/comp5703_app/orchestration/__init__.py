"""M3 orchestration for reconciling M2 source tables into M4 artifact tables."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from dotenv import load_dotenv
from sqlalchemy import MetaData, func, inspect, select

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)

from comp5703_app.celery_config import celery_app
from comp5703_app.m4_analysis.artifact_store import (
    M4ArtifactStore,
    discover_source_countries,
    define_company_year_source_table,
    define_line_items_source_table,
)

logger = logging.getLogger(__name__)


def _country_to_prefix(country: str) -> str:
    """Normalize display country names to source/artifact table prefixes."""
    return country.strip().lower().replace(" ", "_")


@dataclass
class CountryReconcileStats:
    """Outcome summary for one country-level M2 -> M4 reconciliation run."""

    country: str
    source_company_years: int = 0
    created_count: int = 0
    updated_count: int = 0
    failed_count: int = 0
    failures: list[dict[str, Any]] | None = None

    def __post_init__(self) -> None:
        if self.failures is None:
            self.failures = []

    @property
    def artifact_company_years_after(self) -> int:
        return self.source_company_years - self.failed_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "country": self.country,
            "source_company_years": self.source_company_years,
            "artifact_company_years_after": self.artifact_company_years_after,
            "created_count": self.created_count,
            "updated_count": self.updated_count,
            "failed_count": self.failed_count,
            "failures": list(self.failures or []),
        }


class M3Orchestrator:
    """Reconciles country-level source company-years with persisted artifact rows."""

    def __init__(self, artifact_store: Optional[M4ArtifactStore] = None):
        if artifact_store is None:
            from comp5703_app.db.db_client import M4DatabaseClient

            artifact_store = M4ArtifactStore(db_client=M4DatabaseClient())
        self.artifact_store = artifact_store

    def _normalize_country(self, country: str) -> str:
        normalized = _country_to_prefix(country)
        if not normalized:
            raise ValueError("Country must not be empty.")
        return normalized

    def available_source_countries(self) -> list[str]:
        """Return countries that currently have both M2 source tables."""
        return discover_source_countries(self.artifact_store.engine)

    @staticmethod
    def _normalize_int_filter(values: Optional[Sequence[Any]]) -> list[int]:
        if not values:
            return []
        normalized = []
        for value in values:
            if value in (None, ""):
                continue
            normalized.append(int(value))
        return sorted(set(normalized))

    def _list_source_company_years(
        self,
        country: str,
        *,
        fiscal_years: Optional[Sequence[Any]] = None,
    ) -> list[dict[str, Any]]:
        """Return distinct company-year keys that still have at least one source line item."""
        metadata = MetaData()
        schema = "public" if self.artifact_store.engine.dialect.name == "postgresql" else None
        company_years = define_company_year_source_table(country=country, metadata=metadata, schema=schema)
        line_items = define_line_items_source_table(country=country, metadata=metadata, schema=schema)

        if not inspect(self.artifact_store.engine).has_table(company_years.name, schema=schema):
            return []
        if not inspect(self.artifact_store.engine).has_table(line_items.name, schema=schema):
            return []

        with self.artifact_store._db_client.session_scope() as session:
            query = (
                select(
                    company_years.c.stock_code.label("company_code"),
                    func.max(company_years.c.stock_name).label("company_name"),
                    company_years.c.fiscal_year.label("fiscal_year"),
                )
                .select_from(company_years.join(line_items, company_years.c.id == line_items.c.company_year_id))
            )
            normalized_years = self._normalize_int_filter(fiscal_years)
            if normalized_years:
                query = query.where(company_years.c.fiscal_year.in_(normalized_years))

            rows = session.execute(
                query
                .group_by(company_years.c.stock_code, company_years.c.fiscal_year)
                .order_by(company_years.c.stock_code.asc(), company_years.c.fiscal_year.asc())
            ).mappings().all()
        return [dict(row) for row in rows]

    def reconcile_country_artifacts(
        self,
        country: str,
        *,
        fiscal_years: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        """
        Reconcile one country's artifact table against the current M2 source tables.

        This is the core M3 operation:
        - source company-years that exist now are re-persisted into `{country}_artifact`
        """
        country_prefix = self._normalize_country(country)
        available_countries = self.available_source_countries()
        if country_prefix not in available_countries:
            return {
                "status": "failed",
                "country": country_prefix,
                "error": f"Source tables for '{country_prefix}' are not available.",
            }

        source_items = self._list_source_company_years(
            country_prefix,
            fiscal_years=fiscal_years,
        )

        stats = CountryReconcileStats(
            country=country_prefix,
            source_company_years=len(source_items),
        )

        logger.info(
            "M3 reconcile started for %s: source_keys=%s fiscal_years=%s",
            country_prefix,
            stats.source_company_years,
            self._normalize_int_filter(fiscal_years),
        )

        for item in source_items:
            result = self.trigger_m4_analysis(country_prefix, str(item["company_code"]), int(item["fiscal_year"]))
            if result.get("status") == "success":
                artifact_payload = result.get("artifact", {})
                if artifact_payload.get("created"):
                    stats.created_count += 1
                else:
                    stats.updated_count += 1
                continue

            stats.failed_count += 1
            stats.failures.append(
                {
                    "company_code": str(item["company_code"]),
                    "fiscal_year": int(item["fiscal_year"]),
                    "error": result.get("error") or result.get("reason") or "Unknown error",
                }
            )

        logger.info(
            "M3 reconcile finished for %s: created=%s updated=%s failed=%s",
            country_prefix,
            stats.created_count,
            stats.updated_count,
            stats.failed_count,
        )

        return {
            "status": "completed" if stats.failed_count == 0 else "completed_with_errors",
            "country": country_prefix,
            "summary": stats.to_dict(),
        }

    def trigger_m4_analysis(
        self,
        country: str,
        stock_code: str,
        fiscal_year: int,
    ) -> Dict[str, Any]:
        """Rebuild one company-year artifact from the current M2 source rows."""
        try:
            country_prefix = self._normalize_country(country)
            artifact_result = self.artifact_store.persist_artifact(
                company=stock_code,
                fiscal_year=fiscal_year,
                country=country_prefix,
            )

            artifact = artifact_result.get("artifact", artifact_result)
            fragility_score = int(artifact.get("fragility_score", 0) or 0)
            risk_state = self._get_risk_state(fragility_score)
            logger.info(
                "M3 company-year refresh complete: %s/%s/%s fragility=%s risk=%s created=%s",
                country_prefix,
                stock_code,
                fiscal_year,
                fragility_score,
                risk_state,
                artifact_result.get("created"),
            )
            return {
                "status": "success",
                "country": country_prefix,
                "stock_code": stock_code,
                "fiscal_year": fiscal_year,
                "fragility_score": fragility_score,
                "risk_state": risk_state,
                "artifact": artifact_result,
            }
        except Exception as exc:
            logger.error(
                "M3 company-year refresh failed for %s/%s/%s: %s",
                country,
                stock_code,
                fiscal_year,
                exc,
            )
            return {
                "status": "failed",
                "country": _country_to_prefix(country),
                "stock_code": stock_code,
                "fiscal_year": fiscal_year,
                "error": str(exc),
            }

    def trigger_batch_analysis(
        self,
        country: str,
        *,
        fiscal_years: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        """Backward-compatible wrapper for one-country reconcile."""
        return self.reconcile_country_artifacts(
            country,
            fiscal_years=fiscal_years,
        )

    def reconcile_countries(
        self,
        countries: List[str],
        *,
        fiscal_years: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        """Run country reconciliation serially for a provided list of countries."""
        results = []
        completed = 0
        completed_with_errors = 0
        failed = 0

        for country in countries:
            result = self.reconcile_country_artifacts(country, fiscal_years=fiscal_years)
            results.append(result)
            status = result.get("status")
            if status == "completed":
                completed += 1
            elif status == "completed_with_errors":
                completed_with_errors += 1
            else:
                failed += 1

        return {
            "status": "completed" if failed == 0 else "completed_with_errors",
            "countries": [_country_to_prefix(country) for country in countries],
            "completed": completed,
            "completed_with_errors": completed_with_errors,
            "failed": failed,
            "results": results,
        }

    @staticmethod
    def _get_risk_state(fragility_score: int) -> str:
        """Map fragility scores onto a coarse risk-state label."""
        if fragility_score < 30:
            return "Resilient"
        if fragility_score < 70:
            return "Under Pressure"
        return "Fragile"


@celery_app.task(
    bind=True,
    name="app.orchestration.tasks.analyze_company_year",
    max_retries=3,
    default_retry_delay=60,
)
def analyze_company_year(
    self,
    country: str,
    stock_code: str,
    fiscal_year: int,
) -> Dict[str, Any]:
    """Celery task for one company-year rebuild."""
    try:
        orchestrator = M3Orchestrator()
        result = orchestrator.trigger_m4_analysis(country, stock_code, fiscal_year)
        if result.get("status") == "success":
            return result
        raise RuntimeError(result.get("error", "Unknown error"))
    except Exception as exc:
        logger.error("M3 task analyze_company_year failed for %s/%s/%s: %s", country, stock_code, fiscal_year, exc)
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.orchestration.tasks.batch_analyze_country",
    max_retries=2,
    default_retry_delay=60,
)
def batch_analyze_country(
    self,
    country: str,
    fiscal_years: Optional[Sequence[Any]] = None,
) -> Dict[str, Any]:
    """Celery task for country-level reconciliation from M2 source tables into M4 artifacts."""
    try:
        orchestrator = M3Orchestrator()
        result = orchestrator.reconcile_country_artifacts(
            country,
            fiscal_years=fiscal_years,
        )
        if result.get("status") in {"completed", "completed_with_errors"}:
            return result
        raise RuntimeError(result.get("error", "Unknown error"))
    except Exception as exc:
        logger.error("M3 task batch_analyze_country failed for %s: %s", country, exc)
        raise self.retry(exc=exc)


@celery_app.task(
    name="app.orchestration.tasks.trigger_all_countries_analysis",
)
def trigger_all_countries_analysis(
    countries: List[str],
    fiscal_years: Optional[Sequence[Any]] = None,
) -> Dict[str, Any]:
    """Queue one reconcile task per country after an M2 batch update."""
    logger.info("M3 queueing country reconciliations for %s countries", len(countries))
    tasks = [batch_analyze_country.delay(country, fiscal_years) for country in countries]
    return {
        "status": "queued",
        "countries": [_country_to_prefix(country) for country in countries],
        "fiscal_years": M3Orchestrator._normalize_int_filter(fiscal_years),
        "task_count": len(tasks),
        "message": f"Queued {len(tasks)} country reconciliation tasks.",
    }


orchestrator = M3Orchestrator()
