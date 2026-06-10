from __future__ import annotations

import pathlib
import pickle
import sys
import unittest
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any


PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.m4_analysis import (
    build_company_list_item,
    build_history_point,
    build_kpi_summary,
    build_m4_company_year_analysis,
    build_market_summary,
    build_snapshot_payload,
    classify_asset_bucket,
    confidence_level,
    evaluate_snapshot,
    filter_company_analysis_rows,
    find_stress_breakpoint,
    get_rule_config_version,
    risk_state,
)


CACHE_PATH = PROJECT_ROOT / "backend" / "app" / "m4_analysis" / "all_countries_dic.pkl"
COMPANIES_PER_COUNTRY = 5
MIN_HISTORY_YEARS = 3
MIN_COMPANY_PANEL_SIZE = 100
SECTOR_CYCLE = ("Technology", "Industrials", "Healthcare", "Consumer", "Energy")


@lru_cache(maxsize=1)
def load_all_countries_dic_cache() -> dict[str, list[dict[str, Any]]]:
    """Load the notebook-built all_countries_dic cache from disk."""
    with CACHE_PATH.open("rb") as fp:
        return pickle.load(fp)


def ordered_snapshots(snapshots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mirror the notebook: keep only fiscal-year snapshots and sort them chronologically."""
    return sorted(
        (dict(snapshot) for snapshot in snapshots if snapshot.get("year") is not None),
        key=lambda snapshot: (snapshot.get("year") is None, snapshot.get("year")),
    )


@lru_cache(maxsize=1)
def build_representative_company_panel() -> tuple[dict[str, Any], ...]:
    """Select a deterministic multi-country panel from the notebook cache."""
    cache = load_all_countries_dic_cache()
    by_country: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for entity_key in sorted(cache):
        country, ticker = entity_key.split(":", 1)
        snapshots = ordered_snapshots(cache[entity_key])
        if len(snapshots) < MIN_HISTORY_YEARS:
            continue

        latest_snapshot = snapshots[-1]
        financial_tables = list(latest_snapshot.get("financial_tables") or [])
        if not financial_tables:
            continue
        if int(latest_snapshot.get("statement_row_count") or 0) < 1:
            continue
        if len(by_country[country]) >= COMPANIES_PER_COUNTRY:
            continue

        by_country[country].append(
            {
                "entity_key": entity_key,
                "country": country,
                "ticker": ticker,
                "company_name": str(latest_snapshot.get("company_name") or ticker),
                "snapshots": tuple(snapshots),
            }
        )

    panel = tuple(sample for country in sorted(by_country) for sample in by_country[country])
    if len(panel) < MIN_COMPANY_PANEL_SIZE:
        raise AssertionError(
            f"Expected at least {MIN_COMPANY_PANEL_SIZE} real companies from the notebook cache, "
            f"but found {len(panel)} in {CACHE_PATH}."
        )
    return panel


def build_company_metadata(sample: dict[str, Any], index: int) -> dict[str, str]:
    return {
        "id": sample["entity_key"],
        "name": sample["company_name"],
        "countryId": sample["country"],
        "country": sample["country"].replace("_", " ").title(),
        "sector": SECTOR_CYCLE[index % len(SECTOR_CYCLE)],
    }


def build_latest_record(sample: dict[str, Any], index: int) -> dict[str, Any]:
    ordered = [dict(snapshot) for snapshot in sample["snapshots"]]
    current = dict(ordered[-1])
    history = [dict(snapshot) for snapshot in ordered[:-1]]
    previous = history[-1] if history else None
    current_year = int(current["year"])

    evaluation = evaluate_snapshot(current, prev=previous, history=history)
    analysis = build_m4_company_year_analysis(
        company_id=sample["entity_key"],
        year=current_year,
        normalized_snapshot=current,
        history=history,
    )
    company = build_company_metadata(sample, index)

    return {
        "sample": sample,
        "company": company,
        "current": current,
        "history": history,
        "previous": previous,
        "evaluation": evaluation,
        "analysis": analysis,
        "row": {
            "company": company,
            "metric_row": analysis["metric_row"],
            "insight_row": analysis["insight_row"],
            "analysis_payload": analysis["analysis_payload"],
        },
    }


def build_history_fixture(sample: dict[str, Any], index: int) -> dict[str, Any]:
    company = build_company_metadata(sample, index)
    metric_rows: list[dict[str, Any]] = []

    for snapshot_index, snapshot in enumerate(sample["snapshots"]):
        current = dict(snapshot)
        history = [dict(item) for item in sample["snapshots"][:snapshot_index]]
        metric_rows.append(
            build_m4_company_year_analysis(
                company_id=sample["entity_key"],
                year=int(current["year"]),
                normalized_snapshot=current,
                history=history,
            )["metric_row"]
        )

    return {
        "company": company,
        "metric_rows": metric_rows,
    }


def pick_one_per_country(samples: tuple[dict[str, Any], ...]) -> list[tuple[int, dict[str, Any]]]:
    selected: list[tuple[int, dict[str, Any]]] = []
    seen: set[str] = set()
    for index, sample in enumerate(samples):
        if sample["country"] in seen:
            continue
        seen.add(sample["country"])
        selected.append((index, sample))
    return selected


@unittest.skipUnless(CACHE_PATH.exists(), f"{CACHE_PATH} is required for cache-backed M4 analysis tests.")
class M4AnalysisCacheBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.samples = build_representative_company_panel()
        cls.country_counts = Counter(sample["country"] for sample in cls.samples)
        cls.latest_records = [build_latest_record(sample, index) for index, sample in enumerate(cls.samples)]
        cls.rows = [record["row"] for record in cls.latest_records]
        cls.rows_by_country: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in cls.rows:
            cls.rows_by_country[row["company"]["countryId"]].append(row)
        cls.timeline_fixtures = [build_history_fixture(sample, index) for index, sample in pick_one_per_country(cls.samples)[:12]]
        cls.stress_samples = pick_one_per_country(cls.samples)
        cls.expected_rule_config_version = get_rule_config_version()
        cls.dashboard_year = max(row["metric_row"]["year"] for row in cls.rows)

    def test_notebook_cache_provides_a_broad_multi_country_panel(self) -> None:
        self.assertGreaterEqual(len(self.samples), MIN_COMPANY_PANEL_SIZE)
        self.assertGreaterEqual(len(self.country_counts), 20)
        self.assertGreaterEqual(min(self.country_counts.values()), 4)

        for sample in self.samples:
            with self.subTest(entity_key=sample["entity_key"]):
                snapshots = list(sample["snapshots"])
                years = [int(snapshot["year"]) for snapshot in snapshots]
                latest_snapshot = snapshots[-1]

                self.assertEqual(sample["entity_key"].split(":", 1)[0], sample["country"])
                self.assertEqual(years, sorted(years))
                self.assertGreaterEqual(len(years), MIN_HISTORY_YEARS)
                self.assertEqual(latest_snapshot.get("country"), sample["country"])
                self.assertGreaterEqual(int(latest_snapshot.get("statement_row_count") or 0), 1)
                self.assertTrue(latest_snapshot.get("financial_tables"))

    def test_evaluate_snapshot_returns_public_payloads_for_105_real_companies(self) -> None:
        scored_companies = 0
        projection_status_counts: Counter[str] = Counter()

        for record in self.latest_records:
            with self.subTest(entity_key=record["sample"]["entity_key"]):
                evaluation = record["evaluation"]

                self.assertIn("rule_1_liquidity", evaluation)
                self.assertIn("rule_2_debt", evaluation)
                self.assertIn("rule_3_refinancing", evaluation)
                self.assertNotIn("rule_4_future_looking", evaluation)
                self.assertIn("rule_5_composite", evaluation)
                self.assertIn("rule_5_forward_stress_projection", evaluation)
                self.assertEqual(evaluation["rule_2_debt_service"], evaluation["rule_2_debt"])
                self.assertEqual(evaluation["rule_4_composite"], evaluation["rule_5_composite"])

                for result_key in (
                    "rule_1_liquidity",
                    "rule_2_debt",
                    "rule_3_refinancing",
                    "rule_5_composite",
                ):
                    result = evaluation[result_key]
                    coverage_score = result.get("coverage_score")

                    self.assertIsInstance(result.get("signals"), list)
                    self.assertLessEqual(result["valid_rule_count"], result["total_rule_count"])
                    if coverage_score is not None:
                        self.assertGreaterEqual(coverage_score, 0)
                        self.assertLessEqual(coverage_score, 100)

                composite_score = evaluation["rule_5_composite"].get("score")
                if composite_score is not None:
                    scored_companies += 1
                    self.assertGreaterEqual(composite_score, 0)
                    self.assertLessEqual(composite_score, 100)

                projection_status = evaluation["rule_5_forward_stress_projection"].get("status_code")
                projection_status_counts[str(projection_status)] += 1
                self.assertIn(projection_status, {"ok", "insufficient_history", "projection_unavailable"})

        self.assertGreaterEqual(scored_companies, 100)
        self.assertGreaterEqual(projection_status_counts["ok"], 100)

    def test_evaluate_snapshot_can_skip_future_projection_when_requested(self) -> None:
        for record in self.latest_records[:20]:
            with self.subTest(entity_key=record["sample"]["entity_key"]):
                evaluation = evaluate_snapshot(
                    record["current"],
                    prev=record["previous"],
                    history=record["history"],
                    include_future=False,
                )

                self.assertIn("rule_1_liquidity", evaluation)
                self.assertIn("rule_2_debt", evaluation)
                self.assertIn("rule_3_refinancing", evaluation)
                self.assertIn("rule_5_composite", evaluation)
                self.assertNotIn("rule_4_future_looking", evaluation)
                self.assertNotIn("rule_5_forward_stress_projection", evaluation)

    def test_build_m4_company_year_analysis_keeps_public_fields_consistent(self) -> None:
        observed_risk_states: set[str] = set()
        projection_ok_count = 0

        for record in self.latest_records:
            with self.subTest(entity_key=record["sample"]["entity_key"]):
                company = record["company"]
                metric_row = record["analysis"]["metric_row"]
                insight_row = record["analysis"]["insight_row"]
                analysis_payload = record["analysis"]["analysis_payload"]
                data_quality = insight_row["data_quality"]

                self.assertEqual(metric_row["company_id"], company["id"])
                self.assertEqual(insight_row["company_id"], company["id"])
                self.assertEqual(metric_row["year"], int(record["current"]["year"]))
                self.assertEqual(insight_row["year"], int(record["current"]["year"]))
                self.assertEqual(metric_row["rule_config_version"], self.expected_rule_config_version)
                self.assertEqual(analysis_payload["rule_config_version"], self.expected_rule_config_version)
                self.assertGreaterEqual(metric_row["fragility_score"], 0)
                self.assertLessEqual(metric_row["fragility_score"], 100)
                self.assertGreaterEqual(metric_row["confidence_score"], 0)
                self.assertLessEqual(metric_row["confidence_score"], 100)
                self.assertEqual(insight_row["risk_state"], risk_state(metric_row["fragility_score"]))
                self.assertEqual(insight_row["confidence_level"], confidence_level(metric_row["confidence_score"]))
                self.assertEqual(metric_row["projection_status_code"], analysis_payload["rule_5_forward_stress_projection"]["status_code"])
                self.assertEqual(metric_row["projection_status_label"], analysis_payload["rule_5_forward_stress_projection"]["status_label"])
                self.assertEqual(data_quality, analysis_payload["data_quality"])
                self.assertTrue(insight_row["summary"])
                self.assertLessEqual(len(insight_row["top_risk_drivers"]), 6)
                self.assertLessEqual(len(insight_row["reason_tags"]), 6)
                self.assertTrue(all(driver.get("label") and driver.get("value") for driver in insight_row["top_risk_drivers"]))

                if metric_row["missing_fields"]:
                    self.assertIn("missing:", data_quality["summary"])
                else:
                    self.assertIn("no missing fields", data_quality["summary"])

                observed_risk_states.add(insight_row["risk_state"])
                if metric_row["projection_status_code"] == "ok":
                    projection_ok_count += 1

        self.assertGreaterEqual(len(observed_risk_states), 2)
        self.assertGreaterEqual(projection_ok_count, 100)

    def test_dashboard_aggregations_match_real_multi_country_analysis_rows(self) -> None:
        kpis = build_kpi_summary(self.rows, year=self.dashboard_year)

        self.assertEqual(kpis["companyCount"], len(self.rows))
        self.assertEqual(
            kpis["highFragilityCount"],
            sum(1 for row in self.rows if row["metric_row"]["fragility_score"] >= kpis["highFragilityThreshold"]),
        )
        self.assertEqual(
            kpis["averageConfidence"],
            round(sum(row["metric_row"]["confidence_score"] for row in self.rows) / len(self.rows)),
        )

        for country, rows in self.rows_by_country.items():
            with self.subTest(country=country):
                market = {"id": country, "name": rows[0]["company"]["country"]}
                market_year = max(row["metric_row"]["year"] for row in rows)
                summary = build_market_summary(market, rows, year=market_year)

                self.assertEqual(summary["id"], country)
                self.assertEqual(summary["companyCount"], len(rows))
                self.assertEqual(
                    summary["averageFragility"],
                    round(sum(row["metric_row"]["fragility_score"] for row in rows) / len(rows)),
                )
                self.assertEqual(
                    summary["averageConfidence"],
                    round(sum(row["metric_row"]["confidence_score"] for row in rows) / len(rows)),
                )
                self.assertIn(str(len(rows)), summary["summary"])

    def test_filter_company_analysis_rows_applies_user_visible_filters_and_sorting(self) -> None:
        target_row = next(row for row in self.rows if row["metric_row"]["fragility_score"] >= 60)
        search_term = target_row["company"]["name"][:4].lower()
        asset_bucket = classify_asset_bucket(target_row["metric_row"]["assets"])

        filtered = filter_company_analysis_rows(
            self.rows,
            search=search_term,
            sector=target_row["company"]["sector"],
            asset=asset_bucket,
            fragility_min=target_row["metric_row"]["fragility_score"],
            country_id=target_row["company"]["countryId"],
            sort="confidence_desc",
        )

        self.assertTrue(filtered)
        self.assertIn(target_row["company"]["id"], {row["company"]["id"] for row in filtered})

        ranking = [
            (row["metric_row"]["confidence_score"], row["metric_row"]["fragility_score"])
            for row in filtered
        ]
        self.assertEqual(ranking, sorted(ranking, reverse=True))

        for row in filtered:
            with self.subTest(company_id=row["company"]["id"]):
                self.assertEqual(row["company"]["sector"], target_row["company"]["sector"])
                self.assertEqual(row["company"]["countryId"], target_row["company"]["countryId"])
                self.assertGreaterEqual(row["metric_row"]["fragility_score"], target_row["metric_row"]["fragility_score"])
                self.assertEqual(classify_asset_bucket(row["metric_row"]["assets"]), asset_bucket)

    def test_company_list_and_history_helpers_preserve_real_company_timelines(self) -> None:
        for fixture in self.timeline_fixtures:
            with self.subTest(company_id=fixture["company"]["id"]):
                history_rows = fixture["metric_rows"]
                latest_metric_row = history_rows[-1]

                list_item = build_company_list_item(fixture["company"], latest_metric_row, history_rows)
                snapshot_payload = build_snapshot_payload(latest_metric_row)
                history_point = build_history_point(latest_metric_row)
                spark_window = history_rows[-5:]

                self.assertEqual(list_item["id"], fixture["company"]["id"])
                self.assertEqual(list_item["snapshot"], snapshot_payload)
                self.assertEqual(list_item["sparklineYears"], [row["year"] for row in spark_window])
                self.assertEqual(list_item["sparklineFragility"], [row["fragility_score"] for row in spark_window])
                self.assertEqual(snapshot_payload["fragilityScore"], latest_metric_row["fragility_score"])
                self.assertEqual(snapshot_payload["confidenceScore"], latest_metric_row["confidence_score"])
                self.assertEqual(history_point["year"], latest_metric_row["year"])
                self.assertEqual(history_point["fragility"], latest_metric_row["fragility_score"])
                self.assertEqual(history_point["confidence"], latest_metric_row["confidence_score"])

    def test_find_stress_breakpoint_returns_progressive_real_world_scenarios(self) -> None:
        for index, sample in self.stress_samples:
            with self.subTest(entity_key=sample["entity_key"]):
                result = find_stress_breakpoint(dict(sample["snapshots"][-1]), step=0.25, max_shock=0.75)
                scenario_table = result["scenario_table"]
                shocks = [row["shock"] for row in scenario_table]

                self.assertTrue(scenario_table)
                self.assertEqual(shocks, sorted(shocks))
                self.assertEqual(shocks[0], 0.0)
                self.assertLessEqual(shocks[-1], 0.75)

                for row in scenario_table:
                    self.assertIn("composite_score", row)
                    self.assertIn("current_ratio", row)
                    self.assertIn("breached", row)
                    self.assertIsInstance(row["breached"], list)

                if result["breakpoint_shock"] is None:
                    self.assertEqual(result["breaches"], [])
                    self.assertIn("last_evaluation", result)
                else:
                    self.assertEqual(result["breakpoint_shock"], scenario_table[-1]["shock"])
                    self.assertEqual(result["breaches"], scenario_table[-1]["breached"])
                    self.assertTrue(result["breaches"])


if __name__ == "__main__":
    unittest.main()
