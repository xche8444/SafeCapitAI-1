from __future__ import annotations

from typing import Optional

from comp5703_app.m5.schemas import CompanyInsightInput, ReasonTag
from comp5703_app.m5.service import enrich_company_insight


YEARS = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]
ASSET_BUCKETS = ["All Sizes", "Under $75B", "$75B-$150B", "Over $150B"]

_MARKETS = [
    {"id": "germany", "name": "Germany", "lat": 51.1657, "lon": 10.4515, "companyCount": 3},
    {"id": "hong-kong", "name": "Hong Kong", "lat": 22.3193, "lon": 114.1694, "companyCount": 1},
    {"id": "saudi-arabia", "name": "Saudi Arabia", "lat": 23.8859, "lon": 45.0792, "companyCount": 1},
    {"id": "united-arab-emirates", "name": "United Arab Emirates", "lat": 23.4241, "lon": 53.8478, "companyCount": 1},
    {"id": "china", "name": "China", "lat": 35.8617, "lon": 104.1954, "companyCount": 1},
    {"id": "united-kingdom", "name": "United Kingdom", "lat": 55.3781, "lon": -3.4360, "companyCount": 1},
]

_COMPANIES = [
    {
        "id": "germany-rheinwerk-industrial",
        "name": "Rheinwerk Industrial",
        "countryId": "germany",
        "country": "Germany",
        "sector": "Manufacturing",
        "history": [
            {"year": 2017, "assets": 101.4, "fragility": 59, "confidence": 79, "totalDebt": 53.8, "currentRatio": 1.14, "leverage": 0.53},
            {"year": 2018, "assets": 106.7, "fragility": 65, "confidence": 78, "totalDebt": 58.9, "currentRatio": 1.03, "leverage": 0.55},
            {"year": 2019, "assets": 108.5, "fragility": 59, "confidence": 77, "totalDebt": 58.4, "currentRatio": 1.01, "leverage": 0.54},
            {"year": 2020, "assets": 111.3, "fragility": 59, "confidence": 75, "totalDebt": 58.8, "currentRatio": 0.99, "leverage": 0.53},
            {"year": 2021, "assets": 113.0, "fragility": 58, "confidence": 76, "totalDebt": 56.2, "currentRatio": 1.01, "leverage": 0.50},
            {"year": 2022, "assets": 118.4, "fragility": 64, "confidence": 75, "totalDebt": 64.8, "currentRatio": 0.93, "leverage": 0.55},
            {"year": 2023, "assets": 120.2, "fragility": 65, "confidence": 74, "totalDebt": 66.1, "currentRatio": 0.90, "leverage": 0.55},
            {"year": 2024, "assets": 123.7, "fragility": 60, "confidence": 74, "totalDebt": 60.8, "currentRatio": 0.92, "leverage": 0.49},
            {"year": 2025, "assets": 124.9, "fragility": 60, "confidence": 73, "totalDebt": 64.3, "currentRatio": 0.86, "leverage": 0.51},
            {"year": 2026, "assets": 128.0, "fragility": 79, "confidence": 73, "totalDebt": 65.4, "currentRatio": 0.78, "leverage": 0.684},
        ],
        "detail": {
            "year": 2026,
            "assets": 128.0,
            "liabilities": 87.5,
            "equity": 40.6,
            "fragility": 79,
            "confidence": 73,
            "leverage": 0.684,
            "currentRatio": 0.78,
            "intangibleRatio": 0.18,
            "shortTermDebt": 29.0,
            "longTermDebt": 36.4,
            "totalDebt": 65.4,
            "payables": 13.0,
            "deferredItems": 3.9,
            "otherLiabilities": 5.2,
        },
        "insight": {
            "summary": "Short-term debt increased year over year, and the current ratio compressed, indicating reduced balance sheet flexibility.",
            "riskLevel": "elevated",
            "confidenceLevel": "Solid",
            "reasonTags": [
                {"label": "Debt pressure", "value": "+78%"},
                {"label": "Current ratio", "value": "0.78"},
                {"label": "Intangibles", "value": "18%"},
                {"label": "Confidence", "value": "73%"},
            ],
        },
        "balanceSheet": {
            "assets": 128.0,
            "liabilities": 87.5,
            "equity": 40.6,
            "assetsBreakdown": {"cash": 15.2, "receivables": 15.2, "inventory": 20.0, "ppe": 36.9, "intangibles": 26.6, "otherAssets": 14.0},
            "liabilitiesBreakdown": {"shortTermDebt": 29.0, "longTermDebt": 36.4, "payables": 13.0, "deferredItems": 3.9, "otherLiabilities": 5.2},
            "equityBreakdown": {"commonEquity": 18.5, "retainedEarnings": 14.2, "otherEquity": 7.9},
        },
    },
    {
        "id": "hong-kong-east-gate-properties",
        "name": "East Gate Properties",
        "countryId": "hong-kong",
        "country": "Hong Kong",
        "sector": "Real Estate",
        "history": [{"year": year, "assets": value, "fragility": score, "confidence": conf, "totalDebt": debt, "currentRatio": ratio, "leverage": lev} for year, value, score, conf, debt, ratio, lev in [
            (2017, 98.0, 63, 76, 51.4, 1.01, 0.52),
            (2018, 103.2, 68, 75, 55.8, 0.97, 0.54),
            (2019, 108.1, 70, 75, 58.7, 0.95, 0.54),
            (2020, 111.5, 72, 74, 63.5, 0.92, 0.57),
            (2021, 114.0, 69, 74, 61.8, 0.96, 0.54),
            (2022, 116.3, 73, 73, 66.9, 0.90, 0.58),
            (2023, 117.8, 75, 72, 68.2, 0.88, 0.58),
            (2024, 118.9, 73, 72, 67.4, 0.90, 0.57),
            (2025, 119.1, 74, 71, 69.1, 0.87, 0.58),
            (2026, 119.4, 75, 71, 70.0, 0.84, 0.59),
        ]],
        "detail": {"year": 2026, "assets": 119.4, "liabilities": 82.4, "equity": 37.0, "fragility": 75, "confidence": 71, "leverage": 0.59, "currentRatio": 0.84, "intangibleRatio": 0.08, "shortTermDebt": 25.0, "longTermDebt": 45.0, "totalDebt": 70.0, "payables": 8.7, "deferredItems": 2.1, "otherLiabilities": 1.6},
        "insight": {"summary": "Property-sector leverage remains elevated and liquidity headroom is thin, keeping the company in a pressured state.", "riskLevel": "elevated", "confidenceLevel": "Solid", "reasonTags": [{"label": "Leverage", "value": "0.59"}, {"label": "Current ratio", "value": "0.84"}]},
        "balanceSheet": {"assets": 119.4, "liabilities": 82.4, "equity": 37.0, "assetsBreakdown": {"cash": 9.5, "receivables": 10.0, "inventory": 2.0, "ppe": 73.0, "intangibles": 8.0, "otherAssets": 16.9}, "liabilitiesBreakdown": {"shortTermDebt": 25.0, "longTermDebt": 45.0, "payables": 8.7, "deferredItems": 2.1, "otherLiabilities": 1.6}, "equityBreakdown": {"commonEquity": 16.1, "retainedEarnings": 13.0, "otherEquity": 7.9}},
    },
    {
        "id": "united-arab-emirates-falcon-horizon-holdings",
        "name": "Falcon Horizon Holdings",
        "countryId": "united-arab-emirates",
        "country": "United Arab Emirates",
        "sector": "Real Estate",
        "history": [{"year": year, "assets": value, "fragility": score, "confidence": conf, "totalDebt": debt, "currentRatio": ratio, "leverage": lev} for year, value, score, conf, debt, ratio, lev in [
            (2017, 150.0, 61, 80, 77.0, 1.06, 0.51),
            (2018, 155.8, 66, 79, 83.0, 1.00, 0.53),
            (2019, 160.2, 64, 78, 80.9, 1.03, 0.50),
            (2020, 166.1, 66, 77, 84.3, 1.00, 0.51),
            (2021, 170.6, 65, 77, 85.1, 1.01, 0.50),
            (2022, 176.9, 68, 76, 93.2, 0.96, 0.53),
            (2023, 181.4, 69, 75, 96.5, 0.93, 0.53),
            (2024, 183.0, 67, 74, 95.1, 0.95, 0.52),
            (2025, 184.2, 68, 74, 97.7, 0.91, 0.53),
            (2026, 184.8, 73, 74, 101.9, 0.88, 0.55),
        ]],
        "detail": {"year": 2026, "assets": 184.8, "liabilities": 120.0, "equity": 64.8, "fragility": 73, "confidence": 74, "leverage": 0.55, "currentRatio": 0.88, "intangibleRatio": 0.07, "shortTermDebt": 33.0, "longTermDebt": 68.9, "totalDebt": 101.9, "payables": 10.5, "deferredItems": 3.4, "otherLiabilities": 4.2},
        "insight": {"summary": "Debt remains serviceable, but refinancing pressure is building as the short-term liquidity cushion narrows.", "riskLevel": "elevated", "confidenceLevel": "Solid", "reasonTags": [{"label": "Debt scale", "value": "$101.9B"}, {"label": "Current ratio", "value": "0.88"}]},
        "balanceSheet": {"assets": 184.8, "liabilities": 120.0, "equity": 64.8, "assetsBreakdown": {"cash": 13.8, "receivables": 13.0, "inventory": 4.2, "ppe": 109.0, "intangibles": 12.0, "otherAssets": 32.8}, "liabilitiesBreakdown": {"shortTermDebt": 33.0, "longTermDebt": 68.9, "payables": 10.5, "deferredItems": 3.4, "otherLiabilities": 4.2}, "equityBreakdown": {"commonEquity": 29.2, "retainedEarnings": 22.0, "otherEquity": 13.6}},
    },
    {
        "id": "saudi-arabia-riyadh-digital-finance",
        "name": "Riyadh Digital Finance",
        "countryId": "saudi-arabia",
        "country": "Saudi Arabia",
        "sector": "Finance",
        "history": [{"year": year, "assets": value, "fragility": score, "confidence": conf, "totalDebt": debt, "currentRatio": ratio, "leverage": lev} for year, value, score, conf, debt, ratio, lev in [
            (2017, 157.0, 58, 86, 86.4, 1.12, 0.55),
            (2018, 161.8, 60, 85, 89.0, 1.09, 0.55),
            (2019, 166.2, 61, 84, 92.0, 1.08, 0.55),
            (2020, 170.1, 64, 83, 96.5, 1.04, 0.57),
            (2021, 175.0, 66, 83, 101.2, 1.02, 0.58),
            (2022, 178.1, 69, 82, 107.0, 0.98, 0.60),
            (2023, 181.2, 69, 82, 109.5, 0.97, 0.60),
            (2024, 182.0, 68, 81, 108.3, 0.99, 0.59),
            (2025, 183.4, 69, 81, 110.4, 0.96, 0.60),
            (2026, 184.8, 72, 80, 113.2, 0.94, 0.61),
        ]],
        "detail": {"year": 2026, "assets": 184.8, "liabilities": 135.9, "equity": 48.9, "fragility": 72, "confidence": 80, "leverage": 0.61, "currentRatio": 0.94, "intangibleRatio": 0.12, "shortTermDebt": 46.0, "longTermDebt": 67.2, "totalDebt": 113.2, "payables": 12.0, "deferredItems": 4.0, "otherLiabilities": 6.7},
        "insight": {"summary": "Funding depth remains comparatively strong, but debt growth is outpacing liquidity improvement.", "riskLevel": "elevated", "confidenceLevel": "High", "reasonTags": [{"label": "Confidence", "value": "80%"}, {"label": "Debt scale", "value": "$113.2B"}]},
        "balanceSheet": {"assets": 184.8, "liabilities": 135.9, "equity": 48.9, "assetsBreakdown": {"cash": 22.0, "receivables": 30.0, "inventory": 1.0, "ppe": 8.0, "intangibles": 20.0, "otherAssets": 103.8}, "liabilitiesBreakdown": {"shortTermDebt": 46.0, "longTermDebt": 67.2, "payables": 12.0, "deferredItems": 4.0, "otherLiabilities": 6.7}, "equityBreakdown": {"commonEquity": 21.0, "retainedEarnings": 18.6, "otherEquity": 9.3}},
    },
    {
        "id": "china-pearl-metric-tech",
        "name": "Pearl Metric Tech",
        "countryId": "china",
        "country": "China",
        "sector": "Technology",
        "history": [{"year": year, "assets": value, "fragility": score, "confidence": conf, "totalDebt": debt, "currentRatio": ratio, "leverage": lev} for year, value, score, conf, debt, ratio, lev in [
            (2017, 82.0, 43, 87, 29.0, 1.44, 0.35),
            (2018, 87.4, 48, 86, 33.1, 1.38, 0.38),
            (2019, 91.6, 52, 85, 36.2, 1.35, 0.40),
            (2020, 94.8, 56, 84, 39.8, 1.29, 0.42),
            (2021, 98.1, 58, 84, 42.5, 1.26, 0.43),
            (2022, 102.3, 63, 83, 47.2, 1.18, 0.46),
            (2023, 106.0, 67, 82, 50.0, 1.11, 0.47),
            (2024, 109.7, 69, 82, 52.6, 1.05, 0.48),
            (2025, 112.4, 71, 81, 54.1, 1.02, 0.48),
            (2026, 114.3, 72, 81, 56.0, 0.99, 0.49),
        ]],
        "detail": {"year": 2026, "assets": 114.3, "liabilities": 62.9, "equity": 51.4, "fragility": 72, "confidence": 81, "leverage": 0.49, "currentRatio": 0.99, "intangibleRatio": 0.31, "shortTermDebt": 18.4, "longTermDebt": 37.6, "totalDebt": 56.0, "payables": 4.6, "deferredItems": 1.1, "otherLiabilities": 1.2},
        "insight": {"summary": "The capital structure remains manageable, but rising leverage combined with intangible-heavy assets keeps the score elevated.", "riskLevel": "elevated", "confidenceLevel": "High", "reasonTags": [{"label": "Intangibles", "value": "31%"}, {"label": "Leverage", "value": "0.49"}]},
        "balanceSheet": {"assets": 114.3, "liabilities": 62.9, "equity": 51.4, "assetsBreakdown": {"cash": 19.8, "receivables": 14.3, "inventory": 4.6, "ppe": 16.0, "intangibles": 35.4, "otherAssets": 24.2}, "liabilitiesBreakdown": {"shortTermDebt": 18.4, "longTermDebt": 37.6, "payables": 4.6, "deferredItems": 1.1, "otherLiabilities": 1.2}, "equityBreakdown": {"commonEquity": 20.3, "retainedEarnings": 19.0, "otherEquity": 12.1}},
    },
    {
        "id": "united-kingdom-north-sea-capital",
        "name": "North Sea Capital",
        "countryId": "united-kingdom",
        "country": "United Kingdom",
        "sector": "Finance",
        "history": [{"year": year, "assets": value, "fragility": score, "confidence": conf, "totalDebt": debt, "currentRatio": ratio, "leverage": lev} for year, value, score, conf, debt, ratio, lev in [
            (2017, 170.0, 57, 85, 94.1, 1.11, 0.55),
            (2018, 176.8, 60, 84, 98.7, 1.07, 0.56),
            (2019, 181.2, 63, 84, 101.5, 1.05, 0.56),
            (2020, 185.4, 65, 83, 106.8, 1.00, 0.58),
            (2021, 188.8, 66, 82, 110.4, 0.98, 0.58),
            (2022, 191.5, 70, 82, 116.2, 0.94, 0.61),
            (2023, 193.7, 71, 81, 118.8, 0.92, 0.61),
            (2024, 194.8, 70, 81, 117.3, 0.94, 0.60),
            (2025, 195.2, 70, 80, 118.9, 0.92, 0.61),
            (2026, 195.5, 71, 80, 120.0, 0.91, 0.61),
        ]],
        "detail": {"year": 2026, "assets": 195.5, "liabilities": 147.0, "equity": 48.5, "fragility": 71, "confidence": 80, "leverage": 0.61, "currentRatio": 0.91, "intangibleRatio": 0.11, "shortTermDebt": 49.0, "longTermDebt": 71.0, "totalDebt": 120.0, "payables": 13.2, "deferredItems": 4.1, "otherLiabilities": 9.7},
        "insight": {"summary": "The company remains on watch as debt service pressure stays high and liquid buffers remain moderate.", "riskLevel": "elevated", "confidenceLevel": "High", "reasonTags": [{"label": "Risk state", "value": "Watch"}, {"label": "Confidence", "value": "80%"}]},
        "balanceSheet": {"assets": 195.5, "liabilities": 147.0, "equity": 48.5, "assetsBreakdown": {"cash": 24.0, "receivables": 27.0, "inventory": 1.2, "ppe": 9.0, "intangibles": 22.0, "otherAssets": 112.3}, "liabilitiesBreakdown": {"shortTermDebt": 49.0, "longTermDebt": 71.0, "payables": 13.2, "deferredItems": 4.1, "otherLiabilities": 9.7}, "equityBreakdown": {"commonEquity": 20.5, "retainedEarnings": 18.0, "otherEquity": 10.0}},
    },
]


def _asset_bucket(assets: float) -> str:
    if assets < 75:
        return "Under $75B"
    if assets <= 150:
        return "$75B-$150B"
    return "Over $150B"


def _risk_level(score: int) -> str:
    if score >= 80:
        return "high"
    if score >= 60:
        return "elevated"
    if score >= 40:
        return "watch"
    return "stable"


def _risk_state(score: int) -> str:
    if score >= 80:
        return "Fragile"
    if score >= 60:
        return "Under Pressure"
    return "Resilient"


def _confidence_level(score: int) -> str:
    if score >= 85:
        return "High"
    if score >= 70:
        return "Solid"
    if score >= 50:
        return "Moderate"
    return "Low"


def _snapshot_from_record(record: dict, detail: Optional[dict] = None) -> dict:
    base = {
        "year": record["year"],
        "assets": record["assets"],
        "fragility": record["fragility"],
        "fragilityScore": record["fragility"],
        "confidence": record["confidence"],
        "confidenceScore": record["confidence"],
        "totalDebt": record["totalDebt"],
        "currentRatio": record["currentRatio"],
        "leverage": record["leverage"],
    }
    if detail:
        base.update(detail)
    return base


def get_markets() -> list[dict]:
    return _MARKETS


def _find_company(company_id: str) -> Optional[dict]:
    return next((company for company in _COMPANIES if company["id"] == company_id), None)


def _find_record(company: dict, year: int) -> Optional[dict]:
    return next((record for record in company["history"] if record["year"] == year), None)


def _find_previous_record(company: dict, year: int) -> Optional[dict]:
    candidates = [record for record in company["history"] if record["year"] < year]
    if not candidates:
        return None
    return max(candidates, key=lambda record: record["year"])


def _filtered_companies(
    *,
    year: int,
    search: str = "",
    sector: str = "All Industries",
    asset: str = "All Sizes",
    fragility_min: int = 0,
    country_id: Optional[str] = None,
) -> list[dict]:
    search_lower = search.strip().lower()
    results = []
    for company in _COMPANIES:
        if country_id and company["countryId"] != country_id:
            continue
        if sector != "All Industries" and company["sector"] != sector:
            continue
        if search_lower:
            haystack = f'{company["name"]} {company["country"]} {company["sector"]}'.lower()
            if search_lower not in haystack:
                continue
        record = _find_record(company, year)
        if not record:
            continue
        if asset != "All Sizes" and _asset_bucket(record["assets"]) != asset:
            continue
        if record["fragility"] < fragility_min:
            continue
        results.append({"company": company, "record": record})
    return results


def get_kpis(
    *,
    year: int,
    search: str = "",
    sector: str = "All Industries",
    asset: str = "All Sizes",
    fragility_min: int = 0,
    country_id: Optional[str] = None,
) -> dict:
    filtered = _filtered_companies(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        country_id=country_id,
    )
    count = len(filtered)
    average_confidence = round(sum(item["record"]["confidence"] for item in filtered) / count) if count else 0
    return {
        "year": year,
        "companyCount": count,
        "highFragilityCount": sum(1 for item in filtered if item["record"]["fragility"] >= 80),
        "highFragilityThreshold": 80,
        "averageConfidence": average_confidence,
    }


def get_company_list(
    *,
    year: int,
    search: str = "",
    sector: str = "All Industries",
    asset: str = "All Sizes",
    fragility_min: int = 0,
    country_id: Optional[str] = None,
    sort: str = "fragility_desc",
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    filtered = _filtered_companies(
        year=year,
        search=search,
        sector=sector,
        asset=asset,
        fragility_min=fragility_min,
        country_id=country_id,
    )
    sorters = {
        "fragility_desc": (lambda item: (item["record"]["fragility"], item["record"]["assets"]), True),
        "fragility_asc": (lambda item: (item["record"]["fragility"], item["record"]["assets"]), False),
        "assets_desc": (lambda item: (item["record"]["assets"], item["record"]["fragility"]), True),
        "assets_asc": (lambda item: (item["record"]["assets"], item["record"]["fragility"]), False),
        "confidence_desc": (lambda item: (item["record"]["confidence"], item["record"]["fragility"]), True),
        "confidence_asc": (lambda item: (item["record"]["confidence"], item["record"]["fragility"]), False),
    }
    sort_key, reverse = sorters[sort]
    filtered.sort(key=sort_key, reverse=reverse)
    sliced = filtered[offset : offset + limit]
    items = []
    for item in sliced:
        company = item["company"]
        year_index = YEARS.index(year)
        spark_years = YEARS[max(0, year_index - 4) : year_index + 1]
        items.append(
            {
                "id": company["id"],
                "name": company["name"],
                "countryId": company["countryId"],
                "country": company["country"],
                "sector": company["sector"],
                "snapshot": _snapshot_from_record(item["record"]),
                "sparklineYears": spark_years,
                "sparklineFragility": [_find_record(company, item_year)["fragility"] for item_year in spark_years],
            }
        )
    return items


def get_market_companies(*, market_id: str, year: int, search: str = "", sector: str = "All Industries", asset: str = "All Sizes") -> Optional[list[dict]]:
    market = next((market for market in _MARKETS if market["id"] == market_id), None)
    if market is None:
        return None
    filtered = _filtered_companies(year=year, search=search, sector=sector, asset=asset, country_id=market_id)
    filtered.sort(key=lambda item: item["record"]["fragility"], reverse=True)
    return [
        {
            "id": item["company"]["id"],
            "name": item["company"]["name"],
            "sector": item["company"]["sector"],
            "snapshot": _snapshot_from_record(item["record"]),
        }
        for item in filtered
    ]


def get_company_detail(*, company_id: str, year: int) -> Optional[dict]:
    company = _find_company(company_id)
    if company is None:
        return None
    detail = dict(company["detail"])
    detail["year"] = year
    record = _find_record(company, year)
    if record is None:
        return None
    detail.update(
        {
            "assets": detail.get("assets", record["assets"]),
            "fragility": record["fragility"],
            "confidence": record["confidence"],
            "totalDebt": record["totalDebt"],
            "currentRatio": record["currentRatio"],
            "leverage": record["leverage"],
        }
    )
    return {
        "id": company["id"],
        "name": company["name"],
        "countryId": company["countryId"],
        "country": company["country"],
        "sector": company["sector"],
        "snapshot": _snapshot_from_record(record, detail),
        "confidenceLevel": _confidence_level(record["confidence"]),
        "riskLevel": _risk_level(record["fragility"]),
        "riskState": _risk_state(record["fragility"]),
        "fragilityScore": record["fragility"],
        "confidenceScore": record["confidence"],
    }


def get_company_insight(*, company_id: str, year: int) -> Optional[dict]:
    company = _find_company(company_id)
    if company is None:
        return None
    record = _find_record(company, year)
    if record is None:
        return None
    previous_record = _find_previous_record(company, year)

    reason_tags = [ReasonTag(**tag) for tag in company["insight"].get("reasonTags", [])]
    top_drivers = [ReasonTag(**tag) for tag in company["insight"].get("reasonTags", [])[:3]]

    payload = CompanyInsightInput(
        companyId=company_id,
        companyName=company["name"],
        year=year,
        summary=company["insight"].get("summary", ""),
        aiExplanation="",
        riskLevel=company["insight"].get("riskLevel", _risk_level(record["fragility"])),
        riskState=_risk_state(record["fragility"]),
        confidenceLevel=company["insight"].get("confidenceLevel", _confidence_level(record["confidence"])),
        previousFiscalYear=previous_record["year"] if previous_record else None,
        previousYearAssets=previous_record["assets"] if previous_record else None,
        previousYearLiabilities=None,
        previousYearEquity=None,
        reasonTags=reason_tags,
        topRiskDrivers=top_drivers,
        evidenceLinks=[],
    )

    enriched = enrich_company_insight(payload, enable_rewrite=True)
    return enriched.model_dump()


def get_company_history(*, company_id: str, from_year: Optional[int], to_year: Optional[int]) -> Optional[list[dict]]:
    company = _find_company(company_id)
    if company is None:
        return None
    history = company["history"]
    if from_year is not None:
        history = [point for point in history if point["year"] >= from_year]
    if to_year is not None:
        history = [point for point in history if point["year"] <= to_year]
    return history


def get_company_balance_sheet(*, company_id: str, year: int) -> Optional[dict]:
    company = _find_company(company_id)
    if company is None:
        return None
    return {
        "companyId": company_id,
        "year": year,
        **company["balanceSheet"],
    }


def get_filter_metadata() -> dict:
    sectors = sorted({company["sector"] for company in _COMPANIES})
    return {"years": YEARS, "sectors": sectors, "assetBuckets": ASSET_BUCKETS}


def get_market_summary(*, market_id: str, year: int) -> Optional[dict]:
    market = next((market for market in _MARKETS if market["id"] == market_id), None)
    if market is None:
        return None
    filtered = _filtered_companies(year=year, country_id=market_id)
    if not filtered:
        return {
            "id": market["id"],
            "name": market["name"],
            "companyCount": 0,
            "averageFragility": 0,
            "averageConfidence": 0,
            "highFragilityCount": 0,
            "summary": "No companies are currently available for this market and year selection.",
        }
    average_fragility = round(sum(item["record"]["fragility"] for item in filtered) / len(filtered))
    average_confidence = round(sum(item["record"]["confidence"] for item in filtered) / len(filtered))
    return {
        "id": market["id"],
        "name": market["name"],
        "companyCount": len(filtered),
        "averageFragility": average_fragility,
        "averageConfidence": average_confidence,
        "highFragilityCount": sum(1 for item in filtered if item["record"]["fragility"] >= 80),
        "summary": f"{market['name']} has {len(filtered)} tracked companies in {year}, with average fragility {average_fragility} and average confidence {average_confidence}%.",
    }


def get_market_detail(*, market_id: str, year: int) -> Optional[dict]:
    market = next((market for market in _MARKETS if market["id"] == market_id), None)
    if market is None:
        return None
    summary = get_market_summary(market_id=market_id, year=year)
    return {
        "id": market["id"],
        "name": market["name"],
        "lat": market["lat"],
        "lon": market["lon"],
        "companyCount": summary["companyCount"],
        "averageFragility": summary["averageFragility"],
        "averageConfidence": summary["averageConfidence"],
        "highFragilityCount": summary["highFragilityCount"],
        "summary": summary["summary"],
    }


def get_dashboard_overview(*, year: int = 2026) -> dict:
    default_company = _COMPANIES[0]
    default_company_id = default_company["id"]
    default_market_id = default_company["countryId"]
    return {
        "year": year,
        "defaultMarketId": default_market_id,
        "defaultCompanyId": default_company_id,
        "kpis": get_kpis(year=year),
        "filters": get_filter_metadata(),
        "marketSummary": get_market_summary(market_id=default_market_id, year=year),
        "companies": get_company_list(year=year, limit=12),
        "companyDetail": get_company_detail(company_id=default_company_id, year=year),
        "companyInsight": get_company_insight(company_id=default_company_id, year=year),
        "companyHistory": get_company_history(company_id=default_company_id, from_year=None, to_year=None),
        "companyBalanceSheet": get_company_balance_sheet(company_id=default_company_id, year=year),
    }
