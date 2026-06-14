from __future__ import annotations

import pathlib
import sys
import unittest

# Ensure tests work when invoked from either repo root or backend/ working dir.
PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
import os

from backend.app.m4_analysis import (
    build_company_list_item,
    build_history_point,
    build_kpi_summary,
    build_m4_company_year_analysis,
    build_market_summary,
    build_reason_tags,
    build_snapshot_payload,
    build_top_risk_drivers,
    classify_asset_bucket,
    evaluate_snapshot,
    filter_company_analysis_rows,
    find_stress_breakpoint,
    fragility_label,
    get_rule_config_version,
    build_data_quality_summary,
    reset_rule_config_cache,
)
from backend.app.m4_analysis.analysis import risk_higher_better, risk_lower_better
from backend.app.services import fragility_backbone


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

STRONGER_SNAPSHOT = {
    "assets": 210.0,
    "liabilities": 72.0,
    "equity": 138.0,
    "cash": 58.0,
    "receivables": 24.0,
    "inventory": 10.0,
    "prepaid_assets": 2.0,
    "current_assets": 112.0,
    "current_liabilities": 38.0,
    "working_capital_used": 74.0,
    "current_marketable_securities": 12.0,
    "short_term_debt": 4.0,
    "long_term_debt": 22.0,
    "current_debt": 4.0,
    "total_debt": 26.0,
    "net_debt": -32.0,
    "payables": 9.0,
    "ebit_runrate": 42.0,
    "interest_expense_runrate": 1.0,
    "operating_cash_flow_runrate": 44.0,
    "free_cash_flow_runrate": 28.0,
    "principal_repayments_runrate": 4.0,
    "net_debt_funding_runrate": 0.0,
    "change_in_working_capital_runrate": -1.0,
    "change_in_receivables_runrate": -0.4,
    "change_in_payables_runrate": -0.1,
    "restricted_cash": 1.0,
    "year": 2026,
    "report_date": 2026,
}

FRAGILE_SNAPSHOT = {
    "assets": 150.0,
    "liabilities": 118.0,
    "equity": 32.0,
    "cash": 8.0,
    "receivables": 18.0,
    "inventory": 34.0,
    "prepaid_assets": 4.0,
    "current_assets": 54.0,
    "current_liabilities": 72.0,
    "working_capital_used": -18.0,
    "current_marketable_securities": 0.0,
    "short_term_debt": 36.0,
    "long_term_debt": 56.0,
    "current_debt": 36.0,
    "total_debt": 92.0,
    "net_debt": 84.0,
    "payables": 14.0,
    "ebit_runrate": 6.0,
    "interest_expense_runrate": 4.0,
    "operating_cash_flow_runrate": 5.0,
    "free_cash_flow_runrate": -10.0,
    "principal_repayments_runrate": 12.0,
    "net_debt_funding_runrate": 8.0,
    "change_in_working_capital_runrate": -12.0,
    "change_in_receivables_runrate": -6.0,
    "change_in_payables_runrate": -2.0,
    "restricted_cash": 3.0,
    "year": 2026,
    "report_date": 2026,
}


class M4AnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_backup = {key: os.environ.get(key) for key in ("M4_RULE_CONFIG_JSON", "M4_RULE_CONFIG_PATH", "M4_RULE_CONFIG_VERSION")}
        reset_rule_config_cache()

    def tearDown(self) -> None:
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        reset_rule_config_cache()

    def test_evaluate_snapshot_returns_all_four_rules(self) -> None:
        snapshot = {**BASELINE_SNAPSHOT, "year": 2026, "report_date": 2026}
        result = evaluate_snapshot(snapshot, prev=PREVIOUS_SNAPSHOT)

        self.assertEqual(result["report_date"], 2026)
        self.assertIn("rule_1_liquidity", result)
        self.assertIn("rule_2_debt", result)
        self.assertIn("rule_3_refinancing", result)
        self.assertNotIn("rule_4_future_looking", result)
        self.assertIn("rule_5_composite", result)
        self.assertIsNotNone(result["rule_1_liquidity"]["score"])
        self.assertIsNotNone(result["rule_2_debt"]["score"])
        self.assertIsNotNone(result["rule_3_refinancing"]["score"])
        self.assertIn(result["rule_5_composite"]["label"], {"low", "guarded", "elevated", "high"})
        self.assertEqual(result["rule_1_liquidity"]["rules"][0]["rule_id"], "rule_1_liquidity")
        self.assertEqual(result["rule_2_debt"]["rules"][0]["rule_id"], "rule_2_debt_service")
        self.assertEqual(result["rule_3_refinancing"]["rules"][0]["rule_id"], "rule_3_refinancing")
        self.assertIn("rule_9_debt_balance_sheet_leverage", {rule["rule_id"] for rule in result["rule_2_debt"]["rules"]})
        self.assertEqual(result["rule_2_debt_service"], result["rule_2_debt"])
        self.assertEqual(result["rule_4_composite"], result["rule_5_composite"])

    def test_risk_helpers_map_to_fragility_scores(self) -> None:
        self.assertEqual(risk_higher_better(2.0, 2.0, 1.0), 0.0)
        self.assertEqual(risk_higher_better(1.0, 2.0, 1.0), 100.0)
        self.assertEqual(risk_higher_better(1.5, 2.0, 1.0), 50.0)

        self.assertEqual(risk_lower_better(1.0, 1.0, 2.0), 0.0)
        self.assertEqual(risk_lower_better(2.0, 1.0, 2.0), 100.0)
        self.assertEqual(risk_lower_better(1.5, 1.0, 2.0), 50.0)

    def test_active_rule_scores_rise_for_a_more_fragile_company(self) -> None:
        stronger = evaluate_snapshot(STRONGER_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)
        fragile = evaluate_snapshot(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)

        category_keys = ("rule_1_liquidity", "rule_2_debt", "rule_3_refinancing")
        stronger_rule_scores = {
            rule["rule_id"]: rule["score"]
            for category_key in category_keys
            for rule in stronger[category_key]["rules"]
            if rule.get("score") is not None
        }
        fragile_rule_scores = {
            rule["rule_id"]: rule["score"]
            for category_key in category_keys
            for rule in fragile[category_key]["rules"]
            if rule.get("score") is not None
        }

        self.assertEqual(set(stronger_rule_scores), set(fragile_rule_scores))

        for rule_id, stronger_score in stronger_rule_scores.items():
            fragile_score = fragile_rule_scores[rule_id]
            self.assertLess(
                stronger_score,
                fragile_score,
                msg=f"{rule_id} should assign a higher score to the more fragile snapshot",
            )

        for category_key in category_keys:
            self.assertLess(stronger[category_key]["score"], fragile[category_key]["score"])

        self.assertLess(stronger["rule_5_composite"]["score"], fragile["rule_5_composite"]["score"])

    def test_company_year_analysis_builds_metric_and_insight_rows(self) -> None:
        result = build_m4_company_year_analysis(
            company_id="sample-co",
            year=2026,
            normalized_snapshot={**BASELINE_SNAPSHOT, "report_date": 2026},
            history=[PREVIOUS_SNAPSHOT],
        )

        metric_row = result["metric_row"]
        insight_row = result["insight_row"]
        analysis_payload = result["analysis_payload"]

        self.assertEqual(metric_row["company_id"], "sample-co")
        self.assertEqual(metric_row["year"], 2026)
        self.assertGreaterEqual(metric_row["fragility_score"], 0)
        self.assertLessEqual(metric_row["fragility_score"], 100)
        self.assertGreaterEqual(metric_row["confidence_score"], 0)
        self.assertLessEqual(metric_row["confidence_score"], 100)
        self.assertNotIn("rule_4_future_looking", analysis_payload)
        self.assertIn("rule_5_forward_stress_projection", analysis_payload)
        self.assertIn("top_risk_drivers", insight_row)
        self.assertIsInstance(insight_row["top_risk_drivers"], list)
        self.assertLessEqual(len(insight_row["top_risk_drivers"]), 6)
        self.assertLessEqual(len(insight_row["reason_tags"]), 6)
        self.assertEqual(metric_row["rule_config_version"], get_rule_config_version())
        self.assertIn("data_quality", analysis_payload)
        self.assertIn("data_quality", insight_row)
        self.assertIn("projection_status_code", metric_row)
        self.assertIn("projection_status_label", metric_row)

    def test_company_year_analysis_tolerates_missing_fields(self) -> None:
        sparse_snapshot = {
            "assets": 100.0,
            "liabilities": 65.0,
            "cash": 12.0,
            "current_assets": 25.0,
            "current_liabilities": 31.0,
            "current_debt": 18.0,
            "total_debt": 40.0,
        }

        result = build_m4_company_year_analysis(
            company_id="sparse-co",
            year=2026,
            normalized_snapshot=sparse_snapshot,
            history=[],
        )

        self.assertEqual(result["metric_row"]["company_id"], "sparse-co")
        self.assertGreater(result["metric_row"]["data_coverage"], 0)
        self.assertIn("ebit_runrate", result["metric_row"]["missing_fields"])
        self.assertIsInstance(result["metric_row"]["fragility_score"], int)
        self.assertIsInstance(result["metric_row"]["confidence_score"], int)
        self.assertIsNotNone(result["analysis_payload"]["rule_1_liquidity"]["score"])
        self.assertIsNone(result["analysis_payload"]["rule_2_debt"]["score"])
        dq = build_data_quality_summary(result["metric_row"])
        self.assertIsNotNone(dq["summary"])
        self.assertIn("missing", dq["summary"])

    def test_projection_status_for_insufficient_history(self) -> None:
        result = build_m4_company_year_analysis(
            company_id="short-history-co",
            year=2026,
            normalized_snapshot={**BASELINE_SNAPSHOT, "report_date": 2026},
            history=[],
        )
        status_code = result["analysis_payload"]["rule_5_forward_stress_projection"]["status_code"]
        status_label = result["analysis_payload"]["rule_5_forward_stress_projection"]["status_label"]
        self.assertEqual(status_code, "insufficient_history")
        self.assertEqual(status_label, "Insufficient history")

    def test_rule_config_version_and_overrides_apply(self) -> None:
        snapshot = {**BASELINE_SNAPSHOT, "year": 2026, "report_date": 2026}
        os.environ["M4_RULE_CONFIG_JSON"] = json.dumps(
            {
                "version": "test-123",
                "rule_store": {
                    "rule_11_debt_interest_coverage_light": {"weight": 0.40},
                    "rule_13_refinancing_liquid_resources_to_current_debt": {"weight": 0.10},
                },
            }
        )
        reset_rule_config_cache()

        evaluation = evaluate_snapshot(snapshot, prev=PREVIOUS_SNAPSHOT)
        self.assertTrue(evaluation["rule_config_version"].startswith("test-123"))
        self.assertAlmostEqual(evaluation["rule_5_composite"]["weights"]["rule_11_debt_interest_coverage_light"], 0.40)
        self.assertAlmostEqual(evaluation["rule_5_composite"]["weights"]["rule_13_refinancing_liquid_resources_to_current_debt"], 0.10)

        analysis = build_m4_company_year_analysis(
            company_id="sample-co",
            year=2026,
            normalized_snapshot={**BASELINE_SNAPSHOT, "report_date": 2026},
            history=[PREVIOUS_SNAPSHOT],
        )
        self.assertTrue(analysis["metric_row"]["rule_config_version"].startswith("test-123"))

    def test_dynamic_rule_ids_resolve_definition_names_and_preserve_zero_weight(self) -> None:
        snapshot = {**BASELINE_SNAPSHOT, "year": 2026, "report_date": 2026}
        config = {
            "categories": {
                "custom": {"label": "Custom", "result_key": "rule_custom"},
                "liquidity": {"label": "Liquidity", "result_key": "rule_1_liquidity"},
            },
            "category_order": ["custom", "liquidity"],
            "rule_store": {
                "liq_cash_cov_v2_2026": {
                    "category": "liquidity",
                    "label": "Cash coverage",
                    "definition": "liquidity_cash_coverage",
                    "required_inputs": ["cash", "current_liabilities"],
                    "weight": 0.20,
                },
                "custom_current_ratio_rule": {
                    "category": "custom",
                    "label": "Custom current ratio",
                    "evaluator": "single_metric",
                    "metric": "current_ratio",
                    "direction": "higher",
                    "required_inputs": ["current_assets", "current_liabilities"],
                    "thresholds": {"good": 1.25, "bad": 0.90},
                    "signals": {"kind": "lt", "threshold": 1.0, "message": "custom current ratio alert"},
                    "weight": 0.0,
                },
                "disabled_debt_rule": {
                    "category": "debt",
                    "enabled": False,
                    "evaluator": "single_metric",
                    "metric": "interest_coverage",
                    "direction": "higher",
                    "required_inputs": ["ebit_runrate", "interest_expense_runrate"],
                    "thresholds": {"good": 8.0, "bad": 2.0},
                    "weight": 0.50,
                },
            },
        }

        evaluation = evaluate_snapshot(snapshot, prev=PREVIOUS_SNAPSHOT, rule_config=config)

        self.assertIn("rule_1_liquidity", evaluation)
        self.assertIn("rule_custom", evaluation)
        self.assertNotIn("rule_2_debt", evaluation)
        self.assertEqual(evaluation["rule_1_liquidity"]["rules"][0]["rule_id"], "liq_cash_cov_v2_2026")
        self.assertEqual(evaluation["rule_custom"]["rules"][0]["rule_id"], "custom_current_ratio_rule")
        self.assertEqual(evaluation["rule_custom"]["rules"][0]["weight"], 0.0)
        self.assertEqual(evaluation["rule_5_composite"]["weights"]["custom_current_ratio_rule"], 0.0)
        self.assertIn("custom current ratio alert", evaluation["rule_custom"]["signals"])

    def test_build_top_risk_drivers_returns_up_to_six_distinct_items(self) -> None:
        analysis_payload = {
            "rule_1_liquidity": {
                "category": "liquidity",
                "category_label": "Liquidity",
                "score": 80.0,
                "signals": ["weak cash coverage", "negative working-capital protection"],
                "rules": [
                    {
                        "label": "Working-capital drain",
                        "score": 91.0,
                        "signals": ["receivable build-up is absorbing cash", "working-capital movements are draining cash"],
                    }
                ],
            },
            "rule_2_debt": {
                "category": "debt",
                "category_label": "Debt",
                "score": 72.0,
                "signals": ["thin interest coverage"],
                "rules": [
                    {
                        "label": "Debt service burden",
                        "score": 75.0,
                        "signals": ["debt service consumes too much operating cash flow"],
                    }
                ],
            },
            "rule_3_refinancing": {
                "category": "refinancing",
                "category_label": "Refinancing",
                "score": 65.0,
                "signals": ["high current-debt concentration"],
                "rules": [],
            },
        }

        drivers = build_top_risk_drivers(analysis_payload)

        self.assertEqual(len(drivers), 6)
        self.assertEqual(
            [driver["value"] for driver in drivers],
            [
                "receivable build-up is absorbing cash",
                "working-capital movements are draining cash",
                "weak cash coverage",
                "negative working-capital protection",
                "debt service consumes too much operating cash flow",
                "thin interest coverage",
            ],
        )

    def test_build_reason_tags_returns_six_tags_when_metrics_are_available(self) -> None:
        tags = build_reason_tags(
            {
                "current_ratio": 0.78,
                "leverage": 0.68,
                "intangible_ratio": 0.21,
                "data_coverage": 96.5,
                "confidence_score": 84,
                "projection_status_label": "Insufficient history",
                "fragility_score": 62,
                "total_debt": 65.4,
            }
        )

        self.assertEqual(
            tags,
            [
                {"label": "Current ratio", "value": "0.78"},
                {"label": "Leverage", "value": "0.68"},
                {"label": "Intangibles", "value": "21%"},
                {"label": "Data coverage", "value": "96.5%"},
                {"label": "Confidence", "value": "84%"},
                {"label": "Projection", "value": "Insufficient history"},
            ],
        )

    def test_find_stress_breakpoint_detects_breach(self) -> None:
        breakpoint = find_stress_breakpoint({**BASELINE_SNAPSHOT, "year": 2027, "report_date": 2027})

        self.assertIn("breakpoint_shock", breakpoint)
        self.assertIsInstance(breakpoint["scenario_table"], list)
        self.assertGreaterEqual(len(breakpoint["scenario_table"]), 1)
        if breakpoint["breakpoint_shock"] is None:
            self.assertEqual(breakpoint["breaches"], [])
        else:
            self.assertGreaterEqual(breakpoint["breakpoint_shock"], 0.0)
            self.assertTrue(breakpoint["breaches"])

    def test_rule_store_marks_only_missing_rule_invalid(self) -> None:
        snapshot = {
            "year": 2026,
            "report_date": 2026,
            "cash": 12.0,
            "receivables": 8.0,
            "current_assets": 26.0,
            "current_liabilities": 20.0,
            "working_capital_used": 6.0,
            "current_marketable_securities": 1.0,
            "current_debt": 9.0,
            "total_debt": 22.0,
        }

        evaluation = evaluate_snapshot(snapshot)
        liquidity = evaluation["rule_1_liquidity"]
        debt = evaluation["rule_2_debt"]
        refinancing = evaluation["rule_3_refinancing"]
        composite = evaluation["rule_5_composite"]

        self.assertGreater(liquidity["valid_rule_count"], 0)
        self.assertIsNotNone(liquidity["score"])
        self.assertEqual(liquidity["rules"][0]["rule_id"], "rule_1_liquidity")
        self.assertEqual(debt["valid_rule_count"], 0)
        self.assertIsNone(debt["score"])
        self.assertEqual(debt["rules"][0]["rule_id"], "rule_2_debt_service")
        self.assertGreater(refinancing["valid_rule_count"], 0)
        self.assertIsNotNone(refinancing["score"])
        self.assertEqual(refinancing["rules"][0]["rule_id"], "rule_3_refinancing")
        self.assertIsNotNone(composite["score"])
        self.assertIn("rule_2_debt_service", composite["invalid_rule_ids"])
        self.assertIn("required_inputs", liquidity["rules"][0])

    def test_list_and_summary_helpers_shape_frontend_payloads(self) -> None:
        company = {
            "id": "sample-co",
            "name": "Sample Co",
            "countryId": "sample-market",
            "country": "Sample Land",
            "sector": "Technology",
        }
        history_rows = [
            {"year": 2024, "fragility_score": 58, "confidence_score": 82, "assets": 120.0, "total_debt": 55.0, "current_ratio": 1.0, "leverage": 0.45},
            {"year": 2025, "fragility_score": 62, "confidence_score": 84, "assets": 124.0, "total_debt": 58.0, "current_ratio": 0.95, "leverage": 0.47},
            {"year": 2026, "fragility_score": 66, "confidence_score": 91, "assets": 128.0, "total_debt": 65.4, "current_ratio": 0.78, "leverage": 0.684},
        ]
        metric_row = {
            "year": 2026,
            "assets": 128.0,
            "liabilities": 87.5,
            "equity": 40.5,
            "fragility_score": 66,
            "confidence_score": 91,
            "leverage": 0.684,
            "current_ratio": 0.78,
            "intangible_ratio": 0.2078,
            "short_term_debt": 29.0,
            "long_term_debt": 36.4,
            "total_debt": 65.4,
            "payables": 13.0,
            "deferred_items": 0.0,
            "other_liabilities": 5.2,
        }
        row = {"company": company, "metric_row": metric_row}

        list_item = build_company_list_item(company, metric_row, history_rows)
        snapshot = build_snapshot_payload(metric_row)
        history_point = build_history_point(metric_row)
        kpis = build_kpi_summary([row], year=2026)
        market_summary = build_market_summary({"id": "sample-market", "name": "Sample Land"}, [row], year=2026)
        filtered = filter_company_analysis_rows([row], sector="Technology", fragility_min=60)

        self.assertEqual(list_item["id"], "sample-co")
        self.assertEqual(list_item["sparklineYears"], [2024, 2025, 2026])
        self.assertEqual(snapshot["fragilityScore"], 66)
        self.assertEqual(history_point["fragility"], 66)
        self.assertEqual(kpis["companyCount"], 1)
        self.assertEqual(market_summary["averageFragility"], 66)
        self.assertEqual(len(filtered), 1)

    def test_classification_helpers_are_stable(self) -> None:
        self.assertEqual(classify_asset_bucket(50), "Under $75B")
        self.assertEqual(classify_asset_bucket(100), "$75B-$150B")
        self.assertEqual(classify_asset_bucket(200), "Over $150B")
        self.assertEqual(fragility_label(10), "low")
        self.assertEqual(fragility_label(40), "guarded")
        self.assertEqual(fragility_label(60), "elevated")
        self.assertEqual(fragility_label(80), "high")

    def test_service_wrapper_reexports_analysis_functions(self) -> None:
        self.assertIs(fragility_backbone.build_m4_company_year_analysis, build_m4_company_year_analysis)
        self.assertIs(fragility_backbone.build_kpi_summary, build_kpi_summary)


if __name__ == "__main__":
    unittest.main()
