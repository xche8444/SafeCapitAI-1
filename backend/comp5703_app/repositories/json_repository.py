from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Any, Optional

from comp5703_app.languages import language_options
from comp5703_app.repositories import db_repository
from comp5703_app.services.canonical_companies import filter_canonical_companies
from comp5703_app.services.dashboard_snapshot import snapshot_path

ASSET_BUCKETS = ["All Sizes", "Under $75B", "$75B-$150B", "Over $150B"]
RISK_LEVEL_FILTERS = ["All Risk Levels", "Fragile", "Warning", "Stable"]
DATA_SOURCE_ENV = "COMP5703_DASHBOARD_DATA_SOURCE"


@lru_cache(maxsize=1)
def _database_has_artifacts() -> bool:
    try:
        return bool(db_repository.list_markets())
    except Exception:
        return False


def _use_snapshot_source() -> bool:
    source = os.getenv(DATA_SOURCE_ENV, "snapshot").strip().lower()
    if source in {"db", "database", "postgres", "postgresql"}:
        return False
    if source == "auto":
        return not _database_has_artifacts()
    return True


def snapshot_version() -> str:
    path = snapshot_path()
    try:
        stat = path.stat()
    except FileNotFoundError:
        return "db"
    return f"{stat.st_mtime_ns}:{stat.st_size}"


@lru_cache(maxsize=4)
def _load_snapshot(version: str) -> Optional[dict[str, Any]]:
    path = snapshot_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _snapshot() -> Optional[dict[str, Any]]:
    if not _use_snapshot_source():
        return None
    return _load_snapshot(snapshot_version())


def _companies() -> list[dict[str, Any]]:
    data = _snapshot()
    companies = list(data.get("companies") or []) if data else []
    return list(filter_canonical_companies(companies))


def _asset_bucket(assets: float) -> str:
    if assets < 75:
        return "Under $75B"
    if assets <= 150:
        return "$75B-$150B"
    return "Over $150B"


def _normalize_search_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _search_terms(search: str) -> list[str]:
    return [term for term in _normalize_search_text(search).split() if term]


def _risk_tone(company: dict[str, Any]) -> str:
    level = str(company.get("riskLevel") or "").strip().lower()
    state = str(company.get("riskState") or "").strip().lower()
    if level in {"fragile", "high", "critical"} or state == "fragile":
        return "fragile"
    if level in {"elevated", "watch", "warning"} or state in {"under pressure", "warning"}:
        return "warning"
    return "stable"


def _matches(
    company: dict[str, Any],
    *,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int,
    risk_level: str,
    country_id: Optional[str],
) -> bool:
    if country_id and company.get("countryId") != country_id:
        return False
    if sector != "All Industries" and company.get("sector") != sector:
        return False

    snapshot = company.get("snapshot") or {}
    assets = float(snapshot.get("assets") or 0.0)
    if asset != "All Sizes" and _asset_bucket(assets) != asset:
        return False
    if int(snapshot.get("fragilityScore") or snapshot.get("fragility") or 0) < fragility_min:
        return False
    if int(snapshot.get("confidenceScore") or snapshot.get("confidence") or 0) < confidence_min:
        return False
    if risk_level != "All Risk Levels" and _risk_tone(company) != risk_level.strip().lower():
        return False

    terms = _search_terms(search)
    if not terms:
        return True
    haystack = _normalize_search_text(
        " ".join(
            str(company.get(key) or "")
            for key in ("name", "stockCode", "country", "sector")
        )
    )
    return all(term in haystack for term in terms)


def _filtered_companies(
    *,
    year: int,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int,
    risk_level: str,
    country_id: Optional[str],
) -> list[dict[str, Any]]:
    return [
        company
        for company in _companies()
        if _matches(
            company,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=fragility_min,
            confidence_min=confidence_min,
            risk_level=risk_level,
            country_id=country_id,
        )
    ]


def _sort_companies(companies: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    def scores(company: dict[str, Any]) -> tuple[float, float, float]:
        snapshot = company.get("snapshot") or {}
        return (
            float(snapshot.get("fragilityScore") or snapshot.get("fragility") or 0.0),
            float(snapshot.get("assets") or 0.0),
            float(snapshot.get("confidenceScore") or snapshot.get("confidence") or 0.0),
        )

    if sort == "fragility_asc":
        return sorted(companies, key=lambda company: (scores(company)[0], scores(company)[1]))
    if sort == "assets_desc":
        return sorted(companies, key=lambda company: (scores(company)[1], scores(company)[0]), reverse=True)
    if sort == "assets_asc":
        return sorted(companies, key=lambda company: (scores(company)[1], scores(company)[0]))
    if sort == "confidence_desc":
        return sorted(companies, key=lambda company: (scores(company)[2], scores(company)[0]), reverse=True)
    if sort == "confidence_asc":
        return sorted(companies, key=lambda company: (scores(company)[2], scores(company)[0]))
    return sorted(companies, key=lambda company: (scores(company)[0], scores(company)[1]), reverse=True)


def _average(values: list[int]) -> int:
    return round(sum(values) / len(values)) if values else 0


def list_markets() -> list[dict]:
    data = _snapshot()
    if data is None:
        return db_repository.list_markets()
    counts: dict[str, int] = {}
    for company in _companies():
        market_id = str(company.get("countryId") or "")
        if market_id:
            counts[market_id] = counts.get(market_id, 0) + 1
    markets: list[dict] = []
    for market in data.get("markets") or []:
        market_id = str(market.get("id") or "")
        if market_id not in counts:
            continue
        markets.append({**market, "companyCount": counts[market_id]})
    return markets


def get_market_detail(*, market_id: str, year: int) -> Optional[dict]:
    data = _snapshot()
    if data is None:
        return db_repository.get_market_detail(market_id=market_id, year=year)

    market = next((item for item in list_markets() if item.get("id") == market_id), None)
    if market is None:
        return None

    companies = [company for company in _companies() if company.get("countryId") == market_id]
    fragility_scores = [
        int((company.get("snapshot") or {}).get("fragilityScore") or (company.get("snapshot") or {}).get("fragility") or 0)
        for company in companies
    ]
    confidence_scores = [
        int((company.get("snapshot") or {}).get("confidenceScore") or (company.get("snapshot") or {}).get("confidence") or 0)
        for company in companies
    ]
    return {
        **market,
        "companyCount": len(companies),
        "averageFragility": _average(fragility_scores),
        "averageConfidence": _average(confidence_scores),
        "highFragilityCount": sum(1 for score in fragility_scores if score >= 80),
        "summary": f"{market['name']} has {len(companies)} selected companies in the dashboard snapshot.",
    }


def list_market_companies(*, market_id: str, year: int, search: str, sector: str, asset: str) -> Optional[list[dict]]:
    if _snapshot() is None:
        return db_repository.list_market_companies(market_id=market_id, year=year, search=search, sector=sector, asset=asset)
    if market_id not in {market.get("id") for market in list_markets()}:
        return None
    return [
        {
            "id": company["id"],
            "stockCode": company.get("stockCode"),
            "name": company["name"],
            "sector": company["sector"],
            "riskLevel": company["riskLevel"],
            "riskState": company["riskState"],
            "snapshot": company["snapshot"],
        }
        for company in list_companies(
            year=year,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=0,
            confidence_min=0,
            risk_level="All Risk Levels",
            country_id=market_id,
            sort="fragility_desc",
            limit=200,
            offset=0,
        )
    ]


def get_kpis(
    *,
    year: int,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int,
    risk_level: str,
    country_id: Optional[str],
) -> dict:
    if _snapshot() is None:
        return db_repository.get_kpis(
            year=year,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=fragility_min,
            confidence_min=confidence_min,
            risk_level=risk_level,
            country_id=country_id,
        )
    companies = _filtered_companies(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        confidence_min=confidence_min,
        risk_level=risk_level,
        country_id=country_id,
    )
    fragility_scores = [int((company.get("snapshot") or {}).get("fragilityScore") or 0) for company in companies]
    confidence_scores = [int((company.get("snapshot") or {}).get("confidenceScore") or 0) for company in companies]
    return {
        "year": year,
        "companyCount": len(companies),
        "highFragilityCount": sum(1 for score in fragility_scores if score >= 80),
        "highFragilityThreshold": 80,
        "averageConfidence": _average(confidence_scores),
    }


def list_companies(
    *,
    year: int,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int,
    risk_level: str,
    country_id: Optional[str],
    sort: str,
    limit: int,
    offset: int,
) -> list[dict]:
    if _snapshot() is None:
        return db_repository.list_companies(
            year=year,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=fragility_min,
            confidence_min=confidence_min,
            risk_level=risk_level,
            country_id=country_id,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    companies = _filtered_companies(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        confidence_min=confidence_min,
        risk_level=risk_level,
        country_id=country_id,
    )
    sorted_companies = _sort_companies(companies, sort)
    return sorted_companies[offset : offset + limit]


def _lookup(section: str, company_id: str) -> Any:
    data = _snapshot()
    if data is None:
        return None
    return (data.get(section) or {}).get(company_id)


def get_company_detail(*, company_id: str, year: int) -> Optional[dict]:
    return _lookup("details", company_id) or db_repository.get_company_detail(company_id=company_id, year=year)


def get_company_insight(*, company_id: str, year: int) -> Optional[dict]:
    return _lookup("insights", company_id) or db_repository.get_company_insight(company_id=company_id, year=year)


def get_company_history(*, company_id: str, from_year: Optional[int], to_year: Optional[int]) -> Optional[list[dict]]:
    history = _lookup("histories", company_id)
    if history is None:
        return db_repository.get_company_history(company_id=company_id, from_year=from_year, to_year=to_year)
    if from_year is not None:
        history = [point for point in history if int(point.get("year") or 0) >= from_year]
    if to_year is not None:
        history = [point for point in history if int(point.get("year") or 0) <= to_year]
    return history


def get_company_scoring_trends(*, company_id: str, limit: int = 5) -> dict:
    trends = _lookup("scoringTrends", company_id)
    if trends is None:
        return db_repository.get_company_scoring_trends(company_id=company_id, limit=limit)
    return trends


def get_company_balance_sheet(*, company_id: str, year: int) -> Optional[dict]:
    return _lookup("balanceSheets", company_id) or db_repository.get_company_balance_sheet(company_id=company_id, year=year)


def get_filters() -> dict:
    data = _snapshot()
    if data is None:
        return db_repository.get_filters()
    companies = _companies()
    sectors = sorted({str(company.get("sector") or "") for company in companies if str(company.get("sector") or "").strip()})
    years = sorted(
        {
            int((company.get("snapshot") or {}).get("year"))
            for company in companies
            if str((company.get("snapshot") or {}).get("year") or "").strip()
        }
    )
    return {
        "years": years or [int(data.get("year") or 2026)],
        "sectors": sectors,
        "assetBuckets": ASSET_BUCKETS,
        "riskLevels": RISK_LEVEL_FILTERS,
        "languages": language_options(),
    }


def get_dashboard_initial(*, year: int) -> dict:
    if _snapshot() is None:
        return db_repository.get_dashboard_initial(year=year)
    companies = list_companies(
        year=year,
        search="",
        sector="All Industries",
        asset="All Sizes",
        fragility_min=0,
        confidence_min=0,
        risk_level="All Risk Levels",
        country_id=None,
        sort="assets_desc",
        limit=120,
        offset=0,
    )
    default_company_id = str(companies[0]["id"]) if companies else ""
    default_market_id = str(companies[0]["countryId"]) if companies else ""
    return {
        "year": year,
        "defaultMarketId": default_market_id,
        "defaultCompanyId": default_company_id,
        "kpis": get_kpis(
            year=year,
            search="",
            sector="All Industries",
            asset="All Sizes",
            fragility_min=0,
            confidence_min=0,
            risk_level="All Risk Levels",
            country_id=None,
        ),
        "filters": get_filters(),
        "marketSummary": get_market_detail(market_id=default_market_id, year=year) if default_market_id else {
            "id": "",
            "name": "",
            "companyCount": 0,
            "averageFragility": 0,
            "averageConfidence": 0,
            "highFragilityCount": 0,
            "summary": "No data available.",
        },
        "companies": companies,
    }


def get_dashboard_overview(*, year: int) -> dict:
    if _snapshot() is None:
        return db_repository.get_dashboard_overview(year=year)
    initial = get_dashboard_initial(year=year)
    company_id = initial["defaultCompanyId"]
    return {
        **initial,
        "companyDetail": get_company_detail(company_id=company_id, year=year) if company_id else None,
        "companyInsight": get_company_insight(company_id=company_id, year=year) if company_id else None,
        "companyHistory": get_company_history(company_id=company_id, from_year=None, to_year=None) if company_id else [],
        "companyBalanceSheet": get_company_balance_sheet(company_id=company_id, year=year) if company_id else None,
    }
