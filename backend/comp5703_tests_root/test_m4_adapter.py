from __future__ import annotations

import sys
import os
import unittest
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

# Ensure both the top-level app package and backend package are importable.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.m4_analysis import (
    build_history_point,
    build_m4_company_year_analysis,
    build_snapshot_payload,
)


BASELINE_SNAPSHOT = {
    "assets": 128.0,
    "liabilities": 87.5,
    "equity": 40.5,
    "cash": 15.2,
    "receivables": 15.2,
    "inventory": 20.0,
    "prepaid_assets": 2.5,
    "current_assets": 46.0,
    "current_liabilities": 59.0,
    "working_capital_used": -13.0,
    "current_marketable_securities": 0.0,
    "short_term_debt": 29.0,
    "long_term_debt": 36.4,
    "current_debt": 29.0,
    "total_debt": 65.4,
    "payables": 13.0,
    "deferred_items": 0.0,
    "other_liabilities": 5.2,
    "intangibles": 26.6,
    "ebit_runrate": 18.0,
    "interest_expense_runrate": 2.0,
    "operating_cash_flow_runrate": 21.0,
    "free_cash_flow_runrate": 14.0,
    "principal_repayments_runrate": 4.0,
    "net_debt_funding_runrate": 1.0,
    "change_in_working_capital_runrate": -4.0,
    "change_in_receivables_runrate": -1.5,
    "change_in_payables_runrate": -0.4,
    "restricted_cash": 1.0,
}

PREVIOUS_SNAPSHOT = {
    **BASELINE_SNAPSHOT,
    "year": 2025,
    "report_date": 2025,
    "assets": 124.0,
    "liabilities": 82.0,
    "cash": 18.0,
    "receivables": 14.0,
    "current_assets": 52.0,
    "current_liabilities": 55.0,
    "working_capital_used": -3.0,
    "prepaid_assets": 2.2,
    "current_debt": 24.0,
    "total_debt": 58.0,
    "short_term_debt": 24.0,
    "long_term_debt": 34.0,
    "ebit_runrate": 17.0,
    "interest_expense_runrate": 1.8,
    "operating_cash_flow_runrate": 22.0,
    "free_cash_flow_runrate": 13.0,
    "principal_repayments_runrate": 3.5,
    "net_debt_funding_runrate": 0.6,
    "change_in_working_capital_runrate": -2.5,
    "change_in_receivables_runrate": -1.0,
    "change_in_payables_runrate": -0.2,
    "restricted_cash": 0.8,
    "payables": 12.5,
    "intangibles": 24.0,
}

SPARSE_SNAPSHOT = {
    "assets": 100.0,
    "liabilities": 65.0,
    "cash": 12.0,
    "current_assets": 25.0,
    "current_liabilities": 31.0,
    "current_debt": 18.0,
    "total_debt": 40.0,
}


class M4AdapterTests(unittest.TestCase):
    def test_complete_engine_payload_preserves_downstream_adapter_contract(self) -> None:
        payload = build_m4_company_year_analysis(
            company_id="sample-co",
            year=2026,
            normalized_snapshot={**BASELINE_SNAPSHOT, "report_date": 2026},
            history=[PREVIOUS_SNAPSHOT],
        )

        metric_row = payload["metric_row"]
        insight_row = payload["insight_row"]
        analysis_payload = payload["analysis_payload"]
        snapshot_payload = build_snapshot_payload(metric_row)
        history_point = build_history_point(metric_row)

        self.assertEqual(metric_row["company_id"], "sample-co")
        self.assertEqual(metric_row["year"], 2026)
        self.assertEqual(insight_row["company_id"], "sample-co")
        self.assertEqual(insight_row["year"], 2026)
        self.assertIs(metric_row["analysis_payload"], analysis_payload)
        self.assertGreaterEqual(metric_row["fragility_score"], 0)
        self.assertLessEqual(metric_row["fragility_score"], 100)
        self.assertGreaterEqual(metric_row["confidence_score"], 0)
        self.assertLessEqual(metric_row["confidence_score"], 100)
        self.assertTrue(insight_row["risk_state"])
        self.assertIn(insight_row["risk_level"], {"stable", "watch", "elevated", "high"})
        self.assertEqual(insight_row["summary"], insight_row["ai_explanation"])
        self.assertEqual(analysis_payload["rule_4_composite"], analysis_payload["rule_5_composite"])
        self.assertIn("rule_1_liquidity", analysis_payload)
        self.assertIn("rule_2_debt", analysis_payload)
        self.assertIn("rule_3_refinancing", analysis_payload)
        self.assertIn("rule_5_forward_stress_projection", analysis_payload)
        self.assertIn("data_quality", analysis_payload)
        self.assertEqual(insight_row["data_quality"], analysis_payload["data_quality"])
        self.assertGreater(len(insight_row["top_risk_drivers"]), 0)
        self.assertLessEqual(len(insight_row["top_risk_drivers"]), 6)
        self.assertLessEqual(len(insight_row["reason_tags"]), 6)
        self.assertEqual(snapshot_payload["fragilityScore"], metric_row["fragility_score"])
        self.assertEqual(snapshot_payload["confidenceScore"], metric_row["confidence_score"])
        self.assertEqual(history_point["fragility"], metric_row["fragility_score"])
        self.assertEqual(history_point["confidence"], metric_row["confidence_score"])

    def test_sparse_payload_keeps_validation_and_missing_field_coverage(self) -> None:
        payload = build_m4_company_year_analysis(
            company_id="sparse-co",
            year=2026,
            normalized_snapshot=SPARSE_SNAPSHOT,
            history=[],
        )

        metric_row = payload["metric_row"]
        insight_row = payload["insight_row"]
        analysis_payload = payload["analysis_payload"]

        self.assertEqual(metric_row["company_id"], "sparse-co")
        self.assertGreater(metric_row["data_coverage"], 0)
        self.assertLess(metric_row["data_coverage"], 100)
        self.assertIn("receivables", metric_row["missing_fields"])
        self.assertIn("ebit_runrate", metric_row["missing_fields"])
        self.assertIsNotNone(analysis_payload["rule_1_liquidity"]["score"])
        self.assertIsNone(analysis_payload["rule_2_debt"]["score"])
        self.assertIn("missing", analysis_payload["data_quality"]["summary"])
        self.assertEqual(insight_row["company_id"], "sparse-co")
        self.assertEqual(insight_row["data_quality"], analysis_payload["data_quality"])
        self.assertTrue(insight_row["risk_state"])
        self.assertIsInstance(metric_row["fragility_score"], int)
        self.assertIsInstance(metric_row["confidence_score"], int)

    def test_numeric_string_snapshot_is_coerced_for_adapter_payloads(self) -> None:
        string_snapshot = {key: str(value) for key, value in BASELINE_SNAPSHOT.items()}
        string_history = {key: str(value) for key, value in PREVIOUS_SNAPSHOT.items()}
        string_history["year"] = 2025
        string_history["report_date"] = 2025

        payload = build_m4_company_year_analysis(
            company_id="string-co",
            year=2026,
            normalized_snapshot=string_snapshot,
            history=[string_history],
        )

        metric_row = payload["metric_row"]
        snapshot_payload = build_snapshot_payload(metric_row)
        history_point = build_history_point(metric_row)

        self.assertEqual(metric_row["company_id"], "string-co")
        self.assertEqual(metric_row["year"], 2026)
        self.assertEqual(metric_row["assets"], 128.0)
        self.assertEqual(metric_row["liabilities"], 87.5)
        self.assertEqual(metric_row["total_debt"], 65.4)
        self.assertAlmostEqual(metric_row["current_ratio"], 46.0 / 59.0, places=4)
        self.assertAlmostEqual(metric_row["leverage"], 87.5 / 128.0, places=4)
        self.assertEqual(snapshot_payload["totalDebt"], 65.4)
        self.assertEqual(history_point["assets"], 128.0)
        self.assertGreaterEqual(payload["analysis_payload"]["rule_5_composite"]["score"], 0.0)


if __name__ == "__main__":
    unittest.main()
