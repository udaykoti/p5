"""Sequential single-machine local render runner for Phase 3.

No distributed workers, Redis queues, or ML scheduling are used in this phase.
"""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.config import get_settings
from backend.database.session import get_session_factory
from backend.logging_config import setup_logging
from backend.models.enums import JobStatus, TaskStatus
from backend.models.tables import RenderJob, RenderTask, TaskAttempt
from backend.services.job_service import create_tasks_for_job
from backend.services.status_service import transition_job_status, transition_task_status
from render_engine.blender_runner import render_frame
from render_engine.frame_validator import validate_png_frame

logger = setup_logging("rendergrid.local_render")


def run_job_locally(db: Session, job_id: int) -> None:
    """Render every pending task of a job sequentially on the local machine."""
    job = db.scalar(
        select(RenderJob)
        .options(joinedload(RenderJob.project))
        .where(RenderJob.job_id == job_id)
    )
    if job is None:
        logger.error("Local render aborted: job %d not found.", job_id)
        return

    if job.status in {JobStatus.CANCELLED, JobStatus.COMPLETED}:
        logger.info("Local render skipped: job %d is already %s.", job_id, job.status.value)
        return

    create_tasks_for_job(db, job.job_id)

    if job.status == JobStatus.QUEUED:
        transition_job_status(job, JobStatus.RUNNING)
        db.commit()

    settings = get_settings()
    output_dir = settings.resolved_frames_dir / str(job.job_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    pending_tasks = list(
        db.scalars(
            select(RenderTask)
            .where(RenderTask.job_id == job.job_id, RenderTask.status == TaskStatus.PENDING)
            .order_by(RenderTask.frame_number.asc())
        ).all()
    )

    any_failed = False
    for task in pending_tasks:
        # Stop promptly if the job was cancelled while earlier frames were rendering.
        db.refresh(job)
        if job.status == JobStatus.CANCELLED:
            logger.info("Local render stopped: job %d was cancelled.", job.job_id)
            return

        attempt_started_at = datetime.now(timezone.utc)
        transition_task_status(task, TaskStatus.RUNNING)
        db.commit()

        result = render_frame(
            blend_path=job.project.file_path,
            frame_number=task.frame_number,
            output_dir=output_dir,
            engine=job.engine,
            device=job.device,
            samples=job.samples,
            resolution=(job.resolution_x, job.resolution_y),
            allowed_storage_root=settings.resolved_frames_dir,
        )

        error_msg = result.error_message
        succeeded = result.success
        if succeeded and result.output_path:
            valid_img, img_err = validate_png_frame(
                Path(result.output_path), allowed_root=settings.resolved_frames_dir
            )
            if not valid_img:
                succeeded = False
                error_msg = img_err

        attempt = TaskAttempt(
            task_id=task.task_id,
            worker_id=None,
            duration=result.duration_seconds,
            error=error_msg,
            started_at=attempt_started_at,
        )
        db.add(attempt)

        task.duration_seconds = result.duration_seconds
        task.device_used = result.device_used
        task.output_path = result.output_path
        task.error_message = error_msg
        job.device_used = result.device_used

        if succeeded:
            transition_task_status(task, TaskStatus.COMPLETED)
        else:
            any_failed = True
            task.retry_count += 1
            transition_task_status(task, TaskStatus.FAILED)

        db.commit()

    db.refresh(job)
    if job.status == JobStatus.RUNNING:
        final_status = JobStatus.FAILED if any_failed else JobStatus.COMPLETED
        transition_job_status(job, final_status)
        db.commit()
        logger.info("Local render finished for job %d -> %s", job.job_id, final_status.value)


def run_job_locally_background(job_id: int) -> None:
    """BackgroundTasks entry point opening its own database session."""
    session_local = get_session_factory()
    db = session_local()
    try:
        run_job_locally(db, job_id)
    except Exception as exc:
        logger.exception("Unhandled error in local render runner for job %d: %s", job_id, exc)
    finally:
        db.close()
