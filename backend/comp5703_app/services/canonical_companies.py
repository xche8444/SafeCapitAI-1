from __future__ import annotations

import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping


OVERRIDE_PATH = Path(__file__).resolve().parents[1] / "config" / "canonical_company_overrides.json"

LEGAL_SUFFIX_TOKENS = {
    "ab",
    "ag",
    "asa",
    "as",
    "bhd",
    "co",
    "company",
    "corp",
    "corporation",
    "gmbh",
    "group",
    "holdings",
    "holding",
    "inc",
    "incorporated",
    "limited",
    "ltd",
    "nv",
    "oyj",
    "plc",
    "pte",
    "sa",
    "spa",
    "the",
}

MARKET_SUFFIX_COUNTRY = {
    ".AS": "netherlands",
    ".AX": "australia",
    ".BR": "brazil",
    ".CN": "china",
    ".DE": "germany",
    ".F": "germany",
    ".HK": "hong_kong",
    ".IL": "united_kingdom",
    ".IS": "turkey",
    ".JO": "south_africa",
    ".L": "united_kingdom",
    ".MC": "spain",
    ".MI": "italy",
    ".MX": "mexico",
    ".NS": "india",
    ".PA": "france",
    ".SA": "brazil",
    ".SI": "singapore",
    ".SS": "china",
    ".SW": "switzerland",
    ".SZ": "china",
    ".T": "japan",
    ".TO": "canada",
    ".TW": "china",
    ".XC": "united_kingdom",
}


def normalize_company_name(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"\b(n\.?\s*v\.?|a\.?\s*s\.?|s\.?\s*a\.?|p\.?\s*l\.?\s*c\.?)\b", " ", text)
    text = re.sub(r"\bclass\s+[a-z0-9]+\b", " ", text)
    text = re.sub(r"\b(cl|ord|ordinary|sponsored|adr|ads)\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens = [token for token in text.split() if token not in LEGAL_SUFFIX_TOKENS]
    return " ".join(tokens)


def canonical_company_ids(companies: Iterable[Mapping[str, Any]]) -> set[str]:
    rows = [company for company in companies if _company_id(company)]
    selected: set[str] = set()
    for same_name_rows in _group_by_name(rows).values():
        for cluster in _financial_clusters(same_name_rows):
            selected.add(_company_id(max(cluster, key=_selection_rank)))
    return selected


def filter_canonical_companies(companies: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    rows = list(companies)
    selected_ids = canonical_company_ids(rows)
    return [company for company in rows if _company_id(company) in selected_ids]


def canonical_filter_report(companies: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = [company for company in companies if _company_id(company)]
    selected_ids = canonical_company_ids(rows)
    kept = [company for company in rows if _company_id(company) in selected_ids]
    removed = [
        {
            "companyId": _company_id(company),
            "stockCode": str(company.get("stockCode") or ""),
            "name": str(company.get("name") or ""),
            "countryId": str(company.get("countryId") or ""),
            "canonicalGroup": normalize_company_name(company.get("name")),
            "reason": "secondary_listing_or_share_class",
        }
        for company in rows
        if _company_id(company) not in selected_ids
    ]
    return {
        "inputCount": len(rows),
        "keptCount": len(kept),
        "removedCount": len(removed),
        "removed": removed,
    }


def _group_by_name(companies: list[Mapping[str, Any]]) -> dict[str, list[Mapping[str, Any]]]:
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for company in companies:
        key = normalize_company_name(company.get("name"))
        if not key:
            key = _company_id(company).lower()
        grouped.setdefault(key, []).append(company)
    return grouped


def _financial_clusters(companies: list[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
    clusters: list[list[Mapping[str, Any]]] = []
    for company in companies:
        for cluster in clusters:
            if _financially_compatible(company, cluster[0]):
                cluster.append(company)
                break
        else:
            clusters.append([company])
    return clusters


def _financially_compatible(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    compared = 0
    for key in ("assets", "liabilities", "equity"):
        left_value = _snapshot_number(left, key)
        right_value = _snapshot_number(right, key)
        if left_value is None or right_value is None:
            continue
        compared += 1
        tolerance = max(0.1, abs(left_value) * 0.015, abs(right_value) * 0.015)
        if abs(left_value - right_value) > tolerance:
            return False
    return compared > 0 or normalize_company_name(left.get("name")) == normalize_company_name(right.get("name"))


def _selection_rank(company: Mapping[str, Any]) -> tuple[float, float, float, float, str]:
    stock_code = str(company.get("stockCode") or "")
    return (
        _override_score(company),
        _listing_score(company),
        _data_quality_score(company),
        -len(stock_code),
        stock_code,
    )


def _override_score(company: Mapping[str, Any]) -> float:
    overrides = _load_overrides()
    name_key = normalize_company_name(company.get("name"))
    preferred_id = overrides["preferred_company_ids"].get(name_key)
    if preferred_id and preferred_id == _company_id(company):
        return 20_000
    preferred_stock = overrides["preferred_stock_codes"].get(name_key)
    if preferred_stock and preferred_stock.upper() == str(company.get("stockCode") or "").upper():
        return 10_000
    return 0


def _listing_score(company: Mapping[str, Any]) -> float:
    country_id = str(company.get("countryId") or "")
    symbol = str(company.get("stockCode") or "").upper()
    if not symbol:
        return 0

    score = 0.0
    suffix_country = _suffix_country(symbol)
    if suffix_country:
        score += 70 if suffix_country == country_id else -25
    elif country_id == "united_states":
        score += 25 if symbol.endswith(("F", "Y")) else 85
    else:
        score += 15

    if country_id == "united_states" and symbol.endswith("Y"):
        score += 8
    if country_id == "united_states" and symbol.endswith("F"):
        score += 4
    if re.match(r"^\d", symbol):
        score -= 30
    if symbol.count(".") > 1:
        score -= 10
    return score


def _suffix_country(symbol: str) -> str | None:
    matches = [
        (suffix, country)
        for suffix, country in MARKET_SUFFIX_COUNTRY.items()
        if symbol.endswith(suffix)
    ]
    if not matches:
        return None
    return max(matches, key=lambda item: len(item[0]))[1]


def _data_quality_score(company: Mapping[str, Any]) -> float:
    snapshot = company.get("snapshot")
    if not isinstance(snapshot, Mapping):
        snapshot = {}
    confidence = _finite_float(snapshot.get("confidenceScore") or snapshot.get("confidence")) or 0.0
    assets = _finite_float(snapshot.get("assets")) or 0.0
    sparkline_years = company.get("sparklineYears")
    history_depth = len(sparkline_years) if isinstance(sparkline_years, list) else 0
    return confidence + min(history_depth, 10) + min(math.log1p(max(assets, 0.0)), 20)


def _snapshot_number(company: Mapping[str, Any], key: str) -> float | None:
    snapshot = company.get("snapshot")
    if not isinstance(snapshot, Mapping):
        return None
    return _finite_float(snapshot.get(key))


def _finite_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _company_id(company: Mapping[str, Any]) -> str:
    return str(company.get("id") or "")


@lru_cache(maxsize=1)
def _load_overrides() -> dict[str, dict[str, str]]:
    try:
        payload = json.loads(OVERRIDE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        payload = {}
    preferred_ids = {
        normalize_company_name(key): str(value)
        for key, value in (payload.get("preferredCompanyIds") or {}).items()
        if str(value).strip()
    }
    preferred_stock_codes = {
        normalize_company_name(key): str(value)
        for key, value in (payload.get("preferredStockCodes") or {}).items()
        if str(value).strip()
    }
    return {
        "preferred_company_ids": preferred_ids,
        "preferred_stock_codes": preferred_stock_codes,
    }
