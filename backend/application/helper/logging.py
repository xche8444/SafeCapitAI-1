import json
import logging
import os
from collections import deque
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List


LOG_FILE_PATH = Path(os.getenv("APP_LOG_FILE", "api_logs.log")).resolve()
RECENT_LOG_BUFFER_SIZE = max(100, int(os.getenv("APP_LOG_BUFFER_SIZE", "1200")))
_RECENT_LOGS = deque(maxlen=RECENT_LOG_BUFFER_SIZE)
_RECENT_LOGS_LOCK = Lock()
_LOGGING_CONFIGURED = False


class InMemoryLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            formatted = self.format(record)
        except Exception:
            formatted = record.getMessage()
        with _RECENT_LOGS_LOCK:
            _RECENT_LOGS.append(formatted)


def _configure_root_logger() -> None:
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return

    LOG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    root = logging.getLogger()
    root.setLevel(logging.INFO)

    if not any(isinstance(handler, logging.FileHandler) and Path(getattr(handler, "baseFilename", "")).resolve() == LOG_FILE_PATH for handler in root.handlers):
        file_handler = logging.FileHandler(LOG_FILE_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    if not any(isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler) for handler in root.handlers):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)

    if not any(isinstance(handler, InMemoryLogHandler) for handler in root.handlers):
        memory_handler = InMemoryLogHandler()
        memory_handler.setFormatter(formatter)
        root.addHandler(memory_handler)

    _LOGGING_CONFIGURED = True


def setup_logging():
    """Configure logging for the application and return a module logger."""
    _configure_root_logger()
    return logging.getLogger(__name__)


def get_logger(name: str):
    """Get a logger instance for a specific module."""
    _configure_root_logger()
    return logging.getLogger(name)


def get_log_file_path() -> str:
    _configure_root_logger()
    return str(LOG_FILE_PATH)


def get_recent_logs(limit: int = 200) -> List[str]:
    _configure_root_logger()
    safe_limit = max(1, min(int(limit or 1), RECENT_LOG_BUFFER_SIZE))
    with _RECENT_LOGS_LOCK:
        return list(_RECENT_LOGS)[-safe_limit:]


def log_request(logger: logging.Logger, endpoint: str, params: Dict[str, Any]):
    """Log API request parameters."""
    logger.info(f"REQUEST - {endpoint}")
    logger.info(f"Parameters: {json.dumps(params, indent=2, default=str)}")


def log_response(logger: logging.Logger, endpoint: str, response: Any, success: bool = True):
    """Log API response."""
    status = "SUCCESS" if success else "ERROR"
    logger.info(f"RESPONSE - {endpoint} - {status}")

    if isinstance(response, dict):
        summary = {
            "success": response.get("success", success),
            "data_size": len(str(response)),
        }
        if "count" in response:
            summary["count"] = response["count"]
        if "symbols" in response:
            summary["symbols"] = response["symbols"]
        if "error" in response:
            summary["error"] = response["error"]
        logger.info(f"Response Summary: {json.dumps(summary, indent=2)}")
    else:
        logger.info(f"Response Type: {type(response).__name__}")


def log_error(logger: logging.Logger, endpoint: str, error: Exception):
    """Log API error."""
    logger.error(f"ERROR - {endpoint}")
    logger.error(f"Error Type: {type(error).__name__}")
    logger.error(f"Error Message: {str(error)}")
    logger.exception("Full traceback:")
