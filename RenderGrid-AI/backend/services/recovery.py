"""Transactional, idempotent task and master-restart recovery services (Phase 8).

Single-master limitation:
    This system uses one FastAPI master with SQLite and Redis. Master restart
    recovery rebuilds queue state from SQLite on startup, but automatic master
    high availability / active-active failover is NOT implemented.
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.models.enums import JobStatus, TaskStatus, WorkerStatus
from backend.models.tables import MLPrediction, RenderJob, RenderTask, TaskAttempt, Worker
from backend.services.queue_service import (
    enqueue_task_ids_unique,
    replace_queue_task_ids,
)
from backend.services.status_service import transition_task_status
from backend.services.worker_state import transition_worker_status

logger = logging.getLogger("rendergrid.recovery")


def master_utcnow() -> datetime:
    """Single clock source (master UTC) to avoid clock skew between machines."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def compute_task_timeout_seconds(
    predicted_time_seconds: float | None,
    min_timeout_seconds: int = 60,
    multiplier: float = 3.0,
) -> float:
    """Scale per-task timeout from predicted render time with a safe configurable floor."""
    floor = max(1.0, float(min_timeout_seconds))
    mult = max(1.0, float(multiplier))
    if predicted_time_seconds is None or predicted_time_seconds <= 0:
        return floor
    return round(max(floor, float(predicted_time_seconds) * mult), 2)


def _close_open_attempts(
    db: Session,
    task_id: int,
    reason: str,
    now: datetime,
    worker_id: int | None = None,
) -> int:
    """Close any open TASK_ATTEMPTS rows for a task as failed with the given reason."""
    stmt = select(TaskAttempt).where(
        TaskAttempt.task_id == task_id,
        TaskAttempt.finished_at.is_(None),
    )
    if worker_id is not None:
        stmt = stmt.where(TaskAttempt.worker_id == worker_id)
    attempts = list(db.scalars(stmt).all())
    for attempt in attempts:
        attempt.status = "failed"
        attempt.error = reason
        attempt.finished_at = now
        if attempt.started_at is not None:
            started = ensure_utc(attempt.started_at)
            if started is not None:
                attempt.duration = round(max(0.0, (now - started).total_seconds()), 4)
    return len(attempts)


def _append_job_warning(job: RenderJob | None, message: str) -> None:
    if job is None:
        return
    if not job.warning_message:
        job.warning_message = message
    elif message not in job.warning_message:
        job.warning_message = f"{job.warning_message}; {message}"


def requeue_or_fail_task(
    db: Session,
    task: RenderTask,
    reason: str,
    max_retries: int,
    detected_at: datetime | None = None,
    failed_worker_id: int | None = None,
    close_attempts: bool = True,
) -> str:
    """Apply retry policy atomically inside the caller's DB transaction.

    Returns one of: 'requeued', 'failed_permanently', 'skipped_terminal'.
    Never touches COMPLETED or CANCELLED tasks.
    """
    if task.status in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}:
        return "skipped_terminal"

    now = ensure_utc(detected_at) or master_utcnow()
    if close_attempts:
        _close_open_attempts(db, task.task_id, reason=reason, now=now)

    prev_worker = failed_worker_id if failed_worker_id is not None else task.worker_id
    task.retry_count = int(task.retry_count or 0) + 1
    task.error_message = reason
    task.detected_at = now
    task.worker_id = None
    if prev_worker is not None:
        task.last_failed_worker_id = int(prev_worker)

    if task.retry_count <= max_retries:
        if task.status != TaskStatus.PENDING:
            transition_task_status(task, TaskStatus.PENDING)
        return "requeued"

    if task.status != TaskStatus.FAILED:
        transition_task_status(task, TaskStatus.FAILED)
    job = task.job or db.scalar(select(RenderJob).where(RenderJob.job_id == task.job_id))
    _append_job_warning(
        job,
        f"Frame {task.frame_number} (task {task.task_id}) failed permanently after "
        f"{max_retries} retries ({task.retry_count} total attempts): {reason}",
    )
    logger.warning(
        "Task permanently failed: task=%d job=%d frame=%d attempts=%d retries_allowed=%d reason=%s",
        task.task_id,
        task.job_id,
        task.frame_number,
        task.retry_count,
        max_retries,
        reason,
    )
    return "failed_permanently"


def _safe_enqueue_unique(task_ids: list[int], redis_client=None) -> int:
    if not task_ids:
        return 0
    try:
        return enqueue_task_ids_unique(task_ids, redis_client=redis_client)
    except Exception as exc:
        logger.warning("Could not enqueue recovered tasks to Redis (%s); DB remains source of truth.", exc)
        return 0


def recover_offline_worker_tasks(
    db: Session,
    worker_id: int,
    detected_at: datetime | None = None,
    max_retries: int = 3,
    redis_client=None,
) -> dict[str, int]:
    """Transactionally recover all RUNNING tasks owned by an offline worker.

    Idempotent: calling this twice for the same offline worker finds zero remaining
    RUNNING tasks and does not duplicate entries in Redis.
    """
    now = ensure_utc(detected_at) or master_utcnow()
    running_tasks = list(
        db.scalars(
            select(RenderTask)
            .options(joinedload(RenderTask.job))
            .where(
                RenderTask.worker_id == worker_id,
                RenderTask.status == TaskStatus.RUNNING,
            )
            .order_by(RenderTask.task_id.asc())
        ).all()
    )
    if not running_tasks:
        return {"requeued": 0, "failed_permanently": 0, "enqueued_unique": 0}

    requeued_ids: list[int] = []
    failed_count = 0
    for task in running_tasks:
        outcome = requeue_or_fail_task(
            db=db,
            task=task,
            reason="worker_timeout",
            max_retries=max_retries,
            detected_at=now,
            failed_worker_id=worker_id,
        )
        if outcome == "requeued":
            requeued_ids.append(task.task_id)
        elif outcome == "failed_permanently":
            failed_count += 1

    db.commit()
    enqueued = _safe_enqueue_unique(requeued_ids, redis_client=redis_client)
    logger.info(
        "Recovered offline worker=%d detected_at=%s requeued=%d failed=%d enqueued_unique=%d",
        worker_id,
        now.isoformat(),
        len(requeued_ids),
        failed_count,
        enqueued,
    )
    return {
        "requeued": len(requeued_ids),
        "failed_permanently": failed_count,
        "enqueued_unique": enqueued,
    }


def get_latest_predicted_time(db: Session, task_id: int, worker_id: int | None) -> float | None:
    stmt = select(MLPrediction.predicted_time).where(MLPrediction.task_id == task_id)
    if worker_id is not None:
        stmt = stmt.where(MLPrediction.worker_id == worker_id)
    val = db.scalar(stmt.order_by(MLPrediction.prediction_id.desc()).limit(1))
    return float(val) if val is not None else None


def rebuild_queue_on_startup(
    db: Session,
    worker_timeout_seconds: int = 20,
    max_retries: int = 3,
    redis_client=None,
) -> dict[str, int]:
    """Rebuild Redis queue from SQLite after a master restart without duplicates.

    - Any RUNNING task whose worker is OFFLINE or stale (no heartbeat within
      worker_timeout_seconds) is reset to PENDING (or FAILED if over MAX_RETRIES).
    - All PENDING tasks belonging to RUNNING jobs are pushed into a clean Redis queue.
    """
    now = master_utcnow()
    running_tasks = list(
        db.scalars(
            select(RenderTask)
            .options(joinedload(RenderTask.job), joinedload(RenderTask.worker))
            .where(RenderTask.status == TaskStatus.RUNNING)
            .order_by(RenderTask.task_id.asc())
        ).all()
    )

    reset_stale = 0
    failed_stale = 0
    marked_offline_workers: set[int] = set()

    for task in running_tasks:
        worker: Worker | None = task.worker
        is_stale = worker is None or worker.status == WorkerStatus.OFFLINE
        if not is_stale and worker is not None:
            last_seen = ensure_utc(worker.last_seen)
            if last_seen is None or (now - last_seen).total_seconds() > worker_timeout_seconds:
                is_stale = True

        if not is_stale:
            continue

        if worker is not None and worker.worker_id not in marked_offline_workers:
            if worker.status != WorkerStatus.OFFLINE:
                transition_worker_status(worker, WorkerStatus.OFFLINE)
            worker.needs_reregister = 1
            marked_offline_workers.add(worker.worker_id)

        outcome = requeue_or_fail_task(
            db=db,
            task=task,
            reason="master_restart_stale_worker",
            max_retries=max_retries,
            detected_at=now,
            failed_worker_id=task.worker_id,
        )
        if outcome == "requeued":
            reset_stale += 1
        elif outcome == "failed_permanently":
            failed_stale += 1

    # Flush status transitions so autoflush=False sessions include reset tasks below.
    db.flush()

    pending_rows = list(
        db.scalars(
            select(RenderTask)
            .join(RenderJob, RenderTask.job_id == RenderJob.job_id)
            .where(
                RenderJob.status == JobStatus.RUNNING,
                RenderTask.status == TaskStatus.PENDING,
            )
            .order_by(RenderTask.job_id.asc(), RenderTask.frame_number.asc())
        ).all()
    )
    pending_ids = [t.task_id for t in pending_rows]
    recovered_jobs = len({t.job_id for t in pending_rows})

    db.commit()

    enqueued = 0
    try:
        enqueued = replace_queue_task_ids(pending_ids, redis_client=redis_client)
    except Exception as exc:
        logger.warning(
            "Startup Redis queue rebuild skipped (%s); DB remains source of truth.",
            exc,
        )

    logger.info(
        "Startup recovery complete: recovered_jobs=%d recovered_tasks=%d "
        "reset_stale_tasks=%d failed_stale_tasks=%d enqueued_unique=%d",
        recovered_jobs,
        len(pending_ids),
        reset_stale,
        failed_stale,
        enqueued,
    )
    return {
        "recovered_jobs": recovered_jobs,
        "recovered_tasks": len(pending_ids),
        "reset_stale_tasks": reset_stale,
        "failed_stale_tasks": failed_stale,
        "enqueued_unique": enqueued,
    }
