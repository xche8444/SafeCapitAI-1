from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ResolvedCompany:
    company_id: str
    ticker_name: str
    display_name: str
    country: str
    country_id: str
    sector: str
    fiscal_year: int
    assets: float


@dataclass(frozen=True)
class ReportScore:
    key: str
    label: str
    score: float | int | None
    label_text: str = ""
    supporting_value: str = ""


@dataclass(frozen=True)
class ReportHistoryPoint:
    year: int
    fragility_score: int
    confidence_score: int
    assets: float
    total_debt: float
    current_ratio: float
    leverage: float
    liquidity_score: float | int | None
    debt_score: float | int | None
    refinancing_score: float | int | None
    liquidity_label: str = ""
    debt_label: str = ""
    refinancing_label: str = ""


@dataclass(frozen=True)
class TimelineEvent:
    category: str
    event_date: str
    title: str
    summary: str
    impact_note: str
    source_name: str
    source_url: str
    image_url: str = ""


@dataclass(frozen=True)
class SimilarCompanyCandidate:
    ticker_name: str
    display_name: str
    rationale: str


@dataclass(frozen=True)
class FragilityDomainSignal:
    domain: str
    focus: str
    severity: str
    summary: str
    evidence: str
    source_name: str
    source_url: str


@dataclass(frozen=True)
class SimilarCompanyRadar:
    ticker_name: str
    display_name: str
    rationale: str
    risk_state: str
    liquidity_score: float | int | None
    debt_score: float | int | None
    refinancing_score: float | int | None


@dataclass(frozen=True)
class ReportSource:
    title: str
    source_name: str
    source_url: str
    event_date: str
    category: str


@dataclass(frozen=True)
class ReportContext:
    company: ResolvedCompany
    generated_at: str
    lookback_days: int
    risk_state: str
    risk_level: str
    confidence_level: str
    summary: str
    ai_explanation: str
    top_risk_drivers: list[dict[str, str]] = field(default_factory=list)
    reason_tags: list[dict[str, str]] = field(default_factory=list)
    scores: list[ReportScore] = field(default_factory=list)
    history: list[ReportHistoryPoint] = field(default_factory=list)
    trend_mode: str = "chart"
    balance_sheet: dict[str, object] = field(default_factory=dict)
    detail_snapshot: dict[str, object] = field(default_factory=dict)
    external_signal_summary: str = ""
    domain_fragility_signals: list[FragilityDomainSignal] = field(default_factory=list)
    timeline_events: list[TimelineEvent] = field(default_factory=list)
    regulatory_events: list[TimelineEvent] = field(default_factory=list)
    current_company_radar: SimilarCompanyRadar | None = None
    similar_companies: list[SimilarCompanyRadar] = field(default_factory=list)
    sources: list[ReportSource] = field(default_factory=list)
