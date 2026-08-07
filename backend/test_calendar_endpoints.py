from datetime import datetime
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from database.scripts import data_request, user_auth
from presentation import routes


class FakeDataFrame:
    def __init__(self, rows):
        self._rows = rows

    @property
    def empty(self):
        return len(self._rows) == 0

    def iterrows(self):
        for idx, row in enumerate(self._rows):
            yield idx, row


def build_test_client():
    app = FastAPI()
    app.include_router(routes.router, prefix="/v1")
    return TestClient(app), app


def mock_authenticated(app):
    app.dependency_overrides[user_auth.get_current_user_from_cookie] = (
        lambda: {"user_id": 1, "username": "demo", "email": "demo@example.com"}
    )


def test_get_earnings_calendar_success():
    client, app = build_test_client()
    earnings_df = FakeDataFrame(
        [
            {
                "id": 11,
                "symbol": "AAPL",
                "company_name": "Apple Inc.",
                "report_date": datetime(2026, 5, 15),
                "fiscal_date_ending": datetime(2026, 3, 31),
                "eps_estimate": 1.12,
                "eps_actual": 1.20,
                "currency": "USD",
            }
        ]
    )

    with patch("presentation.routes.asyncio.to_thread", new=AsyncMock(return_value=earnings_df)) as mocked_to_thread:
        response = client.get(
            "/v1/calendar/earnings",
            params={
                "start_date": "2026-05-01",
                "end_date": "2026-06-30",
                "symbols": "aapl, msft , nvda",
            },
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["count"] == 1
    assert payload["events"][0]["event_type"] == "earnings"
    assert payload["events"][0]["symbol"] == "AAPL"

    _, kwargs = mocked_to_thread.await_args
    assert kwargs["start_date"] == "2026-05-01"
    assert kwargs["end_date"] == "2026-06-30"
    assert kwargs["symbols"] == ["AAPL", "MSFT", "NVDA"]


def test_get_earnings_calendar_invalid_date():
    client, app = build_test_client()
    response = client.get("/v1/calendar/earnings", params={"start_date": "2026/05/01"})

    app.dependency_overrides.clear()

    assert response.status_code == 400
    assert "Invalid start_date format" in response.json()["detail"]


def test_get_economic_events_success_and_param_passthrough():
    client, app = build_test_client()
    economic_df = FakeDataFrame(
        [
            {
                "id": 21,
                "event_id": "US_CPI",
                "title": "CPI YoY",
                "country": "US",
                "event_date": datetime(2026, 5, 20),
                "importance": "high",
                "previous_value": 2.5,
                "forecast_value": 2.6,
                "actual_value": 2.7,
                "is_high_impact": True,
            }
        ]
    )

    with patch("presentation.routes.asyncio.to_thread", new=AsyncMock(return_value=economic_df)) as mocked_to_thread:
        response = client.get(
            "/v1/calendar/economic-events",
            params={
                "start_date": "2026-05-01",
                "end_date": "2026-06-30",
                "countries": "US,AU",
                "importance": "high,medium",
            },
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["count"] == 1
    assert payload["events"][0]["event_type"] == "economic"
    assert payload["events"][0]["country"] == "US"

    _, kwargs = mocked_to_thread.await_args
    assert kwargs["start_date"] == "2026-05-01"
    assert kwargs["end_date"] == "2026-06-30"
    assert kwargs["countries"] == ["us", "au"]
    assert kwargs["importance"] == ["high", "medium"]


def test_get_yahoo_economic_events_filters_requested_countries():
    client, app = build_test_client()
    yahoo_result = {
        "success": True,
        "provider": "Yahoo Finance",
        "events": [
            {"event_id": "gb-boe", "country": "UK", "title": "BoE Policy Meeting"},
            {"event_id": "au-rba", "country": "AU", "title": "RBA Rate Decision"},
        ],
        "count": 2,
        "partial": False,
        "warnings": [],
        "source_urls": ["https://finance.yahoo.com/calendar/economic"],
    }

    with patch("presentation.routes.YahooEconomicCalendarClient") as mocked_client:
        mocked_client.return_value.get_events = AsyncMock(return_value=yahoo_result)
        response = client.get(
            "/v1/calendar/economic-events/yahoo",
            params={
                "start_date": "2026-07-19",
                "end_date": "2026-07-20",
                "countries": "US,CN,DE,GB",
            },
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "Yahoo Finance"
    assert payload["count"] == 1
    assert payload["events"][0]["event_id"] == "gb-boe"
    mocked_client.return_value.get_events.assert_awaited_once_with("2026-07-19", "2026-07-20")


def test_get_yahoo_economic_events_filters_country_and_importance_together():
    client, app = build_test_client()
    yahoo_result = {
        "success": True,
        "events": [
            {"event_id": "us-medium", "country": "US", "title": "Fed Speech", "importance_tier": "medium"},
            {"event_id": "us-critical", "country": "US", "title": "Fed Rate Decision", "importance_tier": "critical"},
            {"event_id": "jp-medium", "country": "JP", "title": "BoJ Summary of Opinions", "importance_tier": "medium"},
        ],
        "partial": False,
        "warnings": [],
        "source_urls": ["https://finance.yahoo.com/calendar/economic"],
        "successful_dates": ["2026-07-19", "2026-07-20"],
    }

    with patch("presentation.routes.YahooEconomicCalendarClient") as mocked_client:
        mocked_client.return_value.get_events = AsyncMock(return_value=yahoo_result)
        response = client.get(
            "/v1/calendar/economic-events/yahoo",
            params={
                "start_date": "2026-07-19",
                "end_date": "2026-07-20",
                "countries": "US",
                "importance": "medium",
            },
        )

    app.dependency_overrides.clear()
    assert response.status_code == 200
    payload = response.json()
    assert payload["filters"] == {"countries": ["US"], "importance": ["medium"]}
    assert payload["unfiltered_count"] == 3
    assert payload["count"] == 1
    assert payload["events"][0]["event_id"] == "us-medium"
    assert payload["provider_diagnostics"]["yahoo"]["successful_dates"] == ["2026-07-19", "2026-07-20"]


def test_get_yahoo_economic_events_rejects_unknown_importance_tier():
    client, app = build_test_client()
    response = client.get(
        "/v1/calendar/economic-events/yahoo",
        params={"importance": "urgent"},
    )

    app.dependency_overrides.clear()
    assert response.status_code == 400
    assert "Invalid importance tier" in response.json()["detail"]


def test_get_yahoo_economic_events_uses_local_database_fallback():
    client, app = build_test_client()
    fallback_df = FakeDataFrame(
        [
            {
                "id": 31,
                "event_id": "US-FOMC-2026-07-19",
                "title": "FOMC Meeting",
                "country": "US",
                "category": "Monetary Policy",
                "event_date": datetime(2026, 7, 19, 18, 0),
                "importance": "high",
                "is_high_impact": True,
            }
        ]
    )

    with patch("presentation.routes.YahooEconomicCalendarClient") as mocked_client, patch(
        "presentation.routes.TradingEconomicsCalendarClient"
    ) as mocked_trading_client, patch(
        "presentation.routes.asyncio.to_thread",
        new=AsyncMock(return_value=fallback_df),
    ) as mocked_to_thread:
        mocked_client.return_value.get_events = AsyncMock(
            return_value={"success": False, "events": [], "error": "HTTP 429"}
        )
        mocked_trading_client.return_value.get_events = AsyncMock(
            return_value={"success": False, "events": [], "error": "Secondary unavailable"}
        )
        response = client.get(
            "/v1/calendar/economic-events/yahoo",
            params={"start_date": "2026-07-19", "end_date": "2026-07-20", "countries": "US"},
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "Local DB Fallback"
    assert payload["source_provider"] == "Yahoo Finance"
    assert payload["fallback_reason"] == "HTTP 429"
    assert payload["count"] == 1
    assert payload["calendar_status"] == "partial"
    _, kwargs = mocked_to_thread.await_args
    assert kwargs["countries"] == ["us"]


def test_get_yahoo_economic_events_uses_public_calendar_fallback():
    client, app = build_test_client()
    trading_result = {
        "success": True,
        "provider": "Trading Economics",
        "events": [
            {
                "event_id": "te-ecb",
                "country": "EU",
                "affected_countries": ["DE", "FR", "IT"],
                "title": "ECB Interest Rate Decision",
                "event_date": "2026-07-23T12:15:00+00:00",
                "is_policy_meeting": True,
                "importance_tier": "critical",
            },
            {
                "event_id": "te-au",
                "country": "AU",
                "affected_countries": ["AU"],
                "title": "RBA Interest Rate Decision",
                "event_date": "2026-07-23T04:30:00+00:00",
                "is_policy_meeting": True,
                "importance_tier": "critical",
            },
        ],
        "partial": False,
        "warnings": [],
        "source_urls": ["https://tradingeconomics.com/euro-area/calendar"],
    }

    with patch("presentation.routes.YahooEconomicCalendarClient") as mocked_yahoo, patch(
        "presentation.routes.TradingEconomicsCalendarClient"
    ) as mocked_trading:
        mocked_yahoo.return_value.get_events = AsyncMock(
            return_value={"success": False, "events": [], "error": "Yahoo date mismatch"}
        )
        mocked_trading.return_value.get_events = AsyncMock(return_value=trading_result)
        response = client.get(
            "/v1/calendar/economic-events/yahoo",
            params={
                "start_date": "2026-07-19",
                "end_date": "2026-07-29",
                "countries": "US,CN,DE,FR,IT",
            },
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "Trading Economics Fallback"
    assert payload["calendar_status"] == "available"
    assert payload["coverage_complete"] is True
    assert payload["count"] == 1
    assert payload["events"][0]["affected_countries"] == ["DE", "FR", "IT"]


def test_get_calendar_events_combined_result():
    client, app = build_test_client()
    mock_authenticated(app)
    combined_result = {
        "events": [
            {"event_type": "earnings", "id": 11, "symbol": "AAPL"},
            {"event_type": "economic", "id": 21, "title": "CPI YoY"},
        ],
        "count": 2,
    }

    with patch("presentation.routes.asyncio.to_thread", new=AsyncMock(return_value=combined_result)) as mocked_to_thread:
        response = client.get(
            "/v1/calendar/events",
            params={
                "start_date": "2026-05-01",
                "end_date": "2026-06-30",
                "event_types": "earnings,economic",
                "symbols": "AAPL",
                "importance": "high",
            },
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["count"] == 2
    assert len(payload["events"]) == 2

    args, kwargs = mocked_to_thread.await_args
    assert args[0] is data_request.get_combined_calendar_events
    assert kwargs["event_types"] == ["earnings", "economic"]
    assert kwargs["symbols"] == ["AAPL"]
    assert kwargs["importance"] == ["high"]


def test_get_calendar_events_requires_auth():
    client, app = build_test_client()
    response = client.get("/v1/calendar/events")

    app.dependency_overrides.clear()

    assert response.status_code == 401


def test_get_calendar_events_default_date_range_and_default_types():
    client, app = build_test_client()
    mock_authenticated(app)

    with patch("presentation.routes.asyncio.to_thread", new=AsyncMock(return_value={"events": [], "count": 0})) as mocked_to_thread:
        response = client.get("/v1/calendar/events")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    _, kwargs = mocked_to_thread.await_args

    assert kwargs["event_types"] == ["earnings", "economic"]
    assert kwargs["start_date"]
    assert kwargs["end_date"]

    start_dt = datetime.strptime(kwargs["start_date"], "%Y-%m-%d")
    end_dt = datetime.strptime(kwargs["end_date"], "%Y-%m-%d")
    assert (end_dt - start_dt).days == 30
