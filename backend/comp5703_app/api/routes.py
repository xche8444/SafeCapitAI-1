from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query

from comp5703_app.languages import (
    DEFAULT_LANGUAGE,
    UnsupportedLanguageError,
    language_options,
    normalize_language,
)
from comp5703_app.schemas import (
    BalanceSheetResponse,
    CompanyDetailResponse,
    CompanyInsightResponse,
    DashboardOverviewResponse,
    DashboardInitialResponse,
    CompanyListResponse,
    FiltersResponse,
    HistoryResponse,
    LanguagesResponse,
    KpisResponse,
    M4ArtifactRequest,
    M4ArtifactResponse,
    MarketCompaniesResponse,
    MarketDetailResponse,
    MarketResponse,
    PeerRiskConstellationResponseSchema,
    ScoringTrendsResponse,
)
from comp5703_app.m5.similar_company_service import SimilarCompanySearchError
from comp5703_app.services.m4_artifact_service import persist_m4_artifact
from comp5703_app.services.dashboard_service import (
    get_company_balance_sheet,
    get_company_detail,
    get_company_history,
    get_company_insight,
    get_company_scoring_trends,
    list_companies as load_companies,
    get_dashboard_overview,
    get_dashboard_initial,
    get_filters,
    get_kpis,
    list_market_companies as load_market_companies,
    get_market_detail,
    list_markets as load_markets,
)
from comp5703_app.services.peer_risk_constellation_service import get_peer_risk_constellation
from comp5703_app.m4_analysis.artifact_store import (
    AmbiguousCompanyMatchError,
    CompanyYearNotFoundError,
    UnsupportedCountryError,
)

router = APIRouter(tags=["delivery"])


def _resolve_language(language: str | None) -> str:
    try:
        return normalize_language(language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _language_meta(language: str) -> dict[str, str]:
    return {"language": language}


@router.get("/markets", response_model=MarketResponse)
def list_markets(language: str = Query(DEFAULT_LANGUAGE)) -> MarketResponse:
    language_code = _resolve_language(language)
    markets = load_markets()
    return MarketResponse(data=markets, meta={"count": len(markets), **_language_meta(language_code)})


@router.get("/languages", response_model=LanguagesResponse)
def languages() -> LanguagesResponse:
    return LanguagesResponse(data=language_options(), meta={"default": DEFAULT_LANGUAGE})


@router.get("/markets/{market_id}", response_model=MarketDetailResponse)
def market_detail(
    market_id: str,
    year: int = Query(2026),
    language: str = Query(DEFAULT_LANGUAGE),
) -> MarketDetailResponse:
    language_code = _resolve_language(language)
    detail = get_market_detail(market_id=market_id, year=year)
    if detail is None:
        raise HTTPException(status_code=404, detail="Market not found")
    return MarketDetailResponse(data=detail, meta=_language_meta(language_code))


@router.get("/dashboard/kpis", response_model=KpisResponse)
def dashboard_kpis(
    year: int = Query(2026),
    search: str = Query(""),
    sector: str = Query("All Industries"),
    asset: str = Query("All Sizes"),
    fragility_min: int = Query(0, alias="fragilityMin", ge=0, le=100),
    confidence_min: int = Query(0, alias="confidenceMin", ge=0, le=100),
    risk_level: str = Query("All Risk Levels", alias="riskLevel"),
    country_id: Optional[str] = Query(None, alias="countryId"),
    language: str = Query(DEFAULT_LANGUAGE),
) -> KpisResponse:
    language_code = _resolve_language(language)
    summary = get_kpis(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        confidence_min=confidence_min,
        risk_level=risk_level,
        country_id=country_id,
    )
    return KpisResponse(data=summary, meta=_language_meta(language_code))


@router.get("/dashboard/overview", response_model=DashboardOverviewResponse)
def dashboard_overview(
    year: int = Query(2026),
    language: str = Query(DEFAULT_LANGUAGE),
) -> DashboardOverviewResponse:
    language_code = _resolve_language(language)
    return DashboardOverviewResponse(data=get_dashboard_overview(year=year), meta=_language_meta(language_code))


@router.get("/dashboard/initial", response_model=DashboardInitialResponse)
def dashboard_initial(
    year: int = Query(2026),
    language: str = Query(DEFAULT_LANGUAGE),
) -> DashboardInitialResponse:
    language_code = _resolve_language(language)
    return DashboardInitialResponse(data=get_dashboard_initial(year=year), meta=_language_meta(language_code))


@router.get("/companies", response_model=CompanyListResponse)
def list_companies(
    year: int = Query(2026),
    search: str = Query(""),
    sector: str = Query("All Industries"),
    asset: str = Query("All Sizes"),
    fragility_min: int = Query(0, alias="fragilityMin", ge=0, le=100),
    confidence_min: int = Query(0, alias="confidenceMin", ge=0, le=100),
    risk_level: str = Query("All Risk Levels", alias="riskLevel"),
    country_id: Optional[str] = Query(None, alias="countryId"),
    sort: Literal[
        "fragility_desc",
        "fragility_asc",
        "assets_desc",
        "assets_asc",
        "confidence_desc",
        "confidence_asc",
    ] = Query("fragility_desc"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    language: str = Query(DEFAULT_LANGUAGE),
) -> CompanyListResponse:
    language_code = _resolve_language(language)
    items = load_companies(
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
    return CompanyListResponse(
        data=items,
        meta={
            "count": len(items),
            "year": year,
            "limit": limit,
            "offset": offset,
            **_language_meta(language_code),
        },
    )


@router.get("/markets/{market_id}/companies", response_model=MarketCompaniesResponse)
def list_market_companies(
    market_id: str,
    year: int = Query(2026),
    search: str = Query(""),
    sector: str = Query("All Industries"),
    asset: str = Query("All Sizes"),
    language: str = Query(DEFAULT_LANGUAGE),
) -> MarketCompaniesResponse:
    language_code = _resolve_language(language)
    items = load_market_companies(
        market_id=market_id,
        year=year,
        search=search,
        sector=sector,
        asset=asset,
    )
    if items is None:
        raise HTTPException(status_code=404, detail="Market not found")

    return MarketCompaniesResponse(
        data=items,
        meta={
            "marketId": market_id,
            "count": len(items),
            "year": year,
            **_language_meta(language_code),
        },
    )


@router.get("/companies/{company_id}", response_model=CompanyDetailResponse)
def company_detail(
    company_id: str,
    year: int = Query(2026),
    language: str = Query(DEFAULT_LANGUAGE),
) -> CompanyDetailResponse:
    language_code = _resolve_language(language)
    detail = get_company_detail(company_id=company_id, year=year)
    if detail is None:
        raise HTTPException(status_code=404, detail="Company not found")
    return CompanyDetailResponse(data=detail, meta=_language_meta(language_code))


@router.get("/companies/{company_id}/insight", response_model=CompanyInsightResponse)
def company_insight(
    company_id: str,
    year: int = Query(2026),
    language: str = Query(DEFAULT_LANGUAGE),
) -> CompanyInsightResponse:
    language_code = _resolve_language(language)
    insight = get_company_insight(company_id=company_id, year=year)
    if insight is None:
        raise HTTPException(status_code=404, detail="Company insight not found")
    return CompanyInsightResponse(data=insight, meta=_language_meta(language_code))


@router.get("/companies/{company_id}/history", response_model=HistoryResponse)
def company_history(
    company_id: str,
    from_year: Optional[int] = Query(None, alias="fromYear"),
    to_year: Optional[int] = Query(None, alias="toYear"),
    language: str = Query(DEFAULT_LANGUAGE),
) -> HistoryResponse:
    language_code = _resolve_language(language)
    history = get_company_history(company_id=company_id, from_year=from_year, to_year=to_year)
    if history is None:
        raise HTTPException(status_code=404, detail="Company history not found")
    return HistoryResponse(
        data=history,
        meta={
            "companyId": company_id,
            "count": len(history),
            **_language_meta(language_code),
        },
    )


@router.get("/companies/{company_id}/scoring-trends", response_model=ScoringTrendsResponse)
def company_scoring_trends(
    company_id: str,
    language: str = Query(DEFAULT_LANGUAGE),
) -> ScoringTrendsResponse:
    language_code = _resolve_language(language)
    trends = get_company_scoring_trends(company_id=company_id)
    return ScoringTrendsResponse(data=trends, meta=_language_meta(language_code))


@router.get(
    "/companies/{company_id}/peer-risk-constellation",
    response_model=PeerRiskConstellationResponseSchema,
)
def company_peer_risk_constellation(
    company_id: str,
    limit: int = Query(10, ge=1, le=50),
    provider: Literal["auto", "openai", "local"] = Query("local"),
) -> PeerRiskConstellationResponseSchema:
    try:
        constellation = get_peer_risk_constellation(
            company_id=company_id,
            limit=limit,
            provider=provider,
        )
    except SimilarCompanySearchError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if constellation is None:
        return PeerRiskConstellationResponseSchema(
            companyId=company_id,
            renderable=False,
            reason="company_or_scores_not_found",
            candidateCount=0,
            preservedPeerCount=0,
            omittedPeerCount=0,
            axisPair=None,
            selected=None,
            peers=[],
        )
    return PeerRiskConstellationResponseSchema(**constellation)


@router.get("/companies/{company_id}/balance-sheet", response_model=BalanceSheetResponse)
def company_balance_sheet(
    company_id: str,
    year: int = Query(2026),
    language: str = Query(DEFAULT_LANGUAGE),
) -> BalanceSheetResponse:
    language_code = _resolve_language(language)
    balance_sheet = get_company_balance_sheet(company_id=company_id, year=year)
    if balance_sheet is None:
        raise HTTPException(status_code=404, detail="Company balance sheet not found")
    return BalanceSheetResponse(data=balance_sheet, meta=_language_meta(language_code))


@router.get("/filters", response_model=FiltersResponse)
def filters(language: str = Query(DEFAULT_LANGUAGE)) -> FiltersResponse:
    language_code = _resolve_language(language)
    return FiltersResponse(data=get_filters(), meta=_language_meta(language_code))

# Example calling using m4
# @router.post("/m4/artifacts", response_model=M4ArtifactResponse)
# def create_m4_artifact(payload: M4ArtifactRequest) -> M4ArtifactResponse:
#     try:
#         result = persist_m4_artifact(
#             company=payload.company,
#             fiscal_year=payload.fiscalYear,
#             country=payload.country,
#         )
#     except UnsupportedCountryError as exc:
#         raise HTTPException(status_code=400, detail=str(exc)) from exc
#     except CompanyYearNotFoundError as exc:
#         raise HTTPException(status_code=404, detail=str(exc)) from exc
#     except AmbiguousCompanyMatchError as exc:
#         raise HTTPException(status_code=409, detail=str(exc)) from exc
#
#     return M4ArtifactResponse(data=result, meta={"created": result["created"]})
