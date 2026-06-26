"""System tests for additional auth, billing, and social/news endpoints."""

import pytest
import requests


@pytest.mark.system
class TestAuthSupplement:
    """Cover auth endpoints that validate issued tokens and protected identity lookup."""

    def test_auth_me_uses_local_fallback_when_anonymous(self, base_url, require_backend):
        """Identity endpoint should resolve to a local fallback user when demo auth is enabled."""
        response = requests.get(f"{base_url}/auth/me", timeout=30)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert "user" in payload
        assert payload["user"].get("email")
        assert payload["user"].get("auth_provider") in ["demo", "dev", "password"]

    def test_auth_me_rejects_invalid_bearer_token(self, base_url, require_backend):
        """Identity endpoint should reject malformed bearer tokens."""
        response = requests.get(
            f"{base_url}/auth/me",
            headers={"Authorization": "Bearer not-a-real-token"},
            timeout=30,
        )
        assert response.status_code == 401, response.text

    def test_auth_me_with_valid_token(self, base_url, auth_headers, require_backend, require_db_ready):
        """Protected identity endpoint should return current user for valid token."""
        response = requests.get(f"{base_url}/auth/me", headers=auth_headers, timeout=30)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert "user" in payload
        assert "email" in payload["user"]

    def test_verify_token_with_valid_token(self, base_url, auth_headers, require_backend, require_db_ready):
        """Token verification endpoint should decode a valid token into claims."""
        bearer = auth_headers["Authorization"]
        token = bearer.replace("Bearer ", "", 1)
        response = requests.post(
            f"{base_url}/auth/verify-token",
            json={"token": token},
            timeout=30,
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert "claims" in payload

    def test_verify_token_rejects_missing_token(self, base_url, require_backend):
        """Token verification endpoint should reject empty payloads."""
        response = requests.post(f"{base_url}/auth/verify-token", json={}, timeout=30)
        assert response.status_code == 400, response.text

    def test_verify_token_rejects_invalid_token(self, base_url, require_backend):
        """Token verification endpoint should reject malformed tokens."""
        response = requests.post(
            f"{base_url}/auth/verify-token",
            json={"token": "not-a-real-token"},
            timeout=30,
        )
        assert response.status_code == 401, response.text


@pytest.mark.system
class TestBillingSupplement:
    """Cover billing mutation and validation endpoints beyond status/add-credits happy path."""

    def test_set_plan_demo_switches_plan(self, base_url, demo_headers, require_backend, require_db_ready):
        """Demo plan endpoint should accept valid plan transitions."""
        response = requests.post(
            f"{base_url}/billing/demo/set-plan",
            json={"plan": "pro"},
            headers=demo_headers,
            timeout=30,
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload.get("ok") is True
        assert payload.get("billing", {}).get("plan") == "pro"

        reset = requests.post(
            f"{base_url}/billing/demo/set-plan",
            json={"plan": "free"},
            headers=demo_headers,
            timeout=30,
        )
        assert reset.status_code == 200, reset.text
        assert reset.json().get("billing", {}).get("plan") == "free"

    def test_set_plan_demo_rejects_invalid_plan(self, base_url, demo_headers, require_backend, require_db_ready):
        """Demo plan endpoint should reject unsupported plan names."""
        response = requests.post(
            f"{base_url}/billing/demo/set-plan",
            json={"plan": "enterprise"},
            headers=demo_headers,
            timeout=30,
        )
        assert response.status_code in [400, 422], response.text
        payload = response.json()
        assert "error" in payload

    def test_add_demo_credits_rejects_invalid_amount(self, base_url, demo_headers, require_backend, require_db_ready):
        """Credit grant endpoint should validate amount bounds."""
        response = requests.post(
            f"{base_url}/billing/demo/add-credits",
            json={"amount": 0},
            headers=demo_headers,
            timeout=30,
        )
        assert response.status_code == 400, response.text
        payload = response.json()
        assert "error" in payload


@pytest.mark.system
class TestSocialSupplement:
    """Validate news/social endpoints return safe response shapes under varying environment states."""

    def test_news_endpoint_returns_safe_shape(self, base_url, require_backend):
        """News endpoint should return either cached article payload or empty fallback safely."""
        response = requests.get(
            f"{base_url}/news",
            params={"symbol": "AAPL", "lang": "en"},
            timeout=45,
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert isinstance(payload, dict)
        assert "articles" in payload
        assert "score" in payload
        assert isinstance(payload["articles"], list)

    def test_x_posts_endpoint_returns_safe_shape(self, base_url, require_backend):
        """X posts endpoint should return a non-crashing fallback regardless of DB state."""
        response = requests.get(
            f"{base_url}/x_posts",
            params={"symbol": "AAPL", "lang": "en"},
            timeout=45,
        )
        assert response.status_code == 200, response.text
        payload = response.json()

        # Current implementation returns either [] when news DB is disabled,
        # or {posts: [...], score: ...} when DB-backed social data is available.
        assert isinstance(payload, (list, dict))
        if isinstance(payload, dict):
            assert "posts" in payload
            assert "score" in payload
            assert isinstance(payload["posts"], list)

    def test_reddit_endpoint_returns_list(self, base_url, require_backend):
        """Reddit proxy should fail safely to an empty list instead of crashing."""
        response = requests.get(
            f"{base_url}/reddit",
            params={"symbol": "AAPL", "lang": "en"},
            timeout=45,
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert isinstance(payload, list)