"""ML-assisted Earliest Completion Time (ml_ect) scheduler (Phase 7).

Computes for every pending task i and eligible worker j:
    ECT_ij = Q_j + T_hat_ij + D_ij

Where:
    - Q_j: sum of predicted render times of queued/running tasks on worker j,
           minus elapsed time on the currently running task (clamped >= 0).
    - T_hat_ij: predicted render time from the saved regression model.
    - D_ij: estimated transfer/setup overhead (running average per worker).

Falls back cleanly to Phase 5 ResourceAwareScheduler with a logged warning if
the model file is missing or prediction fails.
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.tables import SchedulerState
from backend.scheduler.base import Scheduler, TaskSnapshot, WorkerSnapshot
from backend.scheduler.resource_aware_scheduler import (
    ResourceAwareScheduler,
    ResourceAwareWeights,
)
from backend.scheduler.round_robin_scheduler import RoundRobinScheduler

logger = logging.getLogger("rendergrid.ml_scheduler")
OVERHEAD_STATE_KEY = "worker_overhead_d"
TIE_EPSILON = 1e-6


def load_worker_overhead_map(db: Session | None, default_d: float = 0.5) -> dict[str, float]:
    if db is None:
        return {}
    row = db.scalar(select(SchedulerState).where(SchedulerState.key == OVERHEAD_STATE_KEY))
    if row is None or not isinstance(row.value_json, dict):
        return {}
    out: dict[str, float] = {}
    for k, v in row.value_json.items():
        if isinstance(v, dict) and "avg" in v:
            out[str(k)] = max(0.0, float(v["avg"]))
        else:
            try:
                out[str(k)] = max(0.0, float(v))
            except (TypeError, ValueError):
                out[str(k)] = max(0.0, default_d)
    return out


def update_worker_overhead_d(db: Session, worker_id: int, measured_d: float) -> float:
    """Update per-worker running average transfer/setup overhead D_ij."""
    val = max(0.0, float(measured_d))
    now = datetime.now(timezone.utc)
    row = db.scalar(select(SchedulerState).where(SchedulerState.key == OVERHEAD_STATE_KEY))
    state: dict[str, Any] = dict(row.value_json) if (row and isinstance(row.value_json, dict)) else {}
    entry = state.get(str(worker_id))
    if isinstance(entry, dict) and "avg" in entry and "count" in entry:
        old_avg = float(entry["avg"])
        old_count = max(1, int(entry["count"]))
        new_count = old_count + 1
        new_avg = round(((old_avg * old_count) + val) / new_count, 4)
    else:
        new_count = 1
        new_avg = round(val, 4)
    state[str(worker_id)] = {"avg": new_avg, "count": new_count}
    if row is None:
        db.add(SchedulerState(key=OVERHEAD_STATE_KEY, value_json=state, updated_at=now))
    else:
        row.value_json = state
        row.updated_at = now
    db.flush()
    return new_avg


def compute_ect(
    queue_remaining_seconds: float,
    predicted_render_seconds: float,
    overhead_d_seconds: float,
) -> float:
    """Exact ECT_ij = max(0, Q_j) + T_hat_ij + max(0, D_ij)."""
    q_j = max(0.0, float(queue_remaining_seconds))
    t_hat = max(0.0, float(predicted_render_seconds))
    d_ij = max(0.0, float(overhead_d_seconds))
    return round(q_j + t_hat + d_ij, 6)


def compute_remaining_queue_time(
    queued_predicted_times: list[float],
    running_predicted_time: float | None = None,
    running_elapsed_seconds: float = 0.0,
) -> float:
    """Compute Q_j = sum(queued/running predictions) - elapsed on running task (>= 0)."""
    running_rem = 0.0
    if running_predicted_time is not None:
        running_rem = max(0.0, float(running_predicted_time) - max(0.0, float(running_elapsed_seconds)))
    queued_sum = sum(max(0.0, float(t)) for t in queued_predicted_times)
    return round(max(0.0, running_rem + queued_sum), 6)


def build_worker_feature_dict(worker: WorkerSnapshot) -> dict[str, Any]:
    hw = worker.hardware or {}
    return {
        "worker_id": worker.worker_id,
        "cpu_cores": worker.cpu_cores,
        "cpu_benchmark": worker.cpu_benchmark,
        "gpu_benchmark": worker.gpu_benchmark,
        "gpu_model": hw.get("gpu_model"),
        "gpu_vram_mb": hw.get("gpu_vram_mb"),
        "total_ram_gb": worker.total_ram_gb,
        "has_gpu": 1 if worker.has_gpu else 0,
        "cpu_usage": worker.cpu_usage,
        "available_ram_gb": worker.ram_available_gb,
        "gpu_usage": hw.get("gpu_usage"),
    }


class MLEctScheduler(Scheduler):
    """Selects the eligible worker with the lowest ECT_ij = Q_j + T_hat_ij + D_ij."""

    mode = "ml_ect"

    def __init__(
        self,
        predictor: Any = None,
        default_overhead_d: float = 0.5,
        fallback_weights: ResourceAwareWeights | None = None,
    ) -> None:
        self.predictor = predictor
        self.default_overhead_d = max(0.0, float(default_overhead_d))
        self.fallback = ResourceAwareScheduler(weights=fallback_weights)
        self.tie_breaker = RoundRobinScheduler()

    def _predictor_ready(self) -> bool:
        return self.predictor is not None and bool(getattr(self.predictor, "is_available", False))

    def _predict_cached(
        self,
        task: TaskSnapshot,
        worker: WorkerSnapshot,
        context: dict[str, Any],
    ) -> float:
        cache: dict[tuple[int, int], float] = context.setdefault("prediction_cache", {})
        key = (task.task_id, worker.worker_id)
        if key in cache:
            return cache[key]
        task_feats = dict(context.get("task_features_map", {}).get(task.task_id) or {})
        task_feats.setdefault("device", task.device)
        worker_feats = build_worker_feature_dict(worker)
        pred = float(self.predictor.predict(task_feats, worker_feats))
        cache[key] = pred
        return pred

    def score_candidates(
        self,
        task: TaskSnapshot,
        eligible_workers: list[WorkerSnapshot],
        context: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Compute and log ECT_ij breakdown for every eligible candidate worker."""
        ctx = context if context is not None else {}
        queue_times: dict[int, float] = ctx.get("worker_queue_q", {})
        overhead_map: dict[int, float] = ctx.get("worker_overhead_d", {})
        scores: list[dict[str, Any]] = []

        for worker in sorted(eligible_workers, key=lambda w: w.worker_id):
            q_j = float(queue_times.get(worker.worker_id, 0.0))
            d_ij = float(overhead_map.get(worker.worker_id, self.default_overhead_d))
            t_hat = self._predict_cached(task, worker, ctx)
            ect = compute_ect(q_j, t_hat, d_ij)
            scores.append(
                {
                    "worker_id": worker.worker_id,
                    "Q_j": round(q_j, 4),
                    "T_hat_ij": round(t_hat, 4),
                    "D_ij": round(d_ij, 4),
                    "ECT_ij": round(ect, 4),
                }
            )

        scores.sort(key=lambda s: (s["ECT_ij"], s["worker_id"]))
        logger.info("ML ECT decision task=%d candidates=%s", task.task_id, scores)
        return scores

    def select_worker(
        self,
        task: TaskSnapshot,
        eligible_workers: list[WorkerSnapshot],
        context: dict[str, Any] | None = None,
    ) -> WorkerSnapshot | None:
        if not eligible_workers:
            return None
        ctx = context if context is not None else {}
        if not self._predictor_ready():
            logger.warning("ML model unavailable; falling back to Phase 5 resource_aware scheduler.")
            return self.fallback.select_worker(task, eligible_workers, context=ctx)

        try:
            scores = self.score_candidates(task, eligible_workers, context=ctx)
        except Exception as exc:
            logger.warning("ML prediction failed (%s); falling back to resource_aware.", exc)
            return self.fallback.select_worker(task, eligible_workers, context=ctx)

        best_ect = scores[0]["ECT_ij"]
        tied_ids = {s["worker_id"] for s in scores if abs(s["ECT_ij"] - best_ect) <= TIE_EPSILON}
        tied_workers = [w for w in eligible_workers if w.worker_id in tied_ids]

        # Store last decision details for caller auditing / ML_PREDICTIONS persistence.
        ctx["last_ect_scores"] = scores

        if len(tied_workers) == 1:
            return tied_workers[0]
        return self.tie_breaker.select_worker(task, tied_workers, context=ctx)

    def select_task(
        self,
        worker: WorkerSnapshot,
        pending_tasks: list[TaskSnapshot],
        eligible_workers: list[WorkerSnapshot] | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskSnapshot | None:
        if not pending_tasks:
            return None
        ctx = context if context is not None else {}
        if not self._predictor_ready():
            logger.warning("ML model unavailable; falling back to Phase 5 resource_aware scheduler.")
            return self.fallback.select_task(worker, pending_tasks, eligible_workers=eligible_workers, context=ctx)

        candidates = eligible_workers or [worker]
        ordered = sorted(pending_tasks, key=lambda t: (t.job_id, t.frame_number))
        next_task = ordered[0]
        chosen = self.select_worker(next_task, candidates, context=ctx)
        if chosen is not None and chosen.worker_id == worker.worker_id:
            return next_task
        return None
