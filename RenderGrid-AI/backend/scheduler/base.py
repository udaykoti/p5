"""Abstract scheduler interface, shared snapshots, and common eligibility filter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import re
from typing import Any

from backend.models.enums import WorkerStatus

VERSION_PAIR_RE = re.compile(r"(\d+\.\d+)")


def normalize_blender_version(raw: str | None) -> str:
    if not raw:
        return ""
    match = VERSION_PAIR_RE.search(raw)
    return match.group(1) if match else raw.strip().lower()


@dataclass(frozen=True)
class WorkerSnapshot:
    """Point-in-time worker hardware + telemetry view passed to every scheduler."""

    worker_id: int
    hostname: str
    status: WorkerStatus
    blender_version: str
    cpu_cores: int = 1
    cpu_benchmark: float | None = None  # Lower seconds = faster CPU
    gpu_benchmark: float | None = None  # Lower seconds = faster GPU
    has_gpu: bool = False
    cpu_usage: float = 0.0
    ram_available_gb: float | None = None
    total_ram_gb: float = 0.0
    active_task_count: int = 0
    hardware: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TaskSnapshot:
    """Point-in-time pending task metadata passed to every scheduler."""

    task_id: int
    job_id: int
    frame_number: int
    device: str = "CPU"
    required_ram_gb: float = 0.0
    static_ranges: dict[str, dict[str, int]] | None = None


@dataclass(frozen=True)
class EligibilityPolicy:
    max_cpu_percent: float
    min_free_ram_gb: float
    required_blender_version: str
    require_gpu: bool = False


def filter_eligible_workers(
    workers: list[WorkerSnapshot],
    policy: EligibilityPolicy,
) -> list[WorkerSnapshot]:
    """Shared eligibility filter used by every baseline (and future ML) scheduler."""
    required_ver = normalize_blender_version(policy.required_blender_version)
    eligible: list[WorkerSnapshot] = []
    for worker in workers:
        if worker.status == WorkerStatus.OFFLINE:
            continue
        if worker.cpu_usage >= policy.max_cpu_percent:
            continue
        if worker.ram_available_gb is not None and worker.ram_available_gb < policy.min_free_ram_gb:
            continue
        if policy.require_gpu and not worker.has_gpu:
            continue
        if required_ver and normalize_blender_version(worker.blender_version) != required_ver:
            continue
        eligible.append(worker)
    return sorted(eligible, key=lambda w: w.worker_id)


class Scheduler(ABC):
    """Common interface implemented by static, round_robin, resource_aware, and future ML schedulers."""

    mode: str

    @abstractmethod
    def select_worker(
        self,
        task: TaskSnapshot,
        eligible_workers: list[WorkerSnapshot],
        context: dict[str, Any] | None = None,
    ) -> WorkerSnapshot | None:
        """Choose the best eligible worker for a given task, or None if none can accept it."""

    @abstractmethod
    def select_task(
        self,
        worker: WorkerSnapshot,
        pending_tasks: list[TaskSnapshot],
        eligible_workers: list[WorkerSnapshot] | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskSnapshot | None:
        """Choose which pending task this worker should claim now, or None if none allowed."""
