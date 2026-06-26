"""System tests for authentication flows and market-data endpoints."""

import time

import pytest
import requests


@pytest.mark.system
class TestAuthAndMarket:
    """Cover auth entry points and basic market/detection input validation."""

    def test_dev_token_login(self, base_url, require_backend, require_db_ready):
        """Dev-token endpoint should issue a token and user payload."""
        r = requests.post(
            f"{base_url}/auth/dev-token",
            json={"email": f"dev-{int(time.time())}@safeguard.local"},
            timeout=30,
        )
        assert r.status_code == 200
        payload = r.json()
        assert "token" in payload
        assert "user" in payload

    def test_jwt_registration_and_login(self, base_url, require_backend, require_db_ready):
        """Register/login flow should return JWT tokens for a fresh user."""
        email = f"test-{int(time.time())}@safeguard.local"
        password = "testpass123"

        register = requests.post(
            f"{base_url}/auth/register",
            json={"email": email, "password": password},
            timeout=30,
        )
        assert register.status_code == 200, register.text
        register_payload = register.json()
        assert "token" in register_payload

        login = requests.post(
            f"{base_url}/auth/login",
            json={"email": email, "password": password},
            timeout=30,
        )
        assert login.status_code == 200, login.text
        login_payload = login.json()
        # Token can be regenerated; assert presence instead of strict equality.
        assert "token" in login_payload

    def test_kline_fetch_valid_symbol(self, base_url, demo_headers, require_backend):
        """K-line endpoint should return an array with OHLCV keys."""
        r = requests.get(
            f"{base_url}/kline",
            params={"symbol": "AAPL", "interval": "1h"},
            headers=demo_headers,
            timeout=45,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            first = data[0]
            for key in ["date", "time", "open", "high", "low", "close", "volume"]:
                assert key in first

    def test_invalid_symbol_detection_rejected(self, base_url, demo_headers, require_backend):
        """Detection endpoint should reject malformed symbols with 400."""
        r = requests.post(
            f"{base_url}/run-detection",
            json={"symbol": "INVALID!@#"},
            headers=demo_headers,
            timeout=30,
        )
        assert r.status_code == 400
        payload = r.json()
        assert "error" in payload

    def test_invalid_detection_interval_rejected(self, base_url, demo_headers, require_backend):
        """Detection endpoint should reject unsupported intervals before queueing work."""
        r = requests.post(
            f"{base_url}/run-detection",
            json={"symbol": "AAPL", "interval": "5m"},
            headers=demo_headers,
            timeout=30,
        )

        assert r.status_code == 400, r.text
        payload = r.json()
        assert "interval" in payload.get("error", "").lower()
