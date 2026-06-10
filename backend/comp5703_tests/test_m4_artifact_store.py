from __future__ import annotations

import os
import pathlib
import sys
import unittest
from unittest.mock import patch

from sqlalchemy import Column, Float, Integer, JSON, MetaData, String, Table, Text, create_engine, inspect, insert, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
for path in (PROJECT_ROOT, BACKEND_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

from app.db.db_client import M4DatabaseClient
from app.m4_analysis.artifact_store import (
    AmbiguousCompanyMatchError,
    M4ArtifactStore,
    artifact_table_name,
    artifact_category_score_column_name,
    artifact_rule_score_column_name,
    current_artifact_rule_ids,
    discover_artifact_countries,
    discover_source_countries,
    define_company_year_source_table,
    define_country_artifact_table,
    define_line_items_source_table,
)
from app.main import app
from app.repositories import db_repository as repository

CURRENT_FEATURES = {
    "TotalAssets": 128.0,
    "TotalLiabilitiesNetMinorityInterest": 87.5,
    "StockholdersEquity": 40.5,
    "CashAndCashEquivalents": 15.2,
    "CurrentAssets": 46.0,
    "CurrentLiabilities": 59.0,
    "CurrentDebt": 29.0,
    "LongTermDebt": 36.4,
    "TotalDebt": 65.4,
    "AccountsReceivable": 15.2,
    "Inventory": 20.0,
    "EBIT": 18.0,
    "InterestExpense": 2.0,
    "OperatingCashFlow": 21.0,
    "FreeCashFlow": 14.0,
    "RepaymentOfDebt": 4.0,
    "NetLongTermDebtIssuance": 1.0,
    "ChangeInWorkingCapital": -4.0,
    "ChangeInReceivables": -1.5,
    "ChangeInPayable": -0.4,
    "Payables": 13.0,
    "other_liabilities": 5.2,
    "intangibles": 26.6,
}

PREVIOUS_FEATURES = {
    "TotalAssets": 124.0,
    "TotalLiabilitiesNetMinorityInterest": 82.0,
    "StockholdersEquity": 42.0,
    "CashAndCashEquivalents": 18.0,
    "CurrentAssets": 52.0,
    "CurrentLiabilities": 55.0,
    "CurrentDebt": 24.0,
    "LongTermDebt": 34.0,
    "TotalDebt": 58.0,
    "AccountsReceivable": 14.0,
    "Inventory": 19.0,
    "EBIT": 17.0,
    "InterestExpense": 1.8,
    "OperatingCashFlow": 22.0,
    "FreeCashFlow": 13.0,
    "RepaymentOfDebt": 3.5,
    "NetLongTermDebtIssuance": 0.6,
    "ChangeInWorkingCapital": -2.5,
    "ChangeInReceivables": -1.0,
    "ChangeInPayable": -0.2,
    "Payables": 12.5,
    "other_liabilities": 4.8,
    "intangibles": 24.0,
}


def build_test_store() -> tuple[M4ArtifactStore, sessionmaker]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    db_client = M4DatabaseClient(session_factory=session_factory)
    return M4ArtifactStore(db_client=db_client), session_factory


def seed_country_tables(
    session_factory: sessionmaker,
    *,
    country: str,
    company_code: str = "ABC",
    company_name: str = "ABC Manufacturing",
    current_year: int = 2025,
    previous_year: int = 2024,
) -> None:
    metadata = MetaData()
    company_years = define_company_year_source_table(country=country, metadata=metadata, schema=None)
    line_items = define_line_items_source_table(country=country, metadata=metadata, schema=None)
    metadata.create_all(bind=session_factory.kw["bind"])

    with session_factory.begin() as session:
        session.execute(
            insert(company_years),
            [
                {
                    "id": 1,
                    "stock_code": company_code,
                    "stock_name": company_name,
                    "fiscal_year": current_year,
                    "financial_table": "annual",
                },
                {
                    "id": 2,
                    "stock_code": company_code,
                    "stock_name": company_name,
                    "fiscal_year": previous_year,
                    "financial_table": "annual",
                },
            ],
        )
        session.execute(
            insert(line_items),
            [
                {"company_year_id": 1, "feature": feature, "value": value}
                for feature, value in CURRENT_FEATURES.items()
            ]
            + [
                {"company_year_id": 2, "feature": feature, "value": value}
                for feature, value in PREVIOUS_FEATURES.items()
            ],
        )


class M4ArtifactStoreTests(unittest.TestCase):
    def test_discover_countries_and_persist_dynamic_country(self) -> None:
        store, session_factory = build_test_store()
        seed_country_tables(session_factory, country="japan")

        self.assertEqual(discover_source_countries(store.engine), ["japan"])

        result = store.persist_artifact(company="ABC", fiscal_year=2025)

        self.assertTrue(result["created"])
        self.assertEqual(result["country"], "japan")
        self.assertEqual(result["artifactTable"], "japan_artifact")
        self.assertEqual(discover_artifact_countries(store.engine), ["japan"])

    def test_persist_artifact_from_snapshot_creates_country_specific_row(self) -> None:
        store, session_factory = build_test_store()

        result = store.persist_artifact_from_snapshot(
            company="ABC",
            company_name="ABC Manufacturing",
            fiscal_year=2025,
            country="australia",
            normalized_snapshot={
                "year": 2025,
                "country": "australia",
                "statement_row_count": 3,
                "financial_tables": ["Balance Sheet", "Cash Flow", "income_statement"],
                **CURRENT_FEATURES,
            },
            history=[
                {
                    "year": 2024,
                    "country": "australia",
                    "statement_row_count": 3,
                    "financial_tables": ["Balance Sheet", "Cash Flow", "income_statement"],
                    **PREVIOUS_FEATURES,
                }
            ],
        )

        self.assertTrue(result["created"])
        self.assertEqual(result["country"], "australia")
        self.assertEqual(result["artifactTable"], "australia_artifact")
        self.assertEqual(result["artifact"]["company_code"], "ABC")
        self.assertEqual(result["artifact"]["fiscal_year"], 2025)
        self.assertEqual(result["artifact"]["source_statement_count"], 3)
        self.assertNotIn("source_company_year_ids", result["artifact"])
        self.assertEqual(
            result["artifact"]["source_financial_tables"],
            ["Balance Sheet", "Cash Flow", "income_statement"],
        )
        self.assertIn(artifact_category_score_column_name("liquidity"), result["artifact"])
        self.assertIn(artifact_rule_score_column_name("rule_10_debt_cashflow_burden"), result["artifact"])
        self.assertIn("composite_score", result["artifact"])

        metadata = MetaData()
        artifact_table = define_country_artifact_table(country="australia", metadata=metadata, schema=None)
        with session_factory() as session:
            stored = session.execute(select(artifact_table)).mappings().all()

        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["company_code"], "ABC")
        self.assertEqual(stored[0]["source_statement_count"], 3)
        self.assertNotIn("source_company_year_ids", stored[0])
        self.assertTrue(all(artifact_rule_score_column_name(rule_id) in stored[0] for rule_id in current_artifact_rule_ids()))

    def test_persist_artifact_creates_country_specific_row(self) -> None:
        store, session_factory = build_test_store()
        seed_country_tables(session_factory, country="australia")

        result = store.persist_artifact(company="ABC", fiscal_year=2025, country="australia")

        self.assertTrue(result["created"])
        self.assertEqual(result["country"], "australia")
        self.assertEqual(result["artifactTable"], "australia_artifact")
        self.assertEqual(result["sourceCompanyYearsTable"], "australia_company_years")
        self.assertEqual(result["sourceLineItemsTable"], "australia_line_items")
        self.assertEqual(result["artifact"]["company_code"], "ABC")
        self.assertEqual(result["artifact"]["fiscal_year"], 2025)
        self.assertIsNone(result["artifact"]["explanation"])
        self.assertIn("summary", result["artifact"])

        metadata = MetaData()
        artifact_table = define_country_artifact_table(country="australia", metadata=metadata, schema=None)
        with session_factory() as session:
            stored = session.execute(select(artifact_table)).mappings().all()

        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["company_code"], "ABC")
        self.assertIsNone(stored[0]["explanation"])
        self.assertNotIn("source_company_year_ids", stored[0])
        self.assertIn(artifact_rule_score_column_name("rule_1_liquidity"), stored[0])
        self.assertIn(artifact_rule_score_column_name("rule_14_refinancing_rollover_dependence"), stored[0])
        self.assertIn("composite_score", stored[0])

    def test_persist_artifact_updates_existing_row(self) -> None:
        store, session_factory = build_test_store()
        seed_country_tables(session_factory, country="australia")

        first_result = store.persist_artifact(company="ABC", fiscal_year=2025, country="australia")
        self.assertTrue(first_result["created"])

        metadata = MetaData()
        line_items = define_line_items_source_table(country="australia", metadata=metadata, schema=None)
        artifact_table = define_country_artifact_table(country="australia", metadata=metadata, schema=None)
        with session_factory.begin() as session:
            session.execute(
                update(line_items)
                .where(line_items.c.company_year_id == 1, line_items.c.feature == "TotalAssets")
                .values(value=150.0)
            )

        second_result = store.persist_artifact(company="ABC", fiscal_year=2025, country="australia")
        self.assertFalse(second_result["created"])

        with session_factory() as session:
            stored_rows = session.execute(select(artifact_table)).mappings().all()

        self.assertEqual(len(stored_rows), 1)
        self.assertEqual(stored_rows[0]["assets"], 150.0)

    def test_persist_artifact_migrates_legacy_artifact_schema(self) -> None:
        store, session_factory = build_test_store()
        seed_country_tables(session_factory, country="australia")

        legacy_metadata = MetaData()
        legacy_artifact = Table(
            artifact_table_name("australia"),
            legacy_metadata,
            Column("id", Integer, primary_key=True, autoincrement=True),
            Column("company_code", String(64), nullable=False),
            Column("company_name", String(255), nullable=False),
            Column("fiscal_year", Integer, nullable=False),
            Column("source_company_year_ids", JSON, nullable=False),
            Column("source_financial_tables", JSON, nullable=False),
            Column("source_statement_count", Integer, nullable=False),
            Column("assets", Float),
            Column("liabilities", Float),
            Column("equity", Float),
            Column("fragility_score", Integer, nullable=False),
            Column("confidence_score", Integer, nullable=False),
            Column("rule_config_version", String(128)),
            Column("rule_1_liquidity_score", Float),
            Column("rule_1_liquidity_label", String(64)),
            Column("rule_2_debt_score", Float),
            Column("rule_2_debt_label", String(64)),
            Column("rule_3_refinancing_score", Float),
            Column("rule_3_refinancing_label", String(64)),
            Column("rule_4_future_looking_score", Float),
            Column("rule_4_future_looking_label", String(64)),
            Column("rule_5_composite_score", Float),
            Column("rule_5_composite_label", String(64)),
            Column("forward_stress_breakpoint_shock", Float),
            Column("summary", Text),
            Column("risk_level", String(32)),
            Column("risk_state", String(32)),
            Column("confidence_level", String(32)),
            Column("reason_tags", JSON),
            Column("top_risk_drivers", JSON),
            Column("explanation", Text),
        )
        legacy_metadata.create_all(bind=session_factory.kw["bind"])

        result = store.persist_artifact(company="ABC", fiscal_year=2025, country="australia")

        self.assertTrue(result["created"])

        columns = {
            column["name"]
            for column in inspect(session_factory.kw["bind"]).get_columns(artifact_table_name("australia"))
        }
        self.assertNotIn("source_company_year_ids", columns)
        self.assertNotIn("rule_2_debt_score", columns)
        self.assertNotIn("rule_5_composite_score", columns)
        self.assertIn(artifact_category_score_column_name("liquidity"), columns)
        self.assertIn(artifact_rule_score_column_name("rule_10_debt_cashflow_burden"), columns)
        self.assertIn("composite_score", columns)

    def test_persist_artifact_requires_country_when_match_is_ambiguous(self) -> None:
        store, session_factory = build_test_store()
        seed_country_tables(session_factory, country="australia")
        seed_country_tables(session_factory, country="canada")

        with self.assertRaises(AmbiguousCompanyMatchError):
            store.persist_artifact(company="ABC", fiscal_year=2025)


class ScoringTrendRepositoryTests(unittest.TestCase):
    def test_company_scoring_trends_reads_recent_persisted_artifact_scores(self) -> None:
        store, session_factory = build_test_store()
        seed_country_tables(session_factory, country="australia")
        store.persist_artifact(company="ABC", fiscal_year=2024, country="australia")
        store.persist_artifact(company="ABC", fiscal_year=2025, country="australia")

        repository._artifact_countries.cache_clear()
        repository._artifact_table.cache_clear()
        with patch.object(repository, "engine", store.engine), patch.object(repository, "SessionLocal", session_factory):
            repository._artifact_countries.cache_clear()
            repository._artifact_table.cache_clear()
            trends = repository.get_company_scoring_trends(company_id="australia:ABC")
        repository._artifact_countries.cache_clear()
        repository._artifact_table.cache_clear()

        self.assertEqual(trends["companyId"], "australia:ABC")
        self.assertEqual(trends["asOf"], "2025")
        self.assertIn("categories", trends)
        self.assertTrue(trends["categories"])
        liquidity = next(category for category in trends["categories"] if category["id"] == "liquidity")
        self.assertEqual([point["period"] for point in liquidity["history"]], ["2024", "2025"])
        self.assertLessEqual(len(liquidity["history"]), 5)
        self.assertTrue(liquidity["rules"])
        self.assertTrue(all(rule["history"] for rule in liquidity["rules"]))


# class M4ArtifactRouteTests(unittest.TestCase):
#     def test_create_artifact_route_returns_payload(self) -> None:
#         from fastapi.testclient import TestClient
#
#         fake_result = {
#             "created": True,
#             "country": "australia",
#             "artifactTable": "public.australia_artifact",
#             "sourceCompanyYearsTable": "public.australia_company_years",
#             "sourceLineItemsTable": "public.australia_line_items",
#             "company": "ABC",
#             "companyName": "ABC Manufacturing",
#             "fiscalYear": 2025,
#             "artifact": {
#                 "company_code": "ABC",
#                 "fiscal_year": 2025,
#                 "fragility_score": 62,
#                 "explanation": None,
#             },
#         }
#
#         with patch("app.api.routes.persist_m4_artifact", return_value=fake_result) as mocked:
#             client = TestClient(app)
#             response = client.post("/api/m4/artifacts", json={"company": "ABC", "fiscalYear": 2025})
#
#         self.assertEqual(response.status_code, 200)
#         body = response.json()
#         self.assertTrue(body["meta"]["created"])
#         self.assertEqual(body["data"]["artifactTable"], "public.australia_artifact")
#         self.assertEqual(body["data"]["artifact"]["company_code"], "ABC")
#         mocked.assert_called_once_with(company="ABC", fiscal_year=2025, country=None)


if __name__ == "__main__":
    unittest.main()
