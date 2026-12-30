"""Background failure detector for offline workers and hung tasks (Phase 8).

Uses the master UTC clock exclusively to avoid clock skew between machines.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.database.session import get_session_factory
from backend.models.enums import TaskStatus, WorkerStatus
from backend.models.tables import RenderTask, TaskAttempt, Worker
from backend.services.queue_service import enqueue_task_ids_unique
from backend.services.recovery import (
    compute_task_timeout_seconds,
    ensure_utc,
    get_latest_predicted_time,
    master_utcnow,
    recover_offline_worker_tasks,
    requeue_or_fail_task,
)
from backend.services.worker_state import transition_worker_status

logger = logging.getLogger("rendergrid.heartbeat")


def detect_offline_workers(
    db: Session,
    worker_timeout_seconds: int = 20,
    max_retries: int = 3,
    redis_client=None,
) -> dict[str, int | list[int]]:
    """Mark stale workers OFFLINE using master clock and recover their RUNNING tasks."""
    now = master_utcnow()
    workers = list(
        db.scalars(
            select(Worker).where(Worker.status != WorkerStatus.OFFLINE)
        ).all()
    )

    marked_ids: list[int] = []
    total_requeued = 0
    total_failed = 0

    for worker in workers:
        last_seen = ensure_utc(worker.last_seen)
        if last_seen is None:
            continue
        age_seconds = (now - last_seen).total_seconds()
        if age_seconds <= worker_timeout_seconds:
            continue

        transition_worker_status(worker, WorkerStatus.OFFLINE)
        worker.needs_reregister = 1
        db.flush()
        marked_ids.append(worker.worker_id)
        logger.warning(
            "Worker marked OFFLINE at %s: worker_id=%d host=%s last_seen=%s age=%.2fs timeout=%ds",
            now.isoformat(),
            worker.worker_id,
            worker.hostname,
            last_seen.isoformat(),
            age_seconds,
            worker_timeout_seconds,
        )

        rec = recover_offline_worker_tasks(
            db=db,
            worker_id=worker.worker_id,
            detected_at=now,
            max_retries=max_retries,
            redis_client=redis_client,
        )
        total_requeued += rec["requeued"]
        total_failed += rec["failed_permanently"]

    db.commit()
    return {
        "offline_worker_ids": marked_ids,
        "requeued_tasks": total_requeued,
        "failed_tasks": total_failed,
    }


def detect_timed_out_tasks(
    db: Session,
    min_timeout_seconds: int = 60,
    multiplier: float = 3.0,
    max_retries: int = 3,
    redis_client=None,
) -> dict[str, int]:
    """Detect hung Blender tasks on alive workers whose execution exceeds scaled timeout."""
    now = master_utcnow()
    running_tasks = list(
        db.scalars(
            select(RenderTask)
            .options(joinedload(RenderTask.job))
            .where(RenderTask.status == TaskStatus.RUNNING)
            .order_by(RenderTask.task_id.asc())
        ).all()
    )

    requeued_ids: list[int] = []
    failed_count = 0

    for task in running_tasks:
        attempt = db.scalar(
            select(TaskAttempt)
            .where(
                TaskAttempt.task_id == task.task_id,
                TaskAttempt.finished_at.is_(None),
            )
            .order_by(TaskAttempt.attempt_id.desc())
            .limit(1)
        )
        if attempt is None or attempt.started_at is None:
            continue

        started = ensure_utc(attempt.started_at)
        if started is None:
            continue

        pred = get_latest_predicted_time(db, task.task_id, task.worker_id)
        allowed = compute_task_timeout_seconds(
            predicted_time_seconds=pred,
            min_timeout_seconds=min_timeout_seconds,
            multiplier=multiplier,
        )
        elapsed = (now - started).total_seconds()
        if elapsed <= allowed:
            continue

        logger.warning(
            "Task execution timeout detected at %s: task=%d worker=%s elapsed=%.2fs allowed=%.2fs",
            now.isoformat(),
            task.task_id,
            task.worker_id,
            elapsed,
            allowed,
        )
        outcome = requeue_or_fail_task(
            db=db,
            task=task,
            reason="task_execution_timeout",
            max_retries=max_retries,
            detected_at=now,
            failed_worker_id=task.worker_id,
        )
        if outcome == "requeued":
            requeued_ids.append(task.task_id)
        elif outcome == "failed_permanently":
            failed_count += 1

    if requeued_ids or failed_count:
        db.commit()
        try:
            enqueue_task_ids_unique(requeued_ids, redis_client=redis_client)
        except Exception as exc:
            logger.warning("Could not enqueue timed-out tasks to Redis (%s).", exc)

    return {"requeued_tasks": len(requeued_ids), "failed_tasks": failed_count}


async def heartbeat_monitor_loop(
    stop_event: asyncio.Event,
    check_interval_seconds: int,
    worker_timeout_seconds: int,
    min_task_timeout_seconds: int,
    task_timeout_multiplier: float,
    max_retries: int,
) -> None:
    """Periodic master background loop detecting offline workers and hung tasks."""
    interval = max(1, int(check_interval_seconds))
    logger.info(
        "Failure detector started: check_interval=%ds worker_timeout=%ds "
        "task_timeout_min=%ds multiplier=%.2f max_retries=%d",
        interval,
        worker_timeout_seconds,
        min_task_timeout_seconds,
        task_timeout_multiplier,
        max_retries,
    )
    while not stop_event.is_set():
        try:
            with get_session_factory()() as db:
                detect_offline_workers(
                    db=db,
                    worker_timeout_seconds=worker_timeout_seconds,
                    max_retries=max_retries,
                )
                detect_timed_out_tasks(
                    db=db,
                    min_timeout_seconds=min_task_timeout_seconds,
                    multiplier=task_timeout_multiplier,
                    max_retries=max_retries,
                )
        except Exception as exc:
            logger.exception("Error inside heartbeat monitor loop: %s", exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
    logger.info("Failure detector stopped cleanly.")
