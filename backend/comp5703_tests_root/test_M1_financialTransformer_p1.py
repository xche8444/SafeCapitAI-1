"""P1 tests for financialTransformer: validation, filtering, and mapping prep."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dataCollection.entities import Financial, FinancialStatement  # noqa: E402
from dataCollection.services.financialTransformer import (  # noqa: E402
    FinancialTransformer,
    FinancialTransformerService,
)


class FinancialTransformerP1Tests(unittest.TestCase):
    def test_validate_statement_checks_required_fields(self):
        valid = FinancialStatement(
            statement_type="balance_sheet",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"total_assets": 1.0},
        )
        invalid_empty_items = FinancialStatement(
            statement_type="balance_sheet",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={},
        )
        self.assertTrue(FinancialTransformer.validate_statement(valid))
        self.assertFalse(FinancialTransformer.validate_statement(invalid_empty_items))

    def test_fill_missing_values_removes_none_entries(self):
        items = {"a": 1.0, "b": None, "c": 0.0}
        cleaned = FinancialTransformer.fill_missing_values(items)
        self.assertEqual(cleaned, {"a": 1.0, "c": 0.0})

    def test_transform_financials_filters_invalid_records(self):
        svc = FinancialTransformerService()
        valid = Financial(
            stock_code="AAPL",
            stock_name="Apple",
            country="United States",
            fiscal_year=2024,
            balance_sheet=FinancialStatement(
                statement_type="balance_sheet",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"total_assets": 1.0},
            ),
        )
        invalid_no_code = Financial(
            stock_code="",
            stock_name="NoCode",
            country="United States",
            fiscal_year=2024,
            balance_sheet=FinancialStatement(
                statement_type="balance_sheet",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"total_assets": 1.0},
            ),
        )
        invalid_year = Financial(
            stock_code="BAD",
            stock_name="BadYear",
            country="United States",
            fiscal_year=0,
            balance_sheet=FinancialStatement(
                statement_type="balance_sheet",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"total_assets": 1.0},
            ),
        )

        out = svc.transform_financials([valid, invalid_no_code, invalid_year])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].stock_code, "AAPL")

    def test_prepare_for_mapping_serializes_statements(self):
        svc = FinancialTransformerService()
        fin = Financial(
            stock_code="AAPL",
            stock_name="Apple",
            country="United States",
            fiscal_year=2024,
            income_statement=FinancialStatement(
                statement_type="income_statement",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"revenue": 100.0},
            ),
        )
        payload = svc.prepare_for_mapping(fin)
        self.assertEqual(payload["stock_code"], "AAPL")
        self.assertIsNotNone(payload["income_statement"])
        self.assertEqual(payload["income_statement"]["items"]["revenue"], 100.0)
        self.assertIsNone(payload["balance_sheet"])
        self.assertIsNone(payload["cashflow"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
