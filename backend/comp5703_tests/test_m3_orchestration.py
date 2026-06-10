from __future__ import annotations

import os
import pathlib
import sys
import unittest

from sqlalchemy import MetaData, create_engine, insert, select, update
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
    M4ArtifactStore,
    define_company_year_source_table,
    define_country_artifact_table,
    define_line_items_source_table,
)
from app.orchestration import M3Orchestrator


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


def build_test_orchestrator() -> tuple[M3Orchestrator, sessionmaker]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    store = M4ArtifactStore(db_client=M4DatabaseClient(session_factory=session_factory))
    return M3Orchestrator(artifact_store=store), session_factory


def seed_country_tables(
    session_factory: sessionmaker,
    *,
    country: str,
    company_code: str = "ABC",
    company_name: str = "ABC Manufacturing",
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
                    "fiscal_year": 2025,
                    "financial_table": "annual",
                },
                {
                    "id": 2,
                    "stock_code": company_code,
                    "stock_name": company_name,
                    "fiscal_year": 2024,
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


class M3OrchestrationTests(unittest.TestCase):
    def test_reconcile_country_artifacts_updates_existing_rows(self) -> None:
        orchestrator, session_factory = build_test_orchestrator()
        seed_country_tables(session_factory, country="australia")

        first = orchestrator.reconcile_country_artifacts("australia")
        self.assertEqual(first["status"], "completed")
        self.assertEqual(first["summary"]["created_count"], 2)

        metadata = MetaData()
        line_items = define_line_items_source_table(country="australia", metadata=metadata, schema=None)
        artifact_table = define_country_artifact_table(country="australia", metadata=metadata, schema=None)
        with session_factory.begin() as session:
            session.execute(
                update(line_items)
                .where(line_items.c.company_year_id == 1, line_items.c.feature == "TotalAssets")
                .values(value=150.0)
            )

        second = orchestrator.reconcile_country_artifacts("australia")
        self.assertEqual(second["status"], "completed")
        self.assertEqual(second["summary"]["source_company_years"], 2)
        self.assertEqual(second["summary"]["updated_count"], 2)
        self.assertEqual(second["summary"]["failed_count"], 0)

        with session_factory() as session:
            stored = session.execute(
                select(artifact_table.c.company_code, artifact_table.c.fiscal_year, artifact_table.c.assets)
                .order_by(artifact_table.c.fiscal_year.asc())
            ).all()

        self.assertEqual(stored, [("ABC", 2024, 124.0), ("ABC", 2025, 150.0)])

    def test_reconcile_country_artifacts_can_filter_to_selected_year(self) -> None:
        orchestrator, session_factory = build_test_orchestrator()
        seed_country_tables(session_factory, country="australia")

        first = orchestrator.reconcile_country_artifacts("australia")
        self.assertEqual(first["status"], "completed")
        self.assertEqual(first["summary"]["created_count"], 2)

        metadata = MetaData()
        line_items = define_line_items_source_table(country="australia", metadata=metadata, schema=None)
        artifact_table = define_country_artifact_table(country="australia", metadata=metadata, schema=None)
        with session_factory.begin() as session:
            session.execute(
                update(line_items)
                .where(line_items.c.company_year_id == 1, line_items.c.feature == "TotalAssets")
                .values(value=150.0)
            )
            session.execute(
                update(line_items)
                .where(line_items.c.company_year_id == 2, line_items.c.feature == "TotalAssets")
                .values(value=999.0)
            )

        second = orchestrator.reconcile_country_artifacts("australia", fiscal_years=[2025])
        self.assertEqual(second["status"], "completed")
        self.assertEqual(second["summary"]["source_company_years"], 1)
        self.assertEqual(second["summary"]["updated_count"], 1)
        self.assertEqual(second["summary"]["failed_count"], 0)

        with session_factory() as session:
            stored = session.execute(
                select(artifact_table.c.company_code, artifact_table.c.fiscal_year, artifact_table.c.assets)
                .order_by(artifact_table.c.fiscal_year.asc())
            ).all()

        self.assertEqual(stored, [("ABC", 2024, 124.0), ("ABC", 2025, 150.0)])


if __name__ == "__main__":
    unittest.main()
