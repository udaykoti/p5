"""Baseline 1: Static contiguous range scheduler (no runtime intelligence)."""

from __future__ import annotations

from typing import Any

from backend.scheduler.base import Scheduler, TaskSnapshot, WorkerSnapshot


def compute_static_ranges(frame_numbers: list[int], worker_ids: list[int]) -> dict[str, dict[str, int]]:
    """Split sorted frame numbers into equal contiguous ranges, one per worker_id."""
    if not frame_numbers or not worker_ids:
        return {}
    sorted_frames = sorted(frame_numbers)
    sorted_workers = sorted(set(worker_ids))
    total = len(sorted_frames)
    num_workers = len(sorted_workers)
    base, rem = divmod(total, num_workers)

    ranges: dict[str, dict[str, int]] = {}
    idx = 0
    for pos, wid in enumerate(sorted_workers):
        chunk_size = base + (1 if pos < rem else 0)
        if chunk_size <= 0:
            continue
        chunk = sorted_frames[idx : idx + chunk_size]
        idx += chunk_size
        ranges[str(wid)] = {"frame_start": chunk[0], "frame_end": chunk[-1]}
    return ranges


def frame_in_worker_range(
    frame_number: int,
    worker_id: int,
    static_ranges: dict[str, dict[str, int]] | None,
) -> bool:
    if not static_ranges:
        return False
    bounds = static_ranges.get(str(worker_id))
    if not bounds:
        return False
    return int(bounds["frame_start"]) <= frame_number <= int(bounds["frame_end"])


class StaticScheduler(Scheduler):
    """Assigns fixed contiguous frame ranges at job start; workers claim only their own range."""

    mode = "static"

    def select_worker(
        self,
        task: TaskSnapshot,
        eligible_workers: list[WorkerSnapshot],
        context: dict[str, Any] | None = None,
    ) -> WorkerSnapshot | None:
        if not eligible_workers:
            return None
        ranges = task.static_ranges or (context or {}).get("static_ranges")
        for worker in sorted(eligible_workers, key=lambda w: w.worker_id):
            if frame_in_worker_range(task.frame_number, worker.worker_id, ranges):
                return worker
        return None

    def select_task(
        self,
        worker: WorkerSnapshot,
        pending_tasks: list[TaskSnapshot],
        eligible_workers: list[WorkerSnapshot] | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskSnapshot | None:
        candidates = [
            task
            for task in sorted(pending_tasks, key=lambda t: (t.job_id, t.frame_number))
            if frame_in_worker_range(
                task.frame_number,
                worker.worker_id,
                task.static_ranges or (context or {}).get("static_ranges"),
            )
        ]
        return candidates[0] if candidates else None
