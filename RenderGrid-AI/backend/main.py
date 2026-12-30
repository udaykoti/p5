"""FastAPI entry point for RenderGrid AI (Phase 8: fault tolerance & video generation).

Single-master limitation: master high availability / active-active failover is NOT
implemented. On startup, the master rebuilds Redis queue state from SQLite.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import admin, auth, jobs, ml, projects, research, tasks, workers
from backend.config import get_settings
from backend.database.session import get_session_factory
from backend.logging_config import setup_logging
from backend.schemas.common import ErrorResponse, HealthResponse
from backend.services.errors import register_exception_handlers
from backend.services.heartbeat import heartbeat_monitor_loop
from backend.services.recovery import rebuild_queue_on_startup
from machine_learning.predict import init_predictor

logger = setup_logging("rendergrid.master")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    init_predictor(
        model_path=settings.ml_model_path,
        min_prediction_seconds=settings.ml_min_prediction_seconds,
    )

    # Rebuild Redis queue from SQLite and reset tasks on stale/offline workers.
    try:
        with get_session_factory()() as db:
            rebuild_queue_on_startup(
                db=db,
                worker_timeout_seconds=settings.worker_timeout,
                max_retries=settings.max_retries,
            )
    except Exception as exc:
        logger.warning("Startup queue recovery skipped (DB may not be migrated yet): %s", exc)

    stop_event = asyncio.Event()
    monitor_task = asyncio.create_task(
        heartbeat_monitor_loop(
            stop_event=stop_event,
            check_interval_seconds=settings.heartbeat_check_interval,
            worker_timeout_seconds=settings.worker_timeout,
            min_task_timeout_seconds=settings.task_timeout_min_seconds,
            task_timeout_multiplier=settings.task_timeout_multiplier,
            max_retries=settings.max_retries,
        )
    )
    logger.info(
        "RenderGrid AI Master starting on %s:%s (Phase 10)",
        settings.master_host,
        settings.master_port,
    )
    try:
        yield
    finally:
        stop_event.set()
        try:
            await asyncio.wait_for(monitor_task, timeout=5)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            monitor_task.cancel()
        logger.info("RenderGrid AI Master shutting down")


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title="RenderGrid AI Master API",
        description=(
            "Phase 10 backend API: auth & profile management, uploads, jobs, distributed workers, "
            "detailed telemetry, baseline & ML-assisted (ml_ect) schedulers, fault tolerance, recovery, "
            "frame validation/previews, verified FFmpeg video assembly, owner-only downloads, "
            "admin health/logs/config/storage, and real dataset/experiment observability."
        ),
        version="1.0.0",
        lifespan=lifespan,
        responses={
            400: {"model": ErrorResponse},
            401: {"model": ErrorResponse},
            403: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
            500: {"model": ErrorResponse},
        },
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Worker-Token"],
    )

    register_exception_handlers(application)

    @application.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check() -> HealthResponse:
        logger.info("Health check requested")
        return HealthResponse(
            status="ok",
            service="rendergrid-master",
            phase="10",
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    application.include_router(auth.router)
    application.include_router(projects.router)
    application.include_router(jobs.router)
    application.include_router(workers.router)
    application.include_router(tasks.router)
    application.include_router(ml.router)
    application.include_router(admin.router)
    application.include_router(research.router)

    return application


app = create_app()
