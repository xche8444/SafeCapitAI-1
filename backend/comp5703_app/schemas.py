from typing import Any, Optional

from pydantic import BaseModel, Field


class Snapshot(BaseModel):
    year: int
    assets: float
    liabilities: Optional[float] = None
    equity: Optional[float] = None
    fragility: int
    fragilityScore: int
    confidence: int
    confidenceScore: int
    leverage: Optional[float] = None
    currentRatio: Optional[float] = None
    intangibleRatio: Optional[float] = None
    shortTermDebt: Optional[float] = None
    longTermDebt: Optional[float] = None
    totalDebt: Optional[float] = None
    payables: Optional[float] = None
    deferredItems: Optional[float] = None
    otherLiabilities: Optional[float] = None


class Market(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    companyCount: int


class CompanyListItem(BaseModel):
    id: str
    stockCode: Optional[str] = None
    name: str
    countryId: str
    country: str
    sector: str
    riskLevel: str
    riskState: str
    snapshot: Snapshot
    sparklineYears: list[int]
    sparklineFragility: list[int]


class MarketCompanyItem(BaseModel):
    id: str
    stockCode: Optional[str] = None
    name: str
    sector: str
    riskLevel: str
    riskState: str
    snapshot: Snapshot


class ReasonTag(BaseModel):
    label: str
    value: str


class OverviewMarketSummary(BaseModel):
    id: str
    name: str
    companyCount: int
    averageFragility: int
    averageConfidence: int
    highFragilityCount: int
    summary: str


class MarketDetail(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    companyCount: int
    averageFragility: int
    averageConfidence: int
    highFragilityCount: int
    summary: str


class CompanyInsight(BaseModel):
    companyId: str
    year: int
    summary: str
    aiExplanation: str
    riskLevel: str
    riskState: str
    confidenceLevel: str
    reasonTags: list[ReasonTag]
    topRiskDrivers: list[ReasonTag]


class BalanceBreakdown(BaseModel):
    cash: Optional[float] = None
    receivables: Optional[float] = None
    inventory: Optional[float] = None
    ppe: Optional[float] = None
    intangibles: Optional[float] = None
    otherAssets: Optional[float] = None
    shortTermDebt: Optional[float] = None
    longTermDebt: Optional[float] = None
    payables: Optional[float] = None
    deferredItems: Optional[float] = None
    otherLiabilities: Optional[float] = None
    commonEquity: Optional[float] = None
    retainedEarnings: Optional[float] = None
    otherEquity: Optional[float] = None


class CompanyBalanceSheet(BaseModel):
    companyId: str
    year: int
    assets: float
    liabilities: float
    equity: float
    assetsBreakdown: dict[str, float]
    liabilitiesBreakdown: dict[str, float]
    equityBreakdown: dict[str, float]


class CompanyDetail(BaseModel):
    id: str
    stockCode: Optional[str] = None
    name: str
    countryId: str
    country: str
    sector: str
    snapshot: Snapshot
    confidenceLevel: str
    riskLevel: str
    riskState: str
    fragilityScore: int
    confidenceScore: int


class HistoryPoint(BaseModel):
    year: int
    fragility: int
    confidence: int
    assets: float
    totalDebt: float
    currentRatio: float
    leverage: float


class ScoringTrendPoint(BaseModel):
    period: str
    score: Optional[float] = None


class ScoringRuleTrend(BaseModel):
    id: str
    label: str
    description: str = ""
    currentScore: Optional[float] = None
    history: list[ScoringTrendPoint] = Field(default_factory=list)


class ScoringCategoryTrend(BaseModel):
    id: str
    label: str
    currentScore: Optional[float] = None
    history: list[ScoringTrendPoint] = Field(default_factory=list)
    rules: list[ScoringRuleTrend] = Field(default_factory=list)


class CompanyScoringTrends(BaseModel):
    companyId: str
    asOf: Optional[str] = None
    categories: list[ScoringCategoryTrend] = Field(default_factory=list)


class ConstellationAxisSchema(BaseModel):
    id: str
    label: str
    description: str
    min: int
    max: int


class ConstellationCompanyPointSchema(BaseModel):
    companyId: str
    ticker: str
    name: str
    x: float
    y: float
    categoryScores: dict[str, Optional[float]]


class PeerRiskConstellationResponseSchema(BaseModel):
    companyId: str
    renderable: bool
    reason: Optional[str] = None
    candidateCount: int
    preservedPeerCount: int
    omittedPeerCount: int
    axisPair: Optional[dict[str, ConstellationAxisSchema]] = None
    selected: Optional[ConstellationCompanyPointSchema] = None
    peers: list[ConstellationCompanyPointSchema] = Field(default_factory=list)


class KpiSummary(BaseModel):
    year: int
    companyCount: int
    highFragilityCount: int
    highFragilityThreshold: int
    averageConfidence: int


class LanguageOption(BaseModel):
    code: str
    name: str


class FilterMetadata(BaseModel):
    years: list[int]
    sectors: list[str]
    assetBuckets: list[str]
    riskLevels: list[str] = Field(default_factory=list)
    languages: list[LanguageOption] = Field(default_factory=list)


class DashboardOverview(BaseModel):
    year: int
    defaultMarketId: str
    defaultCompanyId: str
    kpis: KpiSummary
    filters: FilterMetadata
    marketSummary: OverviewMarketSummary
    companies: list[CompanyListItem]
    companyDetail: CompanyDetail
    companyInsight: CompanyInsight
    companyHistory: list[HistoryPoint]
    companyBalanceSheet: CompanyBalanceSheet


class DashboardInitial(BaseModel):
    year: int
    defaultMarketId: str
    defaultCompanyId: str
    kpis: KpiSummary
    filters: FilterMetadata
    marketSummary: OverviewMarketSummary
    companies: list[CompanyListItem]


class ApiResponse(BaseModel):
    data: Any
    meta: Optional[dict[str, Any]] = None


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class M4ArtifactRequest(BaseModel):
    company: str = Field(min_length=1)
    fiscalYear: int = Field(ge=1900, le=3000)
    country: Optional[str] = None


class M4ArtifactPayload(BaseModel):
    created: bool
    country: str
    artifactTable: str
    sourceCompanyYearsTable: str
    sourceLineItemsTable: str
    company: str
    companyName: str
    fiscalYear: int
    artifact: dict[str, Any]


class MarketResponse(ApiResponse):
    data: list[Market]


class LanguagesResponse(ApiResponse):
    data: list[LanguageOption]


class MarketDetailResponse(ApiResponse):
    data: MarketDetail


class KpisResponse(ApiResponse):
    data: KpiSummary


class CompanyListResponse(ApiResponse):
    data: list[CompanyListItem]


class MarketCompaniesResponse(ApiResponse):
    data: list[MarketCompanyItem]


class CompanyDetailResponse(ApiResponse):
    data: CompanyDetail


class CompanyInsightResponse(ApiResponse):
    data: CompanyInsight


class HistoryResponse(ApiResponse):
    data: list[HistoryPoint]


class BalanceSheetResponse(ApiResponse):
    data: CompanyBalanceSheet


class ScoringTrendsResponse(ApiResponse):
    data: CompanyScoringTrends


class FiltersResponse(ApiResponse):
    data: FilterMetadata


class DashboardOverviewResponse(ApiResponse):
    data: DashboardOverview


class DashboardInitialResponse(ApiResponse):
    data: DashboardInitial


class M4ArtifactResponse(ApiResponse):
    data: M4ArtifactPayload
