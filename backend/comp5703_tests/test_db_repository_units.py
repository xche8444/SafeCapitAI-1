from __future__ import annotations

import os
import sys
import unittest
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import JSON, Column, Float, Integer, MetaData, String, Table, create_engine, insert
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.repositories import db_repository as repo


class Row(dict):
    def __getattr__(self, name: str):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class DummySession:
    def __enter__(self) -> "DummySession":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def scalar(self, statement) -> int:
        return 1


def fake_artifact_table(country: str) -> Table:
    return Table(
        f"{country}_artifact",
        MetaData(),
        Column("company_code", String),
    )


def artifact_row(**overrides) -> Row:
    row = Row(
        company_code="ABC",
        company_name="ABC Holdings",
        fiscal_year=2026,
        assets=128_000_000_000,
        liabilities=87_500_000_000,
        equity=40_500_000_000,
        fragility_score=79,
        confidence_score=73,
        confidence_level="Solid",
        leverage=0.684,
        current_ratio=0.78,
        intangible_ratio=0.18,
        short_term_debt=29_000_000_000,
        long_term_debt=36_400_000_000,
        total_debt=65_400_000_000,
        payables=13_000_000_000,
        deferred_items=3_900_000_000,
        other_liabilities=5_200_000_000,
        risk_level="elevated",
        risk_state="Under Pressure",
        summary="Liquidity pressure is rising.",
        explanation="AI narrative.",
        reason_tags=[{"label": "Debt", "value": "High"}],
        top_risk_drivers=[{"label": "Liquidity", "value": "Weak"}],
        category_liquidity_score=66.4,
        category_liquidity_label="Watch",
        category_debt_score=71.6,
        category_debt_label="Elevated",
        category_refinancing_score=80.2,
        category_refinancing_label="Fragile",
    )
    row.update(overrides)
    return row


@contextmanager
def patched_repository(rows: tuple[tuple[str, Row], ...] | None = None):
    rows = rows if rows is not None else (("germany", artifact_row()),)
    with patch.object(repo, "_artifact_countries", return_value=["germany"]), patch.object(
        repo,
        "_cached_latest_rows",
        return_value=rows,
    ), patch.object(repo, "SessionLocal", return_value=DummySession()), patch.object(
        repo,
        "_artifact_table",
        side_effect=fake_artifact_table,
    ), patch.object(repo, "_company_name_lookup", return_value={}), patch.object(
        repo,
        "_resolve_sector_cached",
        return_value="Manufacturing",
    ), patch.object(
        repo,
        "_sparklines_for_companies",
        return_value={"ABC": [Row(fiscal_year=2024, fragility_score=60), Row(fiscal_year=2026, fragility_score=79)]},
    ):
        yield


class DbRepositoryUnitTests(unittest.TestCase):
    def test_helper_functions_handle_boundaries_and_fallbacks(self) -> None:
        self.assertEqual(repo._asset_bucket(74.9), "Under $75B")
        self.assertEqual(repo._asset_bucket(75), "$75B-$150B")
        self.assertEqual(repo._asset_bucket(151), "Over $150B")
        self.assertEqual(repo._to_billions(1_250_000_000), 1.2)
        self.assertIsNone(repo._to_billions(None))
        self.assertEqual(repo._round_score(12.34), 12.3)
        self.assertIsNone(repo._round_score(None))
        self.assertEqual(repo._safe_score("42.5"), 42.5)
        self.assertIsNone(repo._safe_score(""))
        self.assertIsNone(repo._safe_score(object()))
        self.assertIsNone(repo._safe_score(float("nan")))
        self.assertEqual(repo._parse_company_id(repo._company_id("germany", "A/B")), ("germany", "A/B"))
        self.assertEqual(repo._empty_scoring_trends("x"), {"companyId": "x", "asOf": None, "categories": []})

        self.assertTrue(repo._config_rule_enabled({"enabled": "yes"}))
        self.assertFalse(repo._config_rule_enabled({"enabled": "off"}))
        self.assertEqual(
            repo._category_label_from_config("liquidity_risk", {"categories": {"liquidity_risk": {"label": "Liquidity"}}}),
            "Liquidity",
        )
        self.assertEqual(
            repo._category_label_from_config("debt", {"category_labels": {"debt": "Debt Profile"}}),
            "Debt Profile",
        )
        self.assertEqual(repo._category_label_from_config("refinancing_risk", {}), "Refinancing Risk")

        self.assertEqual(repo._period_label({"fiscal_year": 2026.0}, 0), "2026")
        self.assertEqual(repo._period_label({"fiscal_year": "FY26"}, 0), "FY26")
        self.assertEqual(repo._period_label({"report_date": datetime(2026, 5, 1, 12, 0)}, 0), "2026-05-01")
        self.assertEqual(repo._period_label({"snapshot_date": date(2026, 5, 2)}, 0), "2026-05-02")
        self.assertEqual(repo._period_label({"as_of": "2026-05-03T00:00:00"}, 0), "2026-05-03")
        self.assertEqual(repo._period_label({"period": "Q1"}, 0), "Q1")
        self.assertEqual(repo._period_label({"id": 99}, 0), "99")
        self.assertEqual(repo._period_label({}, 2), "3")
        self.assertEqual(repo._market_name("united_states"), "United States")
        self.assertEqual(repo._market_name("new_market"), "New Market")
        self.assertEqual(repo._market_coords("unknown"), (0.0, 0.0))
        self.assertEqual(repo._search_terms(" ABC, holdings! "), ["abc", "holdings"])
        self.assertEqual(repo._current_score([]), None)

        with patch.object(repo, "get_rule_config", return_value={"rule_store": []}):
            self.assertEqual(repo._scoring_category_definitions(), [])
        with patch.object(
            repo,
            "get_rule_config",
            return_value={
                "rule_store": {
                    "bad_shape": [],
                    "disabled": {"enabled": "no", "category": "liquidity"},
                    "missing_category": {"label": "No category"},
                    "rule_1": {"category": "debt", "label": "Debt rule"},
                },
                "category_order": "not-a-list",
            },
        ):
            definitions = repo._scoring_category_definitions()
        self.assertEqual(definitions[0]["id"], "debt")
        self.assertEqual(definitions[0]["rules"][0]["label"], "Debt rule")

        with patch.object(repo, "_company_name_lookup", return_value={"ABC": "Lookup Name"}):
            self.assertEqual(repo._company_display_name("germany", "ABC", "Artifact Name"), "Lookup Name")
        with patch.object(repo, "_company_name_lookup", return_value={}):
            self.assertEqual(repo._company_display_name("germany", "ABC", "ABC"), "ABC")

    def test_row_filtering_ranking_and_balance_breakdowns(self) -> None:
        row = artifact_row()
        self.assertTrue(
            repo._row_matches_filters(
                "germany",
                row,
                search="ABC Manufacturing",
                sector="Manufacturing",
                asset="$75B-$150B",
                fragility_min=70,
                confidence_min=70,
                risk_level="Warning",
                country_id="germany",
                resolved_sector="Manufacturing",
            )
        )
        self.assertFalse(
            repo._row_matches_filters(
                "germany",
                row,
                search="",
                sector="Technology",
                asset="All Sizes",
                fragility_min=0,
                confidence_min=0,
                risk_level="All Risk Levels",
                country_id=None,
                resolved_sector="Manufacturing",
            )
        )
        for kwargs in (
            {"country_id": "france", "asset": "All Sizes", "fragility_min": 0, "confidence_min": 0, "risk_level": "All Risk Levels"},
            {"country_id": None, "asset": "Under $75B", "fragility_min": 0, "confidence_min": 0, "risk_level": "All Risk Levels"},
            {"country_id": None, "asset": "All Sizes", "fragility_min": 90, "confidence_min": 0, "risk_level": "All Risk Levels"},
            {"country_id": None, "asset": "All Sizes", "fragility_min": 0, "confidence_min": 90, "risk_level": "All Risk Levels"},
            {"country_id": None, "asset": "All Sizes", "fragility_min": 0, "confidence_min": 0, "risk_level": "stable"},
        ):
            self.assertFalse(
                repo._row_matches_filters(
                    "germany",
                    row,
                    search="",
                    sector="All Industries",
                    resolved_sector="Manufacturing",
                    **kwargs,
                )
            )
        self.assertEqual(repo._normalized_risk_tone("critical", ""), "fragile")
        self.assertEqual(repo._normalized_risk_tone("watch", ""), "warning")
        self.assertEqual(repo._normalized_risk_tone("", ""), "stable")
        self.assertTrue(repo._matches_search("germany", "ABC Holdings", "ABC", "", "Manufacturing"))
        self.assertFalse(repo._matches_search("germany", "ABC Holdings", "ABC", "unmatched", "Manufacturing"))
        self.assertEqual(repo._search_rank("germany", row, "Manufacturing", "ABC")[0], 0)
        self.assertEqual(repo._search_rank("germany", row, "Manufacturing", "AB")[0], 1)
        self.assertEqual(repo._search_rank("germany", row, "Manufacturing", "Hold")[0], 2)
        self.assertEqual(repo._search_rank("germany", row, "Manufacturing", "BC Holdings")[0], 3)
        self.assertEqual(repo._search_rank("germany", row, "Manufacturing", "German")[0], 4)
        self.assertEqual(repo._search_rank("germany", row, "Manufacturing", "Missing")[0], 5)
        self.assertLess(repo._search_rank("germany", row, "Manufacturing", "ABC")[0], 5)

        line_items = {
            "CashAndCashEquivalents": 15_000_000_000,
            "AccountsReceivable": 12_000_000_000,
            "Inventory": 5_000_000_000,
            "NetPPE": 40_000_000_000,
            "GoodwillAndOtherIntangibleAssets": 10_000_000_000,
            "CurrentDebt": 20_000_000_000,
            "LongTermDebt": 35_000_000_000,
            "AccountsPayable": 8_000_000_000,
            "DeferredRevenue": 2_000_000_000,
            "CommonStockEquity": 9_000_000_000,
            "RetainedEarnings": 11_000_000_000,
        }
        assets, liabilities, equity = repo._build_balance_breakdowns(row, line_items)
        self.assertEqual(assets["cash"], 15.0)
        self.assertEqual(liabilities["otherLiabilities"], 5.2)
        self.assertGreater(equity["otherEquity"], 0)
        _, fallback_liabilities, _ = repo._build_balance_breakdowns(artifact_row(other_liabilities=None), {"CurrentDebt": 20_000_000_000})
        self.assertGreater(fallback_liabilities["otherLiabilities"], 0)

        sortable = [("germany", artifact_row(company_code="A", assets=1, fragility_score=10), "x"), ("germany", row, "x")]
        self.assertEqual(repo._sort_company_rows(sortable, "fragility_desc")[0][1]["company_code"], "ABC")
        self.assertEqual(repo._current_score([{"score": None}, {"score": "88"}]), 88.0)
        self.assertEqual(repo._score_history_for_column([{"fiscal_year": 2025, "score": 60}], "missing"), [])
        self.assertEqual(repo._score_history_for_column([{"fiscal_year": 2025, "score": ""}], "score"), [])
        self.assertEqual(repo._sparklines_for_companies(None, "germany", []), {})

    def test_public_dashboard_repository_functions_with_mocked_storage(self) -> None:
        row = artifact_row()
        with patched_repository((("germany", row),)):
            self.assertEqual(repo.list_markets()[0]["companyCount"], 1)
            self.assertEqual(repo.get_market_detail(market_id="germany", year=2026)["averageFragility"], 79)
            self.assertIsNone(repo.get_market_detail(market_id="unknown", year=2026))
            self.assertEqual(
                repo.get_kpis(
                    year=2026,
                    search="ABC",
                    sector="Manufacturing",
                    asset="$75B-$150B",
                    fragility_min=1,
                    confidence_min=1,
                    risk_level="Warning",
                    country_id="germany",
                )["companyCount"],
                1,
            )
            companies = repo.list_companies(
                year=2026,
                search="ABC",
                sector="All Industries",
                asset="All Sizes",
                fragility_min=0,
                confidence_min=0,
                risk_level="All Risk Levels",
                country_id=None,
                sort="fragility_desc",
                limit=10,
                offset=0,
            )
            self.assertEqual(companies[0]["id"], "germany:ABC")
            self.assertEqual(companies[0]["sparklineYears"], [2024, 2026])
            self.assertEqual(repo.list_market_companies(market_id="germany", year=2026, search="", sector="All Industries", asset="All Sizes")[0]["stockCode"], "ABC")
            self.assertIsNone(repo.list_market_companies(market_id="unknown", year=2026, search="", sector="All Industries", asset="All Sizes"))

        class CountingSession(DummySession):
            def __init__(self) -> None:
                self.calls = 0

            def scalar(self, statement) -> int:
                self.calls += 1
                return 0 if self.calls == 1 else 2

        reference = Table("companies", MetaData(), Column("market_id", String))
        with patch.object(repo, "_artifact_countries", return_value=["germany"]), patch.object(repo, "_company_reference_table", return_value=reference), patch.object(
            repo,
            "_artifact_table",
            side_effect=fake_artifact_table,
        ), patch.object(repo, "SessionLocal", return_value=CountingSession()):
            self.assertEqual(repo.list_markets()[0]["companyCount"], 2)

    def test_company_level_repository_functions_with_mocked_storage(self) -> None:
        current = artifact_row()
        previous = artifact_row(fiscal_year=2025, assets=120_000_000_000, liabilities=80_000_000_000, equity=40_000_000_000)
        with patched_repository((("germany", current),)), patch.object(repo, "_company_row_for_year", return_value=current), patch.object(
            repo,
            "_previous_company_row",
            return_value=previous,
        ), patch.object(
            repo,
            "_company_history_rows",
            return_value=[previous, current],
        ), patch.object(
            repo,
            "_line_items_for_balance_sheet",
            return_value={"CashAndCashEquivalents": 1_000_000_000, "CurrentDebt": 2_000_000_000},
        ), patch.object(
            repo,
            "_available_years",
            return_value=[2025, 2026],
        ), patch.object(
            repo,
            "_available_sectors",
            return_value=["Manufacturing"],
        ):
            detail = repo.get_company_detail(company_id="germany:ABC", year=2026)
            self.assertEqual(detail["name"], "ABC Holdings")
            insight = repo.get_company_insight(company_id="germany:ABC", year=2026)
            self.assertEqual(insight["previousFiscalYear"], 2025)
            history = repo.get_company_history(company_id="germany:ABC", from_year=2026, to_year=2026)
            self.assertEqual(len(history), 1)
            report_history = repo.get_company_report_history(company_id="germany:ABC", from_year=None, to_year=2026)
            self.assertEqual(report_history[-1]["liquidityLabel"], "Watch")
            balance = repo.get_company_balance_sheet(company_id="germany:ABC", year=2026)
            self.assertEqual(balance["companyId"], "germany:ABC")
            self.assertEqual(repo.get_filters()["sectors"], ["Manufacturing"])
            initial = repo.get_dashboard_initial(year=2026)
            self.assertEqual(initial["defaultCompanyId"], "germany:ABC")
            overview = repo.get_dashboard_overview(year=2026)
            self.assertEqual(overview["companyDetail"]["id"], "germany:ABC")

        with patched_repository(()), patch.object(repo, "_artifact_countries", return_value=[]), patch.object(repo, "_available_years", return_value=[]), patch.object(
            repo,
            "_available_sectors",
            return_value=[],
        ):
            empty_initial = repo.get_dashboard_initial(year=2030)
            self.assertEqual(empty_initial["companies"], [])
            self.assertIsNone(repo.get_company_detail(company_id="missing:ABC", year=2026))
            self.assertIsNone(repo.get_company_insight(company_id="missing:ABC", year=2026))
            self.assertIsNone(repo.get_company_history(company_id="missing:ABC", from_year=None, to_year=None))
            self.assertIsNone(repo.get_company_report_history(company_id="missing:ABC", from_year=None, to_year=None))
            self.assertIsNone(repo.get_company_balance_sheet(company_id="missing:ABC", year=2026))
            self.assertEqual(repo.get_company_category_score_snapshots(company_ids=["bad-id", "missing:ABC"]), {})

        with patch.object(repo, "get_dashboard_initial", return_value={"defaultCompanyId": None, "year": 2030}):
            self.assertIsNone(repo.get_dashboard_overview(year=2030)["companyDetail"])

    def test_scoring_trends_and_category_snapshots(self) -> None:
        category_defs = [
            {
                "id": "liquidity",
                "label": "Liquidity",
                "rules": [{"id": "current_ratio", "label": "Current ratio", "description": "Liquidity rule"}],
            }
        ]
        trend_rows = [
            Row(fiscal_year=2025, category_liquidity_score=60, current_ratio_score=55),
            Row(fiscal_year=2026, category_liquidity_score=72, current_ratio_score=70),
        ]
        with patched_repository(), patch.object(repo, "_scoring_category_definitions", return_value=category_defs), patch.object(
            repo,
            "_recent_scoring_artifact_rows",
            return_value=trend_rows,
        ):
            trends = repo.get_company_scoring_trends(company_id="germany:ABC", limit=2)
            self.assertEqual(trends["asOf"], "2026")
            self.assertEqual(trends["categories"][0]["rules"][0]["currentScore"], 70.0)

        self.assertEqual(repo.get_company_scoring_trends(company_id="bad-id", limit=2)["categories"], [])

    def test_sql_backed_helpers_exercise_repository_query_paths(self) -> None:
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            future=True,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
        metadata = MetaData()
        artifact = Table(
            "germany_artifact",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("company_code", String),
            Column("company_name", String),
            Column("fiscal_year", Integer),
            Column("report_date", String),
            Column("assets", Float),
            Column("liabilities", Float),
            Column("equity", Float),
            Column("fragility_score", Integer),
            Column("confidence_score", Integer),
            Column("confidence_level", String),
            Column("leverage", Float),
            Column("current_ratio", Float),
            Column("intangible_ratio", Float),
            Column("short_term_debt", Float),
            Column("long_term_debt", Float),
            Column("total_debt", Float),
            Column("payables", Float),
            Column("deferred_items", Float),
            Column("other_liabilities", Float),
            Column("risk_level", String),
            Column("risk_state", String),
            Column("summary", String),
            Column("explanation", String),
            Column("reason_tags", JSON),
            Column("top_risk_drivers", JSON),
            Column("category_liquidity_score", Float),
            Column("category_liquidity_label", String),
            Column("category_debt_score", Float),
            Column("category_debt_label", String),
            Column("category_refinancing_score", Float),
            Column("category_refinancing_label", String),
            Column("current_ratio_score", Float),
        )
        companies = Table(
            "companies",
            metadata,
            Column("market_id", String),
            Column("name", String),
            Column("sector", String),
        )
        company_years = Table(
            "germany_company_years",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("stock_code", String),
            Column("stock_name", String),
            Column("fiscal_year", Integer),
            Column("financial_table", String),
        )
        line_items = Table(
            "germany_line_items",
            metadata,
            Column("company_year_id", Integer),
            Column("feature", String),
            Column("value", Float),
        )
        metadata.create_all(engine)
        rows = [
            {
                **artifact_row(id=1, fiscal_year=2025, assets=120_000_000_000, fragility_score=65),
                "report_date": "2025-12-31",
                "current_ratio_score": 58.0,
            },
            {
                **artifact_row(id=2, fiscal_year=2026, assets=128_000_000_000, fragility_score=79),
                "report_date": "2026-12-31",
                "current_ratio_score": 72.0,
            },
            {
                **artifact_row(
                    id=3,
                    company_code="XYZ",
                    company_name="XYZ Bank",
                    fiscal_year=2026,
                    assets=220_000_000_000,
                    fragility_score=30,
                    category_liquidity_score=None,
                    current_ratio_score=None,
                ),
                "report_date": "2026-12-31",
            },
        ]
        with engine.begin() as connection:
            connection.execute(insert(artifact), rows)
            connection.execute(insert(companies), [{"market_id": "germany", "name": "ABC Holdings", "sector": "Manufacturing"}])
            connection.execute(
                insert(company_years),
                [
                    {"id": 10, "stock_code": "ABC", "stock_name": "ABC From Source", "fiscal_year": 2026, "financial_table": "Balance Sheet"},
                    {"id": 11, "stock_code": "ABC", "stock_name": "ABC From Source", "fiscal_year": 2025, "financial_table": "Balance Sheet"},
                ],
            )
            connection.execute(
                insert(line_items),
                [
                    {"company_year_id": 10, "feature": "CashAndCashEquivalents", "value": 10_000_000_000},
                    {"company_year_id": 10, "feature": "CurrentDebt", "value": 20_000_000_000},
                    {"company_year_id": 10, "feature": "CommonStockEquity", "value": 15_000_000_000},
                ],
            )

        cached_functions = (
            repo._artifact_table,
            repo._company_reference_table,
            repo._company_year_table,
            repo._line_item_table,
            repo._company_name_lookup,
            repo._cached_latest_rows,
            repo._sector_lookup,
        )
        for function in cached_functions:
            function.cache_clear()
        try:
            with patch.object(repo, "engine", engine), patch.object(repo, "SessionLocal", session_factory), patch.object(
                repo,
                "_artifact_countries",
                return_value=["germany"],
            ):
                with session_factory() as session:
                    latest_rows = repo._artifact_rows_for_year(session, year=2026)
                    fallback_rows = repo._artifact_rows_for_year(session, year=1900)
                    self.assertEqual(len(latest_rows), 2)
                    self.assertEqual(len(fallback_rows), 2)
                    self.assertEqual(repo._resolve_sector(session, "germany", "ABC Holdings"), "Manufacturing")
                    self.assertEqual(repo._available_sectors(session), ["Manufacturing"])
                    self.assertEqual(repo._line_items_for_balance_sheet(session, "germany", "ABC", 2026)["CurrentDebt"], 20_000_000_000)
                    self.assertEqual(len(repo._company_history_rows(session, "germany", "ABC")), 2)
                    self.assertEqual(len(repo._recent_scoring_artifact_rows(session, "germany", "ABC", score_column_names=["category_liquidity_score", "current_ratio_score"], limit=2)), 2)
                    self.assertEqual(len(repo._sparkline_rows(session, "germany", "ABC")), 2)
                    grouped = repo._sparklines_for_companies(session, "germany", ["ABC", "XYZ"])
                    self.assertEqual(sorted(grouped), ["ABC", "XYZ"])
                    self.assertEqual(repo._company_row_for_year(session, "germany", "ABC", 2026)["fiscal_year"], 2026)
                    self.assertEqual(repo._company_row_for_year(session, "germany", "ABC", 1900)["fiscal_year"], 2026)
                    self.assertEqual(repo._previous_company_row(session, "germany", "ABC", 2026)["fiscal_year"], 2025)

                self.assertEqual(repo._company_name_lookup("germany")["ABC"], "ABC From Source")
                self.assertEqual(repo._cached_latest_rows(2026, None)[0][0], "germany")
                self.assertEqual(repo._sector_lookup()[("germany", "ABC Holdings")], "Manufacturing")
                self.assertEqual(repo._resolve_sector_cached("germany", "missing"), repo.FINANCIAL_SECTOR)
                snapshots = repo.get_company_category_score_snapshots(company_ids=["germany:ABC", "bad-id", "germany:ABC", "unknown:ABC"])
                self.assertEqual(snapshots["germany:ABC"]["categoryScores"]["liquidity"], 66.4)
        finally:
            for function in cached_functions:
                function.cache_clear()


if __name__ == "__main__":
    unittest.main()
