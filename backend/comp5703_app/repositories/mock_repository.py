from __future__ import annotations

from typing import Optional

from comp5703_app.services import mock_data


def _with_risk_fields(company: dict) -> dict:
    snapshot = company.get("snapshot") or {}
    fragility = int(snapshot.get("fragilityScore") or snapshot.get("fragility") or 0)
    return {
        **company,
        "riskLevel": company.get("riskLevel") or mock_data._risk_level(fragility),
        "riskState": company.get("riskState") or mock_data._risk_state(fragility),
    }


def list_markets() -> list[dict]:
    return mock_data.get_markets()


def get_market_detail(*, market_id: str, year: int) -> Optional[dict]:
    return mock_data.get_market_detail(market_id=market_id, year=year)


def list_market_companies(*, market_id: str, year: int, search: str, sector: str, asset: str) -> Optional[list[dict]]:
    companies = mock_data.get_market_companies(market_id=market_id, year=year, search=search, sector=sector, asset=asset)
    if companies is None:
        return None
    return [_with_risk_fields(company) for company in companies]


def get_kpis(
    *,
    year: int,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int = 0,
    risk_level: str = "All Risk Levels",
    country_id: Optional[str] = None,
) -> dict:
    return mock_data.get_kpis(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        country_id=country_id,
    )


def list_companies(
    *,
    year: int,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int = 0,
    risk_level: str = "All Risk Levels",
    country_id: Optional[str] = None,
    sort: str,
    limit: int,
    offset: int,
) -> list[dict]:
    companies = mock_data.get_company_list(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        country_id=country_id,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return [_with_risk_fields(company) for company in companies]


def get_company_detail(*, company_id: str, year: int) -> Optional[dict]:
    return mock_data.get_company_detail(company_id=company_id, year=year)


def get_company_insight(*, company_id: str, year: int) -> Optional[dict]:
    return mock_data.get_company_insight(company_id=company_id, year=year)


def get_company_history(*, company_id: str, from_year: Optional[int], to_year: Optional[int]) -> Optional[list[dict]]:
    return mock_data.get_company_history(company_id=company_id, from_year=from_year, to_year=to_year)


def get_company_scoring_trends(*, company_id: str, limit: int = 5) -> dict:
    return {"companyId": company_id, "asOf": None, "categories": []}


def get_company_balance_sheet(*, company_id: str, year: int) -> Optional[dict]:
    return mock_data.get_company_balance_sheet(company_id=company_id, year=year)


def get_filters() -> dict:
    return mock_data.get_filter_metadata()


def get_dashboard_overview(*, year: int) -> dict:
    overview = mock_data.get_dashboard_overview(year=year)
    return {**overview, "companies": [_with_risk_fields(company) for company in overview["companies"]]}


def get_dashboard_initial(*, year: int) -> dict:
    overview = mock_data.get_dashboard_overview(year=year)
    return {
        "year": overview["year"],
        "defaultMarketId": overview["defaultMarketId"],
        "defaultCompanyId": overview["defaultCompanyId"],
        "kpis": overview["kpis"],
        "filters": overview["filters"],
        "marketSummary": overview["marketSummary"],
        "companies": [_with_risk_fields(company) for company in overview["companies"]],
    }
