"""Basic non-functional smoke tests for API responsiveness.

These checks are intentionally small. They support the system test plan's
performance objective without turning the suite into a load test.
"""

import time

import pytest
import requests


def _get_with_elapsed(base_url: str, path: str, **kwargs):
    start = time.perf_counter()
    response = requests.get(f"{base_url}{path}", **kwargs)
    elapsed = time.perf_counter() - start
    return response, elapsed


@pytest.mark.system
@pytest.mark.performance
class TestPerformanceSmoke:
    """Verify that common user-facing endpoints respond within broad budgets."""

    def test_health_endpoint_response_time(self, base_url, require_backend):
        response, elapsed = _get_with_elapsed(base_url, "/", timeout=15)

        assert response.status_code == 200, response.text
        assert elapsed < 2.0, f"GET / took {elapsed:.2f}s; expected < 2.0s"

    def test_watchlist_response_time(self, base_url, require_backend):
        response, elapsed = _get_with_elapsed(base_url, "/watchlist", timeout=30)

        assert response.status_code == 200, response.text
        assert elapsed < 5.0, f"GET /watchlist took {elapsed:.2f}s; expected < 5.0s"

    def test_news_fallback_response_time(self, base_url, require_backend):
        response, elapsed = _get_with_elapsed(
            base_url,
            "/news",
            params={"symbol": "AAPL", "lang": "en"},
            timeout=45,
        )

        assert response.status_code == 200, response.text
        assert elapsed < 10.0, f"GET /news took {elapsed:.2f}s; expected < 10.0s"
