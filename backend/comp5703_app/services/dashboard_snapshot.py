from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from comp5703_app.repositories import db_repository
from comp5703_app.services.canonical_companies import canonical_filter_report, filter_canonical_companies

DEFAULT_SNAPSHOT_PATH = Path(os.getenv("COMP5703_DASHBOARD_SNAPSHOT_PATH", "/app/data/comp5703_dashboard_snapshot.json"))

EUROPE_MARKETS = [
    "united_kingdom",
    "germany",
    "france",
    "italy",
    "netherlands",
    "spain",
    "switzerland",
    "turkey",
]


def snapshot_path(path: str | Path | None = None) -> Path:
    return Path(path) if path else DEFAULT_SNAPSHOT_PATH


def _unique_companies(companies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for company in companies:
        company_id = str(company.get("id") or "")
        if not company_id or company_id in seen:
            continue
        seen.add(company_id)
        unique.append(company)
    return unique


def _companies_for_market(*, market_id: str, year: int, limit: int) -> list[dict[str, Any]]:
    return db_repository.list_companies(
        year=year,
        search="",
        sector="All Industries",
        asset="All Sizes",
        fragility_min=0,
        confidence_min=0,
        risk_level="All Risk Levels",
        country_id=market_id,
        sort="assets_desc",
        limit=limit,
        offset=0,
    )


def _sort_by_assets(companies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        companies,
        key=lambda company: float((company.get("snapshot") or {}).get("assets") or 0.0),
        reverse=True,
    )


def _market_counts(companies: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for company in companies:
        market_id = str(company.get("countryId") or "")
        if market_id:
            counts[market_id] = counts.get(market_id, 0) + 1
    return counts


def _snapshot_markets(companies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts = _market_counts(companies)
    markets = []
    for market in db_repository.list_markets():
        market_id = str(market.get("id") or "")
        if market_id not in counts:
            continue
        markets.append({**market, "companyCount": counts[market_id]})
    return markets


def _company_payloads(companies: list[dict[str, Any]], *, year: int) -> dict[str, dict[str, Any]]:
    details: dict[str, Any] = {}
    insights: dict[str, Any] = {}
    histories: dict[str, Any] = {}
    balance_sheets: dict[str, Any] = {}
    scoring_trends: dict[str, Any] = {}

    for company in companies:
        company_id = str(company["id"])
        detail = db_repository.get_company_detail(company_id=company_id, year=year)
        insight = db_repository.get_company_insight(company_id=company_id, year=year)
        history = db_repository.get_company_history(company_id=company_id, from_year=None, to_year=None)
        balance_sheet = db_repository.get_company_balance_sheet(company_id=company_id, year=year)
        scoring = db_repository.get_company_scoring_trends(company_id=company_id)

        if detail is not None:
            details[company_id] = detail
        if insight is not None:
            insights[company_id] = insight
        if history is not None:
            histories[company_id] = history
        if balance_sheet is not None:
            balance_sheets[company_id] = balance_sheet
        scoring_trends[company_id] = scoring

    return {
        "details": details,
        "insights": insights,
        "histories": histories,
        "balanceSheets": balance_sheets,
        "scoringTrends": scoring_trends,
    }


def build_dashboard_snapshot(
    *,
    year: int = 2026,
    us_limit: int = 50,
    europe_limit: int = 50,
    australia_limit: int = 20,
    europe_country_limit: int = 15,
) -> dict[str, Any]:
    us_companies = _companies_for_market(market_id="united_states", year=year, limit=us_limit)
    australia_companies = _companies_for_market(market_id="australia", year=year, limit=australia_limit)

    europe_candidates: list[dict[str, Any]] = []
    for market_id in EUROPE_MARKETS:
        europe_candidates.extend(_companies_for_market(market_id=market_id, year=year, limit=europe_country_limit))
    europe_companies = _sort_by_assets(_unique_companies(europe_candidates))[:europe_limit]

    raw_companies = _unique_companies([*us_companies, *europe_companies, *australia_companies])
    canonical_report = canonical_filter_report(raw_companies)
    companies = _unique_companies(list(filter_canonical_companies(raw_companies)))
    payloads = _company_payloads(companies, year=year)

    return {
        "version": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "year": year,
        "targets": {
            "unitedStates": {"requested": us_limit, "actual": len(us_companies)},
            "europe": {"requested": europe_limit, "actual": len(europe_companies), "markets": EUROPE_MARKETS},
            "australia": {"requested": australia_limit, "actual": len(australia_companies)},
        },
        "canonicalFilter": canonical_report,
        "markets": _snapshot_markets(companies),
        "companies": companies,
        **payloads,
    }


def write_dashboard_snapshot(snapshot: dict[str, Any], path: str | Path | None = None) -> Path:
    output_path = snapshot_path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(f"{output_path.suffix}.tmp")
    temp_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    temp_path.replace(output_path)
    return output_path


def export_dashboard_snapshot(
    *,
    year: int = 2026,
    us_limit: int = 50,
    europe_limit: int = 50,
    australia_limit: int = 20,
    europe_country_limit: int = 15,
    path: str | Path | None = None,
) -> dict[str, Any]:
    snapshot = build_dashboard_snapshot(
        year=year,
        us_limit=us_limit,
        europe_limit=europe_limit,
        australia_limit=australia_limit,
        europe_country_limit=europe_country_limit,
    )
    output_path = write_dashboard_snapshot(snapshot, path)
    return {
        "status": "success",
        "path": str(output_path),
        "year": snapshot["year"],
        "targets": snapshot["targets"],
        "companyCount": len(snapshot["companies"]),
        "marketCount": len(snapshot["markets"]),
    }
