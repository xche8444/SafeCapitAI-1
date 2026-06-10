"""P1 tests for financialRepository: upsert, line-item replace, and missing-status logic."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dataCollection.entities import Financial, FinancialStatement  # noqa: E402
from dataCollection.models import Base, MissingFinancialStatus, get_models_for_country  # noqa: E402
from dataCollection.repositories.financialRepository import FinancialRepository  # noqa: E402


def _build_statement(statement_type, items, year):
    return FinancialStatement(
        statement_type=statement_type,
        report_date=f"{year}-12-31",
        fiscal_year=year,
        items=items,
    )


def _build_financial(
    items,
    year=2024,
    code="AAPL",
    *,
    income_items=None,
    cashflow_items=None,
):
    return Financial(
        stock_code=code,
        stock_name="Apple",
        country="United States",
        fiscal_year=year,
        balance_sheet=_build_statement("balance_sheet", items, year),
        income_statement=(
            _build_statement("income_statement", income_items, year)
            if income_items is not None
            else None
        ),
        cashflow=(
            _build_statement("cashflow", cashflow_items, year)
            if cashflow_items is not None
            else None
        ),
    )


def _build_complete_financial(items, year=2024, code="AAPL"):
    return _build_financial(
        items,
        year=year,
        code=code,
        income_items={"revenue": float(year)},
        cashflow_items={"operating_cash_flow": float(year)},
    )


class FinancialRepositoryP1Tests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)
        self.session = Session()
        self.repo = FinancialRepository(self.session)
        self.CompanyYear, self.LineItem = get_models_for_country("United States")

    def test_save_batch_filings_inserts_head_and_line_items(self):
        f = _build_financial({"total_assets": 10.0, "cash": 2.0})
        saved = self.repo.save_batch_filings([f], batch_size=1)
        self.assertEqual(len(saved), 1)

        heads = self.session.query(self.CompanyYear).all()
        lines = self.session.query(self.LineItem).all()
        self.assertEqual(len(heads), 1)
        self.assertEqual(len(lines), 2)

    def test_save_batch_filings_upsert_replaces_line_items(self):
        first = _build_financial({"total_assets": 10.0, "cash": 2.0})
        second = _build_financial({"total_assets": 11.0}, year=2024, code="AAPL")

        self.repo.save_batch_filings([first], batch_size=10)
        self.repo.save_batch_filings([second], batch_size=10)

        heads = self.session.query(self.CompanyYear).all()
        lines = self.session.query(self.LineItem).all()
        self.assertEqual(len(heads), 1, "upsert should keep single head row")
        self.assertEqual(len(lines), 1, "old detail rows should be replaced")
        self.assertEqual(lines[0].feature, "total_assets")
        self.assertEqual(lines[0].value, 11.0)

    def test_get_fully_synced_stock_codes_returns_complete_coverage(self):
        self.repo.save_batch_filings(
            [
                _build_complete_financial({"a": 1.0}, year=2023, code="AAPL"),
                _build_complete_financial({"a": 2.0}, year=2024, code="AAPL"),
                _build_financial({"a": 3.0}, year=2024, code="MSFT"),
                _build_complete_financial({"a": 4.0}, year=2023, code="GOOG"),
            ],
            batch_size=10,
        )
        got = self.repo.get_fully_synced_stock_codes("United States", [2023, 2024])
        self.assertEqual(got, {"AAPL"})

    def test_get_fully_synced_stock_codes_requires_target_years(self):
        self.repo.save_batch_filings(
            [_build_complete_financial({"a": 1.0}, year=2024, code="AAPL")],
            batch_size=10,
        )

        self.assertEqual(self.repo.get_fully_synced_stock_codes("United States", []), set())

    def test_read_helpers_filter_and_return_line_items_with_null_values(self):
        self.repo.save_batch_filings(
            [
                _build_financial({"total_assets": 10.0, "cash": None}, year=2024, code="AAPL"),
                _build_financial({"total_assets": 20.0}, year=2023, code="AAPL"),
                _build_financial({"total_assets": 30.0}, year=2024, code="MSFT"),
            ],
            batch_size=10,
        )

        heads = self.repo.get_company_years("United States", stock_code="AAPL", fiscal_year=2024)
        self.assertEqual(len(heads), 1)

        line_items = self.repo.get_line_items("United States", heads[0].id)
        values_by_feature = {item.feature: item.value for item in line_items}
        self.assertEqual(values_by_feature, {"total_assets": 10.0, "cash": None})

    def test_upsert_and_clear_missing_status(self):
        rec = self.repo.upsert_missing_status(
            country="United States",
            fiscal_year=2024,
            stock_code="AAPL",
            balance_sheet_missing=True,
            income_statement_missing=False,
            cash_flow_missing=True,
            status="missing",
            error_category="partial_missing",
            retry_after_hours=2,
        )
        self.assertIsNotNone(rec.id)
        self.assertIsNotNone(rec.retry_after)

        rec2 = self.repo.upsert_missing_status(
            country="United States",
            fiscal_year=2024,
            stock_code="AAPL",
            balance_sheet_missing=False,
            income_statement_missing=False,
            cash_flow_missing=False,
            status="missing",
            error_category=None,
            retry_after_hours=None,
        )
        self.assertEqual(rec.id, rec2.id)
        self.assertFalse(rec2.balance_sheet_missing)
        self.assertIsNone(rec2.retry_after)

        self.repo.clear_missing_status("United States", 2024, "AAPL")
        remains = (
            self.session.query(MissingFinancialStatus)
            .filter(MissingFinancialStatus.country == "United States")
            .all()
        )
        self.assertEqual(remains, [])

    def test_get_skip_missing_stock_codes_is_record_only(self):
        self.repo.upsert_missing_status(
            country="United States",
            fiscal_year=2024,
            stock_code="AAPL",
            balance_sheet_missing=True,
            income_statement_missing=True,
            cash_flow_missing=True,
            status="missing",
        )

        self.assertEqual(self.repo.get_skip_missing_stock_codes("United States", 2024), set())


if __name__ == "__main__":
    unittest.main(verbosity=2)
