"""Render job and project query service with strict owner/admin authorization."""

from datetime import datetime, timezone
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from backend.models.enums import JobStatus, TaskStatus, UserRole
from backend.models.tables import Project, RenderJob, RenderTask, TaskAttempt, User
from backend.schemas.job import JobCreateRequest, TaskCounts
from backend.services.errors import ForbiddenError, NotFoundError
from backend.services.queue_service import remove_task_ids
from backend.services.status_service import transition_job_status, transition_task_status

logger = logging.getLogger("rendergrid.job_service")


def ensure_project_access(project: Project, user: User) -> None:
    if user.role != UserRole.ADMIN and project.user_id != user.user_id:
        raise ForbiddenError("You do not have access to this project.", code="project_access_denied")


def get_project_for_user(db: Session, project_id: int, user: User) -> Project:
    project = db.scalar(select(Project).where(Project.project_id == project_id))
    if project is None:
        raise NotFoundError(f"Project {project_id} not found.", code="project_not_found")
    ensure_project_access(project, user)
    return project


def list_projects_for_user(db: Session, user: User) -> list[Project]:
    stmt = select(Project).order_by(Project.created_at.desc())
    if user.role != UserRole.ADMIN:
        stmt = stmt.where(Project.user_id == user.user_id)
    return list(db.scalars(stmt).all())


def create_tasks_for_job(db: Session, job_id: int) -> list[RenderTask]:
    """Create one pending RenderTask row per frame using frame_start, frame_end, frame_step.

    Idempotent: calling this repeatedly will never insert duplicate frame rows.
    """
    job = db.scalar(select(RenderJob).where(RenderJob.job_id == job_id))
    if job is None:
        raise NotFoundError(f"Job {job_id} not found.", code="job_not_found")

    existing_frames = set(
        db.scalars(
            select(RenderTask.frame_number).where(RenderTask.job_id == job_id)
        ).all()
    )

    step = max(1, int(job.frame_step or 1))
    new_tasks = [
        RenderTask(
            job_id=job.job_id,
            frame_number=frame_num,
            status=TaskStatus.PENDING,
            retry_count=0,
        )
        for frame_num in range(job.frame_start, job.frame_end + 1, step)
        if frame_num not in existing_frames
    ]

    if new_tasks:
        db.add_all(new_tasks)
        db.commit()

    return list(
        db.scalars(
            select(RenderTask)
            .where(RenderTask.job_id == job_id)
            .order_by(RenderTask.frame_number.asc())
        ).all()
    )


def create_job(db: Session, payload: JobCreateRequest, user: User) -> RenderJob:
    """Create a queued render job and idempotently generate pending per-frame tasks."""
    get_project_for_user(db, payload.project_id, user)
    frame_count = len(range(payload.frame_start, payload.frame_end + 1, payload.frame_step))

    job = RenderJob(
        project_id=payload.project_id,
        status=JobStatus.QUEUED,
        frame_start=payload.frame_start,
        frame_end=payload.frame_end,
        frame_step=payload.frame_step,
        frame_count=frame_count,
        fps=payload.fps,
        engine=payload.engine.value,
        device=payload.device.value,
        samples=payload.samples,
        resolution_x=payload.resolution_x,
        resolution_y=payload.resolution_y,
        scheduler_mode=payload.scheduler_mode,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    create_tasks_for_job(db, job.job_id)
    return job


def get_job_for_user(db: Session, job_id: int, user: User) -> RenderJob:
    job = db.scalar(
        select(RenderJob)
        .options(joinedload(RenderJob.project))
        .where(RenderJob.job_id == job_id)
    )
    if job is None:
        raise NotFoundError(f"Job {job_id} not found.", code="job_not_found")
    ensure_project_access(job.project, user)
    return job


def list_tasks_for_job(db: Session, job_id: int, user: User) -> list[RenderTask]:
    get_job_for_user(db, job_id, user)
    return list(
        db.scalars(
            select(RenderTask)
            .where(RenderTask.job_id == job_id)
            .order_by(RenderTask.frame_number.asc())
        ).all()
    )


def get_task_counts(db: Session, job_id: int) -> TaskCounts:
    rows = db.execute(
        select(RenderTask.status, func.count(RenderTask.task_id))
        .where(RenderTask.job_id == job_id)
        .group_by(RenderTask.status)
    ).all()

    counts = {
        TaskStatus.PENDING: 0,
        TaskStatus.RUNNING: 0,
        TaskStatus.COMPLETED: 0,
        TaskStatus.FAILED: 0,
        TaskStatus.CANCELLED: 0,
    }
    for status, total in rows:
        counts[status] = int(total)

    return TaskCounts(
        pending=counts[TaskStatus.PENDING],
        running=counts[TaskStatus.RUNNING],
        completed=counts[TaskStatus.COMPLETED],
        failed=counts[TaskStatus.FAILED],
        cancelled=counts[TaskStatus.CANCELLED],
    )


def list_jobs_for_user(
    db: Session, user: User, page: int, page_size: int
) -> tuple[list[RenderJob], int]:
    base_stmt = select(RenderJob).join(Project, RenderJob.project_id == Project.project_id)
    count_stmt = select(func.count(RenderJob.job_id)).join(
        Project, RenderJob.project_id == Project.project_id
    )

    if user.role != UserRole.ADMIN:
        base_stmt = base_stmt.where(Project.user_id == user.user_id)
        count_stmt = count_stmt.where(Project.user_id == user.user_id)

    total = int(db.scalar(count_stmt) or 0)
    offset = (page - 1) * page_size
    jobs = list(
        db.scalars(base_stmt.order_by(RenderJob.created_at.desc()).offset(offset).limit(page_size)).all()
    )
    return jobs, total


def cancel_job(db: Session, job_id: int, user: User, redis_client=None) -> RenderJob:
    """Cancel a job, remove pending tasks from Redis, and preserve completed frames on disk."""
    job = get_job_for_user(db, job_id, user)

    now = datetime.now(timezone.utc)
    transition_job_status(job, JobStatus.CANCELLED)

    tasks = list(db.scalars(select(RenderTask).where(RenderTask.job_id == job.job_id)).all())
    cancelled_task_ids: list[int] = []
    for task in tasks:
        if task.status in {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.FAILED}:
            transition_task_status(task, TaskStatus.CANCELLED)
            task.worker_id = None
            cancelled_task_ids.append(task.task_id)

            open_attempts = list(
                db.scalars(
                    select(TaskAttempt).where(
                        TaskAttempt.task_id == task.task_id,
                        TaskAttempt.finished_at.is_(None),
                    )
                ).all()
            )
            for attempt in open_attempts:
                attempt.status = "cancelled"
                attempt.error = "job_cancelled"
                attempt.finished_at = now

    db.commit()
    db.refresh(job)

    if cancelled_task_ids:
        try:
            removed = remove_task_ids(cancelled_task_ids, redis_client=redis_client)
            logger.info(
                "Cancelled job=%d: cancelled_tasks=%d removed_from_redis=%d (completed frames kept on disk)",
                job.job_id,
                len(cancelled_task_ids),
                removed,
            )
        except Exception as exc:
            logger.warning("Could not remove cancelled tasks from Redis for job=%d: %s", job.job_id, exc)
    return job
