"""P0 tests for itemNormalizer naming normalization and override behavior."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dataCollection.entities import Financial, FinancialStatement  # noqa: E402
from dataCollection.services.itemNormalizer import ItemNormalizer  # noqa: E402


class ItemNormalizerP0Tests(unittest.TestCase):

    def test_canonicalize_exact_override(self):
        got = ItemNormalizer.canonicalize_item_name(
            "CashFlowsfromusedinOperatingActivitiesDirect"
        )
        self.assertEqual(
            got,
            "cash_flows_from_used_in_operating_activities_direct",
        )

    def test_canonicalize_with_token_fix_and_camel_to_snake(self):
        got = ItemNormalizer.canonicalize_item_name("ReceiptsfromCustomersNet")
        self.assertEqual(got, "receipts_from_customers_net")

    def test_canonicalize_none_and_nan(self):
        self.assertIsNone(ItemNormalizer.canonicalize_item_name(None))
        self.assertIsNone(ItemNormalizer.canonicalize_item_name(float("nan")))

    def test_normalize_statement_deduplicates_on_same_canonical_name(self):
        normalizer = ItemNormalizer()
        statement = FinancialStatement(
            statement_type="income_statement",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={
                "NetIncome": 100.0,
                "Net_Income": 999.0,
                "Revenue": 50.0,
            },
        )

        normalized = normalizer.normalize_statement(statement)

        self.assertEqual(normalized.items["net_income"], 100.0)
        self.assertEqual(normalized.items["revenue"], 50.0)
        self.assertEqual(len(normalized.items), 2)

    def test_normalize_all_updates_all_statement_types(self):
        normalizer = ItemNormalizer()

        financial = Financial(
            stock_code="AAPL",
            stock_name="Apple",
            country="United States",
            fiscal_year=2024,
            balance_sheet=FinancialStatement(
                statement_type="balance_sheet",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"TotalAssets": 10.0},
            ),
            income_statement=FinancialStatement(
                statement_type="income_statement",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"NetIncome": 5.0},
            ),
            cashflow=FinancialStatement(
                statement_type="cashflow",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"ReceiptsfromCustomers": 3.0},
            ),
        )

        normalized_list = normalizer.normalize_all([financial])
        got = normalized_list[0]

        self.assertIn("total_assets", got.balance_sheet.items)
        self.assertIn("net_income", got.income_statement.items)
        self.assertIn("receipts_from_customers", got.cashflow.items)


if __name__ == "__main__":
    unittest.main(verbosity=2)
