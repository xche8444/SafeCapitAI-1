"""Small remaining branch tests for top-level dataCollection helpers."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import dataCollection  # noqa: E402
from dataCollection.entities import Company, Financial, FinancialStatement  # noqa: E402
from dataCollection.models import get_models_for_country  # noqa: E402
from dataCollection.services.financialTransformer import (  # noqa: E402
    FinancialTransformer,
    FinancialTransformerService,
)
from dataCollection.utils.helpers import SyncProgress  # noqa: E402


class ModelHelperTransformerRemainingTests(unittest.TestCase):
    def test_package_lazy_exports_data_collection_service(self):
        sentinel = type("SentinelDataCollectionService", (), {})
        fake_module = types.ModuleType("dataCollection.dataCollectionService")
        fake_module.DataCollectionService = sentinel
        previous = sys.modules.get("dataCollection.dataCollectionService")
        sys.modules["dataCollection.dataCollectionService"] = fake_module
        self.addCleanup(
            lambda: (
                sys.modules.pop("dataCollection.dataCollectionService", None)
                if previous is None
                else sys.modules.__setitem__("dataCollection.dataCollectionService", previous)
            )
        )

        self.assertIs(dataCollection.DataCollectionService, sentinel)

    def test_company_and_financial_to_dict_include_nested_statements(self):
        company = Company(
            symbol="AAPL",
            company_name="Apple Inc.",
            country="United States",
            region_code="us",
            exchange="NMS",
            quote_type="EQUITY",
            currency="USD",
            market="us_market",
        )
        statement = FinancialStatement(
            statement_type="balance_sheet",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"cash": 10.0},
        )
        financial = Financial(
            stock_code="AAPL",
            stock_name="Apple Inc.",
            country="United States",
            fiscal_year=2024,
            balance_sheet=statement,
        )

        self.assertEqual(company.to_dict()["symbol"], "AAPL")
        self.assertEqual(financial.to_dict()["balance_sheet"]["items"], {"cash": 10.0})

    def test_get_models_for_country_rejects_unknown_country(self):
        with self.assertRaises(ValueError) as ctx:
            get_models_for_country("Atlantis")

        self.assertIn("Country 'Atlantis' not supported", str(ctx.exception))

    def test_sync_progress_end_without_start_logs_generic_completion(self):
        progress = SyncProgress()

        with patch("dataCollection.utils.helpers.logger.info") as info_mock:
            progress.end()

        info_mock.assert_called_once_with("Data sync completed")

    def test_financial_transformer_validation_rejects_missing_inputs(self):
        self.assertFalse(FinancialTransformer.validate_statement(None))
        self.assertFalse(
            FinancialTransformer.validate_statement(
                FinancialStatement(
                    statement_type="",
                    report_date="2024-12-31",
                    fiscal_year=2024,
                    items={"cash": 1.0},
                )
            )
        )

        service = FinancialTransformerService()
        empty_financial = Financial(
            stock_code="AAPL",
            stock_name="Apple Inc.",
            country="United States",
            fiscal_year=2024,
        )

        self.assertEqual(service.transform_financials([empty_financial]), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
