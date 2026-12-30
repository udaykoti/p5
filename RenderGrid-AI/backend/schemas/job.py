"""Pydantic v2 schemas for render jobs, frame tasks, and scene analysis."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.models.enums import JobStatus, RenderDevice, RenderEngine, TaskStatus


class JobCreateRequest(BaseModel):
    project_id: int = Field(..., ge=1)
    frame_start: int = Field(..., ge=1)
    frame_end: int = Field(..., ge=1)
    frame_step: int = Field(default=1, ge=1, le=1000)
    fps: int = Field(..., ge=1, le=240)
    engine: RenderEngine = RenderEngine.CYCLES
    device: RenderDevice = RenderDevice.CPU
    samples: int = Field(..., ge=1, le=16384)
    resolution_x: int = Field(..., ge=64, le=15360)
    resolution_y: int = Field(..., ge=64, le=8640)
    scheduler_mode: str | None = Field(default=None, pattern="^(static|round_robin|resource_aware|ml_ect)$")

    @model_validator(mode="after")
    def validate_frame_range(self) -> "JobCreateRequest":
        if self.frame_end < self.frame_start:
            raise ValueError("frame_end must be greater than or equal to frame_start.")
        count = len(range(self.frame_start, self.frame_end + 1, self.frame_step))
        if count > 10000:
            raise ValueError("A single job cannot exceed 10,000 frames.")
        return self


class TaskCounts(BaseModel):
    pending: int = 0
    running: int = 0
    completed: int = 0
    failed: int = 0
    cancelled: int = 0


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: int
    job_id: int
    frame_number: int
    worker_id: int | None = None
    status: TaskStatus
    retry_count: int
    duration_seconds: float | None = None
    device_used: str | None = None
    output_path: str | None = None
    error_message: str | None = None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    project_id: int
    status: JobStatus
    frame_start: int
    frame_end: int
    frame_step: int
    frame_count: int
    fps: int
    engine: str
    device: str
    device_used: str | None = None
    samples: int
    resolution_x: int
    resolution_y: int
    scheduler_mode: str | None = None
    static_ranges: dict[str, Any] | None = None
    scene_features: dict[str, Any] | None = None
    warning_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    task_counts: TaskCounts | None = None


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    page: int
    page_size: int


class JobAnalyzeResponse(BaseModel):
    job_id: int
    project_id: int
    features: dict[str, Any]


class LocalRenderStartResponse(BaseModel):
    job_id: int
    status: JobStatus
    tasks_total: int
    message: str


class FrameValidationResponse(BaseModel):
    job_id: int
    valid: bool
    total_checked: int
    missing_frames: list[int] = Field(default_factory=list)
    corrupt_frames: list[int] = Field(default_factory=list)
    duplicate_frames: list[int] = Field(default_factory=list)
    zero_byte_frames: list[int] = Field(default_factory=list)
    gaps: list[int] = Field(default_factory=list)
    requeued_frames: list[int] = Field(default_factory=list)
    failed_frames: list[int] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class VideoAssemblyResponse(BaseModel):
    job_id: int
    status: str
    video_path: str
    checksum: str
    frame_count: int
    duration_seconds: float
    resolution_x: int
    resolution_y: int
    codec: str
    download_url: str


class ECTDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision_id: int
    job_id: int
    task_id: int
    frame_number: int | None = None
    candidate_worker_id: int | None = None
    selected_worker_id: int | None = None
    is_selected: bool
    queue_workload_seconds: float
    predicted_render_seconds: float
    transfer_overhead_seconds: float
    estimated_completion_time: float
    model_version: str | None = None
    decided_at: datetime
