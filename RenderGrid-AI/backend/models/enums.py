"""Domain enums stored in SQLAlchemy models and validated by Pydantic."""

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    USER = "user"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    RENDER_COMPLETE = "render_complete"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WorkerStatus(str, Enum):
    ONLINE = "online"
    IDLE = "idle"
    BUSY = "busy"
    OFFLINE = "offline"


class RenderEngine(str, Enum):
    CYCLES = "CYCLES"
    EEVEE = "BLENDER_EEVEE_NEXT"
    EEVEE_LEGACY = "BLENDER_EEVEE"
    WORKBENCH = "BLENDER_WORKBENCH"


class RenderDevice(str, Enum):
    CPU = "CPU"
    GPU = "GPU"
