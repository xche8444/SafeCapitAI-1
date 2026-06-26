"""
pipeline/observability.py — Lightweight Observability Tool
Responsibility: Provide run_id, structured logging, and duration statistics for reuse by scheduler / API.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timezone


_LOGGER_NAME = "safeguard.pipeline"


def get_logger() -> logging.Logger:
    """Get the unified logger (stdout, single handler)."""
    logger = logging.getLogger(_LOGGER_NAME)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def new_run_id(prefix: str = "run") -> str:
    """Generate a short run_id for linking all logs of a single task."""
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def now_ms() -> int:
    """Return a millisecond-level timestamp."""
    return int(time.time() * 1000)


def elapsed_ms(start_ms: int) -> int:
    """Calculate the elapsed milliseconds from start_ms to the current time."""
    return max(0, now_ms() - start_ms)


def log_event(
    event: str,
    run_id: str,
    ticker: str | None = None,
    level: str = "info",
    **fields,
) -> None:
    """
    Output structured JSON logs.
    Example fields: event/run_id/ticker/duration_ms/raw_detected/filtered/saved/error...
    """
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "run_id": run_id,
    }
    if ticker:
        payload["ticker"] = ticker
    payload.update(fields)

    logger = get_logger()
    line = json.dumps(payload, default=str, ensure_ascii=False)
    if level == "error":
        logger.error(line)
    elif level == "warning":
        logger.warning(line)
    else:
        logger.info(line)
