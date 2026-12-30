"""Administrator-only system management, dependency health, logs, config, and storage routes."""

from __future__ import annotations

from collections import deque
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.api.deps import require_admin
from backend.config import PROJECT_ROOT, get_settings
from backend.database.session import get_db
from backend.models.enums import TaskStatus, UserRole
from backend.models.tables import RenderTask, User, Worker
from backend.schemas.auth import UserResponse
from backend.services.errors import ConflictError, NotFoundError
from backend.services.queue_service import get_redis_client
from machine_learning.predict import get_predictor

router = APIRouter(prefix="/admin", tags=["Admin"])

_SECRET_REDACTION_PATTERNS = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(X-Worker-Token['\":=\s]+)[A-Za-z0-9._\-]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"((?:password|secret_key|worker_api_key|api_key|token)['\":=\s]+)[^\s,'\";}]+", re.IGNORECASE), r"\1[REDACTED]"),
)


class AdminUserListResponse(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int


class AdminRoleUpdateRequest(BaseModel):
    role: UserRole


class DependencyProbe(BaseModel):
    name: str
    available: bool
    status: str
    detail: str


class AdminSystemHealthResponse(BaseModel):
    overall: str
    probes: list[DependencyProbe]


class AdminLogsResponse(BaseModel):
    available: bool
    line_count: int
    lines: list[str] = Field(default_factory=list)
    reason: str | None = None


class StorageBucket(BaseModel):
    name: str
    file_count: int
    total_bytes: int
    available: bool


class AdminStorageResponse(BaseModel):
    buckets: list[StorageBucket]
    total_bytes: int


class AdminConfigResponse(BaseModel):
    master_host: str
    master_port: int
    master_blender_version: str
    heartbeat_interval: int
    heartbeat_check_interval: int
    worker_timeout: int
    max_retries: int
    task_timeout_min_seconds: int
    task_timeout_multiplier: float
    ffmpeg_timeout_seconds: int
    video_codec: str
    video_pix_fmt: str
    scheduler_mode: str
    worker_max_cpu_percent: float
    worker_min_free_ram_gb: float
    metrics_retention_hours: int
    max_upload_mb: int
    cors_origins: list[str]
    ml_min_prediction_seconds: float
    ml_default_overhead_d_seconds: float
    ml_mape_epsilon: float


def _sanitize_log_line(line: str, secret_values: tuple[str, ...]) -> str:
    cleaned = line.rstrip("\r\n")
    for pattern, repl in _SECRET_REDACTION_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    for secret in secret_values:
        if secret and len(secret) >= 6:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def _probe_cli_version(name: str, executable: str, version_flag: str) -> DependencyProbe:
    resolved = shutil.which(executable)
    if not resolved:
        return DependencyProbe(
            name=name,
            available=False,
            status="unavailable",
            detail=f"Executable '{executable}' not found on PATH.",
        )
    try:
        proc = subprocess.run(
            [resolved, version_flag],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        first_line = (proc.stdout or proc.stderr or "").splitlines()
        detail = first_line[0].strip()[:160] if first_line else f"Detected (exit {proc.returncode})"
        return DependencyProbe(
            name=name,
            available=proc.returncode == 0,
            status="ok" if proc.returncode == 0 else "error",
            detail=detail,
        )
    except Exception as exc:
        return DependencyProbe(
            name=name,
            available=False,
            status="error",
            detail=f"Probe failed: {type(exc).__name__}",
        )


def _measure_dir(name: str, root: Path) -> StorageBucket:
    resolved = root.resolve()
    if not resolved.exists() or not resolved.is_dir():
        return StorageBucket(name=name, file_count=0, total_bytes=0, available=False)
    count = 0
    total = 0
    for entry in resolved.rglob("*"):
        if entry.is_file():
            try:
                count += 1
                total += entry.stat().st_size
            except OSError:
                continue
    return StorageBucket(name=name, file_count=count, total_bytes=total, available=True)


@router.get("/users", response_model=AdminUserListResponse, summary="List users (admin only)")
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminUserListResponse:
    total = int(db.scalar(select(func.count(User.user_id))) or 0)
    offset = (page - 1) * page_size
    rows = list(
        db.scalars(
            select(User)
            .order_by(User.user_id.asc())
            .offset(offset)
            .limit(page_size)
        ).all()
    )
    return AdminUserListResponse(
        items=[UserResponse.model_validate(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch(
    "/users/{user_id}/role",
    response_model=UserResponse,
    summary="Update a user role (admin only)",
)
def update_user_role(
    user_id: int,
    payload: AdminRoleUpdateRequest,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    target = db.scalar(select(User).where(User.user_id == user_id))
    if target is None:
        raise NotFoundError(f"User {user_id} not found.", code="user_not_found")

    if target.role == UserRole.ADMIN and payload.role != UserRole.ADMIN:
        admin_count = int(
            db.scalar(select(func.count(User.user_id)).where(User.role == UserRole.ADMIN)) or 0
        )
        if admin_count <= 1:
            raise ConflictError(
                "Cannot demote the last remaining administrator account.",
                code="last_admin_protected",
            )
        if target.user_id == current_admin.user_id:
            raise ConflictError(
                "Administrators cannot demote their own active session.",
                code="self_demotion_blocked",
            )

    target.role = payload.role
    db.commit()
    db.refresh(target)
    return UserResponse.model_validate(target)


@router.delete(
    "/workers/{worker_id}",
    summary="Remove an idle or offline worker record (admin only)",
)
def remove_worker(
    worker_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    worker = db.scalar(select(Worker).where(Worker.worker_id == worker_id))
    if worker is None:
        raise NotFoundError(f"Worker {worker_id} not found.", code="worker_not_found")

    running_count = int(
        db.scalar(
            select(func.count(RenderTask.task_id)).where(
                RenderTask.worker_id == worker_id,
                RenderTask.status == TaskStatus.RUNNING,
            )
        )
        or 0
    )
    if running_count > 0:
        raise ConflictError(
            f"Worker {worker_id} still has {running_count} running task(s).",
            code="worker_has_running_tasks",
        )

    db.delete(worker)
    db.commit()
    return {"deleted": True, "worker_id": worker_id}


@router.get(
    "/system-health",
    response_model=AdminSystemHealthResponse,
    summary="Probe database, Redis, Blender, FFmpeg, ffprobe, and ML model availability",
)
def get_system_health(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminSystemHealthResponse:
    settings = get_settings()
    probes: list[DependencyProbe] = []

    try:
        db.execute(text("SELECT 1"))
        probes.append(DependencyProbe(name="SQLite Database", available=True, status="ok", detail="SELECT 1 succeeded."))
    except Exception as exc:
        probes.append(
            DependencyProbe(
                name="SQLite Database",
                available=False,
                status="error",
                detail=f"Database query failed: {type(exc).__name__}",
            )
        )

    try:
        redis_client = get_redis_client()
        ok = bool(redis_client.ping())
        probes.append(
            DependencyProbe(
                name="Redis Queue",
                available=ok,
                status="ok" if ok else "error",
                detail="PING returned PONG." if ok else "Redis PING returned False.",
            )
        )
    except Exception as exc:
        probes.append(
            DependencyProbe(
                name="Redis Queue",
                available=False,
                status="unavailable",
                detail=f"Redis unreachable: {type(exc).__name__}",
            )
        )

    probes.append(_probe_cli_version("Blender CLI", settings.blender_path, "--version"))
    probes.append(_probe_cli_version("FFmpeg", settings.ffmpeg_path, "-version"))
    probes.append(_probe_cli_version("ffprobe", settings.ffprobe_path, "-version"))

    predictor = get_predictor()
    if predictor is not None and predictor.is_available:
        probes.append(
            DependencyProbe(
                name="ML Predictor",
                available=True,
                status="ok",
                detail=f"Loaded model version: {predictor.model_version}",
            )
        )
    else:
        probes.append(
            DependencyProbe(
                name="ML Predictor",
                available=False,
                status="unavailable",
                detail="Model artifact not loaded; ml_ect uses resource-aware fallback.",
            )
        )

    overall = "ok" if all(p.available for p in probes[:2]) else "degraded"
    return AdminSystemHealthResponse(overall=overall, probes=probes)


@router.get("/logs", response_model=AdminLogsResponse, summary="Tail sanitized master log lines")
def get_sanitized_logs(
    lines: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_admin),
) -> AdminLogsResponse:
    settings = get_settings()
    project_root = PROJECT_ROOT.resolve()
    raw_log = Path(settings.log_file)
    log_path = (raw_log if raw_log.is_absolute() else (project_root / raw_log)).resolve()

    if not log_path.is_relative_to(project_root):
        return AdminLogsResponse(
            available=False,
            line_count=0,
            reason="Configured log path is outside the project directory.",
        )
    if not log_path.exists() or not log_path.is_file():
        return AdminLogsResponse(
            available=False,
            line_count=0,
            reason="Master log file has not been created yet.",
        )

    secrets_to_mask = (settings.secret_key, settings.worker_api_key)
    buf: deque[str] = deque(maxlen=lines)
    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            buf.append(_sanitize_log_line(line, secrets_to_mask))
    out = list(buf)
    return AdminLogsResponse(available=True, line_count=len(out), lines=out)


@router.get(
    "/config",
    response_model=AdminConfigResponse,
    summary="Return safe non-secret runtime settings (admin only)",
)
def get_safe_config(_: User = Depends(require_admin)) -> AdminConfigResponse:
    s = get_settings()
    return AdminConfigResponse(
        master_host=s.master_host,
        master_port=s.master_port,
        master_blender_version=s.master_blender_version,
        heartbeat_interval=s.heartbeat_interval,
        heartbeat_check_interval=s.heartbeat_check_interval,
        worker_timeout=s.worker_timeout,
        max_retries=s.max_retries,
        task_timeout_min_seconds=s.task_timeout_min_seconds,
        task_timeout_multiplier=s.task_timeout_multiplier,
        ffmpeg_timeout_seconds=s.ffmpeg_timeout_seconds,
        video_codec=s.video_codec,
        video_pix_fmt=s.video_pix_fmt,
        scheduler_mode=s.scheduler_mode,
        worker_max_cpu_percent=s.worker_max_cpu_percent,
        worker_min_free_ram_gb=s.worker_min_free_ram_gb,
        metrics_retention_hours=s.metrics_retention_hours,
        max_upload_mb=s.max_upload_mb,
        cors_origins=list(s.cors_origins),
        ml_min_prediction_seconds=s.ml_min_prediction_seconds,
        ml_default_overhead_d_seconds=s.ml_default_overhead_d_seconds,
        ml_mape_epsilon=s.ml_mape_epsilon,
    )


@router.get(
    "/storage",
    response_model=AdminStorageResponse,
    summary="Summarize managed storage directory sizes without exposing raw paths",
)
def get_storage_usage(_: User = Depends(require_admin)) -> AdminStorageResponse:
    s = get_settings()
    buckets = [
        _measure_dir("uploads", s.resolved_upload_dir),
        _measure_dir("frames", s.resolved_frames_dir),
        _measure_dir("videos", s.resolved_videos_dir),
    ]
    return AdminStorageResponse(
        buckets=buckets,
        total_bytes=sum(b.total_bytes for b in buckets),
    )
