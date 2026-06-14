from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

from sqlalchemy import (
    Column,
    Float,
    Integer,
    JSON,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    inspect,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateColumn

from ..db.db_client import M4DatabaseClient
from .analysis import build_m4_company_year_analysis, get_rule_store

# Docstring tags used in this module:
# PUBLIC API: intended artifact-store entrypoint for services, notebooks, or tests.
# PERSISTENCE HELPER: schema or DB helper used by M4ArtifactStore.
# INTERNAL HELPER: normalization or lookup helper kept inside artifact persistence.

POSTGRES_SCHEMA = "public"
# Legacy compatibility alias. Country discovery is now table-driven instead of hardcoded.
SUPPORTED_COUNTRIES: tuple[str, ...] = ()

LIABILITY_ALIASES: tuple[str, ...] = (
    "liabilities",
    "TotalLiabilitiesNetMinorityInterest",
    "TotalLiabilities",
)

ASSET_ALIASES: tuple[str, ...] = (
    "assets",
    "total_assets",
    "TotalAssets",
)

EQUITY_ALIASES: tuple[str, ...] = (
    "equity",
    "stockholders_equity",
    "StockholdersEquity",
    "CommonStockEquity",
    "TotalEquityGrossMinorityInterest",
)


class ArtifactStoreError(Exception):
    """Base exception for M4 artifact persistence failures."""
    pass


class UnsupportedCountryError(ArtifactStoreError):
    """Raised when artifact persistence is requested with an invalid country value."""
    pass


class CompanyYearNotFoundError(ArtifactStoreError):
    """Raised when no matching company-year source data can be resolved."""
    pass


class AmbiguousCompanyMatchError(ArtifactStoreError):
    """Raised when one company input matches multiple company-year sources."""
    pass


@dataclass(frozen=True)
class CompanyYearMatch:
    """Resolved company-year source metadata used while building an artifact."""
    country: str
    company_code: str
    company_name: str
    fiscal_year: int
    source_row_ids: list[int]
    source_financial_tables: list[str]


def qualified_table_name(*, table_name: str, schema: Optional[str]) -> str:
    """PERSISTENCE HELPER. Formats table names for returned artifact metadata and SQL access."""
    return f"{schema}.{table_name}" if schema else table_name


def source_company_year_table_name(country: str) -> str:
    """PERSISTENCE HELPER. Builds the source company-years table name for a country."""
    return f"{country}_company_years"


def source_line_items_table_name(country: str) -> str:
    """PERSISTENCE HELPER. Builds the source line-items table name for a country."""
    return f"{country}_line_items"


def artifact_table_name(country: str) -> str:
    """PERSISTENCE HELPER. Builds the artifact table name for a country."""
    return f"{country}_artifact"


def artifact_category_score_column_name(category: str) -> str:
    """PERSISTENCE HELPER. Builds the artifact score-column name for one category block."""
    return f"category_{category}_score"


def artifact_category_label_column_name(category: str) -> str:
    """PERSISTENCE HELPER. Builds the artifact label-column name for one category block."""
    return f"category_{category}_label"


def artifact_rule_score_column_name(rule_id: str) -> str:
    """PERSISTENCE HELPER. Builds the artifact score-column name for one configured rule."""
    return f"{rule_id}_score"


def artifact_rule_label_column_name(rule_id: str) -> str:
    """PERSISTENCE HELPER. Builds the artifact label-column name for one configured rule."""
    return f"{rule_id}_label"


def _schema_for_engine(engine: Engine) -> Optional[str]:
    """INTERNAL HELPER. Chooses the schema name expected by the active SQLAlchemy engine."""
    return POSTGRES_SCHEMA if engine.dialect.name == "postgresql" else None


def _table_exists(engine: Engine, *, table_name: str, schema: Optional[str]) -> bool:
    """PERSISTENCE HELPER. Checks table availability before reflection or upsert work."""
    return inspect(engine).has_table(table_name, schema=schema)


def _discover_countries_for_suffix(engine: Engine, *, suffix: str) -> list[str]:
    """INTERNAL HELPER. Scans the active schema for country-prefixed tables that share one suffix."""
    schema = _schema_for_engine(engine)
    table_names = inspect(engine).get_table_names(schema=schema)
    return sorted(
        {
            table_name[: -len(suffix)]
            for table_name in table_names
            if table_name.endswith(suffix) and len(table_name) > len(suffix)
        }
    )


def discover_source_countries(engine: Engine) -> list[str]:
    """PUBLIC API. Lists countries that currently have both source company-year and line-item tables."""
    company_year_countries = set(_discover_countries_for_suffix(engine, suffix="_company_years"))
    line_item_countries = set(_discover_countries_for_suffix(engine, suffix="_line_items"))
    return sorted(company_year_countries & line_item_countries)


def discover_artifact_countries(engine: Engine) -> list[str]:
    """PUBLIC API. Lists countries that currently have artifact tables in the active schema."""
    return _discover_countries_for_suffix(engine, suffix="_artifact")


def current_artifact_rule_ids() -> list[str]:
    """PERSISTENCE HELPER. Returns the current configured rule ids mirrored into artifact columns."""
    return list(get_rule_store().keys())


def current_artifact_categories() -> list[str]:
    """PERSISTENCE HELPER. Returns current configured categories mirrored into artifact columns."""
    categories: list[str] = []
    for rule_cfg in get_rule_store().values():
        category = str(rule_cfg.get("category") or "")
        if category and category not in categories:
            categories.append(category)
    return categories


def build_artifact_rule_columns() -> list[Column[Any]]:
    """PERSISTENCE HELPER. Builds dynamic score/label columns for all current categories and rules."""
    columns: list[Column[Any]] = []
    for category in current_artifact_categories():
        columns.append(Column(artifact_category_score_column_name(category), Float))
        columns.append(Column(artifact_category_label_column_name(category), String(64)))
    for rule_id in current_artifact_rule_ids():
        columns.append(Column(artifact_rule_score_column_name(rule_id), Float))
        columns.append(Column(artifact_rule_label_column_name(rule_id), String(64)))
    columns.append(Column("composite_score", Float))
    columns.append(Column("composite_label", String(64)))
    return columns


def _quoted_identifier(engine: Engine, value: str) -> str:
    """INTERNAL HELPER. Quotes one identifier for dialect-safe DDL strings."""
    return engine.dialect.identifier_preparer.quote(value)


def _qualified_table_identifier(engine: Engine, *, table_name: str, schema: Optional[str]) -> str:
    """INTERNAL HELPER. Builds a quoted schema-qualified table name for ALTER TABLE statements."""
    quoted_table = _quoted_identifier(engine, table_name)
    if schema:
        return f"{_quoted_identifier(engine, schema)}.{quoted_table}"
    return quoted_table


def _coerce_float(value: Any) -> Optional[float]:
    """INTERNAL HELPER. Safe numeric coercion used while normalizing DB or cache snapshots."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        candidate = value.strip().replace(",", "")
        if not candidate:
            return None
        try:
            return float(candidate)
        except ValueError:
            return None
    return None


def _first_known(snapshot: dict[str, Any], *keys: str) -> Optional[float]:
    """INTERNAL HELPER. Returns the first usable numeric alias candidate during snapshot finalization."""
    for key in keys:
        value = _coerce_float(snapshot.get(key))
        if value is not None:
            return value
    return None


def _iter_category_results(payload: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    """INTERNAL HELPER. Scans category result blocks from an analysis payload."""
    category_results: list[tuple[str, Mapping[str, Any]]] = []
    for result in payload.values():
        if not isinstance(result, Mapping):
            continue
        category = result.get("category")
        rules = result.get("rules")
        if not isinstance(category, str):
            continue
        if not isinstance(rules, Sequence) or isinstance(rules, (str, bytes)):
            continue
        category_results.append((category, result))
    return category_results


def build_artifact_rule_values(payload: Mapping[str, Any]) -> dict[str, Any]:
    """PERSISTENCE HELPER. Flattens category/rule/composite results into artifact-table columns."""
    values: dict[str, Any] = {}
    rule_results_by_id: dict[str, Mapping[str, Any]] = {}

    for category, result in _iter_category_results(payload):
        values[artifact_category_score_column_name(category)] = _coerce_float(result.get("score"))
        values[artifact_category_label_column_name(category)] = result.get("label")
        for rule in result.get("rules") or []:
            if not isinstance(rule, Mapping):
                continue
            rule_id = str(rule.get("rule_id") or "")
            if not rule_id:
                continue
            rule_results_by_id[rule_id] = rule

    for rule_id in current_artifact_rule_ids():
        rule = rule_results_by_id.get(rule_id, {})
        values[artifact_rule_score_column_name(rule_id)] = _coerce_float(rule.get("score")) if isinstance(rule, Mapping) else None
        values[artifact_rule_label_column_name(rule_id)] = rule.get("risk_label") if isinstance(rule, Mapping) else None

    composite = payload.get("rule_5_composite", {})
    values["composite_score"] = _coerce_float(composite.get("score")) if isinstance(composite, Mapping) else None
    values["composite_label"] = composite.get("label") if isinstance(composite, Mapping) else None
    return values


def define_company_year_source_table(*, country: str, metadata: MetaData, schema: Optional[str]) -> Table:
    """PERSISTENCE HELPER. Defines the reflected source company-years table used by M4ArtifactStore and tests."""
    return Table(
        source_company_year_table_name(country),
        metadata,
        Column("id", Integer, primary_key=True),
        Column("stock_code", String(64), nullable=False),
        Column("stock_name", String(255)),
        Column("fiscal_year", Integer, nullable=False),
        Column("financial_table", String(128)),
        schema=schema,
        extend_existing=True,
    )


def define_line_items_source_table(*, country: str, metadata: MetaData, schema: Optional[str]) -> Table:
    """PERSISTENCE HELPER. Defines the reflected source line-items table used by M4ArtifactStore and tests."""
    return Table(
        source_line_items_table_name(country),
        metadata,
        Column("id", Integer, primary_key=True),
        Column("company_year_id", Integer, nullable=False, index=True),
        Column("feature", String(255), nullable=False),
        Column("value", Text),
        schema=schema,
        extend_existing=True,
    )


def define_country_artifact_table(*, country: str, metadata: MetaData, schema: Optional[str]) -> Table:
    """PERSISTENCE HELPER. Defines the artifact table shape used for upserts and tests."""
    return Table(
        artifact_table_name(country),
        metadata,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("company_code", String(64), nullable=False),
        Column("company_name", String(255), nullable=False),
        Column("fiscal_year", Integer, nullable=False),
        Column("source_financial_tables", JSON, nullable=False),
        Column("source_statement_count", Integer, nullable=False),
        Column("assets", Float),
        Column("liabilities", Float),
        Column("equity", Float),
        Column("fragility_score", Integer, nullable=False),
        Column("confidence_score", Integer, nullable=False),
        Column("leverage", Float),
        Column("current_ratio", Float),
        Column("intangible_ratio", Float),
        Column("short_term_debt", Float),
        Column("long_term_debt", Float),
        Column("total_debt", Float),
        Column("payables", Float),
        Column("deferred_items", Float),
        Column("other_liabilities", Float),
        Column("data_coverage", Float),
        Column("rule_config_version", String(128)),
        Column("projection_status_code", String(64)),
        Column("projection_status_label", String(128)),
        *build_artifact_rule_columns(),
        Column("forward_stress_breakpoint_shock", Float),
        Column("summary", Text),
        Column("risk_level", String(32)),
        Column("risk_state", String(32)),
        Column("confidence_level", String(32)),
        Column("reason_tags", JSON),
        Column("top_risk_drivers", JSON),
        Column("explanation", Text),
        UniqueConstraint("company_code", "fiscal_year", name=f"uq_{artifact_table_name(country)}_company_year"),
        schema=schema,
        extend_existing=True,
    )


class M4ArtifactStore:
    """Artifact persistence service for building and upserting country-specific M4 rows."""
    def __init__(self, db_client: Optional[M4DatabaseClient] = None) -> None:
        """PUBLIC API. Builds an artifact store bound to the configured DB client or an injected test session factory."""
        self._db_client = db_client or M4DatabaseClient()

    @property
    def engine(self) -> Engine:
        """PUBLIC API. Exposes the resolved SQLAlchemy engine for callers and tests."""
        return self._db_client.engine

    def persist_artifact(self, *, company: str, fiscal_year: int, country: Optional[str] = None) -> dict[str, Any]:
        """PUBLIC API. Builds and upserts an artifact by loading source tables from the database."""
        with self._db_client.session_scope() as session:
            match = self._find_company_year_match(session, company=company, fiscal_year=fiscal_year, country=country)
            history_snapshots = self._load_company_history_snapshots(session, country=match.country, company_code=match.company_code)

            try:
                current_snapshot = history_snapshots[fiscal_year]
            except KeyError as exc:  # pragma: no cover - protected by match search.
                raise CompanyYearNotFoundError(
                    f"No source line items found for {match.company_code} in fiscal year {fiscal_year}."
                ) from exc

            previous_years = sorted(year for year in history_snapshots if year < fiscal_year)
            history = [history_snapshots[year] for year in previous_years]
            analysis = build_m4_company_year_analysis(
                company_id=match.company_code,
                year=fiscal_year,
                normalized_snapshot=current_snapshot,
                history=history,
            )

            artifact_row = self._build_artifact_row(
                match=match,
                normalized_snapshot=current_snapshot,
                analysis=analysis,
            )
            created = self._upsert_artifact_row(session, country=match.country, row=artifact_row)

            return self._build_result_payload(created=created, match=match, artifact_row=artifact_row)

    def persist_artifact_from_snapshot(
        self,
        *,
        company: str,
        fiscal_year: int,
        country: str,
        normalized_snapshot: dict[str, Any],
        history: Optional[Sequence[dict[str, Any]]] = None,
        company_name: Optional[str] = None,
        source_row_ids: Optional[Sequence[int]] = None,
        source_financial_tables: Optional[Sequence[str]] = None,
    ) -> dict[str, Any]:
        """PUBLIC API. Builds and upserts an artifact from an in-memory snapshot/history pair."""
        company_value = company.strip()
        if not company_value:
            raise CompanyYearNotFoundError("Company must not be empty.")

        normalized_country = self._validate_country(country)
        current_snapshot = self._prepare_snapshot(
            snapshot=normalized_snapshot,
            fiscal_year=fiscal_year,
            source_row_ids=source_row_ids,
            source_financial_tables=source_financial_tables,
        )
        history_rows = [
            self._prepare_snapshot(
                snapshot=snapshot,
                fiscal_year=int(snapshot.get("year") or fiscal_year),
            )
            for snapshot in (history or [])
        ]
        match = CompanyYearMatch(
            country=normalized_country,
            company_code=company_value,
            company_name=(company_name or company_value).strip() or company_value,
            fiscal_year=fiscal_year,
            source_row_ids=list(current_snapshot.get("_source_company_year_ids") or []),
            source_financial_tables=list(current_snapshot.get("_source_financial_tables") or []),
        )
        analysis = build_m4_company_year_analysis(
            company_id=company_value,
            year=fiscal_year,
            normalized_snapshot=current_snapshot,
            history=history_rows,
        )
        artifact_row = self._build_artifact_row(
            match=match,
            normalized_snapshot=current_snapshot,
            analysis=analysis,
        )

        with self._db_client.session_scope() as session:
            created = self._upsert_artifact_row(session, country=normalized_country, row=artifact_row)

        return self._build_result_payload(created=created, match=match, artifact_row=artifact_row)

    def _validate_country(self, country: str) -> str:
        """INTERNAL HELPER. Normalizes and validates country inputs for artifact persistence."""
        normalized = country.strip().lower()
        if not normalized:
            raise UnsupportedCountryError("Country must not be empty.")
        return normalized

    def _find_company_year_match(
        self,
        session: Session,
        *,
        company: str,
        fiscal_year: int,
        country: Optional[str],
    ) -> CompanyYearMatch:
        """INTERNAL HELPER. Resolves one company-year match from the source tables."""
        company_value = company.strip()
        if not company_value:
            raise CompanyYearNotFoundError("Company must not be empty.")

        countries = [self._validate_country(country)] if country else discover_source_countries(self.engine)

        stock_code_matches = self._search_matches(
            session,
            countries=countries,
            company_value=company_value,
            fiscal_year=fiscal_year,
            field_name="stock_code",
        )
        if stock_code_matches:
            return self._resolve_single_match(stock_code_matches, company=company_value, fiscal_year=fiscal_year)

        stock_name_matches = self._search_matches(
            session,
            countries=countries,
            company_value=company_value,
            fiscal_year=fiscal_year,
            field_name="stock_name",
        )
        if stock_name_matches:
            return self._resolve_single_match(stock_name_matches, company=company_value, fiscal_year=fiscal_year)

        raise CompanyYearNotFoundError(f"No company-year source rows found for '{company_value}' in fiscal year {fiscal_year}.")

    def _search_matches(
        self,
        session: Session,
        *,
        countries: Sequence[str],
        company_value: str,
        fiscal_year: int,
        field_name: str,
    ) -> list[CompanyYearMatch]:
        """INTERNAL HELPER. Searches source tables for ticker or company-name matches."""
        metadata = MetaData()
        schema = _schema_for_engine(self.engine)
        lowered_company = company_value.lower()
        matches: list[CompanyYearMatch] = []

        for country in countries:
            company_year_table_name = source_company_year_table_name(country)
            if not _table_exists(self.engine, table_name=company_year_table_name, schema=schema):
                continue

            company_years = define_company_year_source_table(country=country, metadata=metadata, schema=schema)
            field = getattr(company_years.c, field_name)
            rows = session.execute(
                select(
                    company_years.c.id,
                    company_years.c.stock_code,
                    company_years.c.stock_name,
                    company_years.c.fiscal_year,
                    company_years.c.financial_table,
                )
                .where(company_years.c.fiscal_year == fiscal_year)
                .where(func.lower(field) == lowered_company)
                .order_by(company_years.c.id.asc())
            ).mappings().all()
            if not rows:
                continue

            grouped: dict[str, list[dict[str, Any]]] = {}
            for row in rows:
                grouped.setdefault(str(row["stock_code"]), []).append(dict(row))

            for company_code, company_rows in grouped.items():
                first_row = company_rows[0]
                matches.append(
                    CompanyYearMatch(
                        country=country,
                        company_code=company_code,
                        company_name=str(first_row.get("stock_name") or company_code),
                        fiscal_year=fiscal_year,
                        source_row_ids=[int(row["id"]) for row in company_rows],
                        source_financial_tables=sorted(
                            {
                                str(row["financial_table"])
                                for row in company_rows
                                if row.get("financial_table") not in (None, "")
                            }
                        ),
                    )
                )

        return matches

    def _resolve_single_match(
        self,
        matches: Sequence[CompanyYearMatch],
        *,
        company: str,
        fiscal_year: int,
    ) -> CompanyYearMatch:
        """INTERNAL HELPER. Converts match lists into one resolved company-year or raises ambiguity errors."""
        if len(matches) == 1:
            return matches[0]

        choices = ", ".join(sorted(f"{match.country}:{match.company_code}" for match in matches))
        raise AmbiguousCompanyMatchError(
            f"Company '{company}' matched multiple country rows for fiscal year {fiscal_year}: {choices}."
        )

    def _load_company_history_snapshots(
        self,
        session: Session,
        *,
        country: str,
        company_code: str,
    ) -> dict[int, dict[str, Any]]:
        """INTERNAL HELPER. Reconstructs normalized historical snapshots from source tables."""
        metadata = MetaData()
        schema = _schema_for_engine(self.engine)
        company_year_table_name = source_company_year_table_name(country)
        line_items_table_name = source_line_items_table_name(country)
        if not _table_exists(self.engine, table_name=company_year_table_name, schema=schema):
            return {}
        if not _table_exists(self.engine, table_name=line_items_table_name, schema=schema):
            return {}

        company_years = define_company_year_source_table(country=country, metadata=metadata, schema=schema)
        line_items = define_line_items_source_table(country=country, metadata=metadata, schema=schema)

        company_rows = session.execute(
            select(
                company_years.c.id,
                company_years.c.stock_code,
                company_years.c.stock_name,
                company_years.c.fiscal_year,
                company_years.c.financial_table,
            )
            .where(func.lower(company_years.c.stock_code) == company_code.lower())
            .order_by(company_years.c.fiscal_year.asc(), company_years.c.id.asc())
        ).mappings().all()

        company_year_ids = [int(row["id"]) for row in company_rows]
        line_item_rows = []
        if company_year_ids:
            line_item_rows = session.execute(
                select(line_items.c.company_year_id, line_items.c.feature, line_items.c.value)
                .where(line_items.c.company_year_id.in_(company_year_ids))
                .order_by(line_items.c.company_year_id.asc())
            ).mappings().all()

        row_id_to_year = {int(row["id"]): int(row["fiscal_year"]) for row in company_rows}
        row_id_to_financial_table = {
            int(row["id"]): str(row["financial_table"])
            for row in company_rows
            if row.get("financial_table") not in (None, "")
        }

        snapshots: dict[int, dict[str, Any]] = {}
        for row in company_rows:
            fiscal_year = int(row["fiscal_year"])
            snapshot = snapshots.setdefault(
                fiscal_year,
                {
                    "year": fiscal_year,
                    "report_date": fiscal_year,
                    "_source_company_year_ids": [],
                    "_source_financial_tables": set(),
                },
            )
            snapshot["_source_company_year_ids"].append(int(row["id"]))
            if row.get("financial_table") not in (None, ""):
                snapshot["_source_financial_tables"].add(str(row["financial_table"]))

        for line_item in line_item_rows:
            company_year_id = int(line_item["company_year_id"])
            fiscal_year = row_id_to_year[company_year_id]
            snapshot = snapshots[fiscal_year]
            feature = str(line_item["feature"])
            parsed_value = _coerce_float(line_item["value"])
            value = parsed_value if parsed_value is not None else line_item["value"]

            if snapshot.get(feature) is None:
                snapshot[feature] = value
            if company_year_id in row_id_to_financial_table:
                snapshot["_source_financial_tables"].add(row_id_to_financial_table[company_year_id])

        for fiscal_year, snapshot in list(snapshots.items()):
            normalized = self._finalize_snapshot(snapshot)
            snapshots[fiscal_year] = normalized

        return snapshots

    def _finalize_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """INTERNAL HELPER. Applies artifact-store normalization and fallback fields to a snapshot."""
        normalized = dict(snapshot)
        normalized["_source_company_year_ids"] = list(normalized.get("_source_company_year_ids", []))
        normalized["_source_financial_tables"] = sorted(normalized.get("_source_financial_tables", set()))

        assets = _first_known(normalized, *ASSET_ALIASES)
        if assets is not None and normalized.get("assets") is None:
            normalized["assets"] = assets

        equity = _first_known(normalized, *EQUITY_ALIASES)
        if equity is not None and normalized.get("equity") is None:
            normalized["equity"] = equity

        liabilities = _first_known(normalized, *LIABILITY_ALIASES)
        if liabilities is None:
            assets_value = _coerce_float(normalized.get("assets"))
            equity_value = _coerce_float(normalized.get("equity"))
            if assets_value is not None and equity_value is not None:
                liabilities = assets_value - equity_value
        if liabilities is None:
            current_liabilities = _coerce_float(normalized.get("CurrentLiabilities"))
            non_current_liabilities = _coerce_float(normalized.get("TotalNonCurrentLiabilitiesNetMinorityInterest"))
            if current_liabilities is not None or non_current_liabilities is not None:
                liabilities = (current_liabilities or 0.0) + (non_current_liabilities or 0.0)
        if liabilities is not None and normalized.get("liabilities") is None:
            normalized["liabilities"] = liabilities

        return normalized

    def _prepare_snapshot(
        self,
        *,
        snapshot: dict[str, Any],
        fiscal_year: int,
        source_row_ids: Optional[Sequence[int]] = None,
        source_financial_tables: Optional[Sequence[str]] = None,
    ) -> dict[str, Any]:
        """INTERNAL HELPER. Validates and normalizes notebook/test snapshots before persistence."""
        prepared = dict(snapshot)
        snapshot_year = prepared.get("year")
        if snapshot_year not in (None, "") and int(snapshot_year) != fiscal_year:
            raise ArtifactStoreError(
                f"Snapshot year {snapshot_year} does not match fiscal year {fiscal_year}."
            )

        prepared["year"] = fiscal_year
        prepared.setdefault("report_date", fiscal_year)
        prepared["_source_company_year_ids"] = [
            int(row_id)
            for row_id in (
                source_row_ids
                if source_row_ids is not None
                else prepared.get("_source_company_year_ids") or []
            )
            if row_id is not None
        ]
        prepared["_source_financial_tables"] = sorted(
            {
                str(name)
                for name in (
                    source_financial_tables
                    if source_financial_tables is not None
                    else prepared.get("_source_financial_tables")
                    or prepared.get("financial_tables")
                    or []
                )
                if name not in (None, "")
            }
        )
        return self._finalize_snapshot(prepared)

    def _build_artifact_row(
        self,
        *,
        match: CompanyYearMatch,
        normalized_snapshot: dict[str, Any],
        analysis: dict[str, Any],
    ) -> dict[str, Any]:
        """PERSISTENCE HELPER. Converts analysis output into the row shape stored in artifact tables."""
        metric_row = analysis["metric_row"]
        insight_row = analysis["insight_row"]
        payload = analysis["analysis_payload"]
        forward_stress = payload.get("rule_5_forward_stress_projection", {})
        source_row_ids = list(normalized_snapshot.get("_source_company_year_ids", match.source_row_ids) or match.source_row_ids)
        source_financial_tables = list(
            normalized_snapshot.get("_source_financial_tables", match.source_financial_tables) or match.source_financial_tables
        )
        source_statement_count = len(source_row_ids)
        if source_statement_count == 0:
            statement_row_count = _coerce_float(normalized_snapshot.get("statement_row_count"))
            if statement_row_count is not None:
                source_statement_count = int(statement_row_count)
            elif source_financial_tables:
                source_statement_count = len(source_financial_tables)

        return {
            "company_code": match.company_code,
            "company_name": match.company_name,
            "fiscal_year": match.fiscal_year,
            "source_financial_tables": source_financial_tables,
            "source_statement_count": source_statement_count,
            "assets": metric_row.get("assets"),
            "liabilities": metric_row.get("liabilities"),
            "equity": metric_row.get("equity"),
            "fragility_score": metric_row["fragility_score"],
            "confidence_score": metric_row["confidence_score"],
            "leverage": metric_row.get("leverage"),
            "current_ratio": metric_row.get("current_ratio"),
            "intangible_ratio": metric_row.get("intangible_ratio"),
            "short_term_debt": metric_row.get("short_term_debt"),
            "long_term_debt": metric_row.get("long_term_debt"),
            "total_debt": metric_row.get("total_debt"),
            "payables": metric_row.get("payables"),
            "deferred_items": metric_row.get("deferred_items"),
            "other_liabilities": metric_row.get("other_liabilities"),
            "data_coverage": metric_row.get("data_coverage"),
            "rule_config_version": metric_row.get("rule_config_version"),
            "projection_status_code": metric_row.get("projection_status_code"),
            "projection_status_label": metric_row.get("projection_status_label"),
            **build_artifact_rule_values(payload),
            "forward_stress_breakpoint_shock": _coerce_float(forward_stress.get("breakpoint_shock")),
            "summary": insight_row.get("summary"),
            "risk_level": insight_row.get("risk_level"),
            "risk_state": insight_row.get("risk_state"),
            "confidence_level": insight_row.get("confidence_level"),
            "reason_tags": insight_row.get("reason_tags"),
            "top_risk_drivers": insight_row.get("top_risk_drivers"),
            "explanation": None,
        }

    def _upsert_artifact_row(self, session: Session, *, country: str, row: dict[str, Any]) -> bool:
        """PERSISTENCE HELPER. Inserts or updates one artifact row in the database."""
        metadata = MetaData()
        schema = _schema_for_engine(self.engine)
        artifact_table = define_country_artifact_table(country=country, metadata=metadata, schema=schema)
        artifact_table.create(bind=session.bind, checkfirst=True)
        self._sync_artifact_table_schema(session, artifact_table=artifact_table)

        existing_id = session.execute(
            select(artifact_table.c.id).where(
                artifact_table.c.company_code == row["company_code"],
                artifact_table.c.fiscal_year == row["fiscal_year"],
            )
        ).scalar_one_or_none()

        if existing_id is None:
            session.execute(insert(artifact_table).values(**row))
            return True

        session.execute(
            update(artifact_table)
            .where(artifact_table.c.id == existing_id)
            .values(**row)
        )
        return False

    def _sync_artifact_table_schema(self, session: Session, *, artifact_table: Table) -> None:
        """PERSISTENCE HELPER. Adds new artifact columns and drops removed legacy ones on existing tables."""
        bind = session.bind
        if bind is None:
            return

        schema = artifact_table.schema
        existing_columns = {
            column["name"]
            for column in inspect(bind).get_columns(artifact_table.name, schema=schema)
        }
        qualified_table = _qualified_table_identifier(bind, table_name=artifact_table.name, schema=schema)

        for column in artifact_table.columns:
            if column.name in existing_columns:
                continue
            column_sql = str(CreateColumn(column).compile(dialect=bind.dialect)).strip()
            session.execute(text(f"ALTER TABLE {qualified_table} ADD COLUMN {column_sql}"))

        legacy_columns = {
            "source_company_year_ids",
            "rule_2_debt_score",
            "rule_2_debt_label",
            "rule_4_future_looking_score",
            "rule_4_future_looking_label",
            "rule_5_composite_score",
            "rule_5_composite_label",
        }
        existing_columns = {
            column["name"]
            for column in inspect(bind).get_columns(artifact_table.name, schema=schema)
        }
        for column_name in sorted(legacy_columns & existing_columns):
            session.execute(text(f"ALTER TABLE {qualified_table} DROP COLUMN {_quoted_identifier(bind, column_name)}"))

    def _build_result_payload(
        self,
        *,
        created: bool,
        match: CompanyYearMatch,
        artifact_row: dict[str, Any],
    ) -> dict[str, Any]:
        """PERSISTENCE HELPER. Builds the returned metadata payload after persistence."""
        schema = _schema_for_engine(self.engine)
        return {
            "created": created,
            "country": match.country,
            "artifactTable": qualified_table_name(
                table_name=artifact_table_name(match.country),
                schema=schema,
            ),
            "sourceCompanyYearsTable": qualified_table_name(
                table_name=source_company_year_table_name(match.country),
                schema=schema,
            ),
            "sourceLineItemsTable": qualified_table_name(
                table_name=source_line_items_table_name(match.country),
                schema=schema,
            ),
            "company": match.company_code,
            "companyName": match.company_name,
            "fiscalYear": match.fiscal_year,
            "artifact": dict(artifact_row),
        }
