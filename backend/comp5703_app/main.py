import asyncio
import contextlib
import logging
import os
import time

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from comp5703_app.api.routes import router as api_router
from comp5703_app.m5.api import router as m5_router
from comp5703_app.db.session import init_db
from comp5703_app.m5.report_generation.ai_enrichment_store import sync_ai_enrichment_caches
from comp5703_app.m5.report_generation.enrichment_cache import DEFAULT_CACHE_DIR as AI_ENRICHMENT_CACHE_DIR
from comp5703_app.services.dashboard_service import get_dashboard_initial, get_filters, get_kpis, list_markets

logger = logging.getLogger(__name__)


def _env_flag(name: str, *, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _is_development_environment() -> bool:
    return os.getenv("APP_ENV", "development").strip().lower() in {"development", "dev", "local", "test"}


def _docs_enabled() -> bool:
    return _env_flag("ENABLE_API_DOCS", default=_is_development_environment())


def _startup_status_detail_enabled() -> bool:
    return _env_flag("EXPOSE_STARTUP_STATUS_DETAIL", default=_is_development_environment())


app = FastAPI(
    title="Safeguard AI API",
    version="0.1.0",
    description="Read-only FastAPI skeleton for balance-sheet fragility delivery.",
    docs_url="/docs" if _docs_enabled() else None,
    openapi_url="/openapi.json" if _docs_enabled() else None,
    redoc_url="/redoc" if _docs_enabled() else None,
)

app.include_router(api_router, prefix="/api")
app.include_router(m5_router, prefix="/api")
init_db()

_warmup_task: asyncio.Task[None] | None = None

_WARMUP_STEP_LABELS = [
    "Market index",
    "Filter metadata",
    "KPI summary",
    "Initial dashboard payload",
]
_startup_status: dict[str, object] = {
    "state": "booting",
    "totalSteps": len(_WARMUP_STEP_LABELS),
    "completedSteps": 0,
    "progress": 0,
    "currentStep": "Preparing startup warmup",
    "message": "Starting backend services...",
    "ready": False,
    "startedAt": None,
    "finishedAt": None,
}


def _set_startup_status(**kwargs: object) -> None:
    _startup_status.update(kwargs)


def _sync_ai_enrichment_cache_copies() -> None:
    stats = sync_ai_enrichment_caches(AI_ENRICHMENT_CACHE_DIR)
    logger.info(
        "AI enrichment cache sync complete: local_to_db=%s db_to_local=%s unchanged=%s skipped=%s",
        stats.local_to_db,
        stats.db_to_local,
        stats.unchanged,
        stats.skipped,
    )


async def _run_warmup() -> None:
    _set_startup_status(
        state="warming",
        completedSteps=0,
        progress=0,
        currentStep="Launching warmup tasks",
        message="Backend is warming caches for faster first load...",
        ready=False,
        startedAt=time.time(),
        finishedAt=None,
    )

    step_functions = [
        ("Market index", lambda: list_markets()),
        ("Filter metadata", lambda: get_filters()),
        (
            "KPI summary",
            lambda: get_kpis(
                year=2026,
                search="",
                sector="All Industries",
                asset="All Sizes",
                fragility_min=0,
                confidence_min=0,
                risk_level="All Risk Levels",
                country_id=None,
            ),
        ),
        ("Initial dashboard payload", lambda: get_dashboard_initial(year=2026)),
    ]

    max_concurrent_warmup = 2
    semaphore = asyncio.Semaphore(max_concurrent_warmup)

    async def _run_step(step_name: str, step_fn):
        async with semaphore:
            try:
                await asyncio.to_thread(step_fn)
                return step_name, None
            except Exception as exc:  # pragma: no cover - defensive startup path
                return step_name, exc

    tasks = [asyncio.create_task(_run_step(step_name, step_fn)) for step_name, step_fn in step_functions]
    failures: list[str] = []
    completed = 0

    try:
        for completed_task in asyncio.as_completed(tasks):
            step_name, exc = await completed_task
            completed += 1
            progress = int(round((completed / len(step_functions)) * 100))
            if exc is not None:
                failures.append(step_name)
                _set_startup_status(
                    completedSteps=completed,
                    progress=progress,
                    currentStep=step_name,
                    message=f"Warmup step failed: {step_name}. Service is still available.",
                )
            else:
                _set_startup_status(
                    completedSteps=completed,
                    progress=progress,
                    currentStep=step_name,
                    message=f"Completed: {step_name}",
                )
    finally:
        final_state = "ready" if not failures else "degraded"
        final_message = "Backend is ready." if not failures else "Backend is ready with partial warmup."
        _set_startup_status(
            state=final_state,
            completedSteps=len(step_functions),
            progress=100,
            currentStep="Warmup complete",
            message=final_message,
            ready=True,
            finishedAt=time.time(),
        )


@app.on_event("startup")
async def warm_dashboard_cache() -> None:
    """Start warmup in background so API can accept requests immediately."""
    global _warmup_task
    try:
        await asyncio.to_thread(_sync_ai_enrichment_cache_copies)
    except Exception:  # pragma: no cover - defensive startup path
        logger.exception("AI enrichment cache startup sync failed.")
    _warmup_task = asyncio.create_task(_run_warmup())


@app.on_event("shutdown")
async def cancel_warmup_cache_task() -> None:
    global _warmup_task
    if _warmup_task is None:
        return
    _warmup_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await _warmup_task


@app.get("/api/startup-status")
def startup_status() -> dict[str, object]:
    if not _startup_status_detail_enabled():
        return {
            "data": {
                "state": _startup_status["state"],
                "ready": _startup_status["ready"],
            }
        }
    return {"data": dict(_startup_status)}


@app.get("/")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 404:
        code = "NOT_FOUND"
    elif exc.status_code == 422:
        code = "VALIDATION_ERROR"
    else:
        code = "HTTP_ERROR"
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": str(exc.detail)}},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    first_error = exc.errors()[0] if exc.errors() else {}
    message = first_error.get("msg", "Request validation failed.")
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": message}},
    )
