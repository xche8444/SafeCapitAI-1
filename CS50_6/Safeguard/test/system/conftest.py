"""Shared fixtures for system-level API tests.

This module centralizes preflight checks and reusable helpers so individual
test files can focus on endpoint behavior.
"""

import os
import socket
import sys
import time
from urllib.parse import urlparse

import pytest
import requests

# Ensure tests can import project modules when run from `Safeguard/`.
SAFEGUARD_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if SAFEGUARD_ROOT not in sys.path:
    sys.path.insert(0, SAFEGUARD_ROOT)

from db.connection import get_connection


BASE_URL = os.getenv("SAFEGUARD_BASE_URL", "http://127.0.0.1:5001")
DEMO_EMAIL = os.getenv("SAFEGUARD_DEMO_EMAIL", "demo@safeguard.local")
DEV_TOKEN_EMAIL = os.getenv("SAFEGUARD_SYSTEM_TEST_EMAIL", "system-test@safeguard.local")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
REQUIRE_REDIS = os.getenv("SAFEGUARD_REQUIRE_REDIS", "").lower() in ("1", "true", "yes")
REQUIRED_TABLES = {
    "app_users",
    "credit_wallets",
    "credit_transactions",
    "market_data",
    "detected_patterns",
}


@pytest.fixture(scope="session")
def base_url() -> str:
    """Base URL for backend API under test."""
    return BASE_URL


@pytest.fixture(scope="session")
def demo_headers() -> dict[str, str]:
    """Header-based demo auth used by most API tests."""
    return {"X-Demo-User-Email": DEMO_EMAIL}


@pytest.fixture(scope="session")
def require_backend(base_url: str):
    """Fail fast when backend API is not reachable."""
    try:
        r = requests.get(f"{base_url}/", timeout=15)
    except Exception as exc:
        pytest.fail(
            f"Backend not reachable at {base_url}: {exc}. "
            "Start backend first: python Safeguard/backend/app.py"
        )
    if r.status_code != 200:
        pytest.fail(
            f"Backend health check failed: GET / returned {r.status_code}. "
            f"Body: {r.text[:200]}"
        )


@pytest.fixture(scope="session")
def require_db_ready():
    """Fail fast when DB connectivity/schema is not ready."""
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        existing = {row[0] for row in cur.fetchall()}
    except Exception as exc:
        pytest.fail(
            f"Database not ready or unreachable: {exc}. "
            "Check DATABASE_URL and run migrations first."
        )
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

    missing = sorted(REQUIRED_TABLES - existing)
    if missing:
        pytest.fail(
            "Database schema incomplete. Missing tables: "
            f"{', '.join(missing)}. Run migration scripts before testing."
        )


@pytest.fixture(scope="session")
def require_queue_ready():
    """Check Redis queue availability for live async detection tests."""
    parsed = urlparse(REDIS_URL)
    host = parsed.hostname or "localhost"
    port = parsed.port or 6379

    try:
        with socket.create_connection((host, port), timeout=3):
            return
    except OSError as exc:
        message = (
            f"Redis queue not reachable at {host}:{port}: {exc}. "
            "Start Redis before running live async detection system tests."
        )
        if REQUIRE_REDIS:
            pytest.fail(message)
        pytest.skip(message)


@pytest.fixture(scope="session")
def auth_headers(base_url: str, require_backend, require_db_ready):
    """Get a dev JWT token and expose Authorization header."""
    r = requests.post(
        f"{base_url}/auth/dev-token",
        json={"email": DEV_TOKEN_EMAIL},
        timeout=30,
    )
    assert r.status_code == 200, f"/auth/dev-token failed: {r.status_code} {r.text}"
    payload = r.json()
    assert "token" in payload
    return {"Authorization": f"Bearer {payload['token']}"}


@pytest.fixture(scope="session")
def poll_until_done(base_url: str):
    """Helper to poll async detection jobs until done/failed/timeout."""

    def _poll(job_id: str, timeout_sec: int = 120, interval_sec: float = 1.0):
        start = time.time()
        last_error = None
        while time.time() - start <= timeout_sec:
            try:
                r = requests.get(f"{base_url}/run-detection/status/{job_id}", timeout=45)
            except requests.RequestException as exc:
                # Under heavy load the status endpoint can temporarily timeout.
                last_error = str(exc)
                time.sleep(interval_sec)
                continue

            if r.status_code >= 500:
                # Retry transient server-side failures until timeout budget is exhausted.
                last_error = f"status={r.status_code} body={r.text[:200]}"
                time.sleep(interval_sec)
                continue

            assert r.status_code == 200, f"Status endpoint failed: {r.status_code} {r.text}"
            data = r.json()
            status = data.get("status")
            if status == "done":
                return data
            if status == "failed":
                pytest.fail(f"Detection job failed: {data.get('error')}")
            time.sleep(interval_sec)
        if last_error:
            pytest.fail(
                f"Detection job timeout after {timeout_sec}s for job_id={job_id}. "
                f"Last transient error: {last_error}"
            )
        pytest.fail(f"Detection job timeout after {timeout_sec}s for job_id={job_id}")

    return _poll
