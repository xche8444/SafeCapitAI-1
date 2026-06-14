from __future__ import annotations

from typing import Optional

from comp5703_app.cache import cache
from comp5703_app.repositories import json_repository as repository

SHORT_TTL = 300
MEDIUM_TTL = 900


def _key(name: str, **kwargs: object) -> str:
    parts = [name, f"snapshot={repository.snapshot_version()}"]
    for key in sorted(kwargs):
        parts.append(f"{key}={kwargs[key]}")
    return "|".join(parts)


def list_markets() -> list[dict]:
    return cache.get_or_set(_key("markets"), MEDIUM_TTL, repository.list_markets)


def get_market_detail(*, market_id: str, year: int) -> Optional[dict]:
    return cache.get_or_set(
        _key("market_detail", market_id=market_id, year=year),
        MEDIUM_TTL,
        lambda: repository.get_market_detail(market_id=market_id, year=year),
    )


def list_market_companies(*, market_id: str, year: int, search: str, sector: str, asset: str) -> Optional[list[dict]]:
    return cache.get_or_set(
        _key("market_companies", market_id=market_id, year=year, search=search, sector=sector, asset=asset),
        SHORT_TTL,
        lambda: repository.list_market_companies(market_id=market_id, year=year, search=search, sector=sector, asset=asset),
    )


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
    return cache.get_or_set(
        _key(
            "kpis",
            year=year,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=fragility_min,
            confidence_min=confidence_min,
            risk_level=risk_level,
            country_id=country_id,
        ),
        SHORT_TTL,
        lambda: repository.get_kpis(
            year=year,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=fragility_min,
            confidence_min=confidence_min,
            risk_level=risk_level,
            country_id=country_id,
        ),
    )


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
    return cache.get_or_set(
        _key(
            "companies",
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
        ),
        SHORT_TTL,
        lambda: repository.list_companies(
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
        ),
    )


def get_company_detail(*, company_id: str, year: int) -> Optional[dict]:
    return cache.get_or_set(
        _key("company_detail", company_id=company_id, year=year),
        MEDIUM_TTL,
        lambda: repository.get_company_detail(company_id=company_id, year=year),
    )


def get_company_insight(*, company_id: str, year: int) -> Optional[dict]:
    return cache.get_or_set(
        _key("company_insight", company_id=company_id, year=year),
        MEDIUM_TTL,
        lambda: repository.get_company_insight(company_id=company_id, year=year),
    )


def get_company_history(*, company_id: str, from_year: Optional[int], to_year: Optional[int]) -> Optional[list[dict]]:
    return cache.get_or_set(
        _key("company_history", company_id=company_id, from_year=from_year, to_year=to_year),
        MEDIUM_TTL,
        lambda: repository.get_company_history(company_id=company_id, from_year=from_year, to_year=to_year),
    )


def get_company_scoring_trends(*, company_id: str, limit: int = 5) -> dict:
    return cache.get_or_set(
        _key("company_scoring_trends", company_id=company_id, limit=limit),
        MEDIUM_TTL,
        lambda: repository.get_company_scoring_trends(company_id=company_id, limit=limit),
    )


def get_company_balance_sheet(*, company_id: str, year: int) -> Optional[dict]:
    return cache.get_or_set(
        _key("company_balance_sheet", company_id=company_id, year=year),
        MEDIUM_TTL,
        lambda: repository.get_company_balance_sheet(company_id=company_id, year=year),
    )


def get_filters() -> dict:
    return cache.get_or_set(_key("filters"), MEDIUM_TTL, repository.get_filters)


def get_dashboard_overview(*, year: int) -> dict:
    return cache.get_or_set(
        _key("dashboard_overview", year=year),
        SHORT_TTL,
        lambda: repository.get_dashboard_overview(year=year),
    )


def get_dashboard_initial(*, year: int) -> dict:
    return cache.get_or_set(
        _key("dashboard_initial", year=year),
        SHORT_TTL,
        lambda: repository.get_dashboard_initial(year=year),
    )
