from __future__ import annotations

from datetime import datetime
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from typing import Optional


class Base(DeclarativeBase):
    pass


class Market(Base):
    __tablename__ = "markets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)

    companies: Mapped[list["Company"]] = relationship(back_populates="market")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    sector: Mapped[str] = mapped_column(String(128), index=True)

    market: Mapped["Market"] = relationship(back_populates="companies")
    yearly_metrics: Mapped[list["CompanyYearlyMetric"]] = relationship(back_populates="company")
    insights: Mapped[list["CompanyInsightArtifact"]] = relationship(back_populates="company")
    balance_sheets: Mapped[list["CompanyBalanceSheetArtifact"]] = relationship(back_populates="company")


class CompanyYearlyMetric(Base):
    __tablename__ = "company_yearly_metrics"
    __table_args__ = (UniqueConstraint("company_id", "year", name="uq_company_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    assets: Mapped[float] = mapped_column(Float)
    liabilities: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    equity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fragility_score: Mapped[int] = mapped_column(Integer, index=True)
    confidence_score: Mapped[int] = mapped_column(Integer, index=True)
    leverage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    intangible_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    short_term_debt: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    long_term_debt: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_debt: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    payables: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    deferred_items: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    other_liabilities: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    company: Mapped["Company"] = relationship(back_populates="yearly_metrics")


class CompanyInsightArtifact(Base):
    __tablename__ = "company_insights"
    __table_args__ = (UniqueConstraint("company_id", "year", name="uq_company_insight_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    ai_explanation: Mapped[str] = mapped_column(Text)
    risk_level: Mapped[str] = mapped_column(String(32))
    confidence_level: Mapped[str] = mapped_column(String(32))
    top_risk_drivers: Mapped[list[dict]] = mapped_column(JSON)

    company: Mapped["Company"] = relationship(back_populates="insights")


class CompanyBalanceSheetArtifact(Base):
    __tablename__ = "company_balance_sheets"
    __table_args__ = (UniqueConstraint("company_id", "year", name="uq_company_balance_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    assets_breakdown: Mapped[dict] = mapped_column(JSON)
    liabilities_breakdown: Mapped[dict] = mapped_column(JSON)
    equity_breakdown: Mapped[dict] = mapped_column(JSON)

    company: Mapped["Company"] = relationship(back_populates="balance_sheets")


class ReportAIEnrichmentCache(Base):
    __tablename__ = "report_ai_enrichment_caches"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "fiscal_year",
            "lookback_days",
            name="uq_report_ai_enrichment_company_year_lookback",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(128), index=True)
    ticker_name: Mapped[str] = mapped_column(String(64), index=True)
    display_name: Mapped[str] = mapped_column(String(255))
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    lookback_days: Mapped[int] = mapped_column(Integer, index=True)
    version: Mapped[int] = mapped_column(Integer)
    raw_payload: Mapped[dict] = mapped_column(JSON)
    signal_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    similar_company_count: Mapped[int] = mapped_column(Integer, default=0)
    domain_signal_count: Mapped[int] = mapped_column(Integer, default=0)
    payload_hash: Mapped[str] = mapped_column(String(64), index=True)
    payload_written_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    db_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    local_cache_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    events: Mapped[list["ReportAIEnrichmentEvent"]] = relationship(
        back_populates="cache",
        cascade="all, delete-orphan",
    )
    similar_companies: Mapped[list["ReportAIEnrichmentSimilarCompany"]] = relationship(
        back_populates="cache",
        cascade="all, delete-orphan",
    )
    domain_signals: Mapped[list["ReportAIEnrichmentDomainSignal"]] = relationship(
        back_populates="cache",
        cascade="all, delete-orphan",
    )


class ReportAIEnrichmentEvent(Base):
    __tablename__ = "report_ai_enrichment_events"
    __table_args__ = (UniqueConstraint("cache_id", "position", name="uq_report_ai_enrichment_event_position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_id: Mapped[int] = mapped_column(ForeignKey("report_ai_enrichment_caches.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(64))
    event_date: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    impact_note: Mapped[str] = mapped_column(Text)
    source_name: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    cache: Mapped["ReportAIEnrichmentCache"] = relationship(back_populates="events")


class ReportAIEnrichmentSimilarCompany(Base):
    __tablename__ = "report_ai_enrichment_similar_companies"
    __table_args__ = (UniqueConstraint("cache_id", "position", name="uq_report_ai_enrichment_similar_position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_id: Mapped[int] = mapped_column(ForeignKey("report_ai_enrichment_caches.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    ticker_name: Mapped[str] = mapped_column(String(64), index=True)
    display_name: Mapped[str] = mapped_column(String(255))
    rationale: Mapped[str] = mapped_column(Text)

    cache: Mapped["ReportAIEnrichmentCache"] = relationship(back_populates="similar_companies")


class ReportAIEnrichmentDomainSignal(Base):
    __tablename__ = "report_ai_enrichment_domain_signals"
    __table_args__ = (UniqueConstraint("cache_id", "position", name="uq_report_ai_enrichment_domain_position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_id: Mapped[int] = mapped_column(ForeignKey("report_ai_enrichment_caches.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    focus: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(64), index=True)
    summary: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    source_name: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(Text)

    cache: Mapped["ReportAIEnrichmentCache"] = relationship(back_populates="domain_signals")
