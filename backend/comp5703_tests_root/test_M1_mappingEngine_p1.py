"""P1 tests for mappingEngine: rule loading, formula application, and batch stats."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dataCollection.entities import Financial, FinancialStatement  # noqa: E402
from dataCollection.services.mappingEngine import MappingEngine  # noqa: E402


def _make_temp_rules() -> str:
    rules = {
        "income_statement": {
            "rule_list": [
                {
                    "target": "gross_profit",
                    "options": [
                        {
                            "dependencies": ["revenue", "cost_of_revenue"],
                            "python_expr": "c['revenue'] - c['cost_of_revenue']",
                        }
                    ],
                }
            ]
        },
        "cash_flow": {"rule_list": []},
        "balance_sheet": {"rule_list": []},
    }
    f = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8")
    with f:
        json.dump(rules, f)
    return f.name


class MappingEngineP1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules_path = _make_temp_rules()

    def setUp(self):
        self.engine = MappingEngine(self.rules_path)

    def test_get_statement_rules_maps_cashflow_to_cash_flow(self):
        rules = self.engine.get_statement_rules("cashflow")
        self.assertIn("rule_list", rules)

    def test_apply_formulas_computes_missing_target(self):
        stmt = FinancialStatement(
            statement_type="income_statement",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"revenue": 100.0, "cost_of_revenue": 60.0},
        )
        updated, applied = self.engine.apply_formulas(stmt)
        self.assertEqual(updated.items["gross_profit"], 40.0)
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["target"], "gross_profit")

    def test_apply_formulas_skips_existing_target(self):
        stmt = FinancialStatement(
            statement_type="income_statement",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"revenue": 100.0, "cost_of_revenue": 60.0, "gross_profit": 55.0},
        )
        updated, applied = self.engine.apply_formulas(stmt)
        self.assertEqual(updated.items["gross_profit"], 55.0)
        self.assertEqual(applied, [])

    def test_eval_formula_rejects_non_numeric_or_invalid(self):
        self.assertIsNone(MappingEngine._eval_formula("'bad'", {"a": 1.0}))
        self.assertIsNone(MappingEngine._eval_formula("c['missing'] + 1", {"a": 1.0}))

    def test_apply_all_to_batch_accumulates_stats(self):
        f1 = Financial(
            stock_code="AAPL",
            stock_name="Apple",
            country="United States",
            fiscal_year=2024,
            income_statement=FinancialStatement(
                statement_type="income_statement",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"revenue": 120.0, "cost_of_revenue": 20.0},
            ),
        )
        f2 = Financial(
            stock_code="MSFT",
            stock_name="Microsoft",
            country="United States",
            fiscal_year=2024,
            income_statement=FinancialStatement(
                statement_type="income_statement",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"revenue": 10.0, "cost_of_revenue": 3.0},
            ),
        )

        out, stats = self.engine.apply_all_to_batch([f1, f2])
        self.assertEqual(len(out), 2)
        self.assertEqual(stats["total_processed"], 2)
        self.assertEqual(stats["statements_processed"], 2)
        self.assertEqual(stats["total_formulas_applied"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
