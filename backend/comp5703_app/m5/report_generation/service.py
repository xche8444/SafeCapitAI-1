from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote

from comp5703_app.repositories import db_repository as repository

from .enrichment_cache import (
    load_cached_domain_fragility_scan,
    load_cached_external_signals,
    write_cached_domain_fragility_scan,
    write_cached_external_signals,
)
from .metadata import extract_link_image_url
from .openai_search import ExternalSearchError, fetch_domain_fragility_scan, fetch_external_signals
from .pdf import export_report_pdf
from .renderer import render_report_html
from .schemas import (
    ReportContext,
    FragilityDomainSignal,
    ReportHistoryPoint,
    ReportScore,
    ReportSource,
    ResolvedCompany,
    SimilarCompanyCandidate,
    SimilarCompanyRadar,
    TimelineEvent,
)

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"
SIMILAR_SCORE_FIELDS = ("liquidity_score", "debt_score", "refinancing_score")


class ReportGenerationError(RuntimeError):
    pass


class CompanyNotFoundError(ReportGenerationError):
    pass


class AmbiguousCompanyMatchError(ReportGenerationError):
    pass


class ExternalEnrichmentError(ReportGenerationError):
    pass


def _env_bool(name: str, *, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _normalize_text(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _candidate_company_code(company_id: str) -> str:
    return unquote(company_id.split(":", 1)[-1])


def _match_rank(company: dict, search: str) -> tuple[int, float]:
    normalized_search = _normalize_text(search)
    display_name = _normalize_text(str(company.get("name") or ""))
    company_code = _normalize_text(_candidate_company_code(str(company.get("id") or "")))

    if display_name == normalized_search or company_code == normalized_search:
        return (0, -float(company.get("snapshot", {}).get("assets", 0.0) or 0.0))
    if display_name.startswith(normalized_search) or company_code.startswith(normalized_search):
        return (1, -float(company.get("snapshot", {}).get("assets", 0.0) or 0.0))
    if normalized_search in display_name or normalized_search in company_code:
        return (2, -float(company.get("snapshot", {}).get("assets", 0.0) or 0.0))
    return (3, -float(company.get("snapshot", {}).get("assets", 0.0) or 0.0))


def _find_candidates(search: str, year: int) -> list[dict]:
    return repository.list_companies(
        year=year,
        search=search,
        sector="All Industries",
        asset="All Sizes",
        fragility_min=0,
        confidence_min=0,
        risk_level="All Risk Levels",
        country_id=None,
        sort="assets_desc",
        limit=200,
        offset=0,
    )


def resolve_company_request(ticker_name: str, fiscal_year: int | None = None) -> ResolvedCompany:
    query = ticker_name.strip()
    if not query:
        raise CompanyNotFoundError("Ticker name must not be empty.")

    available_years = sorted((int(year) for year in repository.get_filters().get("years", [])), reverse=True)
    if fiscal_year is not None:
        years_to_scan = [fiscal_year]
    else:
        years_to_scan = available_years

    for year in years_to_scan:
        candidates = _find_candidates(query, year)
        if not candidates:
            continue

        ranked = sorted(candidates, key=lambda item: _match_rank(item, query))
        best_rank_level = _match_rank(ranked[0], query)[0]
        best_candidates = [item for item in ranked if _match_rank(item, query)[0] == best_rank_level]

        if len(best_candidates) > 1:
            raise AmbiguousCompanyMatchError(
                f"Ticker name '{ticker_name}' matched multiple tracked companies in {year}: "
                + ", ".join(str(item.get("name") or item.get("id")) for item in best_candidates[:5])
            )

        selected = best_candidates[0]
        snapshot = selected.get("snapshot", {})
        resolved_ticker = _candidate_company_code(str(selected["id"]))
        return ResolvedCompany(
            company_id=str(selected["id"]),
            ticker_name=resolved_ticker,
            display_name=str(selected.get("name") or resolved_ticker),
            country=str(selected["country"]),
            country_id=str(selected["countryId"]),
            sector=str(selected["sector"]),
            fiscal_year=int(snapshot.get("year") or year),
            assets=float(snapshot.get("assets") or 0.0),
        )

    if fiscal_year is None and not available_years:
        raise CompanyNotFoundError("No fiscal years are available in the tracked artifact database.")
    raise CompanyNotFoundError(f"Tracked ticker '{ticker_name}' was not found in the artifact database.")


def resolve_company_id_request(company_id: str, fiscal_year: int | None = None) -> ResolvedCompany:
    selected_company_id = company_id.strip()
    if not selected_company_id or ":" not in selected_company_id:
        raise CompanyNotFoundError("A selected company id is required for report generation.")

    if fiscal_year is None:
        history_rows = repository.get_company_report_history(
            company_id=selected_company_id,
            from_year=None,
            to_year=None,
        )
        if not history_rows:
            raise CompanyNotFoundError(f"Tracked company '{selected_company_id}' was not found in the artifact database.")
        fiscal_year = max(int(row["year"]) for row in history_rows)

    detail = repository.get_company_detail(company_id=selected_company_id, year=fiscal_year)
    if detail is None:
        raise CompanyNotFoundError(
            f"Tracked company '{selected_company_id}' was not found for fiscal year {fiscal_year}."
        )

    snapshot = dict(detail.get("snapshot") or {})
    resolved_year = int(snapshot.get("year") or fiscal_year)
    ticker_name = _candidate_company_code(selected_company_id)
    return ResolvedCompany(
        company_id=selected_company_id,
        ticker_name=ticker_name,
        display_name=str(detail.get("name") or ticker_name),
        country=str(detail.get("country") or ""),
        country_id=str(detail.get("countryId") or selected_company_id.split(":", 1)[0]),
        sector=str(detail.get("sector") or ""),
        fiscal_year=resolved_year,
        assets=float(snapshot.get("assets") or 0.0),
    )


def _report_scores(detail: dict, history: list[ReportHistoryPoint]) -> list[ReportScore]:
    current = history[-1]
    return [
        ReportScore(
            key="fragility",
            label="Composite fragility",
            score=int(detail.get("fragilityScore") or current.fragility_score),
            supporting_value=f"State: {detail.get('riskState') or 'Unknown'}",
            label_text=str(detail.get("riskLevel") or ""),
        ),
        ReportScore(
            key="liquidity",
            label="Liquidity",
            score=current.liquidity_score,
            supporting_value=f"Current ratio {current.current_ratio:.2f}",
            label_text=current.liquidity_label,
        ),
        ReportScore(
            key="debt",
            label="Debt",
            score=current.debt_score,
            supporting_value=f"Total debt ${current.total_debt:.1f}B",
            label_text=current.debt_label,
        ),
        ReportScore(
            key="refinancing",
            label="Refinancing",
            score=current.refinancing_score,
            supporting_value=f"Leverage {current.leverage:.2f}",
            label_text=current.refinancing_label,
        ),
        ReportScore(
            key="confidence",
            label="Confidence",
            score=int(detail.get("confidenceScore") or current.confidence_score),
            supporting_value=str(detail.get("confidenceLevel") or ""),
            label_text="Data depth and continuity",
        ),
    ]


def _history_points(rows: Iterable[dict]) -> list[ReportHistoryPoint]:
    return [
        ReportHistoryPoint(
            year=int(row["year"]),
            fragility_score=int(row["fragilityScore"]),
            confidence_score=int(row["confidenceScore"]),
            assets=float(row["assets"]),
            total_debt=float(row["totalDebt"]),
            current_ratio=float(row["currentRatio"]),
            leverage=float(row["leverage"]),
            liquidity_score=row.get("liquidityScore"),
            debt_score=row.get("debtScore"),
            refinancing_score=row.get("refinancingScore"),
            liquidity_label=str(row.get("liquidityLabel") or ""),
            debt_label=str(row.get("debtLabel") or ""),
            refinancing_label=str(row.get("refinancingLabel") or ""),
        )
        for row in rows
    ]


def _source_list(
    events: list[TimelineEvent],
    domain_signals: Iterable[FragilityDomainSignal] = (),
) -> list[ReportSource]:
    seen: set[tuple[str, str]] = set()
    sources: list[ReportSource] = []
    for item in events:
        key = (item.source_url, item.title)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            ReportSource(
                title=item.title,
                source_name=item.source_name,
                source_url=item.source_url,
                event_date=item.event_date,
                category=item.category,
            )
        )
    for item in domain_signals:
        if not item.source_url:
            continue
        key = (item.source_url, item.domain)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            ReportSource(
                title=f"{item.domain}: {item.summary}",
                source_name=item.source_name or "Source",
                source_url=item.source_url,
                event_date="",
                category="domain_scan",
            )
        )
    return sources


def _sort_timeline_events(events: Iterable[TimelineEvent]) -> list[TimelineEvent]:
    return sorted(events, key=lambda item: item.event_date, reverse=True)


def _enrich_event_images(events: Iterable[TimelineEvent]) -> list[TimelineEvent]:
    enriched: list[TimelineEvent] = []
    for event in events:
        if event.image_url:
            enriched.append(event)
            continue
        image_url = extract_link_image_url(event.source_url)
        enriched.append(replace(event, image_url=image_url) if image_url else event)
    return enriched


def _resolve_similar_companies(
    candidates: Iterable[SimilarCompanyCandidate],
    *,
    base_company_id: str,
    fiscal_year: int,
    required_score_fields: tuple[str, ...],
) -> list[SimilarCompanyRadar]:
    if not required_score_fields:
        return []

    similar: list[SimilarCompanyRadar] = []
    seen_ids = {base_company_id}

    for candidate in candidates:
        identifier = (candidate.ticker_name or candidate.display_name).strip()
        if not identifier:
            continue

        try:
            resolved = resolve_company_request(identifier, fiscal_year=fiscal_year)
        except ReportGenerationError:
            continue

        if resolved.company_id in seen_ids:
            continue

        history_rows = repository.get_company_report_history(
            company_id=resolved.company_id,
            from_year=None,
            to_year=resolved.fiscal_year,
        )
        detail = repository.get_company_detail(company_id=resolved.company_id, year=resolved.fiscal_year)
        if not history_rows or detail is None:
            continue

        current = _history_points(history_rows)[-1]
        if not _has_required_scores(current, required_score_fields):
            continue

        similar.append(
            SimilarCompanyRadar(
                ticker_name=resolved.ticker_name,
                display_name=resolved.display_name,
                rationale=candidate.rationale,
                risk_state=str(detail.get("riskState") or "Unknown"),
                liquidity_score=current.liquidity_score,
                debt_score=current.debt_score,
                refinancing_score=current.refinancing_score,
            )
        )
        seen_ids.add(resolved.company_id)

        if len(similar) >= 5:
            break

    return similar


def _available_score_fields(company: SimilarCompanyRadar) -> tuple[str, ...]:
    return tuple(field for field in SIMILAR_SCORE_FIELDS if getattr(company, field) is not None)


def _has_required_scores(company: ReportHistoryPoint, required_score_fields: tuple[str, ...]) -> bool:
    return all(getattr(company, field) is not None for field in required_score_fields)


def _current_company_radar(resolved: ResolvedCompany, detail: dict, history: list[ReportHistoryPoint]) -> SimilarCompanyRadar:
    current = history[-1]
    return SimilarCompanyRadar(
        ticker_name=resolved.ticker_name,
        display_name=resolved.display_name,
        rationale="Current company",
        risk_state=str(detail.get("riskState") or "Unknown"),
        liquidity_score=current.liquidity_score,
        debt_score=current.debt_score,
        refinancing_score=current.refinancing_score,
    )


def _fetch_or_load_external_signals(
    *,
    resolved: ResolvedCompany,
    detail: dict,
    insight: dict,
    lookback_days: int,
) -> tuple[str, list[TimelineEvent], list[SimilarCompanyCandidate], bool]:
    if _env_bool("REPORT_GENERATION_AI_CACHE_ENABLED", default=True):
        cached_signals = load_cached_external_signals(
            company_id=resolved.company_id,
            fiscal_year=resolved.fiscal_year,
            lookback_days=lookback_days,
        )
        if cached_signals is not None:
            signal_summary, timeline_events, similar_candidates = cached_signals
            return signal_summary, timeline_events, similar_candidates, True

    signal_summary, timeline_events, similar_candidates = fetch_external_signals(
        ticker_name=resolved.ticker_name,
        display_name=resolved.display_name,
        country=resolved.country,
        sector=resolved.sector,
        fiscal_year=resolved.fiscal_year,
        risk_state=str(detail.get("riskState") or insight.get("riskState") or ""),
        summary=str(insight.get("summary") or ""),
        top_risk_drivers=list(insight.get("topRiskDrivers") or []),
        lookback_days=lookback_days,
    )
    return signal_summary, timeline_events, similar_candidates, False


def _fetch_or_load_domain_fragility_scan(
    *,
    resolved: ResolvedCompany,
    detail: dict,
    insight: dict,
    lookback_days: int,
) -> tuple[list[FragilityDomainSignal], bool]:
    if _env_bool("REPORT_GENERATION_AI_CACHE_ENABLED", default=True):
        cached_scan = load_cached_domain_fragility_scan(
            company_id=resolved.company_id,
            fiscal_year=resolved.fiscal_year,
            lookback_days=lookback_days,
        )
        if cached_scan is not None:
            return cached_scan, True

    domain_fragility_signals = fetch_domain_fragility_scan(
        ticker_name=resolved.ticker_name,
        display_name=resolved.display_name,
        country=resolved.country,
        sector=resolved.sector,
        fiscal_year=resolved.fiscal_year,
        risk_state=str(detail.get("riskState") or insight.get("riskState") or ""),
        summary=str(insight.get("summary") or ""),
        top_risk_drivers=list(insight.get("topRiskDrivers") or []),
        lookback_days=lookback_days,
    )
    return domain_fragility_signals, False


def _write_live_enrichment_cache(
    *,
    resolved: ResolvedCompany,
    lookback_days: int,
    signal_summary: str | None = None,
    timeline_events: list[TimelineEvent] | None = None,
    similar_candidates: list[SimilarCompanyCandidate] | None = None,
    domain_fragility_signals: list[FragilityDomainSignal] | None = None,
) -> None:
    if not _env_bool("REPORT_GENERATION_AI_CACHE_WRITE_ENABLED", default=True):
        return

    if signal_summary is not None and timeline_events is not None and similar_candidates is not None:
        write_cached_external_signals(
            company_id=resolved.company_id,
            ticker_name=resolved.ticker_name,
            display_name=resolved.display_name,
            fiscal_year=resolved.fiscal_year,
            lookback_days=lookback_days,
            signal_summary=signal_summary,
            events=timeline_events,
            similar_companies=similar_candidates,
        )

    if domain_fragility_signals is not None:
        write_cached_domain_fragility_scan(
            company_id=resolved.company_id,
            ticker_name=resolved.ticker_name,
            display_name=resolved.display_name,
            fiscal_year=resolved.fiscal_year,
            lookback_days=lookback_days,
            domain_signals=domain_fragility_signals,
        )


def _build_company_report_context_for_resolved(resolved: ResolvedCompany, *, lookback_days: int) -> ReportContext:
    detail = repository.get_company_detail(company_id=resolved.company_id, year=resolved.fiscal_year)
    insight = repository.get_company_insight(company_id=resolved.company_id, year=resolved.fiscal_year)
    balance_sheet = repository.get_company_balance_sheet(company_id=resolved.company_id, year=resolved.fiscal_year)
    report_history_rows = repository.get_company_report_history(
        company_id=resolved.company_id,
        from_year=None,
        to_year=resolved.fiscal_year,
    )

    if detail is None or insight is None or balance_sheet is None or not report_history_rows:
        raise ReportGenerationError(
            f"Incomplete tracked data for {resolved.ticker_name} ({resolved.company_id}) in {resolved.fiscal_year}."
        )

    history = _history_points(report_history_rows)

    with ThreadPoolExecutor(max_workers=2) as executor:
        external_future = executor.submit(
            _fetch_or_load_external_signals,
            resolved=resolved,
            detail=detail,
            insight=insight,
            lookback_days=lookback_days,
        )
        domain_future = executor.submit(
            _fetch_or_load_domain_fragility_scan,
            resolved=resolved,
            detail=detail,
            insight=insight,
            lookback_days=lookback_days,
        )

        external_error: ExternalSearchError | None = None
        domain_error: ExternalSearchError | None = None
        external_from_cache = True
        domain_from_cache = True
        signal_summary = ""
        timeline_events: list[TimelineEvent] = []
        similar_candidates: list[SimilarCompanyCandidate] = []
        domain_fragility_signals: list[FragilityDomainSignal] = []

        try:
            signal_summary, timeline_events, similar_candidates, external_from_cache = external_future.result()
        except ExternalSearchError as exc:
            external_error = exc

        try:
            domain_fragility_signals, domain_from_cache = domain_future.result()
        except ExternalSearchError as exc:
            domain_error = exc

    if not external_from_cache and external_error is None:
        _write_live_enrichment_cache(
            resolved=resolved,
            lookback_days=lookback_days,
            signal_summary=signal_summary,
            timeline_events=timeline_events,
            similar_candidates=similar_candidates,
        )
    if not domain_from_cache and domain_error is None:
        _write_live_enrichment_cache(
            resolved=resolved,
            lookback_days=lookback_days,
            domain_fragility_signals=domain_fragility_signals,
        )

    if external_error is not None:
        raise ExternalEnrichmentError(str(external_error)) from external_error
    if domain_error is not None:
        raise ExternalEnrichmentError(str(domain_error)) from domain_error

    timeline_events = _sort_timeline_events(_enrich_event_images(timeline_events))
    regulatory_events = [event for event in timeline_events if event.category == "regulatory"]
    current_company_radar = _current_company_radar(resolved, detail, history)
    similar_companies = _resolve_similar_companies(
        similar_candidates,
        base_company_id=resolved.company_id,
        fiscal_year=resolved.fiscal_year,
        required_score_fields=_available_score_fields(current_company_radar),
    )

    return ReportContext(
        company=resolved,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        lookback_days=lookback_days,
        risk_state=str(detail.get("riskState") or insight.get("riskState") or "Unknown"),
        risk_level=str(detail.get("riskLevel") or insight.get("riskLevel") or "unknown"),
        confidence_level=str(detail.get("confidenceLevel") or insight.get("confidenceLevel") or "Unknown"),
        summary=str(insight.get("summary") or ""),
        ai_explanation=str(insight.get("aiExplanation") or insight.get("summary") or ""),
        top_risk_drivers=list(insight.get("topRiskDrivers") or []),
        reason_tags=list(insight.get("reasonTags") or []),
        scores=_report_scores(detail, history),
        history=history,
        trend_mode="chart" if len(history) >= 3 else "table",
        balance_sheet=balance_sheet,
        detail_snapshot=dict(detail.get("snapshot") or {}),
        external_signal_summary=signal_summary,
        domain_fragility_signals=domain_fragility_signals,
        timeline_events=timeline_events,
        regulatory_events=regulatory_events,
        current_company_radar=current_company_radar,
        similar_companies=similar_companies,
        sources=_source_list(timeline_events, domain_fragility_signals),
    )


def build_company_report_context(ticker_name: str, fiscal_year: int | None = None, lookback_days: int = 365) -> ReportContext:
    resolved = resolve_company_request(ticker_name, fiscal_year)
    return _build_company_report_context_for_resolved(resolved, lookback_days=lookback_days)


def build_company_report_context_for_company_id(
    company_id: str,
    fiscal_year: int | None = None,
    lookback_days: int = 365,
) -> ReportContext:
    resolved = resolve_company_id_request(company_id, fiscal_year=fiscal_year)
    return _build_company_report_context_for_resolved(resolved, lookback_days=lookback_days)


def render_company_report_html(ticker_name: str, fiscal_year: int | None = None, lookback_days: int = 365) -> tuple[ReportContext, str]:
    context = build_company_report_context(ticker_name, fiscal_year=fiscal_year, lookback_days=lookback_days)
    return context, render_report_html(context)


def render_company_report_html_for_company_id(
    company_id: str,
    fiscal_year: int | None = None,
    lookback_days: int = 365,
) -> tuple[ReportContext, str]:
    context = build_company_report_context_for_company_id(
        company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
    )
    return context, render_report_html(context)


def _slugify(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "report"


def generate_company_report_html(
    ticker_name: str,
    *,
    fiscal_year: int | None = None,
    lookback_days: int = 365,
    output_dir: str | Path | None = None,
    filename: str | None = None,
) -> dict[str, object]:
    context, html = render_company_report_html(
        ticker_name,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
    )
    target_dir = Path(output_dir).expanduser().resolve() if output_dir else DEFAULT_OUTPUT_DIR.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    final_name = filename or f"{_slugify(context.company.ticker_name)}-{context.company.fiscal_year}-fragility-report.html"
    output_path = target_dir / final_name
    output_path.write_text(html, encoding="utf-8")
    return {
        "context": context,
        "html": html,
        "output_path": str(output_path),
    }


def generate_company_report_html_for_company_id(
    company_id: str,
    *,
    fiscal_year: int | None = None,
    lookback_days: int = 365,
    output_dir: str | Path | None = None,
    filename: str | None = None,
) -> dict[str, object]:
    context, html = render_company_report_html_for_company_id(
        company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
    )
    target_dir = Path(output_dir).expanduser().resolve() if output_dir else DEFAULT_OUTPUT_DIR.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    final_name = filename or f"{_slugify(context.company.ticker_name)}-{context.company.fiscal_year}-fragility-report.html"
    output_path = target_dir / final_name
    output_path.write_text(html, encoding="utf-8")
    return {
        "context": context,
        "html": html,
        "output_path": str(output_path),
    }


def ensure_company_report_pdf_for_company_id(
    company_id: str,
    *,
    fiscal_year: int | None = None,
    lookback_days: int = 365,
    output_dir: str | Path | None = None,
) -> dict[str, object]:
    resolved = resolve_company_id_request(company_id, fiscal_year=fiscal_year)
    target_dir = Path(output_dir).expanduser().resolve() if output_dir else DEFAULT_OUTPUT_DIR.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    report_stem = f"{_slugify(resolved.ticker_name)}-{resolved.fiscal_year}-fragility-report"
    html_path = target_dir / f"{report_stem}.html"
    pdf_path = target_dir / f"{report_stem}.pdf"

    if pdf_path.exists():
        return {
            "created": False,
            "context": None,
            "company": resolved,
            "html_path": str(html_path),
            "pdf_path": str(pdf_path),
            "download_filename": f"{_slugify(resolved.display_name)}-{resolved.fiscal_year}-fragility-report.pdf",
        }

    if not html_path.exists():
        generated = generate_company_report_html_for_company_id(
            company_id,
            fiscal_year=resolved.fiscal_year,
            lookback_days=lookback_days,
            output_dir=target_dir,
            filename=html_path.name,
        )
        context = generated["context"]
    else:
        context = None

    export_report_pdf(html_path=html_path, output_path=pdf_path)
    return {
        "created": True,
        "context": context,
        "company": resolved,
        "html_path": str(html_path),
        "pdf_path": str(pdf_path),
        "download_filename": f"{_slugify(resolved.display_name)}-{resolved.fiscal_year}-fragility-report.pdf",
    }
