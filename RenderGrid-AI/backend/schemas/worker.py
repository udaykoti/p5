"""Pydantic v2 schemas for worker registration, detailed metrics, claiming, and job experiments."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.models.enums import WorkerStatus


class WorkerRegisterRequest(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=255)
    ip_address: str = Field(..., min_length=3, max_length=64)
    os: str = Field(..., min_length=1, max_length=120)
    cpu_model: str = Field(..., min_length=1, max_length=200)
    cpu_cores: int = Field(..., ge=1, le=2048)
    total_ram_gb: float = Field(..., gt=0)
    gpu_model: str | None = Field(default=None, max_length=200)
    gpu_vram_mb: int | None = Field(default=None, ge=0)
    blender_version: str = Field(..., min_length=1, max_length=64)
    cpu_benchmark: float | None = Field(default=None, gt=0.0)
    gpu_benchmark: float | None = Field(default=None, gt=0.0)


class WorkerHeartbeatRequest(BaseModel):
    worker_id: int = Field(..., ge=1)
    cpu: float = Field(..., ge=0.0, le=100.0)
    cpu_per_core: list[float] | None = None
    cpu_freq_mhz: float | None = Field(default=None, ge=0.0)
    ram: float = Field(..., ge=0.0, le=100.0)
    ram_total_gb: float | None = Field(default=None, gt=0.0)
    ram_available_gb: float | None = Field(default=None, ge=0.0)
    disk_free_gb: float | None = Field(default=None, ge=0.0)
    network_latency_ms: float | None = Field(default=None, ge=0.0)
    gpu: float | None = Field(default=None, ge=0.0, le=100.0)
    gpu_name: str | None = Field(default=None, max_length=200)
    gpu_vram_used_mb: float | None = Field(default=None, ge=0.0)
    gpu_vram_total_mb: float | None = Field(default=None, ge=0.0)
    gpu_temp_c: float | None = Field(default=None)
    status: WorkerStatus


class LatestMetricResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cpu: float
    cpu_per_core: list[float] | None = None
    cpu_freq_mhz: float | None = None
    gpu: float | None = None
    gpu_name: str | None = None
    gpu_vram_used_mb: float | None = None
    gpu_vram_total_mb: float | None = None
    gpu_temp_c: float | None = None
    ram: float
    ram_total_gb: float | None = None
    ram_available_gb: float | None = None
    disk_free_gb: float | None = None
    network_latency_ms: float | None = None
    timestamp: datetime


class WorkerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    worker_id: int
    hostname: str
    ip_address: str
    hardware: dict[str, Any]
    status: WorkerStatus
    last_seen: datetime | None = None
    latest_metric: LatestMetricResponse | None = None


class WorkerHeartbeatResponse(WorkerResponse):
    reregister_required: bool = False
    cancel_job_ids: list[int] = Field(default_factory=list)
    cancel_task_ids: list[int] = Field(default_factory=list)


class WorkerMetricsHistoryResponse(BaseModel):
    worker_id: int
    hostname: str
    status: str
    retention_hours: int
    latest: LatestMetricResponse | None = None
    history: list[LatestMetricResponse] = Field(default_factory=list)


class MetricsCleanupResponse(BaseModel):
    deleted_rows: int
    retention_hours: int


class TaskClaimRequest(BaseModel):
    worker_id: int = Field(..., ge=1)


class ClaimedTaskPayload(BaseModel):
    task_id: int
    job_id: int
    frame_number: int
    attempt_id: int
    project_id: int
    project_filename: str
    project_checksum: str
    project_download_url: str
    assets_download_url: str | None = None
    assets_checksum: str | None = None
    assigned_scheduler: str | None = None
    render_settings: dict[str, Any]


class TaskClaimResponse(BaseModel):
    task: ClaimedTaskPayload | None = None


class TaskFailRequest(BaseModel):
    worker_id: int = Field(..., ge=1)
    attempt_id: int | None = Field(default=None, ge=1)
    error_message: str = Field(..., min_length=1, max_length=4000)
    duration_seconds: float | None = Field(default=None, ge=0.0)


class TaskActionResponse(BaseModel):
    status: str
    task_id: int
    job_status: str | None = None


class JobStartResponse(BaseModel):
    job_id: int
    status: str
    scheduler_mode: str
    enqueued_tasks: int
    static_ranges: dict[str, Any] | None = None


class JobWorkerMetric(BaseModel):
    worker_id: int
    tasks_completed: int
    busy_time_seconds: float
    idle_time_seconds: float
    utilization: float


class JobTaskMetric(BaseModel):
    task_id: int
    frame_number: int
    worker_id: int | None = None
    status: str
    duration_seconds: float | None = None


class JobExperimentMetricsResponse(BaseModel):
    job_id: int
    scheduler_mode: str
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    makespan_seconds: float | None = None
    tasks_total: int
    workers: list[JobWorkerMetric] = Field(default_factory=list)
    tasks: list[JobTaskMetric] = Field(default_factory=list)
