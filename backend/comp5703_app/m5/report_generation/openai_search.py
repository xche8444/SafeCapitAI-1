from __future__ import annotations

import json
import os

from openai import OpenAI

from .schemas import FragilityDomainSignal, SimilarCompanyCandidate, TimelineEvent

DEFAULT_OPENAI_MODEL = "gpt-5.5"
DEFAULT_TEXT_VERBOSITY = "low"
DEFAULT_REASONING_EFFORT = "low"
DEFAULT_SEARCH_CONTEXT_SIZE = "low"
DEFAULT_INCLUDE = [
    "reasoning.encrypted_content",
    "web_search_call.action.sources",
]
FRAGILITY_DOMAINS: tuple[tuple[str, str], ...] = (
    (
        "Revenue concentration",
        "Dependence on one product, customer, geography, channel, subscription stream, or pricing model",
    ),
    (
        "Profit-pool concentration",
        "A small part of the business generating disproportionate margin or cash flow",
    ),
    (
        "Supplier concentration",
        "Single-source suppliers, limited vendors, critical components, scarce inputs",
    ),
    (
        "Manufacturing / operations",
        "Factory concentration, outsourced production, logistics chokepoints, ports, energy, water, labor availability",
    ),
    (
        "Geographic / geopolitical",
        "Exposure to sanctions, tariffs, export controls, war, elections, diplomatic conflict, local regulation",
    ),
    (
        "Regulatory / legal",
        "Antitrust, consumer protection, data privacy, platform regulation, industry licensing, consent decrees",
    ),
    (
        "Technology / product execution",
        "Delays, platform shifts, technical debt, AI disruption, product recalls, dependency on standards",
    ),
    (
        "Cybersecurity / data",
        "Breaches, vulnerabilities, third-party SaaS exposure, identity systems, privacy violations",
    ),
    (
        "Financial structure",
        "Debt maturities, covenants, buybacks, pension obligations, off-balance sheet commitments, working-capital stress",
    ),
    (
        "Market / competition",
        "New entrants, substitution, margin compression, commoditization, ecosystem displacement",
    ),
    (
        "Customer trust / reputation",
        "Safety, privacy, political backlash, quality failures, creator/developer/customer revolt",
    ),
    (
        "Human capital",
        "Founder/key-person risk, executive churn, unionization, talent scarcity, engineering morale",
    ),
    (
        "Governance / incentives",
        "Related-party transactions, dual-class shares, insider control, aggressive compensation incentives",
    ),
    (
        "Accounting / disclosure",
        "Restatements, auditor changes, material weaknesses, segment opacity, changing KPIs",
    ),
    (
        "ESG / climate / physical",
        "Water, emissions, forced labor, conflict minerals, extreme weather, facility exposure",
    ),
    (
        "Platform / ecosystem dependency",
        "Dependence on app stores, cloud vendors, ad networks, payment networks, APIs, operating systems",
    ),
    (
        "IP / licensing",
        "Patents, royalties, standards-essential patents, open-source licenses, infringement suits",
    ),
    (
        "M&A / integration",
        "Goodwill, integration failures, regulatory blocks, cultural mismatch",
    ),
    (
        "Demand fragility",
        "Cyclical demand, discretionary spend, replacement cycles, channel inventory, churn",
    ),
    (
        "Narrative / valuation fragility",
        "Stock price dependent on a story that can break before fundamentals do",
    ),
)
DOMAIN_SEVERITIES = ("low", "moderate", "elevated", "high", "unknown")

ENRICHMENT_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "signal_summary": {
            "type": "string",
            "description": "A concise summary of the current external signal picture for the company.",
        },
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["news", "social_signal", "regulatory"],
                    },
                    "event_date": {
                        "type": "string",
                        "description": "ISO date string in YYYY-MM-DD format.",
                    },
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                    "impact_note": {"type": "string"},
                    "source_name": {"type": "string"},
                    "source_url": {"type": "string"},
                    "image_url": {
                        "type": ["string", "null"],
                        "description": "Best available news image URL from source metadata such as og:image or twitter:image. Use null if unavailable.",
                    },
                },
                "required": [
                    "category",
                    "event_date",
                    "title",
                    "summary",
                    "impact_note",
                    "source_name",
                    "source_url",
                    "image_url",
                ],
            },
        },
        "similar_companies": {
            "type": "array",
            "description": "Companies that are operationally or financially comparable to the target. Empty when no clear linked peers exist.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "ticker_name": {
                        "type": "string",
                        "description": "Ticker or common market identifier where known.",
                    },
                    "display_name": {
                        "type": "string",
                        "description": "Company display name.",
                    },
                    "rationale": {
                        "type": "string",
                        "description": "Short reason this company is comparable or linked.",
                    },
                },
                "required": ["ticker_name", "display_name", "rationale"],
            },
        },
    },
    "required": ["signal_summary", "events", "similar_companies"],
}

DOMAIN_SCAN_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "domains": {
            "type": "array",
            "description": "One row for each requested fragility domain, preserving the requested domain names.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "domain": {
                        "type": "string",
                        "enum": [domain for domain, _focus in FRAGILITY_DOMAINS],
                    },
                    "focus": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": list(DOMAIN_SEVERITIES),
                        "description": "Evidence-based fragility severity for this domain.",
                    },
                    "summary": {
                        "type": "string",
                        "description": "Concise company-specific domain assessment.",
                    },
                    "evidence": {
                        "type": "string",
                        "description": "Specific public evidence behind the assessment, or a short note when no material signal is found.",
                    },
                    "source_name": {
                        "type": "string",
                        "description": "Best source name for the cited evidence. Use an empty string when no source is needed.",
                    },
                    "source_url": {
                        "type": "string",
                        "description": "Direct URL for the cited evidence. Use an empty string when no source is needed.",
                    },
                },
                "required": [
                    "domain",
                    "focus",
                    "severity",
                    "summary",
                    "evidence",
                    "source_name",
                    "source_url",
                ],
            },
        }
    },
    "required": ["domains"],
}


class ExternalSearchError(RuntimeError):
    pass


def _api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API")


def _client() -> OpenAI:
    api_key = _api_key()
    if not api_key:
        raise ExternalSearchError("OPENAI_API_KEY is required for live report enrichment.")

    kwargs: dict[str, object] = {}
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

    chunks: list[str] = []
    for item in data.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if not isinstance(content, dict):
                continue
            content_text = content.get("text")
            if isinstance(content_text, str):
                chunks.append(content_text)
    return "".join(chunks).strip()


def _prompt(
    *,
    ticker_name: str,
    display_name: str,
    country: str,
    sector: str,
    fiscal_year: int,
    risk_state: str,
    summary: str,
    top_risk_drivers: list[dict[str, str]],
    lookback_days: int,
) -> str:
    driver_text = "; ".join(
        f"{item.get('label', '').strip()}: {item.get('value', '').strip()}"
        for item in top_risk_drivers
        if item.get("label") or item.get("value")
    ) or "No specific driver labels were available."

    return f"""
You are enriching a financial fragility report for ticker {ticker_name}.

Company context:
- Ticker: {ticker_name}
- Display name: {display_name}
- Country / market: {country}
- Sector: {sector}
- Fiscal year: {fiscal_year}
- Current risk state: {risk_state}
- Internal summary: {summary}
- Top risk drivers: {driver_text}

Task:
- Use web search to identify external signals from the last {lookback_days} days that could affect this company's fragility profile.
- Cover company-specific news, social media or public-discourse trends, and regulatory changes.
- Prefer high-signal sources with clear publication dates and direct links.
- Return at most 10 events total.
- For news links, include an image_url only when the page/source metadata exposes an og:image or twitter:image-style image. Use null otherwise.
- Include only material items. Skip generic macro news unless it is clearly relevant to the company or its sector.
- Represent social media items as public-discourse or trend signals from reputable reporting or direct public posts with clear links.
- For regulatory items, focus on policy, enforcement, disclosure, market-structure, tariff, or compliance changes that could affect liquidity, debt, refinancing, or operating conditions.
- Decide whether there are linked or similar companies worth comparing. Return 7 similar_companies with ticker_name, display_name, and rationale when clear comparable companies exist; return fewer only when fewer clear comparable companies exist, and return an empty list if there are no clear comparable companies.

Formatting requirements:
- Output valid JSON that matches the provided schema exactly.
- Each event_date must be an ISO date in YYYY-MM-DD format. If the source only gives month-level precision, use the first day of that month and say so briefly in the summary.
- Each summary should stay factual and concise.
- Each impact_note should state why the item matters for fragility monitoring, not valuation advice.
""".strip()


def _domain_prompt(
    *,
    ticker_name: str,
    display_name: str,
    country: str,
    sector: str,
    fiscal_year: int,
    risk_state: str,
    summary: str,
    top_risk_drivers: list[dict[str, str]],
    lookback_days: int,
) -> str:
    driver_text = "; ".join(
        f"{item.get('label', '').strip()}: {item.get('value', '').strip()}"
        for item in top_risk_drivers
        if item.get("label") or item.get("value")
    ) or "No specific driver labels were available."
    domain_text = "\n".join(f"- {domain}: {focus}" for domain, focus in FRAGILITY_DOMAINS)

    return f"""
You are adding a domain-level fragility scan to a research-only balance-sheet indicator summary for ticker {ticker_name}.

Company context:
- Ticker: {ticker_name}
- Display name: {display_name}
- Country / market: {country}
- Sector: {sector}
- Fiscal year: {fiscal_year}
- Current risk state: {risk_state}
- Internal summary: {summary}
- Top internal risk drivers: {driver_text}

Fragility domains to assess:
{domain_text}

Task:
- Use web search to assess every listed fragility domain for this specific company.
- Prioritize the last {lookback_days} days, but use durable public filings or reputable background sources when concentration risks are structural and still current.
- Return exactly one row for each listed domain and preserve the exact domain names.
- Severity scale:
  - high: strong, company-specific public evidence of a material fragility exposure.
  - elevated: meaningful public evidence that should be monitored.
  - moderate: plausible exposure with limited or mixed evidence.
  - low: no material public signal found, or the exposure appears diversified/contained.
  - unknown: public information is too thin or contradictory to judge.
- Keep each summary short enough for a dense PDF table.
- Cite the best source for the evidence when there is a material signal. Use empty strings for source_name and source_url only when the row is low/unknown and no specific source is needed.
- Do not provide valuation advice. Explain why the domain matters for fragility monitoring.

Formatting requirements:
- Output valid JSON that matches the provided schema exactly.
- Do not add domains that are not in the requested list.
- Each evidence field should be factual and concise.
""".strip()


def _domain_focus_lookup() -> dict[str, str]:
    return {domain: focus for domain, focus in FRAGILITY_DOMAINS}


def _fallback_domain_signal(domain: str, focus: str) -> FragilityDomainSignal:
    return FragilityDomainSignal(
        domain=domain,
        focus=focus,
        severity="unknown",
        summary="No usable public signal was returned for this domain.",
        evidence="The live domain scan did not provide a usable row for this domain.",
        source_name="",
        source_url="",
    )


def _normalize_domain_severity(value: str) -> str:
    normalized = value.strip().lower().replace(" ", "_").replace("-", "_")
    if normalized in DOMAIN_SEVERITIES:
        return normalized
    return "unknown"


def fetch_external_signals(
    *,
    ticker_name: str,
    display_name: str,
    country: str,
    sector: str,
    fiscal_year: int,
    risk_state: str,
    summary: str,
    top_risk_drivers: list[dict[str, str]],
    lookback_days: int,
) -> tuple[str, list[TimelineEvent], list[SimilarCompanyCandidate]]:
    tools = _tools()
    if not tools:
        raise ExternalSearchError("OPENAI_WEB_SEARCH_ENABLED must be true for live report enrichment.")

    client = _client()

    try:
        response = client.responses.create(
            model=os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
            input=_prompt(
                ticker_name=ticker_name,
                display_name=display_name,
                country=country,
                sector=sector,
                fiscal_year=fiscal_year,
                risk_state=risk_state,
                summary=summary,
                top_risk_drivers=top_risk_drivers,
                lookback_days=lookback_days,
            ),
            text={
                "format": {
                    "type": "json_schema",
                    "name": "company_fragility_external_signals",
                    "schema": ENRICHMENT_SCHEMA,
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
        raise ExternalSearchError(f"Live report enrichment failed: {exc}") from exc

    raw_text = _response_text(response)
    if not raw_text:
        raise ExternalSearchError("Live report enrichment returned an empty response.")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ExternalSearchError("Live report enrichment did not return valid JSON.") from exc

    summary_text = str(payload.get("signal_summary") or "").strip()
    events: list[TimelineEvent] = []
    for item in payload.get("events", []):
        if not isinstance(item, dict):
            continue
        events.append(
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
        )

    valid_events = [
        event
        for event in events
        if event.category in {"news", "social_signal", "regulatory"}
        and event.event_date
        and event.title
        and event.source_url
    ]

    if not valid_events:
        raise ExternalSearchError("Live report enrichment returned no usable events.")

    similar_companies: list[SimilarCompanyCandidate] = []
    for item in payload.get("similar_companies", []):
        if not isinstance(item, dict):
            continue
        ticker = str(item.get("ticker_name") or "").strip()
        display_name = str(item.get("display_name") or "").strip()
        rationale = str(item.get("rationale") or "").strip()
        if ticker or display_name:
            similar_companies.append(
                SimilarCompanyCandidate(
                    ticker_name=ticker,
                    display_name=display_name,
                    rationale=rationale,
                )
            )

    valid_events.sort(key=lambda item: item.event_date, reverse=True)
    return summary_text, valid_events, similar_companies


def fetch_domain_fragility_scan(
    *,
    ticker_name: str,
    display_name: str,
    country: str,
    sector: str,
    fiscal_year: int,
    risk_state: str,
    summary: str,
    top_risk_drivers: list[dict[str, str]],
    lookback_days: int,
) -> list[FragilityDomainSignal]:
    tools = _tools()
    if not tools:
        raise ExternalSearchError("OPENAI_WEB_SEARCH_ENABLED must be true for live report domain scan.")

    client = _client()

    try:
        response = client.responses.create(
            model=os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
            input=_domain_prompt(
                ticker_name=ticker_name,
                display_name=display_name,
                country=country,
                sector=sector,
                fiscal_year=fiscal_year,
                risk_state=risk_state,
                summary=summary,
                top_risk_drivers=top_risk_drivers,
                lookback_days=lookback_days,
            ),
            text={
                "format": {
                    "type": "json_schema",
                    "name": "company_fragility_domain_scan",
                    "schema": DOMAIN_SCAN_SCHEMA,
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
        raise ExternalSearchError(f"Live report domain scan failed: {exc}") from exc

    raw_text = _response_text(response)
    if not raw_text:
        raise ExternalSearchError("Live report domain scan returned an empty response.")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ExternalSearchError("Live report domain scan did not return valid JSON.") from exc

    focus_lookup = _domain_focus_lookup()
    parsed_by_domain: dict[str, FragilityDomainSignal] = {}
    for item in payload.get("domains", []):
        if not isinstance(item, dict):
            continue
        domain = str(item.get("domain") or "").strip()
        if domain not in focus_lookup:
            continue
        focus = str(item.get("focus") or "").strip() or focus_lookup[domain]
        parsed_by_domain[domain] = FragilityDomainSignal(
            domain=domain,
            focus=focus,
            severity=_normalize_domain_severity(str(item.get("severity") or "")),
            summary=str(item.get("summary") or "").strip(),
            evidence=str(item.get("evidence") or "").strip(),
            source_name=str(item.get("source_name") or "").strip(),
            source_url=str(item.get("source_url") or "").strip(),
        )

    if not parsed_by_domain:
        raise ExternalSearchError("Live report domain scan returned no usable domain rows.")

    return [
        parsed_by_domain.get(domain) or _fallback_domain_signal(domain, focus)
        for domain, focus in FRAGILITY_DOMAINS
    ]
