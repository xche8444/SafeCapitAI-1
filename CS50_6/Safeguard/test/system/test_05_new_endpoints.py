"""Additional system tests for newly testable API endpoints."""

import json

import pytest
import requests


def _parse_sse_events(response: requests.Response, max_lines: int = 20) -> list[dict[str, str]]:
    events: list[dict[str, str]] = []
    event: dict[str, str] = {}

    for line in response.iter_lines(decode_unicode=True):
        if not line:
            if event:
                events.append(event)
                event = {}
            if len(events) >= max_lines:
                break
            continue

        if line.startswith("event:"):
            event["event"] = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            event_data = line.split(":", 1)[1].strip()
            try:
                event["data"] = json.loads(event_data)
            except json.JSONDecodeError:
                event["data"] = event_data

        if len(events) >= max_lines:
            break

    if event:
        events.append(event)
    return events


@pytest.mark.system
class TestNewEndpoints:
    """Cover new backend routes and fallback behavior."""

    def test_watchlist_and_quotes(self, base_url, require_backend):
        r = requests.get(f"{base_url}/watchlist", timeout=30)
        assert r.status_code == 200, r.text
        payload = r.json()
        assert isinstance(payload, list)
        if payload:
            assert isinstance(payload[0], dict)
            assert "symbol" in payload[0]
            assert "name" in payload[0]

        r2 = requests.get(f"{base_url}/watchlist/quotes", timeout=45)
        assert r2.status_code == 200, r2.text
        qpayload = r2.json()
        assert isinstance(qpayload, list)
        if qpayload:
            assert isinstance(qpayload[0], dict)
            assert "symbol" in qpayload[0]

    def test_news_fallback_returns_safe_shape(self, base_url, require_backend):
        r = requests.get(f"{base_url}/news", params={"symbol": "AAPL", "lang": "en"}, timeout=30)
        assert r.status_code == 200, r.text
        payload = r.json()
        assert isinstance(payload, dict)
        assert "articles" in payload
        assert "score" in payload
        assert isinstance(payload["articles"], list)
        assert isinstance(payload["score"], (int, float))

    def test_fundamentals_metrics_and_report_summary(self, base_url, require_backend):
        r = requests.get(f"{base_url}/metrics", params={"symbol": "AAPL"}, timeout=30)
        assert r.status_code in (200, 400, 404, 503), r.text
        if r.status_code == 200:
            p = r.json()
            assert p.get("symbol") == "AAPL"

        r2 = requests.get(f"{base_url}/report-summary", params={"symbol": "AAPL"}, timeout=30)
        assert r2.status_code in (200, 400, 404, 503), r2.text
        if r2.status_code == 200:
            summary = r2.json()
            assert isinstance(summary, dict)
            assert summary.get("symbol") == "AAPL"
            assert any(key in summary for key in ("summary", "business_summary", "report_text", "cached", "filing_date", "message"))

    def test_financial_events_endpoints(self, base_url, require_backend):
        r = requests.get(f"{base_url}/events", params={"type": "earnings"}, timeout=30)
        assert r.status_code == 200, r.text
        ev = r.json()
        assert isinstance(ev, list)

        r2 = requests.get(
            f"{base_url}/financial-events",
            params={"symbol": "AAPL", "from": "2025-01-01", "to": "2025-12-31"},
            timeout=30,
        )
        assert r2.status_code == 200, r2.text
        structured = r2.json()
        assert isinstance(structured, dict)
        assert "earnings" in structured and "economic" in structured
        assert isinstance(structured["earnings"], list)
        assert isinstance(structured["economic"], list)

    def test_commentary_safe_shape(self, base_url, demo_headers, require_backend):
        r = requests.get(
            f"{base_url}/commentary",
            params={"ticker": "AAPL", "lang": "en"},
            headers=demo_headers,
            timeout=30,
        )
        assert r.status_code in (200, 503), r.text
        payload = r.json()
        assert isinstance(payload, dict)
        assert any(key in payload for key in ("verdict", "analysis", "error", "message", "source"))

    def test_deep_report_stream_headers_and_sse(self, base_url, demo_headers, require_backend):
        r = requests.post(
            f"{base_url}/deep-report/stream",
            json={"ticker": "AAPL", "lang": "en"},
            headers=demo_headers,
            timeout=90,
            stream=True,
        )
        assert r.status_code == 200, r.text
        assert "text/event-stream" in r.headers.get("Content-Type", ""), r.headers

        events = _parse_sse_events(r, max_lines=10)
        assert events, "Expected at least one SSE event from /deep-report/stream"
        assert any("data" in event for event in events)
