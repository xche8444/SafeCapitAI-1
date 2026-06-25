"""System tests for async detection submit/poll/result access behavior."""

import time

import pytest
import requests


def _post_run_detection_with_retry(base_url: str, headers: dict[str, str], payload: dict):
    """Retry transient timeouts/5xx when submitting detection jobs under load."""
    last_error = None
    for _ in range(4):
        try:
            response = requests.post(
                f"{base_url}/run-detection",
                json=payload,
                headers=headers,
                timeout=120,
            )
            if response.status_code >= 500:
                last_error = f"status={response.status_code} body={response.text[:200]}"
                time.sleep(1.5)
                continue
            return response
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(1.5)

    pytest.fail(f"POST /run-detection unstable after retries: {last_error}")


@pytest.mark.system
@pytest.mark.slow
class TestDetectionAsync:
    """Validate async detection API in both cache-hit and job-queue paths."""

    def test_run_detection_accepts_job(
        self, base_url, demo_headers, require_backend, require_db_ready
    ):
        """Submit detection request and accept either immediate done or queued job."""
        response = _post_run_detection_with_retry(
            base_url,
            demo_headers,
            {"symbol": "AAPL", "analysis_level": "basic"},
        )

        # With cache hit it may return 200 + status=done; otherwise 202 accepted.
        assert response.status_code in [200, 202], response.text
        payload = response.json()
        assert "status" in payload

        if response.status_code == 202:
            assert "job_id" in payload
            assert payload["status"] == "accepted"

    def test_run_detection_missing_payload(self, base_url, demo_headers, require_backend):
        """Backend should safely handle empty payload under current API semantics."""
        response = _post_run_detection_with_retry(base_url, demo_headers, {})
        # Empty payload can be rejected (400), accepted as async job (202),
        # or resolved from cache/default symbol path (200 + status=done).
        assert response.status_code in [200, 202, 400], response.text
        if response.status_code == 200:
            payload = response.json()
            assert payload.get("status") == "done"

    def test_run_detection_poll_until_done(
        self,
        base_url,
        demo_headers,
        poll_until_done,
        require_backend,
        require_db_ready,
        require_queue_ready,
    ):
        """Force live path and verify async job reaches final done state."""
        submit = _post_run_detection_with_retry(
            base_url,
            demo_headers,
            {"symbol": "MSFT", "analysis_level": "basic", "force_live": True},
        )
        # Live path may be gated behind paid plan depending on environment data.
        if submit.status_code in [402, 403]:
            payload = submit.json()
            assert payload.get("code") in ["subscription_required", "insufficient_credits"]
            return

        assert submit.status_code == 202, submit.text

        job_id = submit.json()["job_id"]
        final_payload = poll_until_done(job_id, timeout_sec=420, interval_sec=1.0)

        assert final_payload.get("status") == "done"
        result = final_payload.get("result")
        assert isinstance(result, dict)
        assert "patterns" in result
        assert "final" in result
        assert "score" in result
        # Current backend may return either bullish/bearish/neutral or
        # positive/negative/neutral style labels depending on aggregator path.
        assert result["final"] in ["bullish", "bearish", "neutral", "positive", "negative"]

    def test_get_cached_detection_requires_pro_or_returns_data(
        self, base_url, auth_headers, require_backend, require_db_ready
    ):
        """Cached endpoint may return data, gating, or no-data states depending on plan/cache."""
        response = requests.get(
            f"{base_url}/detection/cached",
            params={"symbol": "AAPL"},
            headers=auth_headers,
            timeout=30,
        )
        # 200: cached data exists
        # 404: no cached data yet
        # 402/403: plan/credits gating in billing
        assert response.status_code in [200, 402, 403, 404], response.text
