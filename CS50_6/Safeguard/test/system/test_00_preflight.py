"""Preflight checks that must pass before deeper system tests run."""

import pytest
import requests


@pytest.mark.system
class TestPreflight:
    """Validate baseline service and DB readiness."""

    def test_health_endpoint(self, base_url, require_backend):
        """Backend root should be reachable and return service marker text."""
        r = requests.get(f"{base_url}/", timeout=15)
        assert r.status_code == 200
        assert "HOME OK" in r.text

    def test_database_schema_ready(self, require_db_ready):
        # `require_db_ready` performs all DB checks and fails with explicit details.
        assert True
