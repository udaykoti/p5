"""Render job management, scene analysis, and local rendering routes."""

from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.api.deps import get_current_user
from backend.database.session import get_db
from backend.models.enums import JobStatus, TaskStatus
from backend.models.tables import User
from backend.schemas.job import (
    ECTDecisionResponse,
    FrameValidationResponse,
    JobAnalyzeResponse,
    JobCreateRequest,
    JobListResponse,
    JobResponse,
    LocalRenderStartResponse,
    TaskResponse,
    VideoAssemblyResponse,
)
from backend.config import get_settings
from backend.schemas.worker import JobExperimentMetricsResponse, JobStartResponse
from backend.scheduler import (
    SCHEDULER_MODES,
    EligibilityPolicy,
    compute_static_ranges,
    filter_eligible_workers,
)
from backend.services.errors import ConflictError, ValidationAppError
from backend.services.job_service import (
    cancel_job,
    create_job,
    create_tasks_for_job,
    get_job_for_user,
    get_task_counts,
    list_jobs_for_user,
    list_tasks_for_job,
)
from backend.services.local_render_service import run_job_locally_background
from backend.services.metrics_service import get_job_experiment_metrics
from backend.services.queue_service import enqueue_task_ids
from backend.services.status_service import transition_job_status
from backend.services.video_service import (
    assemble_job_video,
    get_latest_video_output,
    validate_and_requeue_job_frames,
)
from backend.services.worker_service import build_worker_snapshots
from render_engine.scene_analyzer import SceneAnalysisError, analyze_scene

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def _find_optional_assets_zip(blend_path: str) -> Path | None:
    """Locate an optional uploaded .zip sitting in the same project upload directory."""
    parent = Path(blend_path).resolve().parent
    if not parent.exists():
        return None
    zips = sorted(parent.glob("*.zip"))
    return zips[0] if zips else None


@router.post(
    "",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new render job for an uploaded project",
)
def create_render_job(
    payload: JobCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = create_job(db, payload, current_user)
    response = JobResponse.model_validate(job)
    response.task_counts = get_task_counts(db, job.job_id)
    return response


@router.get("", response_model=JobListResponse, summary="List jobs with pagination")
def list_render_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobListResponse:
    jobs, total = list_jobs_for_user(db, current_user, page=page, page_size=page_size)
    items: list[JobResponse] = []
    for job in jobs:
        item = JobResponse.model_validate(job)
        item.task_counts = get_task_counts(db, job.job_id)
        items.append(item)

    return JobListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{job_id}", response_model=JobResponse, summary="Get job status and task counts")
def get_render_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = get_job_for_user(db, job_id, current_user)
    response = JobResponse.model_validate(job)
    response.task_counts = get_task_counts(db, job.job_id)
    return response


@router.post("/{job_id}/cancel", response_model=JobResponse, summary="Cancel a render job")
def cancel_render_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = cancel_job(db, job_id, current_user)
    response = JobResponse.model_validate(job)
    response.task_counts = get_task_counts(db, job.job_id)
    return response


@router.post(
    "/{job_id}/analyze",
    response_model=JobAnalyzeResponse,
    summary="Analyze scene features and validate external dependencies via headless Blender",
)
def analyze_render_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobAnalyzeResponse:
    job = get_job_for_user(db, job_id, current_user)
    assets_zip = _find_optional_assets_zip(job.project.file_path)

    try:
        features = analyze_scene(job.project.file_path, assets_zip_path=assets_zip)
    except SceneAnalysisError as exc:
        raise ValidationAppError(str(exc), code="scene_analysis_failed") from exc

    job.project.analysis_metadata = features
    job.scene_features = features
    db.commit()

    return JobAnalyzeResponse(
        job_id=job.job_id,
        project_id=job.project_id,
        features=features,
    )


@router.post(
    "/{job_id}/render-local",
    response_model=LocalRenderStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start sequential single-machine rendering in the background",
)
def start_local_render(
    job_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocalRenderStartResponse:
    job = get_job_for_user(db, job_id, current_user)
    if job.status in {JobStatus.CANCELLED, JobStatus.COMPLETED}:
        raise ConflictError(
            f"Cannot start local render for job in '{job.status.value}' status.",
            code="job_not_renderable",
        )

    tasks = create_tasks_for_job(db, job.job_id)
    background_tasks.add_task(run_job_locally_background, job.job_id)

    return LocalRenderStartResponse(
        job_id=job.job_id,
        status=job.status,
        tasks_total=len(tasks),
        message="Local rendering queued in background.",
    )


@router.post(
    "/{job_id}/start",
    response_model=JobStartResponse,
    summary="Prepare scheduler state, enqueue pending task IDs to Redis, and mark job running",
)
def start_distributed_job(
    job_id: int,
    scheduler_mode: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobStartResponse:
    job = get_job_for_user(db, job_id, current_user)
    if job.status in {JobStatus.CANCELLED, JobStatus.COMPLETED, JobStatus.RENDER_COMPLETE}:
        raise ConflictError(
            f"Cannot start job in '{job.status.value}' status.",
            code="job_not_startable",
        )

    settings = get_settings()
    chosen_mode = (scheduler_mode or job.scheduler_mode or settings.scheduler_mode).strip().lower()
    if chosen_mode not in SCHEDULER_MODES:
        raise ValidationAppError(
            f"Invalid scheduler_mode '{chosen_mode}'. Expected one of: {', '.join(SCHEDULER_MODES)}.",
            code="invalid_scheduler_mode",
        )

    tasks = create_tasks_for_job(db, job.job_id)
    pending_tasks = [t for t in tasks if t.status == TaskStatus.PENDING]
    pending_ids = [t.task_id for t in pending_tasks]

    static_ranges = job.static_ranges
    if chosen_mode == "static" and not static_ranges:
        policy = EligibilityPolicy(
            max_cpu_percent=settings.worker_max_cpu_percent,
            min_free_ram_gb=settings.worker_min_free_ram_gb,
            required_blender_version=settings.master_blender_version,
            require_gpu=(job.device.upper() != "CPU"),
        )
        eligible = filter_eligible_workers(build_worker_snapshots(db), policy)
        if not eligible:
            raise ConflictError(
                "Static scheduling requires at least one registered eligible worker.",
                code="no_eligible_workers",
            )
        static_ranges = compute_static_ranges(
            [t.frame_number for t in pending_tasks],
            [w.worker_id for w in eligible],
        )
        job.static_ranges = static_ranges

    job.scheduler_mode = chosen_mode
    if job.status == JobStatus.QUEUED:
        transition_job_status(job, JobStatus.RUNNING)
    db.commit()

    enqueued = enqueue_task_ids(pending_ids)
    return JobStartResponse(
        job_id=job.job_id,
        status=job.status.value,
        scheduler_mode=chosen_mode,
        enqueued_tasks=enqueued,
        static_ranges=static_ranges,
    )


@router.get(
    "/{job_id}/metrics",
    response_model=JobExperimentMetricsResponse,
    summary="Return makespan, per-task render times, and per-worker utilisation for a job",
)
def get_job_metrics(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobExperimentMetricsResponse:
    get_job_for_user(db, job_id, current_user)
    summary = get_job_experiment_metrics(db, job_id)
    return JobExperimentMetricsResponse.model_validate(summary)


@router.get(
    "/{job_id}/tasks",
    response_model=list[TaskResponse],
    summary="List frame tasks with status, device used, and actual duration",
)
def get_job_tasks(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskResponse]:
    tasks = list_tasks_for_job(db, job_id, current_user)
    return [TaskResponse.model_validate(task) for task in tasks]


@router.post(
    "/{job_id}/validate-frames",
    response_model=FrameValidationResponse,
    summary="Validate every rendered frame with Pillow and optionally re-queue bad frames",
)
def validate_job_frames_endpoint(
    job_id: int,
    auto_requeue: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FrameValidationResponse:
    job = get_job_for_user(db, job_id, current_user)
    report = validate_and_requeue_job_frames(db, job, auto_requeue=auto_requeue)
    return FrameValidationResponse(**report)


@router.post(
    "/{job_id}/assemble-video",
    response_model=VideoAssemblyResponse,
    summary="Validate all frames, assemble MP4 with FFmpeg, verify with ffprobe, and complete job",
)
def assemble_job_video_endpoint(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VideoAssemblyResponse:
    job = get_job_for_user(db, job_id, current_user)
    output = assemble_job_video(db, job)
    return VideoAssemblyResponse(
        job_id=job.job_id,
        status=job.status.value,
        video_path=output.video_path,
        checksum=output.checksum,
        frame_count=int(output.frame_count or 0),
        duration_seconds=float(output.duration_seconds or 0.0),
        resolution_x=int(output.resolution_x or job.resolution_x),
        resolution_y=int(output.resolution_y or job.resolution_y),
        codec=str(output.codec or ""),
        download_url=f"/jobs/{job.job_id}/download",
    )


@router.get(
    "/{job_id}/download",
    summary="Stream the verified output MP4 to the job owner (or admin)",
)
def download_job_video(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    job = get_job_for_user(db, job_id, current_user)
    output, video_path = get_latest_video_output(db, job.job_id)
    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=f"rendergrid_job_{job.job_id}.mp4",
        headers={"X-File-Checksum-SHA256": output.checksum},
    )


@router.get(
    "/{job_id}/attempts",
    summary="Return task attempts including persisted ECT candidate scores (owner or admin)",
)
def get_job_attempts(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    from sqlalchemy import select
    from backend.models.tables import RenderTask, TaskAttempt

    get_job_for_user(db, job_id, current_user)
    rows = list(
        db.execute(
            select(TaskAttempt, RenderTask.frame_number)
            .join(RenderTask, TaskAttempt.task_id == RenderTask.task_id)
            .where(RenderTask.job_id == job_id)
            .order_by(TaskAttempt.attempt_id.desc())
            .limit(200)
        ).all()
    )
    return [
        {
            "attempt_id": att.attempt_id,
            "task_id": att.task_id,
            "frame_number": frame_number,
            "worker_id": att.worker_id,
            "status": att.status,
            "assigned_scheduler": att.assigned_scheduler,
            "duration": att.duration,
            "error": att.error,
            "queue_state": att.queue_state,
            "started_at": att.started_at.isoformat() if att.started_at else None,
            "finished_at": att.finished_at.isoformat() if att.finished_at else None,
        }
        for att, frame_number in rows
    ]


@router.get(
    "/{job_id}/frames",
    summary="List available rendered PNG frames for a job (owner or admin)",
)
def list_job_frames(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    get_job_for_user(db, job_id, current_user)
    tasks = list_tasks_for_job(db, job_id, current_user)
    frames_root = get_settings().resolved_frames_dir.resolve()
    items: list[dict] = []
    for task in tasks:
        available = False
        size_bytes = None
        if task.output_path:
            p = Path(task.output_path).resolve()
            if p.is_relative_to(frames_root) and p.exists() and p.is_file():
                available = True
                size_bytes = p.stat().st_size
        items.append(
            {
                "task_id": task.task_id,
                "frame_number": task.frame_number,
                "status": task.status.value,
                "available": available,
                "size_bytes": size_bytes,
                "preview_url": f"/jobs/{job_id}/frames/{task.frame_number}" if available else None,
            }
        )
    return items


@router.get(
    "/{job_id}/frames/{frame_number}",
    summary="Stream a single rendered PNG frame preview to the job owner or admin",
)
def get_job_frame_preview(
    job_id: int,
    frame_number: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    from sqlalchemy import select
    from backend.models.tables import RenderTask
    from backend.services.errors import NotFoundError

    get_job_for_user(db, job_id, current_user)
    task = db.scalar(
        select(RenderTask).where(
            RenderTask.job_id == job_id,
            RenderTask.frame_number == frame_number,
        )
    )
    if task is None or not task.output_path:
        raise NotFoundError(f"Frame {frame_number} not available for job {job_id}.", code="frame_not_found")

    frames_root = get_settings().resolved_frames_dir.resolve()
    target = Path(task.output_path).resolve()
    if not target.is_relative_to(frames_root) or not target.exists() or not target.is_file():
        raise NotFoundError(f"Frame file {frame_number} not found.", code="frame_file_not_found")

    return FileResponse(path=str(target), media_type="image/png", filename=f"frame_{frame_number:04d}.png")


@router.get(
    "/{job_id}/ect-decisions",
    response_model=list[ECTDecisionResponse],
    summary="Return persisted ECT candidate-worker scheduling decisions for a job (owner or admin)",
)
def get_job_ect_decisions(
    job_id: int,
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ECTDecisionResponse]:
    from sqlalchemy import select
    from backend.models.tables import ECTDecision, RenderTask

    get_job_for_user(db, job_id, current_user)
    rows = list(
        db.execute(
            select(ECTDecision, RenderTask.frame_number)
            .join(RenderTask, ECTDecision.task_id == RenderTask.task_id)
            .where(ECTDecision.job_id == job_id)
            .order_by(ECTDecision.decision_id.desc())
            .limit(limit)
        ).all()
    )
    return [
        ECTDecisionResponse(
            decision_id=dec.decision_id,
            job_id=dec.job_id,
            task_id=dec.task_id,
            frame_number=frame_number,
            candidate_worker_id=dec.candidate_worker_id,
            selected_worker_id=dec.selected_worker_id,
            is_selected=dec.is_selected,
            queue_workload_seconds=dec.queue_workload_seconds,
            predicted_render_seconds=dec.predicted_render_seconds,
            transfer_overhead_seconds=dec.transfer_overhead_seconds,
            estimated_completion_time=dec.estimated_completion_time,
            model_version=dec.model_version,
            decided_at=dec.decided_at,
        )
        for dec, frame_number in rows
    ]
