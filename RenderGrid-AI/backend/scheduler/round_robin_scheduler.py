"""Baseline 2: Round Robin scheduler with persistent rotation pointer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.tables import SchedulerState
from backend.scheduler.base import Scheduler, TaskSnapshot, WorkerSnapshot

RR_STATE_KEY = "round_robin_pointer"


def _load_pointer(db: Session | None, context: dict[str, Any] | None) -> int:
    if context is not None and "rr_pointer" in context:
        return int(context["rr_pointer"])
    if db is None:
        return 0
    row = db.scalar(select(SchedulerState).where(SchedulerState.key == RR_STATE_KEY))
    if row is None or not isinstance(row.value_json, dict):
        return 0
    return int(row.value_json.get("next_index", 0))


def _save_pointer(db: Session | None, context: dict[str, Any] | None, next_worker_id: int, next_index: int) -> None:
    if context is not None:
        context["rr_pointer"] = next_index
        context["last_worker_id"] = next_worker_id
    if db is None:
        return
    now = datetime.now(timezone.utc)
    payload = {"next_index": next_index, "last_worker_id": next_worker_id}
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        stmt = sqlite_insert(SchedulerState).values(
            key=RR_STATE_KEY,
            value_json=payload,
            updated_at=now,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[SchedulerState.key],
            set_={"value_json": payload, "updated_at": now},
        )
        db.execute(stmt)
        return

    row = db.scalar(select(SchedulerState).where(SchedulerState.key == RR_STATE_KEY))
    if row is None:
        db.add(SchedulerState(key=RR_STATE_KEY, value_json=payload, updated_at=now))
    else:
        row.value_json = payload
        row.updated_at = now
    db.flush()


class RoundRobinScheduler(Scheduler):
    """Cycles through eligible workers in persistent rotating order, skipping ineligible ones."""

    mode = "round_robin"

    def select_worker(
        self,
        task: TaskSnapshot,
        eligible_workers: list[WorkerSnapshot],
        context: dict[str, Any] | None = None,
    ) -> WorkerSnapshot | None:
        if not eligible_workers:
            return None
        db: Session | None = (context or {}).get("db")
        ordered = sorted(eligible_workers, key=lambda w: w.worker_id)
        pointer = _load_pointer(db, context) % len(ordered)
        chosen = ordered[pointer]
        _save_pointer(db, context, chosen.worker_id, (pointer + 1) % len(ordered))
        return chosen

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
        candidates = sorted(eligible_workers or [worker], key=lambda w: w.worker_id)
        if not any(w.worker_id == worker.worker_id for w in candidates):
            return None

        db: Session | None = (context or {}).get("db")
        pointer = _load_pointer(db, context) % len(candidates)
        expected_worker = candidates[pointer]

        # Pull-model fairness: if this worker is next in rotation (or the only eligible one),
        # advance the pointer and hand it the oldest pending task.
        if expected_worker.worker_id == worker.worker_id or len(candidates) == 1:
            _save_pointer(db, context, worker.worker_id, (pointer + 1) % len(candidates))
            return ordered_tasks[0]

        # If caller explicitly allows fallback when another worker is busy, claim only when
        # all earlier slots are currently busy.
        if (context or {}).get("allow_busy_skip", True) and expected_worker.active_task_count > 0:
            _save_pointer(db, context, worker.worker_id, (pointer + 1) % len(candidates))
            return ordered_tasks[0]
        return None
