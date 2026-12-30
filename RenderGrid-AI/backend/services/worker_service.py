"""Master-side service for worker registration, detailed metrics, scheduler-aware claiming, and frame submission."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

from typing import Any

from fastapi import UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from backend.config import get_settings
from backend.logging_config import setup_logging
from backend.models.enums import JobStatus, TaskStatus, WorkerStatus
from backend.models.tables import (
    ECTDecision,
    MLPrediction,
    Project,
    RenderJob,
    RenderTask,
    ResourceMetric,
    TaskAttempt,
    Worker,
)
from backend.scheduler import (
    EligibilityPolicy,
    TaskSnapshot,
    WorkerSnapshot,
    compute_remaining_queue_time,
    filter_eligible_workers,
    get_scheduler,
    load_worker_overhead_map,
    update_worker_overhead_d,
)
from machine_learning.predict import get_predictor
from backend.schemas.worker import (
    ClaimedTaskPayload,
    LatestMetricResponse,
    TaskFailRequest,
    WorkerHeartbeatRequest,
    WorkerRegisterRequest,
    WorkerResponse,
)
from backend.services.checksum_service import compute_sha256
from backend.services.errors import ConflictError, NotFoundError, ValidationAppError
from backend.services.queue_service import enqueue_task_ids_unique, queue_length
from backend.services.recovery import ensure_utc, master_utcnow, requeue_or_fail_task
from backend.services.status_service import transition_job_status, transition_task_status
from backend.services.worker_state import transition_worker_status
from render_engine.frame_validator import validate_png_frame

logger = setup_logging("rendergrid.worker_service")

UPLOAD_CHUNK_BYTES = 1024 * 1024
VERSION_PAIR_RE = re.compile(r"(\d+\.\d+)")


def _normalize_blender_version(raw: str) -> str:
    """Normalize '4.2.3 LTS' / 'Blender 4.2.1' -> '4.2' for consistent LAN matching."""
    match = VERSION_PAIR_RE.search(raw)
    return match.group(1) if match else raw.strip().lower()


def _find_assets_zip(blend_path: str) -> Path | None:
    parent = Path(blend_path).resolve().parent
    if not parent.exists():
        return None
    zips = sorted(parent.glob("*.zip"))
    return zips[0] if zips else None


def register_worker(db: Session, payload: WorkerRegisterRequest) -> Worker:
    """Register or re-register a worker by hostname without creating duplicates."""
    settings = get_settings()
    expected_version = _normalize_blender_version(settings.master_blender_version)
    worker_version = _normalize_blender_version(payload.blender_version)
    if worker_version != expected_version:
        raise ConflictError(
            f"Blender version mismatch: worker reported '{payload.blender_version}', "
            f"master requires '{settings.master_blender_version}'.",
            code="blender_version_mismatch",
        )

    hardware_info = {
        "os": payload.os,
        "cpu_model": payload.cpu_model,
        "cpu_cores": payload.cpu_cores,
        "total_ram_gb": payload.total_ram_gb,
        "gpu_model": payload.gpu_model,
        "gpu_vram_mb": payload.gpu_vram_mb,
        "blender_version": payload.blender_version,
        "cpu_benchmark": payload.cpu_benchmark,
        "gpu_benchmark": payload.gpu_benchmark,
    }
    now = datetime.now(timezone.utc)

    existing = db.scalar(select(Worker).where(Worker.hostname == payload.hostname))
    if existing is not None:
        existing.ip_address = payload.ip_address
        existing.hardware = hardware_info
        transition_worker_status(existing, WorkerStatus.IDLE)
        existing.last_seen = now
        existing.needs_reregister = 0
        db.commit()
        db.refresh(existing)
        logger.info("Worker re-registered: id=%d host=%s", existing.worker_id, existing.hostname)
        return existing

    worker = Worker(
        hostname=payload.hostname,
        ip_address=payload.ip_address,
        hardware=hardware_info,
        status=WorkerStatus.IDLE,
        last_seen=now,
        needs_reregister=0,
    )
    db.add(worker)
    db.commit()
    db.refresh(worker)
    logger.info("Worker registered: id=%d host=%s", worker.worker_id, worker.hostname)
    return worker


def record_heartbeat(db: Session, payload: WorkerHeartbeatRequest) -> tuple[Worker, dict[str, object]]:
    """Update worker status/last_seen, record metrics, and return cancel/reregister directives."""
    worker = db.scalar(select(Worker).where(Worker.worker_id == payload.worker_id))
    if worker is None:
        raise NotFoundError(f"Worker {payload.worker_id} not found.", code="worker_not_found")

    now = master_utcnow()
    came_back_from_offline = worker.status == WorkerStatus.OFFLINE
    if came_back_from_offline:
        # Returning offline worker must re-register cleanly and never keeps old tasks.
        worker.needs_reregister = 1
        target_status = WorkerStatus.IDLE if payload.status == WorkerStatus.BUSY else payload.status
        transition_worker_status(worker, target_status)
        logger.info(
            "Offline worker returned via heartbeat: worker_id=%d host=%s (reregister_required=True)",
            worker.worker_id,
            worker.hostname,
        )
    else:
        transition_worker_status(worker, payload.status)

    worker.last_seen = now

    metric = ResourceMetric(
        worker_id=worker.worker_id,
        cpu=payload.cpu,
        cpu_per_core=payload.cpu_per_core,
        cpu_freq_mhz=payload.cpu_freq_mhz,
        gpu=payload.gpu,
        gpu_name=payload.gpu_name,
        gpu_vram_used_mb=payload.gpu_vram_used_mb,
        gpu_vram_total_mb=payload.gpu_vram_total_mb,
        gpu_temp_c=payload.gpu_temp_c,
        ram=payload.ram,
        ram_total_gb=payload.ram_total_gb,
        ram_available_gb=payload.ram_available_gb,
        disk_free_gb=payload.disk_free_gb,
        network_latency_ms=payload.network_latency_ms,
        timestamp=now,
    )
    db.add(metric)

    # Report cancelled jobs/tasks this worker touched so it can kill Blender immediately.
    cancelled_rows = db.execute(
        select(RenderTask.job_id, RenderTask.task_id)
        .join(TaskAttempt, TaskAttempt.task_id == RenderTask.task_id)
        .where(
            TaskAttempt.worker_id == worker.worker_id,
            RenderTask.status == TaskStatus.CANCELLED,
            TaskAttempt.status == "cancelled",
        )
    ).all()
    cancel_job_ids = sorted({int(row[0]) for row in cancelled_rows})
    cancel_task_ids = sorted({int(row[1]) for row in cancelled_rows})

    db.commit()
    db.refresh(worker)
    signals = {
        "reregister_required": bool(worker.needs_reregister),
        "cancel_job_ids": cancel_job_ids,
        "cancel_task_ids": cancel_task_ids,
    }
    return worker, signals


def list_workers_with_metrics(db: Session) -> list[WorkerResponse]:
    """Return all registered workers along with each worker's latest ResourceMetric."""
    workers = list(db.scalars(select(Worker).order_by(Worker.worker_id.asc())).all())
    results: list[WorkerResponse] = []
    for worker in workers:
        latest = db.scalar(
            select(ResourceMetric)
            .where(ResourceMetric.worker_id == worker.worker_id)
            .order_by(ResourceMetric.timestamp.desc(), ResourceMetric.metric_id.desc())
            .limit(1)
        )
        results.append(
            WorkerResponse(
                worker_id=worker.worker_id,
                hostname=worker.hostname,
                ip_address=worker.ip_address,
                hardware=worker.hardware or {},
                status=worker.status,
                last_seen=worker.last_seen,
                latest_metric=LatestMetricResponse.model_validate(latest) if latest else None,
            )
        )
    return results


def build_worker_snapshots(db: Session) -> list[WorkerSnapshot]:
    """Construct scheduler WorkerSnapshot objects from DB workers, latest metrics, and active counts."""
    workers = list(db.scalars(select(Worker).order_by(Worker.worker_id.asc())).all())
    active_rows = db.execute(
        select(RenderTask.worker_id, func.count(RenderTask.task_id))
        .where(RenderTask.status == TaskStatus.RUNNING, RenderTask.worker_id.is_not(None))
        .group_by(RenderTask.worker_id)
    ).all()
    active_counts = {int(wid): int(cnt) for wid, cnt in active_rows if wid is not None}

    snapshots: list[WorkerSnapshot] = []
    for worker in workers:
        hw = worker.hardware or {}
        latest = db.scalar(
            select(ResourceMetric)
            .where(ResourceMetric.worker_id == worker.worker_id)
            .order_by(ResourceMetric.timestamp.desc(), ResourceMetric.metric_id.desc())
            .limit(1)
        )
        has_gpu = bool(
            hw.get("gpu_model")
            or (latest is not None and (latest.gpu_name or latest.gpu_vram_total_mb))
        )
        snapshots.append(
            WorkerSnapshot(
                worker_id=worker.worker_id,
                hostname=worker.hostname,
                status=worker.status,
                blender_version=str(hw.get("blender_version") or ""),
                cpu_cores=int(hw.get("cpu_cores") or 1),
                cpu_benchmark=(
                    float(hw["cpu_benchmark"]) if hw.get("cpu_benchmark") is not None else None
                ),
                gpu_benchmark=(
                    float(hw["gpu_benchmark"]) if hw.get("gpu_benchmark") is not None else None
                ),
                has_gpu=has_gpu,
                cpu_usage=float(latest.cpu) if latest is not None else 0.0,
                ram_available_gb=(
                    float(latest.ram_available_gb)
                    if (latest is not None and latest.ram_available_gb is not None)
                    else None
                ),
                total_ram_gb=float(hw.get("total_ram_gb") or 0.0),
                active_task_count=active_counts.get(worker.worker_id, 0),
                hardware=hw,
            )
        )
    return snapshots


def _safe_redis_qlen(redis_client) -> int | None:
    try:
        return queue_length(redis_client=redis_client)
    except Exception:
        return None


def _extract_job_task_features(job: RenderJob) -> dict[str, Any]:
    """Build task/scene feature dict from job metadata and project analysis."""
    feats = dict(job.scene_features or (job.project.analysis_metadata if job.project else {}) or {})
    feats.setdefault("render_engine", job.engine)
    feats.setdefault("render_device", job.device)
    feats.setdefault("samples", job.samples)
    feats.setdefault("resolution_width", job.resolution_x)
    feats.setdefault("resolution_height", job.resolution_y)
    return feats


def _compute_worker_queue_q_map(
    db: Session,
    worker_ids: list[int],
    default_pred_seconds: float,
) -> dict[int, float]:
    """Compute remaining predicted queue time Q_j for each eligible worker."""
    if not worker_ids:
        return {}
    now = datetime.now(timezone.utc)
    running_tasks = list(
        db.scalars(
            select(RenderTask).where(
                RenderTask.status == TaskStatus.RUNNING,
                RenderTask.worker_id.in_(worker_ids),
            )
        ).all()
    )
    by_worker: dict[int, list[RenderTask]] = {wid: [] for wid in worker_ids}
    for task in running_tasks:
        if task.worker_id is not None:
            by_worker.setdefault(task.worker_id, []).append(task)

    queue_map: dict[int, float] = {}
    for wid in worker_ids:
        active = by_worker.get(wid, [])
        if not active:
            queue_map[wid] = 0.0
            continue
        remaining_items: list[tuple[float, float]] = []
        for task in active:
            pred_row = db.scalar(
                select(MLPrediction)
                .where(MLPrediction.task_id == task.task_id, MLPrediction.worker_id == wid)
                .order_by(MLPrediction.prediction_id.desc())
                .limit(1)
            )
            pred_val = float(pred_row.predicted_time) if pred_row is not None else float(default_pred_seconds)
            attempt_row = db.scalar(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task.task_id, TaskAttempt.worker_id == wid)
                .order_by(TaskAttempt.attempt_id.desc())
                .limit(1)
            )
            elapsed = 0.0
            if attempt_row is not None and attempt_row.started_at is not None:
                started = attempt_row.started_at
                if started.tzinfo is None:
                    started = started.replace(tzinfo=timezone.utc)
                elapsed = max(0.0, (now - started).total_seconds())
            remaining_items.append((pred_val, elapsed))

        # Subtract elapsed time on the first running task; treat any additional active tasks as queued.
        first_pred, first_elapsed = remaining_items[0]
        extra_preds = [item[0] for item in remaining_items[1:]]
        queue_map[wid] = compute_remaining_queue_time(
            queued_predicted_times=extra_preds,
            running_predicted_time=first_pred,
            running_elapsed_seconds=first_elapsed,
        )
    return queue_map


def claim_next_task(
    db: Session,
    worker_id: int,
    redis_client=None,
) -> ClaimedTaskPayload | None:
    """Use the active scheduler + atomic conditional SQL UPDATE to claim a task safely."""
    settings = get_settings()
    worker = db.scalar(select(Worker).where(Worker.worker_id == worker_id))
    if worker is None:
        raise NotFoundError(f"Worker {worker_id} not found.", code="worker_not_found")

    worker_snapshots = build_worker_snapshots(db)
    requester = next((w for w in worker_snapshots if w.worker_id == worker_id), None)
    if requester is None:
        return None

    # Gather running jobs and their pending tasks in FIFO job/frame order.
    pending_tasks = list(
        db.scalars(
            select(RenderTask)
            .join(RenderJob, RenderTask.job_id == RenderJob.job_id)
            .options(joinedload(RenderTask.job).joinedload(RenderJob.project))
            .where(
                RenderJob.status == JobStatus.RUNNING,
                RenderTask.status == TaskStatus.PENDING,
            )
            .order_by(RenderTask.job_id.asc(), RenderTask.frame_number.asc())
        ).all()
    )
    if not pending_tasks:
        return None

    # Group by job so each job honors its own scheduler_mode (or .env default).
    tasks_by_job: dict[int, list[RenderTask]] = {}
    for task in pending_tasks:
        tasks_by_job.setdefault(task.job_id, []).append(task)

    for job_id, job_tasks in tasks_by_job.items():
        job = job_tasks[0].job
        mode = (job.scheduler_mode or settings.scheduler_mode).strip().lower()
        require_gpu = job.device.upper() != "CPU"

        policy = EligibilityPolicy(
            max_cpu_percent=settings.worker_max_cpu_percent,
            min_free_ram_gb=settings.worker_min_free_ram_gb,
            required_blender_version=settings.master_blender_version,
            require_gpu=require_gpu,
        )
        eligible = filter_eligible_workers(worker_snapshots, policy)
        if not any(w.worker_id == worker_id for w in eligible):
            continue

        # Prefer a different worker for retries whenever another eligible worker exists.
        candidate_tasks = job_tasks
        sched_eligible = eligible
        if len(eligible) > 1:
            preferred = [t for t in job_tasks if t.last_failed_worker_id != worker_id]
            if preferred:
                candidate_tasks = preferred
            else:
                continue
            failed_ids = {t.last_failed_worker_id for t in candidate_tasks if t.last_failed_worker_id is not None}
            if len(candidate_tasks) == 1 and failed_ids:
                healthy = [w for w in eligible if w.worker_id not in failed_ids]
                if healthy:
                    sched_eligible = healthy

        scheduler = get_scheduler(mode, settings=settings)
        task_snaps = [
            TaskSnapshot(
                task_id=t.task_id,
                job_id=t.job_id,
                frame_number=t.frame_number,
                device=job.device,
                static_ranges=job.static_ranges,
            )
            for t in candidate_tasks
        ]
        ctx: dict[str, Any] = {"db": db, "static_ranges": job.static_ranges}
        if scheduler.mode == "ml_ect":
            job_feats = _extract_job_task_features(job)
            raw_overhead = load_worker_overhead_map(db, settings.ml_default_overhead_d_seconds)
            overhead_int_map = {
                int(k): v for k, v in raw_overhead.items() if str(k).isdigit()
            }
            ctx["task_features_map"] = {t.task_id: job_feats for t in job_tasks}
            ctx["worker_queue_q"] = _compute_worker_queue_q_map(
                db,
                [w.worker_id for w in sched_eligible],
                default_pred_seconds=settings.ml_min_prediction_seconds,
            )
            ctx["worker_overhead_d"] = overhead_int_map
            ctx["prediction_cache"] = {}

        chosen_snap = scheduler.select_task(
            worker=requester,
            pending_tasks=task_snaps,
            eligible_workers=sched_eligible,
            context=ctx,
        )
        if chosen_snap is None:
            continue

        # Atomic conditional UPDATE guarantees zero duplicate claims under concurrency.
        update_stmt = (
            update(RenderTask)
            .where(RenderTask.task_id == chosen_snap.task_id, RenderTask.status == TaskStatus.PENDING)
            .values(status=TaskStatus.RUNNING, worker_id=worker_id)
        )
        result = db.execute(update_stmt)
        if result.rowcount != 1:
            db.rollback()
            continue

        task = db.scalar(
            select(RenderTask)
            .options(joinedload(RenderTask.job).joinedload(RenderJob.project))
            .where(RenderTask.task_id == chosen_snap.task_id)
        )
        if task is None:
            db.rollback()
            continue

        now = master_utcnow()
        if task.detected_at is not None and task.recovery_latency_seconds is None:
            detected = ensure_utc(task.detected_at)
            if detected is not None:
                task.recovery_latency_seconds = round(max(0.0, (now - detected).total_seconds()), 4)
                logger.info(
                    "Recovery claim recorded: task=%d reassigned_to=%d recovery_latency=%.3fs",
                    task.task_id,
                    worker_id,
                    task.recovery_latency_seconds,
                )

        queue_snapshot: dict[str, Any] = {
            "job_id": job_id,
            "pending_in_job": max(0, len(job_tasks) - 1),
            "pending_total": max(0, len(pending_tasks) - 1),
            "redis_queue_length": _safe_redis_qlen(redis_client),
            "eligible_worker_ids": [w.worker_id for w in eligible],
            "requester_cpu_usage": requester.cpu_usage,
            "requester_ram_available_gb": requester.ram_available_gb,
        }
        if scheduler.mode == "ml_ect" and ctx.get("last_ect_scores"):
            queue_snapshot["ect_scores"] = ctx["last_ect_scores"]

        attempt = TaskAttempt(
            task_id=task.task_id,
            worker_id=worker_id,
            assigned_scheduler=scheduler.mode,
            queue_state=queue_snapshot,
            status="running",
            started_at=now,
        )
        db.add(attempt)

        if scheduler.mode == "ml_ect":
            cached_pred = ctx.get("prediction_cache", {}).get((task.task_id, worker_id))
            predictor = get_predictor()
            model_version = (
                predictor.model_version if (predictor is not None and predictor.is_available) else None
            )
            if cached_pred is not None and model_version is not None:
                db.add(
                    MLPrediction(
                        task_id=task.task_id,
                        worker_id=worker_id,
                        predicted_time=float(cached_pred),
                        model_version=model_version,
                        created_at=now,
                    )
                )
            for score in ctx.get("last_ect_scores") or []:
                cand_id = score.get("worker_id")
                db.add(
                    ECTDecision(
                        job_id=task.job_id,
                        task_id=task.task_id,
                        candidate_worker_id=int(cand_id) if cand_id is not None else None,
                        selected_worker_id=worker_id,
                        is_selected=(cand_id == worker_id),
                        queue_workload_seconds=float(score.get("Q_j", 0.0)),
                        predicted_render_seconds=float(score.get("T_hat_ij", 0.0)),
                        transfer_overhead_seconds=float(score.get("D_ij", 0.0)),
                        estimated_completion_time=float(score.get("ECT_ij", 0.0)),
                        model_version=model_version,
                        decided_at=now,
                    )
                )

        transition_worker_status(worker, WorkerStatus.BUSY)
        worker.last_seen = now
        db.commit()
        db.refresh(attempt)

        project: Project = task.job.project
        blend_path = Path(project.file_path).resolve()
        blend_checksum = compute_sha256(blend_path) if blend_path.exists() else ""

        assets_zip = _find_assets_zip(project.file_path)
        assets_checksum = compute_sha256(assets_zip) if assets_zip else None

        return ClaimedTaskPayload(
            task_id=task.task_id,
            job_id=task.job_id,
            frame_number=task.frame_number,
            attempt_id=attempt.attempt_id,
            project_id=project.project_id,
            project_filename=blend_path.name,
            project_checksum=blend_checksum,
            project_download_url=f"/projects/{project.project_id}/download?kind=blend",
            assets_download_url=(
                f"/projects/{project.project_id}/download?kind=assets" if assets_zip else None
            ),
            assets_checksum=assets_checksum,
            assigned_scheduler=scheduler.mode,
            render_settings={
                "engine": task.job.engine,
                "device": task.job.device,
                "samples": task.job.samples,
                "resolution_x": task.job.resolution_x,
                "resolution_y": task.job.resolution_y,
            },
        )

    return None


async def complete_task(
    db: Session,
    task_id: int,
    worker_id: int,
    duration_seconds: float,
    device_used: str,
    frame_file: UploadFile,
    attempt_id: int | None = None,
    transfer_time_d: float | None = None,
) -> tuple[str, str]:
    """Validate uploaded PNG frame, store it on master, and close task/attempt safely."""
    task = db.scalar(
        select(RenderTask)
        .options(joinedload(RenderTask.job))
        .where(RenderTask.task_id == task_id)
    )
    if task is None:
        await frame_file.close()
        raise NotFoundError(f"Task {task_id} not found.", code="task_not_found")

    if task.status == TaskStatus.COMPLETED:
        await frame_file.close()
        logger.warning(
            "Discarding duplicate complete submission for already-completed task=%d worker=%d attempt=%s",
            task_id,
            worker_id,
            attempt_id,
        )
        return "duplicate_ignored", task.job.status.value

    if task.status != TaskStatus.RUNNING or task.worker_id != worker_id:
        await frame_file.close()
        if attempt_id is not None:
            stale = db.scalar(
                select(TaskAttempt).where(
                    TaskAttempt.attempt_id == attempt_id,
                    TaskAttempt.task_id == task_id,
                )
            )
            if stale is not None and stale.status == "running":
                stale.status = "discarded_late"
                stale.error = "late_submission_after_reassignment"
                stale.finished_at = master_utcnow()
                db.commit()
        logger.warning(
            "Discarding late/unassigned result for task=%d worker=%d (status=%s owner=%s attempt=%s)",
            task_id,
            worker_id,
            task.status.value,
            task.worker_id,
            attempt_id,
        )
        return "discarded_late", task.job.status.value

    # Reject stale attempt IDs explicitly even if the same worker re-claimed the task.
    attempt: TaskAttempt | None = None
    if attempt_id is not None:
        attempt = db.scalar(
            select(TaskAttempt).where(
                TaskAttempt.attempt_id == attempt_id,
                TaskAttempt.task_id == task_id,
                TaskAttempt.worker_id == worker_id,
            )
        )
        if attempt is None or attempt.status != "running":
            await frame_file.close()
            logger.warning(
                "Rejecting stale attempt submission for task=%d worker=%d attempt=%d",
                task_id,
                worker_id,
                attempt_id,
            )
            return "discarded_late", task.job.status.value
    else:
        attempt = db.scalar(
            select(TaskAttempt)
            .where(
                TaskAttempt.task_id == task_id,
                TaskAttempt.worker_id == worker_id,
                TaskAttempt.status == "running",
            )
            .order_by(TaskAttempt.attempt_id.desc())
            .limit(1)
        )

    frames_root = get_settings().resolved_frames_dir.resolve()
    job_dir = (frames_root / str(task.job_id)).resolve()
    if not job_dir.is_relative_to(frames_root):
        await frame_file.close()
        raise ValidationAppError("Invalid job output directory.", code="path_traversal_blocked")
    job_dir.mkdir(parents=True, exist_ok=True)

    target_name = f"frame_{task.frame_number:04d}.png"
    target_path = (job_dir / target_name).resolve()
    temp_path = (job_dir / f".{target_name}.{worker_id}.{attempt_id or 0}.tmp").resolve()
    if not target_path.is_relative_to(job_dir) or not temp_path.is_relative_to(job_dir):
        await frame_file.close()
        raise ValidationAppError("Invalid frame output path.", code="path_traversal_blocked")

    try:
        with temp_path.open("wb") as out_file:
            while True:
                chunk = await frame_file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                out_file.write(chunk)
    finally:
        await frame_file.close()

    valid, err_msg = validate_png_frame(temp_path, allowed_root=frames_root)
    if not valid:
        temp_path.unlink(missing_ok=True)
        raise ValidationAppError(
            err_msg or "Uploaded frame is not a valid PNG image.",
            code="invalid_frame_image",
        )

    # Atomic conditional UPDATE ensures two concurrent completes can NEVER both succeed.
    now = master_utcnow()
    win_stmt = (
        update(RenderTask)
        .where(
            RenderTask.task_id == task_id,
            RenderTask.status == TaskStatus.RUNNING,
            RenderTask.worker_id == worker_id,
        )
        .values(
            status=TaskStatus.COMPLETED,
            duration_seconds=duration_seconds,
            device_used=device_used,
            output_path=str(target_path),
            error_message=None,
        )
    )
    win_result = db.execute(win_stmt)
    if win_result.rowcount != 1:
        temp_path.unlink(missing_ok=True)
        if attempt is not None:
            attempt.status = "discarded_late"
            attempt.error = "lost_completion_race"
            attempt.finished_at = now
        db.commit()
        logger.warning(
            "Discarded late completion that lost atomic race: task=%d worker=%d attempt=%s",
            task_id,
            worker_id,
            attempt_id,
        )
        return "discarded_late", task.job.status.value

    temp_path.replace(target_path)

    if attempt is not None:
        attempt.status = "completed"
        attempt.duration = duration_seconds
        attempt.error = None
        attempt.finished_at = now

    # Record live feedback in ML_PREDICTIONS so GET /ml/accuracy tracks running error.
    pred_record = db.scalar(
        select(MLPrediction)
        .where(
            MLPrediction.task_id == task_id,
            MLPrediction.worker_id == worker_id,
            MLPrediction.actual_time.is_(None),
        )
        .order_by(MLPrediction.prediction_id.desc())
        .limit(1)
    )
    if pred_record is None:
        pred_record = db.scalar(
            select(MLPrediction)
            .where(MLPrediction.task_id == task_id, MLPrediction.worker_id == worker_id)
            .order_by(MLPrediction.prediction_id.desc())
            .limit(1)
        )
    if pred_record is not None:
        pred_record.actual_time = duration_seconds

    if transfer_time_d is not None:
        update_worker_overhead_d(db, worker_id, transfer_time_d)

    db.refresh(task)
    task.job.device_used = device_used

    # Transition worker back to idle if it has no other active running task.
    worker = db.scalar(select(Worker).where(Worker.worker_id == worker_id))
    if worker is not None:
        active_for_worker = int(
            db.scalar(
                select(func.count(RenderTask.task_id)).where(
                    RenderTask.worker_id == worker_id,
                    RenderTask.status == TaskStatus.RUNNING,
                    RenderTask.task_id != task.task_id,
                )
            )
            or 0
        )
        if active_for_worker == 0:
            transition_worker_status(worker, WorkerStatus.IDLE)

    remaining = int(
        db.scalar(
            select(func.count(RenderTask.task_id)).where(
                RenderTask.job_id == task.job_id,
                RenderTask.status != TaskStatus.COMPLETED,
            )
        )
        or 0
    )
    if remaining == 0 and task.job.status == JobStatus.RUNNING:
        transition_job_status(task.job, JobStatus.RENDER_COMPLETE)

    db.commit()
    return "completed", task.job.status.value


def fail_and_requeue_task(
    db: Session,
    task_id: int,
    payload: TaskFailRequest,
    redis_client=None,
) -> tuple[str, str]:
    """Record failure on TaskAttempt and apply shared MAX_RETRIES policy."""
    settings = get_settings()
    task = db.scalar(
        select(RenderTask)
        .options(joinedload(RenderTask.job))
        .where(RenderTask.task_id == task_id)
    )
    if task is None:
        raise NotFoundError(f"Task {task_id} not found.", code="task_not_found")

    if task.status == TaskStatus.COMPLETED:
        return "already_completed", task.job.status.value
    if task.status == TaskStatus.CANCELLED:
        return "cancelled", task.job.status.value

    now = master_utcnow()
    attempt = None
    if payload.attempt_id is not None:
        attempt = db.scalar(
            select(TaskAttempt).where(
                TaskAttempt.attempt_id == payload.attempt_id, TaskAttempt.task_id == task_id
            )
        )
    if attempt is None:
        attempt = db.scalar(
            select(TaskAttempt)
            .where(TaskAttempt.task_id == task_id, TaskAttempt.worker_id == payload.worker_id)
            .order_by(TaskAttempt.attempt_id.desc())
            .limit(1)
        )
    if attempt is not None:
        attempt.status = "failed"
        attempt.error = payload.error_message
        attempt.duration = payload.duration_seconds
        attempt.finished_at = now

    outcome = requeue_or_fail_task(
        db=db,
        task=task,
        reason=payload.error_message,
        max_retries=settings.max_retries,
        detected_at=now,
        failed_worker_id=payload.worker_id,
        close_attempts=False,
    )

    worker = db.scalar(select(Worker).where(Worker.worker_id == payload.worker_id))
    if worker is not None:
        active_for_worker = int(
            db.scalar(
                select(func.count(RenderTask.task_id)).where(
                    RenderTask.worker_id == payload.worker_id,
                    RenderTask.status == TaskStatus.RUNNING,
                    RenderTask.task_id != task.task_id,
                )
            )
            or 0
        )
        if active_for_worker == 0:
            transition_worker_status(worker, WorkerStatus.IDLE)

    db.commit()

    if outcome == "requeued" and task.job.status != JobStatus.CANCELLED:
        try:
            enqueue_task_ids_unique([task.task_id], redis_client=redis_client)
        except Exception as exc:
            logger.warning("Could not re-queue failed task %d to Redis: %s", task.task_id, exc)

    return outcome, task.job.status.value
