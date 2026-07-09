from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime
from functools import lru_cache
import re
from typing import Any, Mapping, Optional
from urllib.parse import quote, unquote

from sqlalchemy import MetaData, Table, and_, func, inspect, select

from ..db.session import SessionLocal, engine
from ..languages import language_options
from ..m4_analysis.artifact_store import (
    artifact_category_score_column_name,
    artifact_rule_score_column_name,
    discover_artifact_countries,
)
from ..m4_analysis.config import get_rule_config
from ..services.canonical_companies import canonical_company_ids

ASSET_BUCKETS = ["All Sizes", "Under $75B", "$75B-$150B", "Over $150B"]
RISK_LEVEL_FILTERS = ["All Risk Levels", "Fragile", "Warning", "Stable"]
DEFAULT_MARKET_ID = "germany"
DISPLAY_SCALE = 1_000_000_000

MARKET_METADATA: dict[str, dict[str, Any]] = {
    "australia": {"name": "Australia", "lat": -25.2744, "lon": 133.7751},
    "brazil": {"name": "Brazil", "lat": -14.2350, "lon": -51.9253},
    "canada": {"name": "Canada", "lat": 56.1304, "lon": -106.3468},
    "china": {"name": "China", "lat": 35.8617, "lon": 104.1954},
    "france": {"name": "France", "lat": 46.2276, "lon": 2.2137},
    "germany": {"name": "Germany", "lat": 51.1657, "lon": 10.4515},
    "hong_kong": {"name": "Hong Kong", "lat": 22.3193, "lon": 114.1694},
    "india": {"name": "India", "lat": 20.5937, "lon": 78.9629},
    "italy": {"name": "Italy", "lat": 41.8719, "lon": 12.5674},
    "japan": {"name": "Japan", "lat": 36.2048, "lon": 138.2529},
    "mexico": {"name": "Mexico", "lat": 23.6345, "lon": -102.5528},
    "netherlands": {"name": "Netherlands", "lat": 52.1326, "lon": 5.2913},
    "saudi_arabia": {"name": "Saudi Arabia", "lat": 23.8859, "lon": 45.0792},
    "singapore": {"name": "Singapore", "lat": 1.3521, "lon": 103.8198},
    "south_africa": {"name": "South Africa", "lat": -30.5595, "lon": 22.9375},
    "south_korea": {"name": "South Korea", "lat": 35.9078, "lon": 127.7669},
    "spain": {"name": "Spain", "lat": 40.4637, "lon": -3.7492},
    "switzerland": {"name": "Switzerland", "lat": 46.8182, "lon": 8.2275},
    "turkey": {"name": "Turkey", "lat": 38.9637, "lon": 35.2433},
    "united_arab_emirates": {"name": "United Arab Emirates", "lat": 23.4241, "lon": 53.8478},
    "united_kingdom": {"name": "United Kingdom", "lat": 55.3781, "lon": -3.4360},
    "united_states": {"name": "United States", "lat": 37.0902, "lon": -95.7129},
}

FINANCIAL_SECTOR = "Unclassified"
CATEGORY_SCORE_AXES: tuple[str, ...] = ("liquidity", "debt", "refinancing")

ARTIFACT_LIST_COLUMNS: tuple[str, ...] = (
    "company_code",
    "company_name",
    "fiscal_year",
    "assets",
    "liabilities",
    "equity",
    "fragility_score",
    "confidence_score",
    "leverage",
    "current_ratio",
    "intangible_ratio",
    "short_term_debt",
    "long_term_debt",
    "total_debt",
    "payables",
    "deferred_items",
    "other_liabilities",
    "risk_level",
    "risk_state",
)

BALANCE_ASSET_KEYS = {
    "cash": (
        "CashAndCashEquivalents",
        "CashCashEquivalentsAndShortTermInvestments",
        "CashEquivalents",
        "CashFinancial",
    ),
    "receivables": ("AccountsReceivable", "Receivables", "GrossAccountsReceivable"),
    "inventory": ("Inventory",),
    "ppe": ("NetPPE", "PropertyPlantEquipmentNet", "Properties", "GrossPPE"),
    "intangibles": (
        "GoodwillAndOtherIntangibleAssets",
        "OtherIntangibleAssets",
        "IntangibleAssets",
    ),
}

BALANCE_LIABILITY_KEYS = {
    "shortTermDebt": (
        "CurrentDebtAndCapitalLeaseObligation",
        "CurrentDebt",
        "ShortTermDebt",
    ),
    "longTermDebt": (
        "LongTermDebtAndCapitalLeaseObligation",
        "LongTermDebt",
        "LongTermDebtNoncurrent",
    ),
    "payables": ("Payables", "AccountsPayable", "PayablesAndAccruedExpenses"),
    "deferredItems": (
        "DeferredRevenue",
        "DeferredRevenueCurrent",
        "CurrentDeferredRevenue",
        "DeferredTaxLiabilitiesNonCurrent",
    ),
}

BALANCE_EQUITY_KEYS = {
    "commonEquity": ("CommonStockEquity", "StockholdersEquity", "CommonStock"),
    "retainedEarnings": ("RetainedEarnings",),
}


def _asset_bucket(assets_in_billions: float) -> str:
    if assets_in_billions < 75:
        return "Under $75B"
    if assets_in_billions <= 150:
        return "$75B-$150B"
    return "Over $150B"


def _to_billions(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return round(float(value) / DISPLAY_SCALE, 1)


def _round_score(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), 1)


def _safe_score(value: Any) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return score if math.isfinite(score) else None


def _company_id(market_id: str, company_code: str) -> str:
    return f"{market_id}:{quote(company_code, safe='')}"


def _parse_company_id(company_id: str) -> tuple[str, str]:
    market_id, encoded_company_code = company_id.split(":", 1)
    return market_id, unquote(encoded_company_code)


def _empty_scoring_trends(company_id: str) -> dict[str, Any]:
    return {"companyId": company_id, "asOf": None, "categories": []}


def _config_rule_enabled(rule_cfg: Mapping[str, Any]) -> bool:
    raw_enabled = rule_cfg.get("enabled", True)
    if isinstance(raw_enabled, str):
        return raw_enabled.strip().lower() not in {"", "0", "false", "no", "off"}
    return bool(raw_enabled)


def _category_label_from_config(category: str, config: Mapping[str, Any]) -> str:
    categories = config.get("categories")
    if isinstance(categories, Mapping):
        category_spec = categories.get(category)
        if isinstance(category_spec, Mapping) and category_spec.get("label") not in (None, ""):
            return str(category_spec["label"])

    category_labels = config.get("category_labels")
    if isinstance(category_labels, Mapping) and category_labels.get(category) not in (None, ""):
        return str(category_labels[category])

    return category.replace("_", " ").title()


def _scoring_category_definitions() -> list[dict[str, Any]]:
    config = get_rule_config()
    rule_store = config.get("rule_store", {})
    if not isinstance(rule_store, Mapping):
        return []

    rules_by_category: dict[str, list[dict[str, str]]] = defaultdict(list)
    for rule_id, rule_cfg in rule_store.items():
        if not isinstance(rule_cfg, Mapping) or not _config_rule_enabled(rule_cfg):
            continue
        category = str(rule_cfg.get("category") or "")
        if not category:
            continue
        rule_key = str(rule_id)
        rules_by_category[category].append(
            {
                "id": rule_key,
                "label": str(rule_cfg.get("label") or rule_key),
                "description": str(rule_cfg.get("description") or ""),
            }
        )

    raw_order = config.get("category_order", [])
    ordered_categories = [
        str(category)
        for category in raw_order
        if str(category) in rules_by_category
    ] if isinstance(raw_order, list) else []
    ordered_categories.extend(sorted(set(rules_by_category) - set(ordered_categories)))

    return [
        {
            "id": category,
            "label": _category_label_from_config(category, config),
            "rules": rules_by_category[category],
        }
        for category in ordered_categories
    ]


def _period_label(row: Mapping[str, Any], fallback_index: int) -> str:
    fiscal_year = row.get("fiscal_year")
    if fiscal_year not in (None, ""):
        try:
            numeric_year = float(fiscal_year)
            if math.isfinite(numeric_year) and numeric_year.is_integer():
                return str(int(numeric_year))
        except (TypeError, ValueError):
            pass
        return str(fiscal_year)

    for key in ("report_date", "snapshot_date", "as_of", "period"):
        value = row.get(key)
        if value in (None, ""):
            continue
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = str(value).strip()
        if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
            return text[:10]
        return text

    row_id = row.get("id")
    if row_id not in (None, ""):
        return str(row_id)
    return str(fallback_index + 1)


def _market_name(market_id: str) -> str:
    metadata = MARKET_METADATA.get(market_id)
    if metadata:
        return str(metadata["name"])
    return market_id.replace("_", " ").title()


def _market_coords(market_id: str) -> tuple[float, float]:
    metadata = MARKET_METADATA.get(market_id, {})
    return float(metadata.get("lat", 0.0)), float(metadata.get("lon", 0.0))


@lru_cache
def _artifact_countries() -> list[str]:
    return discover_artifact_countries(engine)


@lru_cache
def _artifact_table(country_slug: str) -> Table:
    metadata = MetaData()
    return Table(f"{country_slug}_artifact", metadata, autoload_with=engine)


@lru_cache
def _company_reference_table() -> Optional[Table]:
    if not inspect(engine).has_table("companies"):
        return None
    metadata = MetaData()
    return Table("companies", metadata, autoload_with=engine)


@lru_cache
def _company_year_table(country_slug: str) -> Table:
    metadata = MetaData()
    return Table(f"{country_slug}_company_years", metadata, autoload_with=engine)


@lru_cache
def _line_item_table(country_slug: str) -> Table:
    metadata = MetaData()
    return Table(f"{country_slug}_line_items", metadata, autoload_with=engine)


def _normalize_search_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _search_terms(search: str) -> list[str]:
    return [term for term in _normalize_search_text(search).split() if term]


@lru_cache(maxsize=32)
def _company_name_lookup(country_slug: str) -> dict[str, str]:
    if country_slug not in _artifact_countries():
        return {}
    if not inspect(engine).has_table(f"{country_slug}_company_years"):
        return {}
    company_year = _company_year_table(country_slug)
    with SessionLocal() as session:
        rows = session.execute(
            select(company_year.c.stock_code, company_year.c.stock_name)
            .where(company_year.c.stock_name.is_not(None))
            .order_by(company_year.c.fiscal_year.desc())
        ).all()

    lookup: dict[str, str] = {}
    for stock_code, stock_name in rows:
        code = str(stock_code or "").strip()
        name = str(stock_name or "").strip()
        if not code or not name:
            continue
        existing = lookup.get(code)
        if existing and existing.lower() != code.lower():
            continue
        lookup[code] = name
    return lookup


def _company_display_name(country_slug: str, company_code: str, artifact_name: Any) -> str:
    fallback = str(artifact_name or "").strip()
    code = company_code.strip()
    lookup_name = _company_name_lookup(country_slug).get(code, "").strip()
    if lookup_name:
        return lookup_name
    if fallback and fallback.lower() != code.lower():
        return fallback
    return code


def _available_years() -> list[int]:
    years: set[int] = set()
    with SessionLocal() as session:
        for country_slug in _artifact_countries():
            artifact = _artifact_table(country_slug)
            values = session.scalars(select(artifact.c.fiscal_year).distinct()).all()
            years.update(int(value) for value in values if value is not None)
    return sorted(years)


def _resolve_sector(session, market_id: str, company_name: str) -> str:
    reference = _company_reference_table()
    if reference is None:
        return FINANCIAL_SECTOR
    sector = session.scalar(
        select(reference.c.sector).where(
            reference.c.market_id == market_id,
            reference.c.name == company_name,
        )
    )
    return str(sector) if sector else FINANCIAL_SECTOR


def _available_sectors(session) -> list[str]:
    reference = _company_reference_table()
    if reference is None:
        return []
    sectors = session.scalars(
        select(reference.c.sector).distinct().where(reference.c.sector.is_not(None)).order_by(reference.c.sector.asc())
    ).all()
    normalized = [str(sector).strip() for sector in sectors if str(sector).strip()]
    return [sector for sector in normalized if sector != FINANCIAL_SECTOR]


def _snapshot_from_artifact(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "year": int(row["fiscal_year"]),
        "assets": _to_billions(row["assets"]) or 0.0,
        "liabilities": _to_billions(row["liabilities"]) or 0.0,
        "equity": _to_billions(row["equity"]) or 0.0,
        "fragility": int(row["fragility_score"] or 0),
        "fragilityScore": int(row["fragility_score"] or 0),
        "confidence": int(row["confidence_score"] or 0),
        "confidenceScore": int(row["confidence_score"] or 0),
        "leverage": float(row["leverage"]) if row["leverage"] is not None else None,
        "currentRatio": float(row["current_ratio"]) if row["current_ratio"] is not None else None,
        "intangibleRatio": float(row["intangible_ratio"]) if row["intangible_ratio"] is not None else None,
        "shortTermDebt": _to_billions(row["short_term_debt"]),
        "longTermDebt": _to_billions(row["long_term_debt"]),
        "totalDebt": _to_billions(row["total_debt"]),
        "payables": _to_billions(row["payables"]),
        "deferredItems": _to_billions(row["deferred_items"]),
        "otherLiabilities": _to_billions(row["other_liabilities"]),
    }


def _artifact_rows_for_year(
    session,
    *,
    year: int,
    market_id: Optional[str] = None,
    columns: Optional[tuple[str, ...]] = None,
) -> list[tuple[str, Mapping[str, Any]]]:
    rows: list[tuple[str, Any]] = []
    countries_source = _artifact_countries()
    countries = [market_id] if market_id else countries_source
    for country_slug in countries:
        if country_slug not in countries_source:
            continue
        artifact = _artifact_table(country_slug)
        latest_per_company = (
            select(
                artifact.c.company_code.label("company_code"),
                func.max(artifact.c.fiscal_year).label("latest_year"),
            )
            .where(artifact.c.fiscal_year <= year)
            .group_by(artifact.c.company_code)
            .subquery()
        )

        if columns:
            select_columns = [artifact.c[column] for column in columns]
        else:
            select_columns = [artifact]

        result = session.execute(
            select(*select_columns).join(
                latest_per_company,
                and_(
                    artifact.c.company_code == latest_per_company.c.company_code,
                    artifact.c.fiscal_year == latest_per_company.c.latest_year,
                ),
            )
        ).mappings().all()
        # For edge cases where requested year is earlier than available data,
        # fall back to each company's globally latest snapshot.
        if not result:
            latest_per_company_any = (
                select(
                    artifact.c.company_code.label("company_code"),
                    func.max(artifact.c.fiscal_year).label("latest_year"),
                )
                .group_by(artifact.c.company_code)
                .subquery()
            )
            result = session.execute(
                select(*select_columns).join(
                    latest_per_company_any,
                    and_(
                        artifact.c.company_code == latest_per_company_any.c.company_code,
                        artifact.c.fiscal_year == latest_per_company_any.c.latest_year,
                    ),
                )
            ).mappings().all()
        rows.extend((country_slug, record) for record in result)
    return rows


@lru_cache(maxsize=16)
def _cached_latest_rows(year: int, market_id: Optional[str]) -> tuple[tuple[str, dict[str, Any]], ...]:
    with SessionLocal() as session:
        rows = _artifact_rows_for_year(
            session,
            year=year,
            market_id=market_id,
            columns=ARTIFACT_LIST_COLUMNS,
        )
    return tuple((country_slug, dict(record)) for country_slug, record in rows)


@lru_cache
def _sector_lookup() -> dict[tuple[str, str], str]:
    reference = _company_reference_table()
    if reference is None:
        return {}
    with SessionLocal() as session:
        rows = session.execute(
            select(reference.c.market_id, reference.c.name, reference.c.sector).where(reference.c.sector.is_not(None))
        ).all()
    lookup: dict[tuple[str, str], str] = {}
    for market_id, name, sector in rows:
        market = str(market_id)
        company_name = str(name)
        sector_value = str(sector).strip()
        if not sector_value:
            continue
        lookup[(market, company_name)] = sector_value
    return lookup


def clear_metadata_cache() -> None:
    """Clear reflected-table and derived lookup caches after sync creates new artifact tables."""
    _artifact_countries.cache_clear()
    _artifact_table.cache_clear()
    _company_reference_table.cache_clear()
    _company_year_table.cache_clear()
    _line_item_table.cache_clear()
    _company_name_lookup.cache_clear()
    _cached_latest_rows.cache_clear()
    _canonical_company_ids_for_year.cache_clear()
    _sector_lookup.cache_clear()


def _resolve_sector_cached(market_id: str, company_name: str) -> str:
    return _sector_lookup().get((market_id, company_name), FINANCIAL_SECTOR)


def _matches_search(country_slug: str, company_name: str, company_code: str, search: str, sector: str) -> bool:
    terms = _search_terms(search)
    if not terms:
        return True
    haystack = _normalize_search_text(
        f"{company_name} {company_code} {_market_name(country_slug)} {sector}"
    )
    return all(term in haystack for term in terms)


def _search_rank(country_slug: str, row: Mapping[str, Any], resolved_sector: str, search: str) -> tuple[int, str]:
    terms = _search_terms(search)
    if not terms:
        return (0, "")

    company_code = str(row["company_code"])
    company_name = _company_display_name(country_slug, company_code, row.get("company_name"))
    query = " ".join(terms)
    normalized_code = _normalize_search_text(company_code)
    normalized_name = _normalize_search_text(company_name)
    normalized_market = _normalize_search_text(_market_name(country_slug))
    normalized_sector = _normalize_search_text(resolved_sector)

    if query in {normalized_code, normalized_name}:
        rank = 0
    elif normalized_code.startswith(query) or normalized_name.startswith(query):
        rank = 1
    elif all(any(part.startswith(term) for part in normalized_name.split()) for term in terms):
        rank = 2
    elif all(term in normalized_code or term in normalized_name for term in terms):
        rank = 3
    elif all(term in normalized_market or term in normalized_sector for term in terms):
        rank = 4
    else:
        rank = 5
    return (rank, normalized_name or normalized_code)


def _normalized_risk_tone(risk_level: Any, risk_state: Any) -> str:
    level = str(risk_level or "").strip().lower()
    state = str(risk_state or "").strip().lower()
    if level in {"fragile", "high", "critical"} or state == "fragile":
        return "fragile"
    if level in {"elevated", "watch", "warning"} or state in {"under pressure", "warning"}:
        return "warning"
    return "stable"


def _row_matches_filters(
    country_slug: str,
    row: Mapping[str, Any],
    *,
    search: str,
    sector: str,
    asset: str,
    fragility_min: int,
    confidence_min: int,
    risk_level: str,
    country_id: Optional[str],
    resolved_sector: str,
) -> bool:
    if country_id and country_slug != country_id:
        return False
    if sector != "All Industries" and sector != resolved_sector:
        return False
    assets_in_billions = _to_billions(row["assets"]) or 0.0
    if asset != "All Sizes" and _asset_bucket(assets_in_billions) != asset:
        return False
    if int(row["fragility_score"] or 0) < fragility_min:
        return False
    if int(row["confidence_score"] or 0) < confidence_min:
        return False
    if risk_level != "All Risk Levels":
        expected_tone = risk_level.strip().lower()
        if _normalized_risk_tone(row.get("risk_level"), row.get("risk_state")) != expected_tone:
            return False
    if not _search_terms(search):
        return True
    company_code = str(row["company_code"])
    company_name = _company_display_name(country_slug, company_code, row.get("company_name"))
    return _matches_search(country_slug, company_name, company_code, search, resolved_sector)


def _canonical_candidate_from_row(market_id: str, row: Mapping[str, Any], resolved_sector: str = FINANCIAL_SECTOR) -> dict[str, Any]:
    company_code = str(row["company_code"])
    company_name = _company_display_name(market_id, company_code, row.get("company_name"))
    return {
        "id": _company_id(market_id, company_code),
        "stockCode": company_code,
        "name": company_name,
        "countryId": market_id,
        "country": _market_name(market_id),
        "sector": resolved_sector,
        "riskLevel": str(row.get("risk_level") or "unknown"),
        "riskState": str(row.get("risk_state") or "Unknown"),
        "snapshot": _snapshot_from_artifact(row),
    }


@lru_cache(maxsize=16)
def _canonical_company_ids_for_year(year: int) -> frozenset[str]:
    candidates = []
    for market_id, row in _cached_latest_rows(year, None):
        company_name = str(row.get("company_name") or row.get("company_code") or "")
        candidates.append(_canonical_candidate_from_row(market_id, row, _resolve_sector_cached(market_id, company_name)))
    return frozenset(canonical_company_ids(candidates))


def _is_canonical_row(year: int, market_id: str, row: Mapping[str, Any]) -> bool:
    return _company_id(market_id, str(row["company_code"])) in _canonical_company_ids_for_year(year)


def _pick_first(data: dict[str, float], *keys: str) -> Optional[float]:
    for key in keys:
        value = data.get(key)
        if value is not None:
            return _to_billions(value)
    return None


def _prune_none(data: dict[str, Optional[float]]) -> dict[str, float]:
    return {key: float(value) for key, value in data.items() if value is not None}


def _line_items_for_balance_sheet(session, market_id: str, company_code: str, year: int) -> dict[str, float]:
    company_year = _company_year_table(market_id)
    line_item = _line_item_table(market_id)
    company_year_id = session.scalar(
        select(company_year.c.id).where(
            company_year.c.stock_code == company_code,
            company_year.c.fiscal_year == year,
            company_year.c.financial_table == "Balance Sheet",
        )
    )
    if company_year_id is None:
        return {}
    rows = session.execute(
        select(line_item.c.feature, line_item.c.value).where(line_item.c.company_year_id == company_year_id)
    ).all()
    return {
        str(feature): float(value)
        for feature, value in rows
        if value is not None
    }


def _build_balance_breakdowns(row: Mapping[str, Any], line_items: dict[str, float]) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
    assets_total = _to_billions(row["assets"]) or 0.0
    liabilities_total = _to_billions(row["liabilities"]) or 0.0
    equity_total = _to_billions(row["equity"]) or 0.0

    assets_breakdown = {
        key: _pick_first(line_items, *aliases)
        for key, aliases in BALANCE_ASSET_KEYS.items()
    }
    liabilities_breakdown = {
        key: _pick_first(line_items, *aliases)
        for key, aliases in BALANCE_LIABILITY_KEYS.items()
    }
    equity_breakdown = {
        key: _pick_first(line_items, *aliases)
        for key, aliases in BALANCE_EQUITY_KEYS.items()
    }

    known_assets = sum(value or 0.0 for value in assets_breakdown.values())
    known_liabilities = sum(value or 0.0 for value in liabilities_breakdown.values())
    known_equity = sum(value or 0.0 for value in equity_breakdown.values())

    assets_breakdown["otherAssets"] = max(assets_total - known_assets, 0.0)
    liabilities_breakdown["otherLiabilities"] = max(
        (
            _to_billions(row["other_liabilities"])
            if row["other_liabilities"] is not None
            else liabilities_total - known_liabilities
        ),
        0.0,
    )
    equity_breakdown["otherEquity"] = max(equity_total - known_equity, 0.0)

    return (
        _prune_none(assets_breakdown),
        _prune_none(liabilities_breakdown),
        _prune_none(equity_breakdown),
    )


def _sort_company_rows(
    rows: list[tuple[str, Mapping[str, Any], str]],
    sort: str,
) -> list[tuple[str, Mapping[str, Any], str]]:
    sorters = {
        "fragility_desc": (lambda item: (int(item[1]["fragility_score"] or 0), float(item[1]["assets"] or 0.0)), True),
        "fragility_asc": (lambda item: (int(item[1]["fragility_score"] or 0), float(item[1]["assets"] or 0.0)), False),
        "assets_desc": (lambda item: (float(item[1]["assets"] or 0.0), int(item[1]["fragility_score"] or 0)), True),
        "assets_asc": (lambda item: (float(item[1]["assets"] or 0.0), int(item[1]["fragility_score"] or 0)), False),
        "confidence_desc": (lambda item: (int(item[1]["confidence_score"] or 0), int(item[1]["fragility_score"] or 0)), True),
        "confidence_asc": (lambda item: (int(item[1]["confidence_score"] or 0), int(item[1]["fragility_score"] or 0)), False),
    }
    key_func, reverse = sorters[sort]
    rows.sort(key=key_func, reverse=reverse)
    return rows


def _company_history_rows(session, market_id: str, company_code: str) -> list[Mapping[str, Any]]:
    artifact = _artifact_table(market_id)
    return session.execute(
        select(artifact)
        .where(artifact.c.company_code == company_code)
        .order_by(artifact.c.fiscal_year.asc())
    ).mappings().all()


def _recent_scoring_artifact_rows(
    session,
    market_id: str,
    company_code: str,
    *,
    score_column_names: list[str],
    limit: int,
) -> list[Mapping[str, Any]]:
    artifact = _artifact_table(market_id)
    available_columns = set(artifact.c.keys())
    available_score_columns = [column for column in score_column_names if column in available_columns]
    if "company_code" not in available_columns or not available_score_columns:
        return []

    select_column_names: list[str] = []
    for column in ("id", "company_code", "fiscal_year", "report_date", "snapshot_date", "as_of", "period"):
        if column in available_columns:
            select_column_names.append(column)
    for column in available_score_columns:
        if column not in select_column_names:
            select_column_names.append(column)

    if "fiscal_year" in available_columns:
        order_column = artifact.c.fiscal_year
    elif "id" in available_columns:
        order_column = artifact.c.id
    else:
        order_column = artifact.c.company_code

    rows_desc = session.execute(
        select(*(artifact.c[column] for column in select_column_names))
        .where(artifact.c.company_code == company_code)
        .order_by(order_column.desc())
        .limit(max(1, limit))
    ).mappings().all()
    return list(reversed(rows_desc))


def _score_history_for_column(rows: list[Mapping[str, Any]], column_name: str) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    has_score = False
    for index, row in enumerate(rows):
        if column_name not in row:
            continue
        score = _safe_score(row.get(column_name))
        if score is not None:
            has_score = True
        points.append({"period": _period_label(row, index), "score": score})
    return points if has_score else []


def _current_score(history: list[dict[str, Any]]) -> Optional[float]:
    if not history:
        return None
    return _safe_score(history[-1].get("score"))


def _sparkline_rows(session, market_id: str, company_code: str, *, size: int = 5) -> list[Mapping[str, Any]]:
    artifact = _artifact_table(market_id)
    rows_desc = session.execute(
        select(artifact.c.fiscal_year, artifact.c.fragility_score)
        .where(artifact.c.company_code == company_code)
        .order_by(artifact.c.fiscal_year.desc())
        .limit(size)
    ).mappings().all()
    return list(reversed(rows_desc))


def _sparklines_for_companies(
    session,
    market_id: str,
    company_codes: list[str],
    *,
    size: int = 5,
) -> dict[str, list[Mapping[str, Any]]]:
    if not company_codes:
        return {}
    artifact = _artifact_table(market_id)
    ranked = (
        select(
            artifact.c.company_code.label("company_code"),
            artifact.c.fiscal_year.label("fiscal_year"),
            artifact.c.fragility_score.label("fragility_score"),
            func.row_number().over(
                partition_by=artifact.c.company_code,
                order_by=artifact.c.fiscal_year.desc(),
            ).label("row_no"),
        )
        .where(artifact.c.company_code.in_(company_codes))
        .subquery()
    )
    rows = session.execute(
        select(ranked.c.company_code, ranked.c.fiscal_year, ranked.c.fragility_score)
        .where(ranked.c.row_no <= size)
        .order_by(ranked.c.company_code.asc(), ranked.c.fiscal_year.asc())
    ).mappings().all()
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["company_code"])].append(row)
    return grouped


def _company_row_for_year(session, market_id: str, company_code: str, year: int) -> Optional[Mapping[str, Any]]:
    artifact = _artifact_table(market_id)
    row = session.execute(
        select(artifact).where(
            artifact.c.company_code == company_code,
            artifact.c.fiscal_year == year,
        )
    ).mappings().first()
    if row is not None:
        return row
    return session.execute(
        select(artifact)
        .where(artifact.c.company_code == company_code)
        .order_by(artifact.c.fiscal_year.desc())
        .limit(1)
    ).mappings().first()


def _previous_company_row(session, market_id: str, company_code: str, year: int) -> Optional[Mapping[str, Any]]:
    artifact = _artifact_table(market_id)
    return session.execute(
        select(artifact)
        .where(
            artifact.c.company_code == company_code,
            artifact.c.fiscal_year < year,
        )
        .order_by(artifact.c.fiscal_year.desc())
        .limit(1)
    ).mappings().first()


def list_markets() -> list[dict]:
    years = _available_years()
    count_year = max(years) if years else 2026
    canonical_ids = _canonical_company_ids_for_year(count_year)
    counts: dict[str, int] = defaultdict(int)
    for market_id, row in _cached_latest_rows(count_year, None):
        if _company_id(market_id, str(row["company_code"])) in canonical_ids:
            counts[market_id] += 1

    items: list[dict] = []
    for market_id in _artifact_countries():
        company_count = int(counts.get(market_id, 0))
        if company_count <= 0:
            continue
        lat, lon = _market_coords(market_id)
        items.append(
            {
                "id": market_id,
                "name": _market_name(market_id),
                "lat": lat,
                "lon": lon,
                "companyCount": company_count,
            }
        )
    return sorted(items, key=lambda item: item["name"])


def get_market_detail(*, market_id: str, year: int) -> Optional[dict]:
    if market_id not in _artifact_countries():
        return None
    rows = [
        (country_slug, row)
        for country_slug, row in _cached_latest_rows(year, market_id)
        if _is_canonical_row(year, country_slug, row)
    ]
    scores = [int(row["fragility_score"] or 0) for _, row in rows]
    confidences = [int(row["confidence_score"] or 0) for _, row in rows]
    lat, lon = _market_coords(market_id)
    company_count = len(rows)
    average_fragility = round(sum(scores) / len(scores)) if scores else 0
    average_confidence = round(sum(confidences) / len(confidences)) if confidences else 0
    return {
        "id": market_id,
        "name": _market_name(market_id),
        "lat": lat,
        "lon": lon,
        "companyCount": company_count,
        "averageFragility": average_fragility,
        "averageConfidence": average_confidence,
        "highFragilityCount": sum(1 for score in scores if score >= 80),
        "summary": (
            f"{_market_name(market_id)} has {company_count} tracked companies in {year}, "
            f"with average fragility {average_fragility} and average confidence {average_confidence}%."
            if company_count
            else f"No tracked companies are available for {_market_name(market_id)} in {year}."
        ),
    }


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
    rows: list[tuple[str, Mapping[str, Any], str]] = []
    for market_id, row in _cached_latest_rows(year, country_id):
        if not _is_canonical_row(year, market_id, row):
            continue
        company_name = str(row["company_name"] or row["company_code"])
        resolved_sector = _resolve_sector_cached(market_id, company_name)
        if not _row_matches_filters(
            market_id,
            row,
            search=search,
            sector=sector,
            asset=asset,
            fragility_min=fragility_min,
            confidence_min=confidence_min,
            risk_level=risk_level,
            country_id=country_id,
            resolved_sector=resolved_sector,
        ):
            continue
        rows.append((market_id, row, resolved_sector))
    count = len(rows)
    average_confidence = round(sum(int(row["confidence_score"] or 0) for _, row, _ in rows) / count) if count else 0
    return {
        "year": year,
        "companyCount": count,
        "highFragilityCount": sum(1 for _, row, _ in rows if int(row["fragility_score"] or 0) >= 80),
        "highFragilityThreshold": 80,
        "averageConfidence": average_confidence,
    }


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
    with SessionLocal() as session:
        rows: list[tuple[str, Mapping[str, Any], str]] = []
        for market_id, row in _cached_latest_rows(year, country_id):
            if not _is_canonical_row(year, market_id, row):
                continue
            company_name = str(row["company_name"] or row["company_code"])
            resolved_sector = _resolve_sector_cached(market_id, company_name)
            if not _row_matches_filters(
                market_id,
                row,
                search=search,
                sector=sector,
                asset=asset,
                fragility_min=fragility_min,
                confidence_min=confidence_min,
                risk_level=risk_level,
                country_id=country_id,
                resolved_sector=resolved_sector,
            ):
                continue
            rows.append((market_id, row, resolved_sector))
        _sort_company_rows(rows, sort)
        if _search_terms(search):
            rows.sort(key=lambda item: _search_rank(item[0], item[1], item[2], search))
        sliced = rows[offset : offset + limit]
        items: list[dict] = []
        codes_by_market: dict[str, list[str]] = defaultdict(list)
        for market_id, row, _ in sliced:
            codes_by_market[market_id].append(str(row["company_code"]))
        sparkline_by_market: dict[str, dict[str, list[Mapping[str, Any]]]] = {}
        for market_id, company_codes in codes_by_market.items():
            sparkline_by_market[market_id] = _sparklines_for_companies(session, market_id, company_codes)
        for market_id, row, resolved_sector in sliced:
            company_code = str(row["company_code"])
            company_name = _company_display_name(market_id, company_code, row.get("company_name"))
            sparkline_rows = sparkline_by_market.get(market_id, {}).get(company_code, [])
            items.append(
                {
                    "id": _company_id(market_id, company_code),
                    "stockCode": company_code,
                    "name": company_name,
                    "countryId": market_id,
                    "country": _market_name(market_id),
                    "sector": resolved_sector,
                    "riskLevel": str(row["risk_level"] or "unknown"),
                    "riskState": str(row["risk_state"] or "Unknown"),
                    "snapshot": _snapshot_from_artifact(row),
                    "sparklineYears": [int(item["fiscal_year"]) for item in sparkline_rows],
                    "sparklineFragility": [int(item["fragility_score"] or 0) for item in sparkline_rows],
                }
            )
        return items


def list_market_companies(*, market_id: str, year: int, search: str, sector: str, asset: str) -> Optional[list[dict]]:
    if market_id not in _artifact_countries():
        return None
    rows = list_companies(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=0,
        confidence_min=0,
        risk_level="All Risk Levels",
        country_id=market_id,
        sort="fragility_desc",
        limit=200,
        offset=0,
    )
    return [
        {
            "id": item["id"],
            "stockCode": item.get("stockCode"),
            "name": item["name"],
            "sector": item["sector"],
            "riskLevel": item["riskLevel"],
            "riskState": item["riskState"],
            "snapshot": item["snapshot"],
        }
        for item in rows
    ]


def get_company_detail(*, company_id: str, year: int) -> Optional[dict]:
    market_id, company_code = _parse_company_id(company_id)
    if market_id not in _artifact_countries():
        return None
    with SessionLocal() as session:
        row = _company_row_for_year(session, market_id, company_code, year)
        if row is None:
            return None
        company_name = _company_display_name(market_id, company_code, row.get("company_name"))
        return {
            "id": company_id,
            "stockCode": company_code,
            "name": company_name,
            "countryId": market_id,
            "country": _market_name(market_id),
            "sector": _resolve_sector_cached(market_id, company_name),
            "snapshot": _snapshot_from_artifact(row),
            "confidenceLevel": str(row["confidence_level"] or "Unknown"),
            "riskLevel": str(row["risk_level"] or "unknown"),
            "riskState": str(row["risk_state"] or "Unknown"),
            "fragilityScore": int(row["fragility_score"] or 0),
            "confidenceScore": int(row["confidence_score"] or 0),
        }


def get_company_insight(*, company_id: str, year: int) -> Optional[dict]:
    market_id, company_code = _parse_company_id(company_id)
    if market_id not in _artifact_countries():
        return None
    with SessionLocal() as session:
        row = _company_row_for_year(session, market_id, company_code, year)
        if row is None:
            return None
        previous_row = _previous_company_row(session, market_id, company_code, int(row["fiscal_year"]))
        reason_tags = list(row["reason_tags"] or [])
        top_risk_drivers = list(row["top_risk_drivers"] or [])
        return {
            "companyId": company_id,
            "companyName": str(row["company_name"] or company_code),
            "year": int(row["fiscal_year"]),
            "summary": str(row["summary"] or row["explanation"] or ""),
            "aiExplanation": str(row["explanation"] or row["summary"] or ""),
            "riskLevel": str(row["risk_level"] or "unknown"),
            "riskState": str(row["risk_state"] or "Unknown"),
            "confidenceLevel": str(row["confidence_level"] or "Unknown"),
            "previousFiscalYear": int(previous_row["fiscal_year"]) if previous_row is not None else None,
            "previousYearAssets": _to_billions(previous_row["assets"]) if previous_row is not None else None,
            "previousYearLiabilities": _to_billions(previous_row["liabilities"]) if previous_row is not None else None,
            "previousYearEquity": _to_billions(previous_row["equity"]) if previous_row is not None else None,
            "reasonTags": reason_tags,
            "topRiskDrivers": top_risk_drivers,
        }


def get_company_history(*, company_id: str, from_year: Optional[int], to_year: Optional[int]) -> Optional[list[dict]]:
    market_id, company_code = _parse_company_id(company_id)
    if market_id not in _artifact_countries():
        return None
    with SessionLocal() as session:
        rows = _company_history_rows(session, market_id, company_code)
        if not rows:
            return None
        if from_year is not None:
            rows = [row for row in rows if int(row.fiscal_year) >= from_year]
        if to_year is not None:
            rows = [row for row in rows if int(row.fiscal_year) <= to_year]
        return [
            {
                "year": int(row["fiscal_year"]),
                "fragility": int(row["fragility_score"] or 0),
                "confidence": int(row["confidence_score"] or 0),
                "assets": _to_billions(row["assets"]) or 0.0,
                "totalDebt": _to_billions(row["total_debt"]) or 0.0,
                "currentRatio": float(row["current_ratio"] or 0.0),
                "leverage": float(row["leverage"] or 0.0),
            }
            for row in rows
        ]


def get_company_scoring_trends(*, company_id: str, limit: int = 5) -> dict:
    try:
        market_id, company_code = _parse_company_id(company_id)
    except ValueError:
        return _empty_scoring_trends(company_id)

    if market_id not in _artifact_countries():
        return _empty_scoring_trends(company_id)

    category_definitions = _scoring_category_definitions()
    if not category_definitions:
        return _empty_scoring_trends(company_id)

    score_column_names: list[str] = []
    for category in category_definitions:
        score_column_names.append(artifact_category_score_column_name(str(category["id"])))
        for rule in category["rules"]:
            score_column_names.append(artifact_rule_score_column_name(str(rule["id"])))

    with SessionLocal() as session:
        rows = _recent_scoring_artifact_rows(
            session,
            market_id,
            company_code,
            score_column_names=score_column_names,
            limit=limit,
        )

    if not rows:
        return _empty_scoring_trends(company_id)

    categories: list[dict[str, Any]] = []
    for category in category_definitions:
        category_id = str(category["id"])
        category_history = _score_history_for_column(rows, artifact_category_score_column_name(category_id))
        rules: list[dict[str, Any]] = []
        for rule in category["rules"]:
            rule_id = str(rule["id"])
            rule_history = _score_history_for_column(rows, artifact_rule_score_column_name(rule_id))
            if not rule_history:
                continue
            rules.append(
                {
                    "id": rule_id,
                    "label": str(rule["label"]),
                    "description": str(rule.get("description") or ""),
                    "currentScore": _current_score(rule_history),
                    "history": rule_history,
                }
            )

        if not category_history and not rules:
            continue

        categories.append(
            {
                "id": category_id,
                "label": str(category["label"]),
                "currentScore": _current_score(category_history),
                "history": category_history,
                "rules": rules,
            }
        )

    if not categories:
        return _empty_scoring_trends(company_id)

    return {
        "companyId": company_id,
        "asOf": _period_label(rows[-1], len(rows) - 1),
        "categories": categories,
    }


def get_company_category_score_snapshots(*, company_ids: list[str]) -> dict[str, dict[str, Any]]:
    grouped_codes: dict[str, list[str]] = defaultdict(list)
    requested_ids: dict[tuple[str, str], str] = {}
    countries = set(_artifact_countries())
    for raw_company_id in company_ids:
        company_id = str(raw_company_id or "")
        try:
            market_id, company_code = _parse_company_id(company_id)
        except ValueError:
            continue
        if market_id not in countries:
            continue
        key = (market_id, company_code)
        if key in requested_ids:
            continue
        requested_ids[key] = company_id
        grouped_codes[market_id].append(company_code)

    if not grouped_codes:
        return {}

    snapshots: dict[str, dict[str, Any]] = {}
    with SessionLocal() as session:
        for market_id, company_codes in grouped_codes.items():
            artifact = _artifact_table(market_id)
            available_columns = set(artifact.c.keys())
            if "company_code" not in available_columns:
                continue

            select_column_names = [
                column
                for column in ("company_code", "company_name", "fiscal_year")
                if column in available_columns
            ]
            score_columns = {
                axis: artifact_category_score_column_name(axis)
                for axis in CATEGORY_SCORE_AXES
            }
            for column in score_columns.values():
                if column in available_columns and column not in select_column_names:
                    select_column_names.append(column)

            order_column = artifact.c.fiscal_year if "fiscal_year" in available_columns else artifact.c.company_code
            ranked = (
                select(
                    *(artifact.c[column] for column in select_column_names),
                    func.row_number()
                    .over(
                        partition_by=artifact.c.company_code,
                        order_by=order_column.desc(),
                    )
                    .label("row_no"),
                )
                .where(artifact.c.company_code.in_(company_codes))
                .subquery()
            )
            rows = session.execute(
                select(ranked).where(ranked.c.row_no == 1)
            ).mappings().all()

            for row in rows:
                company_code = str(row.get("company_code") or "")
                if not company_code:
                    continue
                company_id = requested_ids.get((market_id, company_code), _company_id(market_id, company_code))
                category_scores = {
                    axis: _safe_score(row.get(column)) if column in row else None
                    for axis, column in score_columns.items()
                }
                snapshots[company_id] = {
                    "companyId": company_id,
                    "ticker": company_code,
                    "name": str(row.get("company_name") or company_code),
                    "categoryScores": category_scores,
                }

    return snapshots


def get_company_report_history(*, company_id: str, from_year: Optional[int], to_year: Optional[int]) -> Optional[list[dict]]:
    market_id, company_code = _parse_company_id(company_id)
    if market_id not in _artifact_countries():
        return None
    with SessionLocal() as session:
        rows = _company_history_rows(session, market_id, company_code)
        if not rows:
            return None
        if from_year is not None:
            rows = [row for row in rows if int(row["fiscal_year"]) >= from_year]
        if to_year is not None:
            rows = [row for row in rows if int(row["fiscal_year"]) <= to_year]
        return [
            {
                "year": int(row["fiscal_year"]),
                "fragilityScore": int(row["fragility_score"] or 0),
                "confidenceScore": int(row["confidence_score"] or 0),
                "assets": _to_billions(row["assets"]) or 0.0,
                "totalDebt": _to_billions(row["total_debt"]) or 0.0,
                "currentRatio": float(row["current_ratio"] or 0.0),
                "leverage": float(row["leverage"] or 0.0),
                "liquidityScore": _round_score(row.get("category_liquidity_score")),
                "liquidityLabel": str(row.get("category_liquidity_label") or ""),
                "debtScore": _round_score(row.get("category_debt_score")),
                "debtLabel": str(row.get("category_debt_label") or ""),
                "refinancingScore": _round_score(row.get("category_refinancing_score")),
                "refinancingLabel": str(row.get("category_refinancing_label") or ""),
            }
            for row in rows
        ]


def get_company_balance_sheet(*, company_id: str, year: int) -> Optional[dict]:
    market_id, company_code = _parse_company_id(company_id)
    if market_id not in _artifact_countries():
        return None
    with SessionLocal() as session:
        row = _company_row_for_year(session, market_id, company_code, year)
        if row is None:
            return None
        line_items = _line_items_for_balance_sheet(session, market_id, company_code, int(row["fiscal_year"]))
        assets_breakdown, liabilities_breakdown, equity_breakdown = _build_balance_breakdowns(row, line_items)
        return {
            "companyId": company_id,
            "year": int(row["fiscal_year"]),
            "assets": _to_billions(row["assets"]) or 0.0,
            "liabilities": _to_billions(row["liabilities"]) or 0.0,
            "equity": _to_billions(row["equity"]) or 0.0,
            "assetsBreakdown": assets_breakdown,
            "liabilitiesBreakdown": liabilities_breakdown,
            "equityBreakdown": equity_breakdown,
        }


def get_filters() -> dict:
    years = _available_years()
    with SessionLocal() as session:
        sectors = _available_sectors(session)
    return {
        "years": years,
        "sectors": sectors,
        "assetBuckets": ASSET_BUCKETS,
        "riskLevels": RISK_LEVEL_FILTERS,
        "languages": language_options(),
    }


def get_dashboard_overview(*, year: int) -> dict:
    base = get_dashboard_initial(year=year)
    default_company_id = base["defaultCompanyId"]
    if not default_company_id:
        return {
            **base,
            "companyDetail": None,
            "companyInsight": None,
            "companyHistory": [],
            "companyBalanceSheet": None,
        }

    return {
        **base,
        "companyDetail": get_company_detail(company_id=default_company_id, year=year),
        "companyInsight": get_company_insight(company_id=default_company_id, year=year),
        "companyHistory": get_company_history(company_id=default_company_id, from_year=None, to_year=None),
        "companyBalanceSheet": get_company_balance_sheet(company_id=default_company_id, year=year),
    }


def get_dashboard_initial(*, year: int) -> dict:
    companies = list_companies(
        year=year,
        search="",
        sector="All Industries",
        asset="All Sizes",
        fragility_min=0,
        confidence_min=0,
        risk_level="All Risk Levels",
        country_id=None,
        sort="fragility_desc",
        limit=50,
        offset=0,
    )
    if not companies:
        default_market_id = _artifact_countries()[0] if _artifact_countries() else ""
        return {
            "year": year,
            "defaultMarketId": default_market_id,
            "defaultCompanyId": "",
            "kpis": get_kpis(
                year=year,
                search="",
                sector="All Industries",
                asset="All Sizes",
                fragility_min=0,
                confidence_min=0,
                risk_level="All Risk Levels",
                country_id=None,
            ),
            "filters": get_filters(),
            "marketSummary": {
                "id": default_market_id,
                "name": _market_name(default_market_id) if default_market_id else "",
                "companyCount": 0,
                "averageFragility": 0,
                "averageConfidence": 0,
                "highFragilityCount": 0,
                "summary": "No data available.",
            },
            "companies": [],
        }

    default_company_id = str(companies[0]["id"])
    default_market_id, _ = _parse_company_id(default_company_id)
    return {
        "year": year,
        "defaultMarketId": default_market_id,
        "defaultCompanyId": default_company_id,
        "kpis": get_kpis(
            year=year,
            search="",
            sector="All Industries",
            asset="All Sizes",
            fragility_min=0,
            confidence_min=0,
            risk_level="All Risk Levels",
            country_id=None,
        ),
        "filters": get_filters(),
        "marketSummary": get_market_detail(market_id=default_market_id, year=year),
        "companies": companies,
    }
