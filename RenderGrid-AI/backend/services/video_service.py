"""Job-level frame validation, auto-requeueing, and verified video assembly service (Phase 8)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models.enums import JobStatus, TaskStatus
from backend.models.tables import RenderJob, RenderOutput, RenderTask
from backend.services.errors import ConflictError, NotFoundError
from backend.services.queue_service import enqueue_task_ids_unique
from backend.services.recovery import requeue_or_fail_task
from backend.services.status_service import transition_job_status
from render_engine.frame_validator import FrameValidationReport, validate_job_frames
from render_engine.video_generator import VideoGenerationError, generate_video

logger = logging.getLogger("rendergrid.video_service")


def validate_and_requeue_job_frames(
    db: Session,
    job: RenderJob,
    auto_requeue: bool = True,
    redis_client=None,
) -> dict[str, Any]:
    """Validate all frames for a job and automatically re-queue missing/corrupt frames."""
    settings = get_settings()
    frames_root = settings.resolved_frames_dir.resolve()
    job_frames_dir = (frames_root / str(job.job_id)).resolve()

    report: FrameValidationReport = validate_job_frames(
        frames_dir=job_frames_dir,
        frame_start=job.frame_start,
        frame_end=job.frame_end,
        frame_step=job.frame_step,
        expected_width=job.resolution_x,
        expected_height=job.resolution_y,
        allowed_root=frames_root,
    )

    requeued_frames: list[int] = []
    failed_frames: list[int] = []
    bad_frames = sorted(set(report.missing_frames) | set(report.corrupt_frames))

    if auto_requeue and bad_frames and job.status != JobStatus.CANCELLED:
        tasks = list(
            db.scalars(
                select(RenderTask).where(
                    RenderTask.job_id == job.job_id,
                    RenderTask.frame_number.in_(bad_frames),
                )
            ).all()
        )
        requeue_ids: list[int] = []
        now = datetime.now(timezone.utc)
        for task in tasks:
            # Validation detected a missing/corrupt frame on disk; allow retry even if task was marked completed.
            if task.status == TaskStatus.COMPLETED:
                task.status = TaskStatus.PENDING
                task.output_path = None
                task.worker_id = None
                task.retry_count = int(task.retry_count or 0) + 1
                task.error_message = "frame_validation_failed"
                task.detected_at = now
                if task.retry_count < settings.max_retries:
                    requeue_ids.append(task.task_id)
                    requeued_frames.append(task.frame_number)
                else:
                    task.status = TaskStatus.FAILED
                    failed_frames.append(task.frame_number)
                    msg = (
                        f"Frame {task.frame_number} failed validation permanently after "
                        f"{task.retry_count}/{settings.max_retries} attempts."
                    )
                    job.warning_message = f"{job.warning_message}; {msg}" if job.warning_message else msg
            else:
                outcome = requeue_or_fail_task(
                    db=db,
                    task=task,
                    reason="frame_validation_failed",
                    max_retries=settings.max_retries,
                    detected_at=now,
                    failed_worker_id=task.worker_id,
                )
                if outcome == "requeued":
                    requeue_ids.append(task.task_id)
                    requeued_frames.append(task.frame_number)
                elif outcome == "failed_permanently":
                    failed_frames.append(task.frame_number)

        if requeue_ids and job.status == JobStatus.RENDER_COMPLETE:
            transition_job_status(job, JobStatus.RUNNING)

        db.commit()
        if requeue_ids:
            try:
                enqueue_task_ids_unique(requeue_ids, redis_client=redis_client)
            except Exception as exc:
                logger.warning("Could not enqueue validation-requeued tasks: %s", exc)

    return {
        "job_id": job.job_id,
        "valid": report.valid,
        "total_checked": report.total_checked,
        "missing_frames": report.missing_frames,
        "corrupt_frames": report.corrupt_frames,
        "duplicate_frames": report.duplicate_frames,
        "zero_byte_frames": report.zero_byte_frames,
        "gaps": report.gaps,
        "requeued_frames": sorted(requeued_frames),
        "failed_frames": sorted(failed_frames),
        "errors": report.errors,
    }


def assemble_job_video(
    db: Session,
    job: RenderJob,
    redis_client=None,
) -> RenderOutput:
    """Validate frames, run FFmpeg + ffprobe, persist RENDER_OUTPUTS, and complete the job."""
    if job.status == JobStatus.CANCELLED:
        raise ConflictError("Cannot assemble video for a cancelled job.", code="job_cancelled")

    settings = get_settings()
    val = validate_and_requeue_job_frames(db, job, auto_requeue=True, redis_client=redis_client)
    if not val["valid"]:
        raise ConflictError(
            f"Video generation blocked: missing={val['missing_frames']}, "
            f"corrupt={val['corrupt_frames']}, duplicates={val['duplicate_frames']}. "
            f"Requeued={val['requeued_frames']}.",
            code="frame_validation_failed",
        )

    frames_root = settings.resolved_frames_dir.resolve()
    videos_root = settings.resolved_videos_dir.resolve()
    job_frames_dir = (frames_root / str(job.job_id)).resolve()
    job_videos_dir = (videos_root / str(job.job_id)).resolve()

    try:
        result = generate_video(
            frames_dir=job_frames_dir,
            output_dir=job_videos_dir,
            frame_start=job.frame_start,
            frame_end=job.frame_end,
            fps=job.fps,
            frame_step=job.frame_step,
            expected_width=job.resolution_x,
            expected_height=job.resolution_y,
            allowed_frames_root=frames_root,
            allowed_videos_root=videos_root,
            ffmpeg_bin=settings.ffmpeg_path,
            ffprobe_bin=settings.ffprobe_path,
            video_codec=settings.video_codec,
            pix_fmt=settings.video_pix_fmt,
            timeout_seconds=settings.ffmpeg_timeout_seconds,
        )
    except VideoGenerationError as exc:
        raise ConflictError(str(exc), code="video_generation_failed") from exc

    output = RenderOutput(
        job_id=job.job_id,
        video_path=result.output_path,
        checksum=result.checksum,
        frame_count=result.probe.frame_count,
        duration_seconds=result.probe.duration_seconds,
        resolution_x=result.probe.width,
        resolution_y=result.probe.height,
        codec=result.probe.codec,
        created_at=datetime.now(timezone.utc),
    )
    db.add(output)
    if job.status in {JobStatus.RUNNING, JobStatus.RENDER_COMPLETE}:
        transition_job_status(job, JobStatus.COMPLETED)
    db.commit()
    db.refresh(output)
    return output


def get_latest_video_output(db: Session, job_id: int) -> tuple[RenderOutput, Path]:
    """Return latest verified RENDER_OUTPUTS row and its path confined inside VIDEOS_DIR."""
    output = db.scalar(
        select(RenderOutput)
        .where(RenderOutput.job_id == job_id)
        .order_by(RenderOutput.output_id.desc())
        .limit(1)
    )
    if output is None:
        raise NotFoundError(f"No assembled video found for job {job_id}.", code="video_not_found")

    videos_root = get_settings().resolved_videos_dir.resolve()
    resolved = Path(output.video_path).resolve()
    if not resolved.is_relative_to(videos_root):
        raise NotFoundError("Video output path escapes allowed storage directory.", code="video_path_invalid")
    if not resolved.exists() or not resolved.is_file():
        raise NotFoundError(f"Video file not found on disk for job {job_id}.", code="video_file_missing")
    return output, resolved
