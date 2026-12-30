"""Metrics retention cleanup, worker history queries, and job experiment summaries."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.models.tables import RenderJob, RenderTask, ResourceMetric, TaskAttempt, Worker
from backend.services.errors import NotFoundError


def cleanup_old_metrics(db: Session, retention_hours: int) -> int:
    """Delete ResourceMetric rows older than retention_hours and return deleted row count."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, retention_hours))
    result = db.execute(delete(ResourceMetric).where(ResourceMetric.timestamp < cutoff))
    db.commit()
    return int(result.rowcount or 0)


def get_worker_metrics_history(
    db: Session,
    worker_id: int,
    limit: int = 120,
    retention_hours: int = 24,
) -> dict[str, Any]:
    """Return the latest and historical metrics for a single worker."""
    worker = db.scalar(select(Worker).where(Worker.worker_id == worker_id))
    if worker is None:
        raise NotFoundError(f"Worker {worker_id} not found.", code="worker_not_found")

    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, retention_hours))
    rows = list(
        db.scalars(
            select(ResourceMetric)
            .where(
                ResourceMetric.worker_id == worker_id,
                ResourceMetric.timestamp >= cutoff,
            )
            .order_by(ResourceMetric.timestamp.desc(), ResourceMetric.metric_id.desc())
            .limit(max(1, min(limit, 1000)))
        ).all()
    )
    latest = rows[0] if rows else None
    return {
        "worker_id": worker.worker_id,
        "hostname": worker.hostname,
        "status": worker.status.value,
        "retention_hours": retention_hours,
        "latest": latest,
        "history": rows,
    }


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def get_job_experiment_metrics(db: Session, job_id: int) -> dict[str, Any]:
    """Compute makespan, per-task durations, tasks per worker, utilisation, and idle time."""
    job = db.scalar(select(RenderJob).where(RenderJob.job_id == job_id))
    if job is None:
        raise NotFoundError(f"Job {job_id} not found.", code="job_not_found")

    tasks = list(
        db.scalars(
            select(RenderTask)
            .where(RenderTask.job_id == job_id)
            .order_by(RenderTask.frame_number.asc())
        ).all()
    )
    task_ids = [t.task_id for t in tasks]
    attempts: list[TaskAttempt] = []
    if task_ids:
        attempts = list(
            db.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id.in_(task_ids))
                .order_by(TaskAttempt.attempt_id.asc())
            ).all()
        )

    started_at = _to_utc(job.started_at)
    finished_at = _to_utc(job.finished_at)
    makespan_seconds: float | None = None
    if started_at is not None and finished_at is not None:
        makespan_seconds = round(max(0.0, (finished_at - started_at).total_seconds()), 4)

    tasks_per_worker: dict[int, int] = defaultdict(int)
    busy_time_per_worker: dict[int, float] = defaultdict(float)
    per_task_times: list[dict[str, Any]] = []

    for task in tasks:
        if task.worker_id is not None:
            tasks_per_worker[task.worker_id] += 1
        per_task_times.append(
            {
                "task_id": task.task_id,
                "frame_number": task.frame_number,
                "worker_id": task.worker_id,
                "status": task.status.value,
                "duration_seconds": task.duration_seconds,
            }
        )

    for attempt in attempts:
        if attempt.worker_id is not None and attempt.duration is not None:
            busy_time_per_worker[attempt.worker_id] += float(attempt.duration)

    worker_summaries: list[dict[str, Any]] = []
    all_worker_ids = sorted(set(tasks_per_worker.keys()) | set(busy_time_per_worker.keys()))
    for wid in all_worker_ids:
        busy = round(busy_time_per_worker[wid], 4)
        if makespan_seconds and makespan_seconds > 0:
            utilization = round(min(1.0, busy / makespan_seconds), 4)
            idle = round(max(0.0, makespan_seconds - busy), 4)
        else:
            utilization = 0.0
            idle = 0.0
        worker_summaries.append(
            {
                "worker_id": wid,
                "tasks_completed": tasks_per_worker[wid],
                "busy_time_seconds": busy,
                "idle_time_seconds": idle,
                "utilization": utilization,
            }
        )

    return {
        "job_id": job.job_id,
        "scheduler_mode": job.scheduler_mode or "fcfs",
        "status": job.status.value,
        "started_at": started_at,
        "finished_at": finished_at,
        "makespan_seconds": makespan_seconds,
        "tasks_total": len(tasks),
        "workers": worker_summaries,
        "tasks": per_task_times,
    }
