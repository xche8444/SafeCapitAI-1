from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class CacheSyncStats:
    local_to_db: int = 0
    db_to_local: int = 0
    unchanged: int = 0
    skipped: int = 0


@dataclass(frozen=True)
class _CacheCandidate:
    payload: dict[str, Any]
    payload_hash: str
    effective_timestamp: datetime
    local_path: Path | None = None


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
TABLE_MODEL_NAMES = (
    "ReportAIEnrichmentCache",
    "ReportAIEnrichmentEvent",
    "ReportAIEnrichmentSimilarCompany",
    "ReportAIEnrichmentDomainSignal",
)


def _db_components(required: bool = False):
    try:
        from comp5703_app.db import models
        from comp5703_app.db.session import SessionLocal
    except RuntimeError:
        if required:
            raise
        return None

    return (
        SessionLocal,
        models.ReportAIEnrichmentCache,
        models.ReportAIEnrichmentEvent,
        models.ReportAIEnrichmentSimilarCompany,
        models.ReportAIEnrichmentDomainSignal,
    )


def _ensure_cache_tables(session: Session) -> None:
    bind = session.get_bind()
    if bind is None:
        return
    from comp5703_app.db import models

    for model_name in TABLE_MODEL_NAMES:
        getattr(models, model_name).__table__.create(bind=bind, checkfirst=True)


def _json_copy(payload: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload, sort_keys=True))


def _slugify(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "company"


def _cache_path_for_payload(payload: dict[str, Any], cache_dir: str | Path) -> Path:
    company_id, fiscal_year, lookback_days = _payload_key(payload)
    root = Path(cache_dir).expanduser().resolve()
    return root / f"{_slugify(company_id)}-{fiscal_year}-lookback-{lookback_days}.json"


def _read_payload_file(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return _json_copy(payload)


def _write_payload_file(payload: dict[str, Any], cache_dir: str | Path) -> Path:
    cache_path = _cache_path_for_payload(payload, cache_dir)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return cache_path


def _payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _payload_key(payload: dict[str, Any]) -> tuple[str, int, int]:
    company_id = str(payload.get("company_id") or "").strip()
    fiscal_year = int(payload.get("fiscal_year") or 0)
    lookback_days = int(payload.get("lookback_days") or 0)
    if not company_id or fiscal_year <= 0 or lookback_days <= 0:
        raise ValueError("AI enrichment cache payload is missing company_id, fiscal_year, or lookback_days.")
    return company_id, fiscal_year, lookback_days


def _parse_payload_written_at(payload: dict[str, Any]) -> datetime | None:
    created_at = payload.get("created_at")
    if not isinstance(created_at, str) or not created_at.strip():
        return None
    value = created_at.strip()
    if value.endswith("Z"):
        value = f"{value[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _local_file_timestamp(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return None


def _effective_timestamp(
    *,
    payload: dict[str, Any],
    fallback: datetime | None,
) -> datetime:
    return _parse_payload_written_at(payload) or fallback or EPOCH


def _safe_payload_key(payload: dict[str, Any]) -> tuple[str, int, int] | None:
    try:
        return _payload_key(payload)
    except (TypeError, ValueError):
        return None


def _payload_list(payload: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = payload.get(key)
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _domain_payload_list(payload: dict[str, Any]) -> list[dict[str, Any]]:
    value = payload.get("domain_fragility_signals")
    if value is None:
        value = payload.get("domains")
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _upsert_payload_in_session(
    session: Session,
    *,
    payload: dict[str, Any],
    local_cache_path: str | Path | None,
    sync_source: str,
) -> None:
    (
        _,
        ReportAIEnrichmentCache,
        ReportAIEnrichmentEvent,
        ReportAIEnrichmentSimilarCompany,
        ReportAIEnrichmentDomainSignal,
    ) = _db_components(required=True)
    company_id, fiscal_year, lookback_days = _payload_key(payload)
    payload = _json_copy(payload)
    events = _payload_list(payload, "events")
    similar_companies = _payload_list(payload, "similar_companies")
    domain_signals = _domain_payload_list(payload)
    now = datetime.now(timezone.utc)
    cache = session.execute(
        select(ReportAIEnrichmentCache).where(
            ReportAIEnrichmentCache.company_id == company_id,
            ReportAIEnrichmentCache.fiscal_year == fiscal_year,
            ReportAIEnrichmentCache.lookback_days == lookback_days,
        )
    ).scalar_one_or_none()

    values = {
        "company_id": company_id,
        "ticker_name": str(payload.get("ticker_name") or ""),
        "display_name": str(payload.get("display_name") or ""),
        "fiscal_year": fiscal_year,
        "lookback_days": lookback_days,
        "version": int(payload.get("version") or 0),
        "raw_payload": payload,
        "signal_summary": str(payload.get("signal_summary") or "") or None,
        "event_count": len(events),
        "similar_company_count": len(similar_companies),
        "domain_signal_count": len(domain_signals),
        "payload_hash": _payload_hash(payload),
        "payload_written_at": _parse_payload_written_at(payload),
        "db_updated_at": now,
        "local_cache_path": str(local_cache_path) if local_cache_path is not None else None,
        "last_synced_at": now,
        "last_sync_source": sync_source,
    }
    if cache is None:
        cache = ReportAIEnrichmentCache(**values)
        session.add(cache)
        session.flush()
    else:
        for key, value in values.items():
            setattr(cache, key, value)
        session.flush()

    session.execute(delete(ReportAIEnrichmentEvent).where(ReportAIEnrichmentEvent.cache_id == cache.id))
    session.execute(delete(ReportAIEnrichmentSimilarCompany).where(ReportAIEnrichmentSimilarCompany.cache_id == cache.id))
    session.execute(delete(ReportAIEnrichmentDomainSignal).where(ReportAIEnrichmentDomainSignal.cache_id == cache.id))
    session.flush()

    session.add_all(
        ReportAIEnrichmentEvent(
            cache_id=cache.id,
            position=position,
            category=str(item.get("category") or ""),
            event_date=str(item.get("event_date") or ""),
            title=str(item.get("title") or ""),
            summary=str(item.get("summary") or ""),
            impact_note=str(item.get("impact_note") or ""),
            source_name=str(item.get("source_name") or ""),
            source_url=str(item.get("source_url") or ""),
            image_url=str(item.get("image_url") or "") or None,
        )
        for position, item in enumerate(events)
    )
    session.add_all(
        ReportAIEnrichmentSimilarCompany(
            cache_id=cache.id,
            position=position,
            ticker_name=str(item.get("ticker_name") or ""),
            display_name=str(item.get("display_name") or ""),
            rationale=str(item.get("rationale") or ""),
        )
        for position, item in enumerate(similar_companies)
    )
    session.add_all(
        ReportAIEnrichmentDomainSignal(
            cache_id=cache.id,
            position=position,
            domain=str(item.get("domain") or ""),
            focus=str(item.get("focus") or ""),
            severity=str(item.get("severity") or ""),
            summary=str(item.get("summary") or ""),
            evidence=str(item.get("evidence") or ""),
            source_name=str(item.get("source_name") or ""),
            source_url=str(item.get("source_url") or ""),
        )
        for position, item in enumerate(domain_signals)
    )


def upsert_ai_enrichment_cache_payload(
    payload: dict[str, Any],
    *,
    local_cache_path: str | Path | None = None,
    sync_source: str = "local",
    required_db: bool = False,
) -> bool:
    components = _db_components(required=required_db)
    if components is None:
        return False
    SessionLocal = components[0]
    with SessionLocal() as session:
        _ensure_cache_tables(session)
        _upsert_payload_in_session(
            session,
            payload=payload,
            local_cache_path=local_cache_path,
            sync_source=sync_source,
        )
        session.commit()
    return True


def load_ai_enrichment_cache_payload_from_db(
    *,
    company_id: str,
    fiscal_year: int,
    lookback_days: int,
    cache_dir: str | Path,
    write_local: bool = True,
) -> dict[str, Any] | None:
    components = _db_components(required=False)
    if components is None:
        return None
    SessionLocal, ReportAIEnrichmentCache, *_ = components
    with SessionLocal() as session:
        _ensure_cache_tables(session)
        cache = session.execute(
            select(ReportAIEnrichmentCache).where(
                ReportAIEnrichmentCache.company_id == company_id,
                ReportAIEnrichmentCache.fiscal_year == fiscal_year,
                ReportAIEnrichmentCache.lookback_days == lookback_days,
            )
        ).scalar_one_or_none()
        if cache is None or not isinstance(cache.raw_payload, dict):
            return None
        payload = _json_copy(cache.raw_payload)

    if write_local:
        _write_payload_file(payload, cache_dir)
    return payload


def _load_local_candidates(cache_dir: str | Path) -> dict[tuple[str, int, int], _CacheCandidate]:
    root = Path(cache_dir).expanduser().resolve()
    candidates: dict[tuple[str, int, int], _CacheCandidate] = {}
    if not root.exists():
        return candidates

    for path in root.glob("*.json"):
        payload = _read_payload_file(path)
        if payload is None:
            continue
        key = _safe_payload_key(payload)
        if key is None:
            continue
        fallback = _local_file_timestamp(path)
        candidate = _CacheCandidate(
            payload=payload,
            payload_hash=_payload_hash(payload),
            effective_timestamp=_effective_timestamp(payload=payload, fallback=fallback),
            local_path=path,
        )
        existing = candidates.get(key)
        if existing is None or candidate.effective_timestamp > existing.effective_timestamp:
            candidates[key] = candidate
    return candidates


def _load_db_candidates(session: Session) -> dict[tuple[str, int, int], _CacheCandidate]:
    components = _db_components(required=True)
    _, ReportAIEnrichmentCache, *_ = components
    rows = session.execute(select(ReportAIEnrichmentCache)).scalars().all()
    candidates: dict[tuple[str, int, int], _CacheCandidate] = {}
    for row in rows:
        if not isinstance(row.raw_payload, dict):
            continue
        payload = _json_copy(row.raw_payload)
        key = _safe_payload_key(payload)
        if key is None:
            continue
        fallback = row.db_updated_at
        if fallback is not None and fallback.tzinfo is None:
            fallback = fallback.replace(tzinfo=timezone.utc)
        candidate = _CacheCandidate(
            payload=payload,
            payload_hash=row.payload_hash or _payload_hash(payload),
            effective_timestamp=_effective_timestamp(payload=payload, fallback=fallback),
            local_path=Path(row.local_cache_path).expanduser().resolve() if row.local_cache_path else None,
        )
        existing = candidates.get(key)
        if existing is None or candidate.effective_timestamp > existing.effective_timestamp:
            candidates[key] = candidate
    return candidates


def _mark_db_sync_metadata(
    session: Session,
    *,
    payload: dict[str, Any],
    local_cache_path: str | Path | None,
    sync_source: str,
) -> None:
    components = _db_components(required=True)
    _, ReportAIEnrichmentCache, *_ = components
    company_id, fiscal_year, lookback_days = _payload_key(payload)
    cache = session.execute(
        select(ReportAIEnrichmentCache).where(
            ReportAIEnrichmentCache.company_id == company_id,
            ReportAIEnrichmentCache.fiscal_year == fiscal_year,
            ReportAIEnrichmentCache.lookback_days == lookback_days,
        )
    ).scalar_one_or_none()
    if cache is None:
        _upsert_payload_in_session(
            session,
            payload=payload,
            local_cache_path=local_cache_path,
            sync_source=sync_source,
        )
        return
    cache.last_synced_at = datetime.now(timezone.utc)
    cache.last_sync_source = sync_source
    if local_cache_path is not None:
        cache.local_cache_path = str(local_cache_path)


def sync_ai_enrichment_caches(cache_dir: str | Path) -> CacheSyncStats:
    components = _db_components(required=True)
    SessionLocal = components[0]
    local_to_db = 0
    db_to_local = 0
    unchanged = 0
    skipped = 0

    local_candidates = _load_local_candidates(cache_dir)
    with SessionLocal() as session:
        _ensure_cache_tables(session)
        db_candidates = _load_db_candidates(session)
        for key in sorted(set(local_candidates) | set(db_candidates)):
            local = local_candidates.get(key)
            db = db_candidates.get(key)
            try:
                if local is not None and db is None:
                    cache_path = _write_payload_file(local.payload, cache_dir)
                    _upsert_payload_in_session(
                        session,
                        payload=local.payload,
                        local_cache_path=cache_path,
                        sync_source="local",
                    )
                    local_to_db += 1
                elif db is not None and local is None:
                    cache_path = _write_payload_file(db.payload, cache_dir)
                    _mark_db_sync_metadata(
                        session,
                        payload=db.payload,
                        local_cache_path=cache_path,
                        sync_source="db",
                    )
                    db_to_local += 1
                elif local is not None and db is not None and local.payload_hash == db.payload_hash:
                    cache_path = local.local_path or _cache_path_for_payload(local.payload, cache_dir)
                    _mark_db_sync_metadata(
                        session,
                        payload=local.payload,
                        local_cache_path=cache_path,
                        sync_source="unchanged",
                    )
                    unchanged += 1
                elif local is not None and db is not None and local.effective_timestamp >= db.effective_timestamp:
                    cache_path = _write_payload_file(local.payload, cache_dir)
                    _upsert_payload_in_session(
                        session,
                        payload=local.payload,
                        local_cache_path=cache_path,
                        sync_source="local",
                    )
                    local_to_db += 1
                elif db is not None:
                    cache_path = _write_payload_file(db.payload, cache_dir)
                    _mark_db_sync_metadata(
                        session,
                        payload=db.payload,
                        local_cache_path=cache_path,
                        sync_source="db",
                    )
                    db_to_local += 1
                else:
                    skipped += 1
            except (OSError, TypeError, ValueError):
                skipped += 1
        session.commit()

    return CacheSyncStats(
        local_to_db=local_to_db,
        db_to_local=db_to_local,
        unchanged=unchanged,
        skipped=skipped,
    )
