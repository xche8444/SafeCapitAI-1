"""Yahoo Finance economic-calendar page client.

Yahoo does not publish a stable public JSON contract for this calendar. This
client therefore reads the server-rendered table used by Yahoo Finance's public
economic-calendar page and returns a small normalized schema. Callers must keep
their existing local calendar as a fallback because Yahoo can rate-limit or
change the page markup without notice.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from bs4 import BeautifulSoup


_HOSTS = (
    "https://finance.yahoo.com/calendar/economic",
    "https://au.finance.yahoo.com/calendar/economic",
    "https://uk.finance.yahoo.com/calendar/economic",
)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}

_POLICY_MEETING_PATTERNS = (
    re.compile(r"\bmeeting\b", re.I),
    re.compile(r"\binterest rate decision\b", re.I),
    re.compile(r"\brate decision\b", re.I),
    re.compile(r"\bpolicy rate\b", re.I),
    re.compile(r"\bcash rate\b", re.I),
    re.compile(r"\bbank rate\b", re.I),
    re.compile(r"\bloan prime rate\b", re.I),
    re.compile(r"\b(?:reverse )?repo rate\b", re.I),
    re.compile(r"\brefinancing rate\b", re.I),
    re.compile(r"\bdeposit facility rate\b", re.I),
    re.compile(r"\bfederal funds (?:target )?rate\b", re.I),
    re.compile(r"\bmonetary policy\b", re.I),
    re.compile(r"\bfomc\b", re.I),
    re.compile(r"\bmpc\b", re.I),
    re.compile(r"\bcentral bank\b", re.I),
    re.compile(r"\b(?:fed|ecb|boj|pboc|rbi|boc|bcb)\b.*\b(?:rate|minutes|decision)\b", re.I),
    re.compile(r"\b(?:rate|policy)\b.*\bminutes\b", re.I),
    re.compile(r"\bsummary of opinions\b", re.I),
    re.compile(r"\bpolicy (?:statement|report)\b", re.I),
    re.compile(
        r"\b(?:fed|federal reserve|fomc|ecb|boj|bank of japan|pboc|people'?s bank of china|"
        r"rbi|reserve bank of india|boe|bank of england|boc|bank of canada|bcb)\b"
        r".*\b(?:speech|remarks|testimony|hearing|press conference|minutes|meeting|summary of opinions)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:speech|remarks|testimony|hearing|press conference|minutes|meeting|summary of opinions)\b"
        r".*\b(?:fed|federal reserve|fomc|ecb|boj|bank of japan|pboc|people'?s bank of china|"
        r"rbi|reserve bank of india|boe|bank of england|boc|bank of canada|bcb)\b",
        re.I,
    ),
)

_CRITICAL_MEETING_PATTERNS = (
    re.compile(r"\bemergency\b", re.I),
    re.compile(r"\binterest rate decision\b", re.I),
    re.compile(r"\brate decision\b", re.I),
    re.compile(r"\bpolicy rate\b", re.I),
    re.compile(r"\bcash rate\b", re.I),
    re.compile(r"\bbank rate\b", re.I),
    re.compile(r"\bloan prime rate\b", re.I),
    re.compile(r"\b(?:reverse )?repo rate\b", re.I),
    re.compile(r"\brefinancing rate\b", re.I),
    re.compile(r"\bdeposit facility rate\b", re.I),
    re.compile(r"\bfederal funds (?:target )?rate\b", re.I),
)

_MEDIUM_MEETING_PATTERNS = (
    re.compile(r"\bminutes\b", re.I),
    re.compile(r"\bpress conference\b", re.I),
    re.compile(r"\btestimony\b", re.I),
    re.compile(r"\bhearing\b", re.I),
    re.compile(r"\bspeech\b", re.I),
    re.compile(r"\bremarks\b", re.I),
    re.compile(r"\bsummary of opinions\b", re.I),
    re.compile(r"\bpolicy (?:statement|report)\b", re.I),
)

_HIGH_MEETING_PATTERNS = (
    re.compile(r"\bfomc\b", re.I),
    re.compile(r"\bmpc\b", re.I),
    re.compile(r"\bmonetary policy\b", re.I),
    re.compile(r"\bcentral bank\b", re.I),
    re.compile(r"\b(?:fed|ecb|boj|pboc|rbi|boc|bcb)\b", re.I),
)


def _normalize_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _cell_text(cell) -> str:
    text = " ".join(cell.stripped_strings).strip()
    if text:
        return text
    image = cell.find("img")
    return str((image or {}).get("alt") or "").strip()


def _parse_event_datetime(event_day: date, time_text: str) -> str:
    normalized = re.sub(r"\s+", " ", str(time_text or "").strip()).upper()
    normalized = normalized.replace(" GMT", " UTC")
    normalized = re.sub(r"\s+UTC$", "", normalized).strip()
    for fmt in ("%I:%M %p", "%H:%M", "%I %p", "%H"):
        try:
            parsed_time = datetime.strptime(normalized, fmt).time()
            return datetime.combine(event_day, parsed_time, tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return datetime.combine(event_day, datetime.min.time(), tzinfo=timezone.utc).isoformat()


def _is_policy_meeting(title: str) -> bool:
    return any(pattern.search(str(title or "")) for pattern in _POLICY_MEETING_PATTERNS)


def _meeting_importance_tier(title: str, is_high_impact: bool = False) -> str:
    normalized = str(title or "")
    if any(pattern.search(normalized) for pattern in _CRITICAL_MEETING_PATTERNS):
        return "critical"
    if any(pattern.search(normalized) for pattern in _MEDIUM_MEETING_PATTERNS):
        return "medium"
    if any(pattern.search(normalized) for pattern in _HIGH_MEETING_PATTERNS):
        return "high"
    if is_high_impact:
        return "high"
    return "low"


def _displayed_event_day(soup: BeautifulSoup, requested_day: date, table) -> date:
    section = table.find_parent("section") if table is not None else None
    text = section.get_text(" ", strip=True) if section is not None else ""
    month_first = re.search(
        r"Economic Events On\s+\w{3,9}\s*,?\s*([A-Za-z]{3,9})\s+(\d{1,2})",
        text,
        re.I,
    )
    day_first = re.search(
        r"Economic Events On\s+\w{3,9}\s*,?\s*(\d{1,2})\s+([A-Za-z]{3,9})",
        text,
        re.I,
    )
    if month_first:
        month_name, day_number = month_first.group(1), month_first.group(2)
    elif day_first:
        month_name, day_number = day_first.group(2), day_first.group(1)
    else:
        return requested_day

    candidates = []
    for year in (requested_day.year - 1, requested_day.year, requested_day.year + 1):
        for fmt in ("%b %d %Y", "%B %d %Y"):
            try:
                parsed = datetime.strptime(f"{month_name} {day_number} {year}", fmt).date()
                candidates.append(parsed)
                break
            except ValueError:
                continue
    return min(candidates, key=lambda value: abs((value - requested_day).days)) if candidates else requested_day


class YahooEconomicCalendarClient:
    def __init__(self, timeout: float = 12.0):
        self.timeout = timeout

    @staticmethod
    def parse_page(
        html: str,
        requested_day: date,
        source_url: str = _HOSTS[0],
    ) -> Tuple[List[Dict[str, Any]], bool, date]:
        soup = BeautifulSoup(html or "", "html.parser")
        target_table = None
        header_cells = []

        for table in soup.find_all("table"):
            candidate_headers = table.find_all("th")
            normalized = {_normalize_header(_cell_text(cell)) for cell in candidate_headers}
            if "event" in normalized and "country" in normalized and "eventtime" in normalized:
                target_table = table
                header_cells = candidate_headers
                break

        if target_table is None:
            no_events = "no economic events" in soup.get_text(" ", strip=True).lower()
            return [], no_events, requested_day

        event_day = _displayed_event_day(soup, requested_day, target_table)

        headers = [_normalize_header(_cell_text(cell)) for cell in header_cells]
        events: List[Dict[str, Any]] = []
        for row in target_table.find_all("tr"):
            cells = row.find_all("td")
            if not cells:
                continue
            values = [_cell_text(cell) for cell in cells]
            record = {headers[index]: value for index, value in enumerate(values) if index < len(headers)}
            raw_title = record.get("event", "").strip()
            country = record.get("country", "").strip().upper()
            event_time = record.get("eventtime", "").strip()
            if not raw_title or not country:
                continue

            is_high_impact = raw_title.endswith("*")
            title = raw_title.rstrip("*").strip()
            event_date = _parse_event_datetime(event_day, event_time)
            is_policy_meeting = _is_policy_meeting(title)
            importance_tier = _meeting_importance_tier(title, is_high_impact) if is_policy_meeting else None
            digest = hashlib.sha1(
                f"{event_day.isoformat()}|{country}|{event_time}|{title}".encode("utf-8")
            ).hexdigest()[:16]
            events.append(
                {
                    "event_type": "economic",
                    "event_id": f"yahoo-{digest}",
                    "title": title,
                    "country": country,
                    "category": "policy_meeting" if is_policy_meeting else "economic_release",
                    "event_date": event_date,
                    "event_time": event_time,
                    "importance": importance_tier or ("high" if is_high_impact else "medium"),
                    "importance_tier": importance_tier,
                    "is_high_impact": is_high_impact,
                    "is_policy_meeting": is_policy_meeting,
                    "period": record.get("for") or None,
                    "actual_value": record.get("actual") or None,
                    "forecast_value": record.get("marketexpectation") or None,
                    "previous_value": record.get("priortothis") or None,
                    "revised_value": record.get("revisedfrom") or None,
                    "source": "Yahoo Finance",
                    "source_url": source_url,
                }
            )

        return events, True, event_day

    async def _fetch_day(self, client: httpx.AsyncClient, event_day: date) -> Dict[str, Any]:
        errors = []
        params = {
            "day": event_day.isoformat(),
            "offset": 0,
            "size": 100,
        }
        for host in _HOSTS:
            try:
                response = await client.get(host, params=params)
                if response.status_code == 429 or response.status_code >= 500:
                    errors.append(f"{host}: HTTP {response.status_code}")
                    continue
                response.raise_for_status()
                if "too many requests" in response.text.lower():
                    errors.append(f"{host}: rate limited")
                    continue
                events, page_recognized, displayed_day = self.parse_page(
                    response.text,
                    event_day,
                    str(response.url),
                )
                if page_recognized:
                    if displayed_day != event_day:
                        return {
                            "success": False,
                            "events": [],
                            "requested_date": event_day.isoformat(),
                            "displayed_date": displayed_day.isoformat(),
                            "source_url": str(response.url),
                            "error": (
                                f"{host}: requested {event_day.isoformat()} "
                                f"but Yahoo displayed {displayed_day.isoformat()}"
                            ),
                        }
                    return {
                        "success": True,
                        "events": events,
                        "source_url": str(response.url),
                        "requested_date": event_day.isoformat(),
                        "displayed_date": displayed_day.isoformat(),
                    }
                errors.append(f"{host}: economic calendar table not found")
            except Exception as exc:  # noqa: BLE001 - provider fallback handles this
                errors.append(f"{host}: {str(exc)[:180]}")
        return {"success": False, "events": [], "error": "; ".join(errors)}

    async def get_events(self, start_date: str, end_date: str) -> Dict[str, Any]:
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return {"success": False, "events": [], "error": "Dates must use YYYY-MM-DD"}

        if end < start:
            return {"success": False, "events": [], "error": "end_date must be on or after start_date"}
        if (end - start).days > 10:
            return {"success": False, "events": [], "error": "Yahoo calendar range is limited to 11 days"}

        days = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
        async with httpx.AsyncClient(
            timeout=self.timeout,
            headers=_HEADERS,
            follow_redirects=True,
        ) as client:
            semaphore = asyncio.Semaphore(3)

            async def fetch_bounded(day):
                async with semaphore:
                    return await self._fetch_day(client, day)

            results = await asyncio.gather(*(fetch_bounded(day) for day in days))

        events: List[Dict[str, Any]] = []
        errors = []
        successful_days = 0
        source_urls = []
        failed_dates = []
        successful_dates = []
        date_coverage = []
        for index, result in enumerate(results):
            requested_date = result.get("requested_date") or days[index].isoformat()
            date_coverage.append({
                "requested_date": requested_date,
                "displayed_date": result.get("displayed_date"),
                "success": bool(result.get("success")),
                "event_count": len(result.get("events") or []),
                "source_url": result.get("source_url"),
                "error": result.get("error"),
            })
            if result.get("success"):
                successful_days += 1
                successful_dates.append(requested_date)
                events.extend(result.get("events") or [])
                if result.get("source_url"):
                    source_urls.append(result["source_url"])
            elif result.get("error"):
                errors.append(result["error"])
                failed_dates.append(days[index].isoformat())

        if successful_days == 0:
            return {
                "success": False,
                "events": [],
                "error": "; ".join(errors) or "Yahoo calendar unavailable",
                "failed_dates": failed_dates,
                "successful_dates": [],
                "date_coverage": date_coverage,
            }

        deduplicated = {event["event_id"]: event for event in events}
        return {
            "success": True,
            "provider": "Yahoo Finance",
            "events": list(deduplicated.values()),
            "count": len(deduplicated),
            "partial": successful_days < len(days),
            "warnings": errors,
            "source_urls": source_urls,
            "failed_dates": failed_dates,
            "successful_dates": successful_dates,
            "date_coverage": date_coverage,
        }
