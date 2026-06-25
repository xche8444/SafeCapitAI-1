"""System tests for billing status and demo credit mutation behavior."""

import pytest
import requests


@pytest.mark.system
class TestBilling:
    """Validate billing endpoints used by analysis quota/credits flow."""

    def test_billing_status_available(self, base_url, demo_headers, require_backend, require_db_ready):
        """Billing status should expose core account/usage fields."""
        r = requests.get(f"{base_url}/billing/status", headers=demo_headers, timeout=30)
        assert r.status_code == 200, r.text
        payload = r.json()

        assert "user" in payload
        assert "plan" in payload
        assert "credits" in payload
        assert "free_usage" in payload

    def test_add_demo_credits(self, base_url, demo_headers, require_backend, require_db_ready):
        """Adding demo credits should increase visible credit balance."""
        before = requests.get(f"{base_url}/billing/status", headers=demo_headers, timeout=30)
        assert before.status_code == 200
        before_credits = int(before.json().get("credits", 0))

        add = requests.post(
            f"{base_url}/billing/demo/add-credits",
            json={"amount": 3},
            headers=demo_headers,
            timeout=30,
        )
        assert add.status_code == 200, add.text

        after = requests.get(f"{base_url}/billing/status", headers=demo_headers, timeout=30)
        assert after.status_code == 200
        after_credits = int(after.json().get("credits", 0))

        assert after_credits >= before_credits + 3
