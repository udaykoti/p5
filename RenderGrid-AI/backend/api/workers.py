"""Master routes for worker registration, heartbeat ingestion, listings, and metric history."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.api.deps import get_current_user, require_admin, require_worker_token
from backend.config import get_settings
from backend.database.session import get_db
from backend.models.tables import User
from backend.schemas.worker import (
    LatestMetricResponse,
    MetricsCleanupResponse,
    WorkerHeartbeatRequest,
    WorkerHeartbeatResponse,
    WorkerMetricsHistoryResponse,
    WorkerRegisterRequest,
    WorkerResponse,
)
from backend.services.metrics_service import cleanup_old_metrics, get_worker_metrics_history
from backend.services.worker_service import (
    list_workers_with_metrics,
    record_heartbeat,
    register_worker,
)

router = APIRouter(prefix="/workers", tags=["Workers"])


@router.post(
    "/register",
    response_model=WorkerResponse,
    status_code=status.HTTP_200_OK,
    summary="Register or re-register a LAN worker node with hardware benchmarks",
)
def register(
    payload: WorkerRegisterRequest,
    _: str = Depends(require_worker_token),
    db: Session = Depends(get_db),
) -> WorkerResponse:
    worker = register_worker(db, payload)
    return WorkerResponse.model_validate(worker)


@router.post(
    "/heartbeat",
    response_model=WorkerHeartbeatResponse,
    status_code=status.HTTP_200_OK,
    summary="Record a worker heartbeat and return any reregister or cancel directives",
)
def heartbeat(
    payload: WorkerHeartbeatRequest,
    _: str = Depends(require_worker_token),
    db: Session = Depends(get_db),
) -> WorkerHeartbeatResponse:
    worker, signals = record_heartbeat(db, payload)
    base = WorkerResponse.model_validate(worker)
    return WorkerHeartbeatResponse(
        **base.model_dump(),
        reregister_required=bool(signals["reregister_required"]),
        cancel_job_ids=list(signals["cancel_job_ids"]),
        cancel_task_ids=list(signals["cancel_task_ids"]),
    )


@router.get(
    "",
    response_model=list[WorkerResponse],
    summary="List registered workers with status and latest resource metrics",
)
def list_workers(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkerResponse]:
    return list_workers_with_metrics(db)


@router.get(
    "/{worker_id}/metrics",
    response_model=WorkerMetricsHistoryResponse,
    summary="Return the latest and recent historical resource metrics for a worker",
)
def get_worker_metrics(
    worker_id: int,
    limit: int = Query(default=120, ge=1, le=1000),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkerMetricsHistoryResponse:
    retention = get_settings().metrics_retention_hours
    data = get_worker_metrics_history(db, worker_id=worker_id, limit=limit, retention_hours=retention)
    return WorkerMetricsHistoryResponse(
        worker_id=data["worker_id"],
        hostname=data["hostname"],
        status=data["status"],
        retention_hours=data["retention_hours"],
        latest=LatestMetricResponse.model_validate(data["latest"]) if data["latest"] else None,
        history=[LatestMetricResponse.model_validate(row) for row in data["history"]],
    )


@router.post(
    "/metrics/cleanup",
    response_model=MetricsCleanupResponse,
    summary="Delete RESOURCE_METRICS rows older than the configured retention window",
)
def run_metrics_cleanup(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MetricsCleanupResponse:
    retention = get_settings().metrics_retention_hours
    deleted = cleanup_old_metrics(db, retention_hours=retention)
    return MetricsCleanupResponse(deleted_rows=deleted, retention_hours=retention)
