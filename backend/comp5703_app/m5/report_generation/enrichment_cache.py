from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .ai_enrichment_store import (
    load_ai_enrichment_cache_payload_from_db,
    upsert_ai_enrichment_cache_payload,
)
from .schemas import FragilityDomainSignal, SimilarCompanyCandidate, TimelineEvent

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_CACHE_DIR = PACKAGE_DIR / "local_caches" / "ai_enrichment"
CACHE_VERSION = 1


def _slugify(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "company"


def external_signals_cache_path(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path | None = None,
) -> Path:
    root = Path(cache_dir).expanduser().resolve() if cache_dir else DEFAULT_CACHE_DIR
    filename = f"{_slugify(company_id)}-{fiscal_year}-lookback-{lookback_days}.json"
    return root / filename


def domain_fragility_cache_path(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path | None = None,
) -> Path:
    return external_signals_cache_path(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=cache_dir,
    )


def _legacy_domain_fragility_cache_path(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path | None = None,
) -> Path:
    root = Path(cache_dir).expanduser().resolve() if cache_dir else DEFAULT_CACHE_DIR
    filename = f"{_slugify(company_id)}-{fiscal_year}-lookback-{lookback_days}-domain-scan.json"
    return root / filename


def _read_cache_payload(cache_path: Path) -> dict[str, object] | None:
    if not cache_path.exists():
        return None

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if int(payload.get("version") or 0) != CACHE_VERSION:
        return None
    return payload


def _cache_root(cache_dir: str | Path | None) -> Path:
    return Path(cache_dir).expanduser().resolve() if cache_dir else DEFAULT_CACHE_DIR


def _read_cache_payload_from_local_or_db(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path | None = None,
) -> dict[str, object] | None:
    cache_path = external_signals_cache_path(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=cache_dir,
    )
    payload = _read_cache_payload(cache_path)
    if payload is not None:
        return payload
    return load_ai_enrichment_cache_payload_from_db(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=_cache_root(cache_dir),
    )


def load_cached_external_signals(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path | None = None,
) -> tuple[str, list[TimelineEvent], list[SimilarCompanyCandidate]] | None:
    payload = _read_cache_payload_from_local_or_db(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=cache_dir,
    )
    if payload is None:
        return None
    if (
        "signal_summary" not in payload
        and "events" not in payload
        and "similar_companies" not in payload
    ):
        return None

    events = [
        TimelineEvent(
            category=str(item.get("category") or "").strip(),
            event_date=str(item.get("event_date") or "").strip(),
            title=str(item.get("title") or "").strip(),
            summary=str(item.get("summary") or "").strip(),
            impact_note=str(item.get("impact_note") or "").strip(),
            source_name=str(item.get("source_name") or "").strip(),
            source_url=str(item.get("source_url") or "").strip(),
            image_url=str(item.get("image_url") or "").strip(),
        )
        for item in payload.get("events", [])
        if isinstance(item, dict)
    ]
    similar_companies = [
        SimilarCompanyCandidate(
            ticker_name=str(item.get("ticker_name") or "").strip(),
            display_name=str(item.get("display_name") or "").strip(),
            rationale=str(item.get("rationale") or "").strip(),
        )
        for item in payload.get("similar_companies", [])
        if isinstance(item, dict)
    ]
    return str(payload.get("signal_summary") or ""), events, similar_companies


def load_cached_domain_fragility_scan(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path | None = None,
) -> list[FragilityDomainSignal] | None:
    cache_path = domain_fragility_cache_path(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=cache_dir,
    )
    payload = _read_cache_payload(cache_path)
    if payload is None:
        legacy_path = _legacy_domain_fragility_cache_path(
            company_id=company_id,
            fiscal_year=fiscal_year,
            lookback_days=lookback_days,
            cache_dir=cache_dir,
        )
        payload = _read_cache_payload(legacy_path)
        if payload is None:
            payload = load_ai_enrichment_cache_payload_from_db(
                company_id=company_id,
                fiscal_year=fiscal_year,
                lookback_days=lookback_days,
                cache_dir=_cache_root(cache_dir),
            )
            if payload is None:
                return None

    domain_items = payload.get("domain_fragility_signals")
    if domain_items is None:
        domain_items = payload.get("domains", [])
    if "domain_fragility_signals" not in payload and "domains" not in payload:
        return None

    return [
        FragilityDomainSignal(
            domain=str(item.get("domain") or "").strip(),
            focus=str(item.get("focus") or "").strip(),
            severity=str(item.get("severity") or "").strip(),
            summary=str(item.get("summary") or "").strip(),
            evidence=str(item.get("evidence") or "").strip(),
            source_name=str(item.get("source_name") or "").strip(),
            source_url=str(item.get("source_url") or "").strip(),
        )
        for item in domain_items
        if isinstance(item, dict)
    ]


def write_cached_external_signals(
    *,
    company_id: str,
    ticker_name: str,
    display_name: str,
    fiscal_year: int,
    lookback_days: int,
    signal_summary: str,
    events: list[TimelineEvent],
    similar_companies: list[SimilarCompanyCandidate],
    cache_dir: str | Path | None = None,
) -> Path:
    cache_path = external_signals_cache_path(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=cache_dir,
    )
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    existing_payload = _read_cache_payload(cache_path) or load_ai_enrichment_cache_payload_from_db(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=_cache_root(cache_dir),
        write_local=False,
    ) or {}
    payload = {
        **existing_payload,
        "version": CACHE_VERSION,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "company_id": company_id,
        "ticker_name": ticker_name,
        "display_name": display_name,
        "fiscal_year": fiscal_year,
        "lookback_days": lookback_days,
        "signal_summary": signal_summary,
        "events": [asdict(item) for item in events],
        "similar_companies": [asdict(item) for item in similar_companies],
    }
    cache_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    upsert_ai_enrichment_cache_payload(
        payload,
        local_cache_path=cache_path,
        sync_source="local",
    )
    return cache_path


def write_cached_domain_fragility_scan(
    *,
    company_id: str,
    ticker_name: str,
    display_name: str,
    fiscal_year: int,
    lookback_days: int,
    domain_signals: list[FragilityDomainSignal],
    cache_dir: str | Path | None = None,
) -> Path:
    cache_path = domain_fragility_cache_path(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=cache_dir,
    )
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    existing_payload = _read_cache_payload(cache_path) or load_ai_enrichment_cache_payload_from_db(
        company_id=company_id,
        fiscal_year=fiscal_year,
        lookback_days=lookback_days,
        cache_dir=_cache_root(cache_dir),
        write_local=False,
    ) or {}
    payload = {
        **existing_payload,
        "version": CACHE_VERSION,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "company_id": company_id,
        "ticker_name": ticker_name,
        "display_name": display_name,
        "fiscal_year": fiscal_year,
        "lookback_days": lookback_days,
        "domain_fragility_signals": [asdict(item) for item in domain_signals],
    }
    cache_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    upsert_ai_enrichment_cache_payload(
        payload,
        local_cache_path=cache_path,
        sync_source="local",
    )
    return cache_path
