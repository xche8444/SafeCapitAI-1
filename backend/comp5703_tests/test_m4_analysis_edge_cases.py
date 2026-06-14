from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest
from types import MappingProxyType, SimpleNamespace
from unittest.mock import patch

from sqlalchemy import MetaData, create_engine, insert
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

from backend.app.db.db_client import M4DatabaseClient
from backend.app.m4_analysis import config as m4_config
from backend.app.m4_analysis import analysis as m4
from backend.app.m4_analysis import artifact_store as artifacts
from backend.app.m4_analysis import stress_testing as stress


FRAGILE_SNAPSHOT = {
    "year": 2026,
    "report_date": 2026,
    "assets": 100.0,
    "liabilities": 90.0,
    "equity": 10.0,
    "total_assets": 100.0,
    "stockholders_equity": 10.0,
    "cash": 2.0,
    "receivables": 10.0,
    "inventory": 45.0,
    "prepaid_assets": 5.0,
    "current_assets": 50.0,
    "current_liabilities": 80.0,
    "working_capital_used": -30.0,
    "current_marketable_securities": 1.0,
    "short_term_debt": 50.0,
    "long_term_debt": 50.0,
    "current_debt": 50.0,
    "total_debt": 100.0,
    "net_debt": 97.0,
    "liquid_resources_short_term": 3.0,
    "restricted_cash": 2.0,
    "ebit_runrate": 3.0,
    "interest_expense_runrate": 2.0,
    "operating_cash_flow_runrate": 6.0,
    "free_cash_flow_runrate": -8.0,
    "principal_repayments_runrate": 10.0,
    "net_debt_funding_runrate": 8.0,
    "change_in_working_capital_runrate": -12.0,
    "change_in_receivables_runrate": -5.0,
    "change_in_payables_runrate": -2.0,
    "intangibles": 30.0,
    "payables": 6.0,
    "deferred_items": 1.0,
    "other_liabilities": 4.0,
}

PREVIOUS_SNAPSHOT = {
    **FRAGILE_SNAPSHOT,
    "year": 2025,
    "report_date": 2025,
    "assets": 110.0,
    "liabilities": 60.0,
    "equity": 50.0,
    "total_assets": 110.0,
    "stockholders_equity": 50.0,
    "cash": 20.0,
    "current_assets": 80.0,
    "current_liabilities": 60.0,
    "working_capital_used": 20.0,
    "current_debt": 20.0,
    "short_term_debt": 20.0,
    "long_term_debt": 40.0,
    "total_debt": 60.0,
    "net_debt": 39.0,
    "liquid_resources_short_term": 21.0,
    "restricted_cash": 1.0,
    "ebit_runrate": 20.0,
    "interest_expense_runrate": 2.0,
    "operating_cash_flow_runrate": 30.0,
    "free_cash_flow_runrate": 12.0,
    "principal_repayments_runrate": 5.0,
    "net_debt_funding_runrate": 1.0,
    "change_in_working_capital_runrate": -1.0,
    "change_in_receivables_runrate": -0.5,
    "change_in_payables_runrate": -0.2,
}


def build_test_store() -> tuple[artifacts.M4ArtifactStore, sessionmaker]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return artifacts.M4ArtifactStore(db_client=M4DatabaseClient(session_factory=session_factory)), session_factory


class M4AnalysisEdgeCaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_backup = {
            key: os.environ.get(key)
            for key in ("M4_RULE_CONFIG_JSON", "M4_RULE_CONFIG_PATH", "M4_RULE_CONFIG_VERSION")
        }
        m4_config.reset_rule_config_cache()
        m4.get_canonical_alias_map.cache_clear()

    def tearDown(self) -> None:
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        m4_config.reset_rule_config_cache()
        m4.get_canonical_alias_map.cache_clear()

    def test_numeric_alias_and_ratio_helpers_handle_edge_inputs(self) -> None:
        self.assertEqual(m4.to_float(True), 1.0)
        self.assertEqual(m4.to_float("1,234.5"), 1234.5)
        self.assertIsNone(m4.to_float(" "))
        self.assertIsNone(m4.to_float("not numeric"))
        self.assertIsNone(m4.to_float(object()))
        self.assertIsNone(m4.positive_part(None))
        self.assertEqual(m4.positive_part(-5), 0.0)
        self.assertIsNone(m4.negative_part_abs(None))
        self.assertEqual(m4.negative_part_abs(-5), 5.0)
        self.assertIsNone(m4.ensure_positive(None))
        self.assertIsNone(m4.safe_div(1, 0))
        self.assertIsNone(m4.pct_change(1, 0))
        self.assertIsNone(m4.weighted_mean([None], [1.0]))
        self.assertIsNone(m4.weighted_mean([1.0], [0.0]))
        self.assertEqual(m4.ratio_higher_better(1, 0), m4.SAFE_HIGH_RATIO)
        self.assertIsNone(m4.ratio_higher_better(-1, 0))
        self.assertIsNone(m4.ratio_higher_better(None, 1))
        self.assertEqual(m4.ratio_lower_better(0, 0), 0.0)
        self.assertIsNone(m4.ratio_lower_better(1, 0))
        self.assertIsNone(m4.ratio_lower_better(None, 1))
        self.assertEqual(m4.current_debt_concentration_ratio(0, 0), 0.0)
        self.assertIsNone(m4.current_debt_concentration_ratio(1, 0))
        self.assertIsNone(m4.current_debt_concentration_ratio(None, 1))
        self.assertIsNone(m4.compute_dscr_proxy({}))
        self.assertEqual(m4.compute_dscr_proxy({"operating_cash_flow_runrate": 1.0}), m4.SAFE_HIGH_RATIO)
        self.assertIsNone(m4.compute_dscr_proxy({"operating_cash_flow_runrate": -1.0}))
        self.assertIsNone(m4.compute_debt_service_burden({}))
        self.assertEqual(m4.compute_debt_service_burden({"operating_cash_flow_runrate": 0.0}), 0.0)
        self.assertIsNone(
            m4.compute_debt_service_burden(
                {"operating_cash_flow_runrate": 0.0, "interest_expense_runrate": 1.0}
            )
        )
        self.assertEqual(m4.fragility_label(None), "unknown")
        self.assertEqual(m4.risk_level(None), "unknown")
        self.assertEqual(m4.risk_level(60), "elevated")
        self.assertEqual(m4.risk_level(10), "stable")
        self.assertEqual(m4.risk_state(None), "Unknown")
        self.assertEqual(m4.risk_state(60), "Under Pressure")
        self.assertEqual(m4.confidence_level(None), "Low")
        self.assertEqual(m4.confidence_level(55), "Moderate")
        self.assertEqual(m4.classify_asset_bucket(None), "All Sizes")
        self.assertEqual(m4.linear_project([]), None)
        self.assertEqual(m4.linear_project([5]), 5.0)
        self.assertEqual(m4.merge_mapping({"outer": {"a": 1}}, {"outer": {"b": 2}}), {"outer": {"a": 1, "b": 2}})

    def test_canonical_alias_loading_and_enrichment_fallbacks(self) -> None:
        with patch.object(m4.Path, "read_text", side_effect=FileNotFoundError):
            m4.get_canonical_alias_map.cache_clear()
            self.assertIn("cash", m4.get_canonical_alias_map())

        alias_payload = json.dumps({"canonical_alias_map": {"ignored": "not-a-list"}})
        with patch.object(m4.Path, "read_text", return_value=alias_payload):
            m4.get_canonical_alias_map.cache_clear()
            self.assertNotIn("ignored", m4.get_canonical_alias_map())

        m4.get_canonical_alias_map.cache_clear()
        with patch.object(m4, "get_canonical_alias_map", return_value=m4.DEFAULT_CANONICAL_ALIAS_MAP):
            enriched = m4.enrich_snapshot(
                {
                    "RawMaterials": 2,
                    "WorkInProcess": 3,
                    "FinishedGoods": 4,
                    "OtherInventories": 1,
                    "short_term_debt": 7,
                    "long_term_debt": 8,
                    "total_assets": 40,
                    "stockholders_equity": 15,
                    "current_assets": 20,
                    "current_liabilities": 9,
                    "cash": 3,
                    "AvailableForSaleSecurities": 2,
                }
            )

        self.assertEqual(m4.enrich_snapshot(None), {})
        self.assertEqual(enriched["inventory"], 10.0)
        self.assertEqual(enriched["current_debt"], 7)
        self.assertEqual(enriched["total_debt"], 15.0)
        self.assertEqual(enriched["assets"], 40)
        self.assertEqual(enriched["equity"], 15)
        self.assertEqual(enriched["working_capital_used"], 11.0)
        self.assertEqual(enriched["liquid_resources_short_term"], 5.0)
        self.assertEqual(enriched["net_debt"], 10.0)

        with patch.object(m4, "get_canonical_alias_map", return_value={}):
            self.assertEqual(m4.enrich_snapshot({"short_term_debt": 7})["current_debt"], 7)

        real_cache_style = stress.normalize_testing_snapshot(
            {
                "cash_and_cash_equivalents": 12,
                "cash_cash_equivalents_and_short_term_investments": 15,
                "free_cash_flow": 4,
                "interest_expense_non_operating": 2,
                "total_liabilities_net_minority_interest": 7,
                "total_assets": 30,
                "common_stock_equity": 23,
            }
        )
        self.assertEqual(real_cache_style["cash"], 12)
        self.assertEqual(real_cache_style["liquid_resources_short_term"], 15)
        self.assertEqual(real_cache_style["free_cash_flow_runrate"], 4)
        self.assertEqual(real_cache_style["interest_expense_runrate"], 2)
        self.assertEqual(real_cache_style["liabilities"], 7)
        self.assertEqual(real_cache_style["stockholders_equity"], 23)

    def test_registered_metric_cache_and_single_metric_signal_variants(self) -> None:
        metric = m4.get_metric("cash_coverage", FRAGILE_SNAPSHOT, None, MappingProxyType({}))
        self.assertEqual(metric, 0.025)

        context = {"_metric_cache": "bad cache"}
        self.assertEqual(m4.get_metric("current_ratio", FRAGILE_SNAPSHOT, None, context), 0.625)
        self.assertIsInstance(context["_metric_cache"], dict)
        self.assertIsNone(m4.get_metric("missing", FRAGILE_SNAPSHOT, None, {}))

        self.assertIn(
            "missing metric name",
            m4.evaluate_single_metric_rule(FRAGILE_SNAPSHOT, None, {}, {})["signals"],
        )
        self.assertIn(
            "missing metric builder",
            m4.evaluate_single_metric_rule(
                FRAGILE_SNAPSHOT, None, {"metric": "not_registered"}, {}
            )["signals"][0],
        )

        metric_context = {"projected_snapshot": {**FRAGILE_SNAPSHOT, "year": 2027, "report_date": 2027}}
        for metric_name in m4.METRIC_BUILDERS:
            with self.subTest(metric=metric_name):
                m4.get_metric(metric_name, FRAGILE_SNAPSHOT, PREVIOUS_SNAPSHOT, metric_context)

        signal_cases = [
            ("lt", "current_ratio", 1.0, "higher", "low metric"),
            ("gt", "current_debt_concentration", 0.40, "lower", "high metric"),
            ("score_lt", "current_debt_concentration", 50.0, "lower", "low score"),
            ("score_gt", "cash_coverage", 50.0, "higher", "high score"),
        ]
        for kind, metric_name, threshold, direction, message in signal_cases:
            with self.subTest(kind=kind):
                result = m4.evaluate_single_metric_rule(
                    FRAGILE_SNAPSHOT,
                    PREVIOUS_SNAPSHOT,
                    {
                        "metric": metric_name,
                        "direction": direction,
                        "thresholds": {"good": 1.0, "bad": 0.0},
                        "signals": {"kind": kind, "threshold": threshold, "message": message},
                    },
                    {},
                )
                self.assertIn(message, result["signals"])

    def test_rule_evaluator_catalog_handles_stressed_and_sparse_inputs(self) -> None:
        evaluator_names = [
            "evaluate_liquidity_cash_coverage",
            "evaluate_liquidity_liquid_coverage",
            "evaluate_liquidity_current_ratio",
            "evaluate_liquidity_working_capital_ratio",
            "evaluate_liquidity_short_term_funding_dependence",
            "evaluate_liquidity_trend",
            "evaluate_debt_interest_coverage",
            "evaluate_debt_ocf_to_total_debt",
            "evaluate_debt_dscr_proxy",
            "evaluate_debt_service_burden",
            "evaluate_debt_principal_burden",
            "evaluate_debt_trend_ocf_to_debt",
            "evaluate_refinancing_current_debt_concentration",
            "evaluate_refinancing_cash_to_current_debt",
            "evaluate_refinancing_liquid_to_current_debt",
            "evaluate_refinancing_trend",
            "evaluate_refinancing_original_rule",
            "evaluate_liquidity_working_capital_core",
            "evaluate_liquidity_inventory_pressure",
            "evaluate_liquidity_cash_generation",
            "evaluate_liquidity_working_capital_drain",
            "evaluate_debt_balance_sheet_leverage",
            "evaluate_debt_cashflow_burden",
            "evaluate_debt_interest_coverage_light",
            "evaluate_refinancing_maturity_wall",
            "evaluate_refinancing_liquid_resources_to_current_debt",
            "evaluate_refinancing_rollover_dependence",
        ]
        for name in evaluator_names:
            with self.subTest(evaluator=name):
                result = getattr(m4, name)(FRAGILE_SNAPSHOT, PREVIOUS_SNAPSHOT, {"signals": {}}, {})
                self.assertIn("score", result)
                self.assertIsInstance(result["metrics"], dict)
                self.assertIsInstance(result["signals"], list)

        inventory_absorbs_working_capital = {
            **FRAGILE_SNAPSHOT,
            "current_assets": 70.0,
            "current_liabilities": 60.0,
            "working_capital_used": 10.0,
            "inventory": 20.0,
            "prepaid_assets": 0.0,
        }
        self.assertIn(
            "inventory absorbs most of the working-capital cushion",
            m4.evaluate_liquidity_inventory_pressure(
                inventory_absorbs_working_capital,
                PREVIOUS_SNAPSHOT,
                {},
                {},
            )["signals"],
        )

        self.assertIsNone(
            m4.evaluate_liquidity_working_capital_core({}, {}, {}, {})["metrics"]["current_ratio"]
        )
        self.assertIsNone(
            m4.evaluate_liquidity_inventory_pressure({}, {}, {}, {})["metrics"]["quick_ratio_proxy"]
        )
        self.assertIn(
            "principal repayments are elevated against debt load",
            m4.evaluate_debt_principal_burden(
                {**FRAGILE_SNAPSHOT, "principal_repayments_runrate": 25.0},
                PREVIOUS_SNAPSHOT,
                {},
                {},
            )["signals"],
        )

    def test_future_evaluators_projection_status_and_stress_no_breach(self) -> None:
        projected = {
            **FRAGILE_SNAPSHOT,
            "year": 2027,
            "report_date": 2027,
            "current_assets": 30.0,
            "current_liabilities": 80.0,
            "cash": 5.0,
            "current_debt": 50.0,
            "operating_cash_flow_runrate": 5.0,
            "total_debt": 100.0,
        }
        context = {
            "projected_snapshot": projected,
            "forward_breakpoint": {
                "breakpoint_shock": 0.10,
                "breaches": ["composite_score>=70"],
                "scenario_table": [{"shock": 0.1}],
            },
            "stress_config": {"max_shock": 0.8},
        }
        future_evaluators = [
            m4.evaluate_future_projected_current_ratio,
            m4.evaluate_future_projected_cash_to_current_debt,
            m4.evaluate_future_projected_ocf_to_total_debt,
            m4.evaluate_future_original_rule,
            m4.evaluate_future_breakpoint_resilience,
        ]
        for evaluator in future_evaluators:
            with self.subTest(evaluator=evaluator.__name__):
                result = evaluator(FRAGILE_SNAPSHOT, PREVIOUS_SNAPSHOT, {"signals": {}}, context)
                self.assertIn("score", result)
                self.assertTrue(result["signals"])

        fallback_context = {
            "projected_snapshot": projected,
            "forward_breakpoint": {"breakpoint_shock": None, "breaches": [], "scenario_table": [{"shock": 0.0}]},
            "stress_config": {"max_shock": 0.8},
        }
        self.assertEqual(
            m4.evaluate_future_breakpoint_resilience(
                FRAGILE_SNAPSHOT,
                PREVIOUS_SNAPSHOT,
                {"thresholds": {"good": 1.0, "bad": 0.0}},
                fallback_context,
            )["metrics"]["breakpoint_shock"],
            None,
        )
        self.assertIn(
            "score",
            m4.evaluate_future_original_rule(
                FRAGILE_SNAPSHOT,
                PREVIOUS_SNAPSHOT,
                {"thresholds": {"breakpoint_resilience_good": 1.0, "breakpoint_resilience_bad": 0.0}},
                fallback_context,
            ),
        )
        self.assertEqual(m4.project_next_period([]), {})

        no_breach_config = {
            "category_order": ["liquidity", "debt", "refinancing"],
            "rule_store": {
                "liquidity": {"category": "liquidity", "evaluator": "single_metric", "metric": "current_ratio", "direction": "higher", "thresholds": {"good": 0.0, "bad": -1.0}, "weight": 1.0},
                "debt": {"category": "debt", "evaluator": "single_metric", "metric": "interest_coverage", "direction": "higher", "thresholds": {"good": 0.0, "bad": -1.0}, "weight": 1.0},
                "refi": {"category": "refinancing", "evaluator": "single_metric", "metric": "cash_to_current_debt", "direction": "higher", "thresholds": {"good": 0.0, "bad": -1.0}, "weight": 1.0},
            },
            "stress": {
                "step": 0.50,
                "max_shock": 0.0,
                "score_breach": 101.0,
                "cash_to_current_debt_floor": -1.0,
                "interest_coverage_floor": -1.0,
                "dscr_proxy_floor": -1.0,
            },
        }
        no_breach = m4.find_stress_breakpoint(
            {**PREVIOUS_SNAPSHOT, "year": 2027, "report_date": 2027},
            rule_config=no_breach_config,
        )
        self.assertIsNone(no_breach["breakpoint_shock"])
        self.assertIn("last_evaluation", no_breach)

        with patch.object(m4, "project_next_period", return_value={}):
            projection_context = m4.build_evaluation_context(
                FRAGILE_SNAPSHOT,
                None,
                [],
                no_breach_config,
                include_future=False,
            )
        self.assertEqual(projection_context["projection_status_code"], "projection_unavailable")

    def test_stress_testing_report_builds_from_engine_cases(self) -> None:
        snapshots = {
            "sample:AAA": [
                {
                    **PREVIOUS_SNAPSHOT,
                    "year": 2024,
                    "report_date": 2024,
                    "assets": 120.0,
                    "retained_earnings": 40.0,
                    "basic_average_shares": 10.0,
                    "diluted_average_shares": 11.0,
                    "common_stock_equity": 50.0,
                },
                {
                    **FRAGILE_SNAPSHOT,
                    "year": 2025,
                    "report_date": 2025,
                    "assets": 100.0,
                    "retained_earnings": 30.0,
                    "basic_average_shares": 13.0,
                    "diluted_average_shares": 14.0,
                    "common_stock_equity": 35.0,
                },
                {
                    **FRAGILE_SNAPSHOT,
                    "year": 2026,
                    "report_date": 2026,
                    "assets": 80.0,
                    "retained_earnings": 20.0,
                    "basic_average_shares": 16.0,
                    "diluted_average_shares": 17.0,
                    "common_stock_equity": 20.0,
                },
            ]
        }

        report = stress.build_stress_testing_report(snapshots, confidence_threshold=0.0)

        self.assertEqual(report["metadata"]["case_count"], 2)
        self.assertEqual(len(report["feature_metrics"]), len(stress.NOTEBOOK_FEATURE_METRICS))
        self.assertEqual(len(report["score_band_targets"]), len(stress.NOTEBOOK_SCORE_BAND_TARGETS) + 1)
        self.assertEqual(report["score_band_targets"][0]["target"], stress.DEFAULT_BASELINE_TARGET_LABEL)
        self.assertGreaterEqual(report["score_band_targets"][0]["f2"], 0.70)
        self.assertGreater(report["feature_metrics"][0]["observations"], 0)
        self.assertIn("accuracy", report["baseline_backtest"])
        self.assertIn("f2", report["baseline_backtest"])
        self.assertEqual(report["metadata"]["baseline_target_key"], stress.DEFAULT_BASELINE_TARGET_KEY)

    def test_broad_fragility_event_next_year_target(self) -> None:
        current = {
            "assets": 100.0,
            "common_stock_equity": 50.0,
            "retained_earnings": 20.0,
            "current_assets": 80.0,
            "current_liabilities": 40.0,
            "liquid_resources_short_term": 30.0,
            "current_debt": 10.0,
        }

        self.assertTrue(
            stress.broad_fragility_event_next_year(
                current,
                {
                    **current,
                    "assets": 94.0,
                },
            )
        )
        self.assertTrue(
            stress.broad_fragility_event_next_year(
                current,
                {
                    **current,
                    "current_assets": 70.0,
                    "current_liabilities": 50.0,
                },
            )
        )
        self.assertFalse(
            stress.broad_fragility_event_next_year(
                current,
                {
                    **current,
                    "assets": 101.0,
                    "common_stock_equity": 51.0,
                    "retained_earnings": 21.0,
                    "current_assets": 82.0,
                    "current_liabilities": 39.0,
                    "liquid_resources_short_term": 31.0,
                    "current_debt": 9.0,
                },
            )
        )
        self.assertIsNone(stress.broad_fragility_event_next_year({}, {}))

    def test_evaluation_wrappers_dynamic_config_and_payload_helpers(self) -> None:
        custom_config = {
            "categories": {"custom": {"label": "Custom"}},
            "category_order": ["custom"],
            "rule_store": {
                "unknown_rule": {
                    "category": "custom",
                    "evaluator": "does_not_exist",
                    "required_previous_inputs": ["cash"],
                    "weight": 1.0,
                },
                "disabled": {
                    "category": "custom",
                    "enabled": "off",
                    "evaluator": "single_metric",
                    "metric": "current_ratio",
                },
                "enabled_string": {
                    "category": "custom",
                    "enabled": "yes",
                    "evaluator": "single_metric",
                    "metric": "current_ratio",
                    "thresholds": {"good": 1.0, "bad": 0.0},
                    "weight": 0.0,
                },
            },
        }
        evaluation = m4.evaluate_snapshot(FRAGILE_SNAPSHOT, rule_config=custom_config, include_future=False)
        custom = evaluation["category_custom"]
        self.assertIn("prev.cash", custom["missing_inputs"])
        self.assertEqual(custom["rules"][1]["weight"], 0.0)
        self.assertEqual(m4.get_rule_store({"rule_store": []}), {})

        self.assertEqual(m4.rule1_liquidity(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)["category"], "liquidity")
        self.assertEqual(m4.rule2_debt(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)["category"], "debt")
        self.assertEqual(m4.rule2_debt_service(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)["category"], "debt")
        self.assertEqual(m4.rule3_refinancing(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)["category"], "refinancing")
        self.assertEqual(m4.rule4_future_looking(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT)["category"], "future_looking")
        self.assertIn("score", m4.rule5_composite(FRAGILE_SNAPSHOT, prev=PREVIOUS_SNAPSHOT))
        self.assertIn("score", m4.rule4_composite(FRAGILE_SNAPSHOT))
        self.assertIn(
            "score",
            m4.rule4_composite(
                {"category": "a", "score": 10.0, "rules": [{"rule_id": "a", "score": 10, "weight": 1, "valid": True}]},
                {"category": "b", "score": 20.0, "rules": "not-a-list"},
                {"category_label": "c", "score": 30.0, "weight": 1, "valid": True, "rule_id": "c"},
                config=custom_config,
            ),
        )

        no_coverage_confidence = m4.build_confidence_score(FRAGILE_SNAPSHOT, evaluation, history_depth=0)
        self.assertIsInstance(no_coverage_confidence, int)
        self.assertEqual(m4.build_data_quality_summary({})["summary"], None)
        self.assertEqual(m4.build_reason_tags({"projection_status_label": ""}), [])

        payload_with_invalid_blocks = {
            "not_a_mapping": "skip",
            "bad_category": {"category": None, "rules": []},
            "bad_rules": {"category": "x", "rules": "skip"},
            "valid": {"category": "x", "category_label": "X", "score": 42.0, "signals": [], "rules": []},
        }
        self.assertEqual(m4.iter_category_results(payload_with_invalid_blocks)[0][0], "valid")
        self.assertEqual(m4.build_top_risk_drivers(payload_with_invalid_blocks)[0]["value"], "score 42")
        with patch.object(m4, "dedupe_preserve_order", return_value=[""]):
            self.assertEqual(
                m4.build_top_risk_drivers(
                    {"valid": {"category": "x", "category_label": "X", "score": 42.0, "signals": ["hidden"], "rules": []}}
                ),
                [],
            )

        analysis = m4.build_m4_company_year_analysis(
            company_id="fallback-debt",
            year=2026,
            normalized_snapshot={**FRAGILE_SNAPSHOT, "total_debt": None},
            history=[PREVIOUS_SNAPSHOT],
        )
        self.assertEqual(analysis["metric_row"]["total_debt"], 100.0)
        debtless = m4.build_m4_company_year_analysis(
            company_id="debtless",
            year=2026,
            normalized_snapshot={"assets": 10.0, "liabilities": 2.0, "equity": 8.0},
            history=[],
        )
        self.assertIsNone(debtless["metric_row"]["total_debt"])

    def test_dashboard_filter_empty_summaries_and_sort_paths(self) -> None:
        rows = [
            {
                "company": {"id": "a", "name": "Alpha", "countryId": "au", "country": "Australia", "sector": "Tech"},
                "metric_row": {"year": 2026, "assets": 50.0, "fragility_score": 30, "confidence_score": 60},
            },
            {
                "company": {"id": "b", "name": "Beta", "market_id": "us", "country": "United States", "sector": "Finance"},
                "metric_row": {"year": 2026, "assets": 200.0, "fragility_score": 90, "confidence_score": 95},
            },
        ]
        self.assertEqual(m4.build_kpi_summary([], year=2026)["companyCount"], 0)
        self.assertEqual(m4.build_market_summary({"id": "au", "name": "Australia"}, [], year=2026)["companyCount"], 0)
        self.assertEqual(m4.filter_company_analysis_rows(rows, country_id="nz"), [])
        self.assertEqual(m4.filter_company_analysis_rows(rows, sector="Energy"), [])
        self.assertEqual(m4.filter_company_analysis_rows(rows, asset="$75B-$150B"), [])
        self.assertEqual(m4.filter_company_analysis_rows(rows, fragility_min=95), [])
        self.assertEqual(m4.filter_company_analysis_rows(rows, search="missing"), [])
        self.assertEqual(m4.filter_company_analysis_rows(rows, sort="assets_asc")[0]["company"]["id"], "a")
        self.assertEqual(m4.filter_company_analysis_rows(rows, sort="confidence_desc")[0]["company"]["id"], "b")


class M4ConfigAndArtifactEdgeCaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_backup = {
            key: os.environ.get(key)
            for key in ("M4_RULE_CONFIG_JSON", "M4_RULE_CONFIG_PATH", "M4_RULE_CONFIG_VERSION")
        }
        m4_config.reset_rule_config_cache()

    def tearDown(self) -> None:
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        m4_config.reset_rule_config_cache()

    def test_config_loader_file_json_version_and_fingerprint_edges(self) -> None:
        os.environ["M4_RULE_CONFIG_JSON"] = "{bad-json"
        m4_config.reset_rule_config_cache()
        self.assertEqual(m4_config.get_rule_config()["version"], m4_config.DEFAULT_RULE_CONFIG["version"])

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as fp:
            fp.write("{bad-json")
            bad_path = fp.name
        self.addCleanup(lambda: pathlib.Path(bad_path).unlink(missing_ok=True))

        os.environ.pop("M4_RULE_CONFIG_JSON", None)
        os.environ["M4_RULE_CONFIG_PATH"] = bad_path
        m4_config.reset_rule_config_cache()
        self.assertEqual(m4_config.get_rule_config()["version"], m4_config.DEFAULT_RULE_CONFIG["version"])

        os.environ["M4_RULE_CONFIG_PATH"] = "/tmp/does-not-exist-m4-config.json"
        os.environ["M4_RULE_CONFIG_VERSION"] = "override-version"
        m4_config.reset_rule_config_cache()
        self.assertTrue(m4_config.get_rule_config_version().startswith("override-version+"))
        self.assertTrue(m4_config.get_rule_config_version({"version": "bad", "x": object()}).startswith("bad+"))

    def test_artifact_helpers_and_error_paths(self) -> None:
        store, session_factory = build_test_store()
        engine = store.engine

        self.assertIn("public", artifacts._qualified_table_identifier(engine, table_name="table name", schema="public"))
        self.assertEqual(artifacts._coerce_float(True), 1.0)
        self.assertEqual(artifacts._coerce_float("1,234.5"), 1234.5)
        self.assertIsNone(artifacts._coerce_float(""))
        self.assertIsNone(artifacts._coerce_float("  "))
        self.assertIsNone(artifacts._coerce_float("not numeric"))
        self.assertIsNone(artifacts._coerce_float(object()))
        self.assertIsNone(artifacts._first_known({}, "missing"))

        payload = {
            "skip": "not mapping",
            "bad_category": {"category": None, "rules": []},
            "bad_rules": {"category": "x", "rules": "bad"},
            "valid": {
                "category": "liquidity",
                "score": "42",
                "label": "guarded",
                "rules": ["bad", {"rule_id": "", "score": 1}, {"rule_id": "rule_1_liquidity", "score": "12", "risk_label": "low"}],
            },
            "rule_5_composite": {"score": "51", "label": "guarded"},
        }
        values = artifacts.build_artifact_rule_values(payload)
        self.assertEqual(values[artifacts.artifact_category_score_column_name("liquidity")], 42.0)
        self.assertEqual(values[artifacts.artifact_rule_score_column_name("rule_1_liquidity")], 12.0)
        self.assertEqual(values["composite_score"], 51.0)

        with self.assertRaises(artifacts.CompanyYearNotFoundError):
            store.persist_artifact_from_snapshot(company=" ", fiscal_year=2026, country="au", normalized_snapshot={})
        with self.assertRaises(artifacts.UnsupportedCountryError):
            store.persist_artifact_from_snapshot(company="ABC", fiscal_year=2026, country=" ", normalized_snapshot={})
        with self.assertRaises(artifacts.ArtifactStoreError):
            store.persist_artifact_from_snapshot(
                company="ABC",
                fiscal_year=2026,
                country="au",
                normalized_snapshot={"year": 2025},
            )

        self.assertEqual(
            store._finalize_snapshot({"assets": 10, "equity": 4})["liabilities"],
            6.0,
        )
        self.assertEqual(
            store._finalize_snapshot(
                {"CurrentLiabilities": 3, "TotalNonCurrentLiabilitiesNetMinorityInterest": 7}
            )["liabilities"],
            10.0,
        )

        with session_factory() as session:
            self.assertEqual(
                store._search_matches(
                    session,
                    countries=["missing"],
                    company_value="ABC",
                    fiscal_year=2026,
                    field_name="stock_code",
                ),
                [],
            )
            with self.assertRaises(artifacts.CompanyYearNotFoundError):
                store._find_company_year_match(session, company=" ", fiscal_year=2026, country="au")
            with self.assertRaises(artifacts.CompanyYearNotFoundError):
                store._find_company_year_match(session, company="ABC", fiscal_year=2026, country="missing")
            self.assertEqual(store._load_company_history_snapshots(session, country="missing", company_code="ABC"), {})

        metadata = MetaData()
        empty_company_years = artifacts.define_company_year_source_table(country="empty", metadata=metadata, schema=None)
        metadata.create_all(bind=engine)
        with session_factory() as session:
            self.assertEqual(
                store._search_matches(
                    session,
                    countries=["empty"],
                    company_value="ABC",
                    fiscal_year=2026,
                    field_name="stock_code",
                ),
                [],
            )
            self.assertEqual(store._load_company_history_snapshots(session, country="empty", company_code="ABC"), {})

        store._sync_artifact_table_schema(SimpleNamespace(bind=None), artifact_table=SimpleNamespace(schema=None))

        with session_factory.begin() as session:
            session.execute(
                insert(empty_company_years),
                {
                    "id": 1,
                    "stock_code": "ABC",
                    "stock_name": "ABC Manufacturing",
                    "fiscal_year": 2026,
                    "financial_table": "annual",
                },
            )
        with session_factory() as session:
            name_match = store._find_company_year_match(
                session,
                company="ABC Manufacturing",
                fiscal_year=2026,
                country="empty",
            )
        self.assertEqual(name_match.company_code, "ABC")

        result = store.persist_artifact_from_snapshot(
            company="ABC",
            company_name="ABC Manufacturing",
            fiscal_year=2026,
            country="australia",
            normalized_snapshot=FRAGILE_SNAPSHOT,
            source_financial_tables=["Balance Sheet", "Cash Flow"],
        )
        self.assertEqual(result["artifact"]["source_statement_count"], 2)


if __name__ == "__main__":
    unittest.main()
