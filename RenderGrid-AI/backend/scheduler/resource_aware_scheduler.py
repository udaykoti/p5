"""Baseline 3: Resource-aware heuristic scheduler (no ML model)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.scheduler.base import Scheduler, TaskSnapshot, WorkerSnapshot


@dataclass(frozen=True)
class ResourceAwareWeights:
    benchmark: float = 1.0
    free_cpu: float = 0.5
    free_ram: float = 0.3
    gpu: float = 0.5
    queue: float = 1.0


def estimate_relative_speed(
    worker: WorkerSnapshot,
    require_gpu: bool,
    weights: ResourceAwareWeights,
) -> float:
    """Estimate worker relative speed from measured hardware & live utilization only.

    Benchmark values are elapsed seconds (lower is faster), so speed = 1 / benchmark.
    """
    bench_time = worker.cpu_benchmark if (worker.cpu_benchmark and worker.cpu_benchmark > 0) else 1.0
    cpu_speed = 1.0 / bench_time
    # Normalize around core count so multi-core nodes scale naturally when benchmarks tie.
    cpu_speed *= max(1.0, float(worker.cpu_cores) / 4.0)

    free_cpu_ratio = max(0.05, (100.0 - max(0.0, min(100.0, worker.cpu_usage))) / 100.0)
    ram_gb = worker.ram_available_gb if worker.ram_available_gb is not None else worker.total_ram_gb
    ram_factor = max(0.2, min(2.0, (ram_gb or 1.0) / 8.0))

    gpu_bonus = 0.0
    if require_gpu and worker.has_gpu:
        if worker.gpu_benchmark and worker.gpu_benchmark > 0:
            gpu_bonus = (1.0 / worker.gpu_benchmark) * max(0.1, weights.gpu)
        else:
            gpu_bonus = max(0.1, weights.gpu)

    speed = (
        max(0.05, weights.benchmark) * cpu_speed
        + max(0.0, weights.free_cpu) * free_cpu_ratio
        + max(0.0, weights.free_ram) * ram_factor
        + gpu_bonus
    )
    return round(max(0.01, speed), 6)


def estimate_completion_time(
    worker: WorkerSnapshot,
    require_gpu: bool,
    weights: ResourceAwareWeights,
) -> float:
    """Compute (current queue length + 1) / relative_speed."""
    rel_speed = estimate_relative_speed(worker, require_gpu=require_gpu, weights=weights)
    effective_queue = max(0.0, float(worker.active_task_count)) * max(0.1, weights.queue)
    return round((effective_queue + 1.0) / rel_speed, 6)


class ResourceAwareScheduler(Scheduler):
    """Non-ML baseline minimizing estimated completion time from measured resources."""

    mode = "resource_aware"

    def __init__(self, weights: ResourceAwareWeights | None = None) -> None:
        self.weights = weights or ResourceAwareWeights()

    def _weights_from_context(self, context: dict[str, Any] | None) -> ResourceAwareWeights:
        if context and isinstance(context.get("weights"), ResourceAwareWeights):
            return context["weights"]
        return self.weights

    def select_worker(
        self,
        task: TaskSnapshot,
        eligible_workers: list[WorkerSnapshot],
        context: dict[str, Any] | None = None,
    ) -> WorkerSnapshot | None:
        if not eligible_workers:
            return None
        weights = self._weights_from_context(context)
        require_gpu = task.device.upper() != "CPU"
        ranked = sorted(
            eligible_workers,
            key=lambda w: (estimate_completion_time(w, require_gpu, weights), w.worker_id),
        )
        return ranked[0]

    def select_task(
        self,
        worker: WorkerSnapshot,
        pending_tasks: list[TaskSnapshot],
        eligible_workers: list[WorkerSnapshot] | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskSnapshot | None:
        if not pending_tasks:
            return None
        ordered_tasks = sorted(pending_tasks, key=lambda t: (t.job_id, t.frame_number))
        next_task = ordered_tasks[0]
        candidates = eligible_workers or [worker]
        best_worker = self.select_worker(next_task, candidates, context=context)
        if best_worker is not None and best_worker.worker_id == worker.worker_id:
            return next_task
        return None
