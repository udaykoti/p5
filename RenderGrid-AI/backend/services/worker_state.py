"""Worker state machine and usage policy enforcement."""

from __future__ import annotations

from backend.config import Settings
from backend.models.enums import WorkerStatus
from backend.models.tables import ResourceMetric, Worker
from backend.services.errors import ConflictError

ALLOWED_WORKER_TRANSITIONS: dict[WorkerStatus, frozenset[WorkerStatus]] = {
    WorkerStatus.OFFLINE: frozenset({WorkerStatus.ONLINE, WorkerStatus.IDLE, WorkerStatus.OFFLINE}),
    WorkerStatus.ONLINE: frozenset({WorkerStatus.ONLINE, WorkerStatus.IDLE, WorkerStatus.BUSY, WorkerStatus.OFFLINE}),
    WorkerStatus.IDLE: frozenset({WorkerStatus.IDLE, WorkerStatus.BUSY, WorkerStatus.ONLINE, WorkerStatus.OFFLINE}),
    WorkerStatus.BUSY: frozenset({WorkerStatus.BUSY, WorkerStatus.IDLE, WorkerStatus.ONLINE, WorkerStatus.OFFLINE}),
}


def validate_worker_transition(current: WorkerStatus, target: WorkerStatus) -> None:
    allowed = ALLOWED_WORKER_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ConflictError(
            f"Invalid worker status transition: '{current.value}' -> '{target.value}'.",
            code="invalid_worker_transition",
        )


def transition_worker_status(worker: Worker, target: WorkerStatus) -> Worker:
    validate_worker_transition(worker.status, target)
    worker.status = target
    return worker


def derive_worker_status(has_active_task: bool) -> WorkerStatus:
    """idle = online with no active task; busy = online with an active task."""
    return WorkerStatus.BUSY if has_active_task else WorkerStatus.IDLE


def check_usage_policy(
    latest_metric: ResourceMetric | None,
    settings: Settings,
) -> tuple[bool, str | None]:
    """Return (allowed, reason) against configured CPU and free RAM thresholds."""
    if latest_metric is None:
        return True, None
    if latest_metric.cpu >= settings.worker_max_cpu_percent:
        return (
            False,
            f"CPU usage {latest_metric.cpu:.1f}% exceeds max {settings.worker_max_cpu_percent:.1f}%.",
        )
    if (
        latest_metric.ram_available_gb is not None
        and latest_metric.ram_available_gb < settings.worker_min_free_ram_gb
    ):
        return (
            False,
            f"Available RAM {latest_metric.ram_available_gb:.2f} GB is below min {settings.worker_min_free_ram_gb:.2f} GB.",
        )
    return True, None
