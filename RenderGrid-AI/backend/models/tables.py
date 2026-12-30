"""SQLAlchemy 2.x ORM models for all 9 RenderGrid AI database tables."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.session import Base
from backend.models.enums import JobStatus, TaskStatus, UserRole, WorkerStatus


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role", native_enum=False),
        nullable=False,
        default=UserRole.USER,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    projects: Mapped[list["Project"]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"

    project_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    owner: Mapped["User"] = relationship(back_populates="projects")
    jobs: Mapped[list["RenderJob"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class RenderJob(Base):
    __tablename__ = "render_jobs"
    __table_args__ = (
        Index("ix_render_jobs_project_status", "project_id", "status"),
    )

    job_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[JobStatus] = mapped_column(
        SAEnum(JobStatus, name="job_status", native_enum=False),
        nullable=False,
        default=JobStatus.QUEUED,
        index=True,
    )
    frame_start: Mapped[int] = mapped_column(Integer, nullable=False)
    frame_end: Mapped[int] = mapped_column(Integer, nullable=False)
    frame_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False)
    fps: Mapped[int] = mapped_column(Integer, nullable=False)
    engine: Mapped[str] = mapped_column(String(50), nullable=False)
    device: Mapped[str] = mapped_column(String(20), nullable=False)
    device_used: Mapped[str | None] = mapped_column(String(32), nullable=True)
    samples: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_x: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_y: Mapped[int] = mapped_column(Integer, nullable=False)
    scheduler_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    static_ranges: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    scene_features: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    warning_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship(back_populates="jobs")
    tasks: Mapped[list["RenderTask"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    outputs: Mapped[list["RenderOutput"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    ect_decisions: Mapped[list["ECTDecision"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class Worker(Base):
    __tablename__ = "workers"

    worker_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False)
    hardware: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[WorkerStatus] = mapped_column(
        SAEnum(WorkerStatus, name="worker_status", native_enum=False),
        nullable=False,
        default=WorkerStatus.OFFLINE,
        index=True,
    )
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    needs_reregister: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    metrics: Mapped[list["ResourceMetric"]] = relationship(back_populates="worker", cascade="all, delete-orphan")
    tasks: Mapped[list["RenderTask"]] = relationship(back_populates="worker")
    attempts: Mapped[list["TaskAttempt"]] = relationship(back_populates="worker")
    predictions: Mapped[list["MLPrediction"]] = relationship(back_populates="worker")
    ect_decisions: Mapped[list["ECTDecision"]] = relationship(
        back_populates="candidate_worker",
        foreign_keys="ECTDecision.candidate_worker_id",
    )


class ResourceMetric(Base):
    __tablename__ = "resource_metrics"

    metric_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    worker_id: Mapped[int] = mapped_column(
        ForeignKey("workers.worker_id", ondelete="CASCADE"), nullable=False, index=True
    )
    cpu: Mapped[float] = mapped_column(Float, nullable=False)
    cpu_per_core: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    cpu_freq_mhz: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gpu_vram_used_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_vram_total_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    ram: Mapped[float] = mapped_column(Float, nullable=False)
    ram_total_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    ram_available_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    disk_free_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    network_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    worker: Mapped["Worker"] = relationship(back_populates="metrics")


class RenderTask(Base):
    __tablename__ = "render_tasks"
    __table_args__ = (
        Index("ix_render_tasks_job_status", "job_id", "status"),
        UniqueConstraint("job_id", "frame_number", name="uq_render_tasks_job_frame"),
    )

    task_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("render_jobs.job_id", ondelete="CASCADE"), nullable=False, index=True
    )
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False)
    worker_id: Mapped[int | None] = mapped_column(
        ForeignKey("workers.worker_id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(TaskStatus, name="task_status", native_enum=False),
        nullable=False,
        default=TaskStatus.PENDING,
        index=True,
    )
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    device_used: Mapped[str | None] = mapped_column(String(32), nullable=True)
    output_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failed_worker_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recovery_latency_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    job: Mapped["RenderJob"] = relationship(back_populates="tasks")
    worker: Mapped["Worker | None"] = relationship(back_populates="tasks")
    attempts: Mapped[list["TaskAttempt"]] = relationship(back_populates="task", cascade="all, delete-orphan")
    predictions: Mapped[list["MLPrediction"]] = relationship(back_populates="task", cascade="all, delete-orphan")
    ect_decisions: Mapped[list["ECTDecision"]] = relationship(back_populates="task", cascade="all, delete-orphan")


class TaskAttempt(Base):
    __tablename__ = "task_attempts"

    attempt_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("render_tasks.task_id", ondelete="CASCADE"), nullable=False, index=True
    )
    worker_id: Mapped[int | None] = mapped_column(
        ForeignKey("workers.worker_id", ondelete="SET NULL"), nullable=True, index=True
    )
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_scheduler: Mapped[str | None] = mapped_column(String(32), nullable=True)
    queue_state: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task: Mapped["RenderTask"] = relationship(back_populates="attempts")
    worker: Mapped["Worker | None"] = relationship(back_populates="attempts")


class MLPrediction(Base):
    __tablename__ = "ml_predictions"

    prediction_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("render_tasks.task_id", ondelete="CASCADE"), nullable=False, index=True
    )
    worker_id: Mapped[int | None] = mapped_column(
        ForeignKey("workers.worker_id", ondelete="SET NULL"), nullable=True, index=True
    )
    predicted_time: Mapped[float] = mapped_column(Float, nullable=False)
    actual_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    task: Mapped["RenderTask"] = relationship(back_populates="predictions")
    worker: Mapped["Worker | None"] = relationship(back_populates="predictions")


class RenderOutput(Base):
    __tablename__ = "render_outputs"

    output_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("render_jobs.job_id", ondelete="CASCADE"), nullable=False, index=True
    )
    video_path: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    frame_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolution_y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    codec: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=_utcnow)

    job: Mapped["RenderJob"] = relationship(back_populates="outputs")


class SchedulerState(Base):
    """Persistent key-value state for schedulers (e.g., Round Robin rotation pointer)."""

    __tablename__ = "scheduler_state"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ECTDecision(Base):
    """Persistent per-candidate ECT decision record captured during ml_ect scheduling."""

    __tablename__ = "ect_decisions"
    __table_args__ = (
        Index("ix_ect_decisions_job_decided", "job_id", "decided_at"),
        Index("ix_ect_decisions_task", "task_id"),
    )

    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("render_jobs.job_id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[int] = mapped_column(
        ForeignKey("render_tasks.task_id", ondelete="CASCADE"), nullable=False
    )
    candidate_worker_id: Mapped[int | None] = mapped_column(
        ForeignKey("workers.worker_id", ondelete="SET NULL"), nullable=True, index=True
    )
    selected_worker_id: Mapped[int | None] = mapped_column(
        ForeignKey("workers.worker_id", ondelete="SET NULL"), nullable=True
    )
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    queue_workload_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_render_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    transfer_overhead_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_completion_time: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    job: Mapped["RenderJob"] = relationship(back_populates="ect_decisions")
    task: Mapped["RenderTask"] = relationship(back_populates="ect_decisions")
    candidate_worker: Mapped["Worker | None"] = relationship(
        back_populates="ect_decisions",
        foreign_keys=[candidate_worker_id],
    )
