from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Any, Iterable, Literal

from openai import OpenAI

from comp5703_app.repositories import db_repository as repository

DEFAULT_SIMILAR_COMPANY_SEARCH_LIMIT = 10
SIMILAR_COMPANY_SEARCH_LIMIT_ENV = "M5_SIMILAR_COMPANY_SEARCH_LIMIT"
DEFAULT_OPENAI_MODEL = "gpt-5.5"
DEFAULT_TEXT_VERBOSITY = "low"
DEFAULT_REASONING_EFFORT = "low"
DEFAULT_SEARCH_CONTEXT_SIZE = "low"
DEFAULT_INCLUDE = [
    "reasoning.encrypted_content",
    "web_search_call.action.sources",
]
CANDIDATE_POOL_LIMIT = 120


class SimilarCompanySearchError(RuntimeError):
    pass


@dataclass(frozen=True)
class _CompanyProfile:
    company_id: str
    display_name: str
    country: str
    country_id: str
    sector: str
    fiscal_year: int
    assets: float
    fragility_score: int
    risk_state: str
    summary: str = ""
    top_risk_drivers: tuple[dict[str, Any], ...] = ()


def configured_similar_company_search_limit() -> int:
    raw = os.getenv(SIMILAR_COMPANY_SEARCH_LIMIT_ENV)
    if raw is None:
        return DEFAULT_SIMILAR_COMPANY_SEARCH_LIMIT
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_SIMILAR_COMPANY_SEARCH_LIMIT
    return value if value > 0 else DEFAULT_SIMILAR_COMPANY_SEARCH_LIMIT


def generate_similar_company_ids(
    company_id: str,
    n: int | None = None,
    *,
    provider: Literal["auto", "openai", "local"] = "auto",
) -> list[str]:
    limit = _resolve_limit(n)
    if provider == "local":
        return generate_similar_company_ids_local(company_id, limit)
    if provider == "openai":
        return generate_similar_company_ids_openai(company_id, limit)

    try:
        return generate_similar_company_ids_openai(company_id, limit)
    except SimilarCompanySearchError:
        return generate_similar_company_ids_local(company_id, limit)


def generate_similar_company_ids_local(company_id: str, n: int | None = None) -> list[str]:
    limit = _resolve_limit(n)
    target = _load_company_profile(company_id)
    candidates = _candidate_pool(target, minimum_size=limit)
    ranked = sorted(candidates, key=lambda item: _local_similarity_key(target, item))
    return [item.company_id for item in ranked[:limit]]


def generate_similar_company_ids_openai(company_id: str, n: int | None = None) -> list[str]:
    limit = _resolve_limit(n)
    tools = _tools()
    if not tools:
        raise SimilarCompanySearchError("OPENAI_WEB_SEARCH_ENABLED must be true for live similar-company search.")

    client = _client()
    if client is None:
        raise SimilarCompanySearchError("OPENAI_API_KEY is required for live similar-company search.")

    target = _load_company_profile(company_id)
    candidates = _candidate_pool(target, minimum_size=limit)
    if not candidates:
        return []

    try:
        response = client.responses.create(
            model=os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
            input=_openai_prompt(target=target, candidates=candidates, limit=limit),
            text={
                "format": {
                    "type": "json_schema",
                    "name": "similar_company_id_search",
                    "schema": _similar_company_schema(limit),
                    "strict": True,
                },
                "verbosity": os.getenv("OPENAI_TEXT_VERBOSITY", DEFAULT_TEXT_VERBOSITY),
            },
            reasoning={
                "effort": os.getenv("OPENAI_REASONING_EFFORT", DEFAULT_REASONING_EFFORT),
                "summary": _reasoning_summary(),
            },
            tools=tools,
            store=_env_bool("OPENAI_STORE", default=True),
            include=_include(),
        )
    except Exception as exc:
        raise SimilarCompanySearchError(f"Live similar-company search failed: {exc}") from exc

    raw_text = _response_text(response)
    if not raw_text:
        raise SimilarCompanySearchError("Live similar-company search returned an empty response.")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SimilarCompanySearchError("Live similar-company search did not return valid JSON.") from exc

    company_ids = payload.get("company_ids", [])
    if not isinstance(company_ids, list):
        raise SimilarCompanySearchError("Live similar-company search returned an invalid company_ids value.")

    return _valid_company_ids(
        company_ids,
        target_company_id=target.company_id,
        candidates=candidates,
        limit=limit,
    )


def _resolve_limit(n: int | None) -> int:
    if n is None:
        return configured_similar_company_search_limit()
    if n <= 0:
        raise ValueError("Similar company limit must be greater than zero.")
    return n


def _latest_fiscal_year(company_id: str) -> int:
    try:
        history = repository.get_company_report_history(company_id=company_id, from_year=None, to_year=None)
    except ValueError as exc:
        raise SimilarCompanySearchError(f"Invalid company id '{company_id}'.") from exc
    if not history:
        raise SimilarCompanySearchError(f"Tracked company '{company_id}' was not found in the artifact database.")
    return max(int(item["year"]) for item in history)


def _load_company_profile(company_id: str, fiscal_year: int | None = None) -> _CompanyProfile:
    resolved_year = fiscal_year or _latest_fiscal_year(company_id)
    detail = repository.get_company_detail(company_id=company_id, year=resolved_year)
    if detail is None:
        raise SimilarCompanySearchError(f"Tracked company '{company_id}' was not found for fiscal year {resolved_year}.")

    insight = repository.get_company_insight(company_id=company_id, year=resolved_year) or {}
    snapshot = dict(detail.get("snapshot") or {})
    return _CompanyProfile(
        company_id=str(detail.get("id") or company_id),
        display_name=str(detail.get("name") or company_id),
        country=str(detail.get("country") or ""),
        country_id=str(detail.get("countryId") or company_id.split(":", 1)[0]),
        sector=str(detail.get("sector") or ""),
        fiscal_year=int(snapshot.get("year") or resolved_year),
        assets=float(snapshot.get("assets") or 0.0),
        fragility_score=int(detail.get("fragilityScore") or snapshot.get("fragilityScore") or 0),
        risk_state=str(detail.get("riskState") or "Unknown"),
        summary=str(insight.get("summary") or ""),
        top_risk_drivers=tuple(item for item in insight.get("topRiskDrivers", []) if isinstance(item, dict)),
    )


def _candidate_pool(target: _CompanyProfile, *, minimum_size: int) -> list[_CompanyProfile]:
    seen = {target.company_id}
    candidates: list[_CompanyProfile] = []
    pool_limit = min(250, max(CANDIDATE_POOL_LIMIT, minimum_size * 8))
    queries = (
        {"sector": target.sector or "All Industries", "country_id": target.country_id},
        {"sector": "All Industries", "country_id": target.country_id},
        {"sector": target.sector or "All Industries", "country_id": None},
        {"sector": "All Industries", "country_id": None},
    )

    for query in queries:
        rows = repository.list_companies(
            year=target.fiscal_year,
            search="",
            sector=query["sector"],
            asset="All Sizes",
            fragility_min=0,
            confidence_min=0,
            risk_level="All Risk Levels",
            country_id=query["country_id"],
            sort="assets_desc",
            limit=pool_limit,
            offset=0,
        )
        for row in rows:
            candidate_id = str(row.get("id") or "")
            if not candidate_id or candidate_id in seen:
                continue
            seen.add(candidate_id)
            candidates.append(_profile_from_listing(row, fiscal_year=target.fiscal_year))
            if len(candidates) >= pool_limit:
                return candidates

    return candidates


def _profile_from_listing(row: dict[str, Any], *, fiscal_year: int) -> _CompanyProfile:
    snapshot = dict(row.get("snapshot") or {})
    return _CompanyProfile(
        company_id=str(row.get("id") or ""),
        display_name=str(row.get("name") or row.get("id") or ""),
        country=str(row.get("country") or ""),
        country_id=str(row.get("countryId") or ""),
        sector=str(row.get("sector") or ""),
        fiscal_year=int(snapshot.get("year") or fiscal_year),
        assets=float(snapshot.get("assets") or 0.0),
        fragility_score=int(snapshot.get("fragilityScore") or snapshot.get("fragility") or 0),
        risk_state=str(row.get("riskState") or "Unknown"),
    )


def _local_similarity_key(target: _CompanyProfile, candidate: _CompanyProfile) -> tuple[int, int, float, int, str]:
    sector_distance = 0 if _normalized(target.sector) == _normalized(candidate.sector) else 1
    country_distance = 0 if target.country_id == candidate.country_id else 1
    asset_distance = abs(math.log1p(max(target.assets, 0.0)) - math.log1p(max(candidate.assets, 0.0)))
    fragility_distance = abs(target.fragility_score - candidate.fragility_score)
    return (sector_distance, country_distance, asset_distance, fragility_distance, candidate.company_id)


def _normalized(value: str) -> str:
    return " ".join(value.lower().split())


def _openai_prompt(
    *,
    target: _CompanyProfile,
    candidates: Iterable[_CompanyProfile],
    limit: int,
) -> str:
    driver_text = "; ".join(
        f"{item.get('label', '').strip()}: {str(item.get('value') or '').strip()}"
        for item in target.top_risk_drivers
        if item.get("label") or item.get("value")
    ) or "No specific driver labels were available."
    candidate_text = "\n".join(
        "- "
        f"company_id={item.company_id}; "
        f"display_name={item.display_name}; "
        f"country={item.country}; "
        f"sector={item.sector}; "
        f"assets={item.assets:.1f}B; "
        f"fragility_score={item.fragility_score}; "
        f"risk_state={item.risk_state}"
        for item in candidates
    )

    return f"""
You are selecting similar companies for a read-only financial fragility monitoring system.

Target company:
- Company ID: {target.company_id}
- Display name: {target.display_name}
- Country / market: {target.country}
- Sector: {target.sector}
- Fiscal year: {target.fiscal_year}
- Assets: {target.assets:.1f}B
- Current fragility score: {target.fragility_score}
- Current risk state: {target.risk_state}
- Internal summary: {target.summary}
- Top risk drivers: {driver_text}

Candidate tracked companies:
{candidate_text}

Task:
- Use web search when helpful to decide which tracked companies are operationally or financially comparable to the target.
- Return at most {limit} company_ids.
- Return fewer than {limit} when fewer clear comparable companies exist.
- Only return IDs from the Candidate tracked companies list.
- Do not return the target company ID.
- Prefer companies with comparable business model, sector exposure, market context, asset scale, and financial fragility profile.
- Do not provide valuation advice.

Formatting requirements:
- Output valid JSON that matches the provided schema exactly.
- Preserve the candidate company_id string exactly.
- Do not include explanations or company names in the output.
""".strip()


def _similar_company_schema(limit: int) -> dict[str, object]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "company_ids": {
                "type": "array",
                "description": "Tracked company IDs that are comparable to the target. May contain fewer than the requested limit.",
                "maxItems": limit,
                "items": {"type": "string"},
            }
        },
        "required": ["company_ids"],
    }


def _valid_company_ids(
    values: Iterable[object],
    *,
    target_company_id: str,
    candidates: Iterable[_CompanyProfile],
    limit: int,
) -> list[str]:
    candidate_ids = {item.company_id for item in candidates}
    seen = {target_company_id}
    valid: list[str] = []
    for value in values:
        company_id = str(value or "").strip()
        if not company_id or company_id in seen or company_id not in candidate_ids:
            continue
        seen.add(company_id)
        valid.append(company_id)
        if len(valid) >= limit:
            break
    return valid


def _api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API")


def _client() -> OpenAI | None:
    api_key = _api_key()
    if not api_key:
        return None

    kwargs = {}
    if not os.getenv("OPENAI_API_KEY"):
        kwargs["api_key"] = api_key
    if os.getenv("OPENAI_BASE_URL"):
        kwargs["base_url"] = os.getenv("OPENAI_BASE_URL")
    return OpenAI(**kwargs)


def _env_bool(name: str, *, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _reasoning_summary() -> str | None:
    value = os.getenv("OPENAI_REASONING_SUMMARY", "null").strip()
    if not value or value.lower() == "null":
        return None
    return value


def _include() -> list[str]:
    raw = os.getenv("OPENAI_INCLUDE")
    if raw is None:
        return list(DEFAULT_INCLUDE)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _tools() -> list[dict[str, object]]:
    if not _env_bool("OPENAI_WEB_SEARCH_ENABLED", default=True):
        return []
    return [
        {
            "type": "web_search",
            "user_location": {
                "type": "approximate",
            },
            "search_context_size": os.getenv("OPENAI_SEARCH_CONTEXT_SIZE", DEFAULT_SEARCH_CONTEXT_SIZE),
        }
    ]


def _response_text(response: object) -> str:
    text = getattr(response, "output_text", None)
    if isinstance(text, str):
        return text.strip()

    if hasattr(response, "model_dump"):
        data = response.model_dump()
    elif isinstance(response, dict):
        data = response
    else:
        data = {}

    output_chunks: list[str] = []
    for item in data.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if not isinstance(content, dict):
                continue
            content_text = content.get("text")
            if isinstance(content_text, str):
                output_chunks.append(content_text)
    return "".join(output_chunks).strip()
