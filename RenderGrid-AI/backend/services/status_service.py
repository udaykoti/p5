"""Explicit status transition rules for render jobs and render tasks."""

from datetime import datetime, timezone

from backend.models.enums import JobStatus, TaskStatus
from backend.models.tables import RenderJob, RenderTask
from backend.services.errors import ConflictError

# Allowed directed transitions for render jobs.
ALLOWED_JOB_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.QUEUED: frozenset({JobStatus.RUNNING, JobStatus.CANCELLED, JobStatus.FAILED}),
    JobStatus.RUNNING: frozenset(
        {JobStatus.RENDER_COMPLETE, JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED}
    ),
    JobStatus.RENDER_COMPLETE: frozenset({JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.RUNNING}),
    JobStatus.COMPLETED: frozenset(),
    JobStatus.FAILED: frozenset(),
    JobStatus.CANCELLED: frozenset(),
}

# Allowed directed transitions for individual frame tasks.
ALLOWED_TASK_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.PENDING: frozenset({TaskStatus.RUNNING, TaskStatus.CANCELLED, TaskStatus.FAILED}),
    TaskStatus.RUNNING: frozenset(
        {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.PENDING, TaskStatus.CANCELLED}
    ),
    TaskStatus.FAILED: frozenset({TaskStatus.PENDING, TaskStatus.CANCELLED}),
    TaskStatus.COMPLETED: frozenset(),
    TaskStatus.CANCELLED: frozenset(),
}


def validate_job_transition(current: JobStatus, target: JobStatus) -> None:
    allowed = ALLOWED_JOB_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ConflictError(
            f"Invalid job status transition: '{current.value}' -> '{target.value}'.",
            code="invalid_job_transition",
        )


def validate_task_transition(current: TaskStatus, target: TaskStatus) -> None:
    allowed = ALLOWED_TASK_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ConflictError(
            f"Invalid task status transition: '{current.value}' -> '{target.value}'.",
            code="invalid_task_transition",
        )


def transition_job_status(job: RenderJob, target: JobStatus) -> RenderJob:
    validate_job_transition(job.status, target)
    now = datetime.now(timezone.utc)
    job.status = target
    if target == JobStatus.RUNNING:
        if job.started_at is None:
            job.started_at = now
        job.finished_at = None
    if target in {
        JobStatus.RENDER_COMPLETE,
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.CANCELLED,
    }:
        job.finished_at = now
    return job


def transition_task_status(task: RenderTask, target: TaskStatus) -> RenderTask:
    validate_task_transition(task.status, target)
    task.status = target
    return task
