"""Scheduler registry mapping mode names to Scheduler implementations."""

from __future__ import annotations

from typing import Any

from backend.config import Settings
from backend.scheduler.base import Scheduler
from backend.scheduler.ml_scheduler import MLEctScheduler
from backend.scheduler.resource_aware_scheduler import (
    ResourceAwareScheduler,
    ResourceAwareWeights,
)
from backend.scheduler.round_robin_scheduler import RoundRobinScheduler
from backend.scheduler.static_scheduler import StaticScheduler

SCHEDULER_MODES = ("static", "round_robin", "resource_aware", "ml_ect")


def get_scheduler(
    mode: str,
    settings: Settings | None = None,
    predictor: Any = None,
) -> Scheduler:
    """Instantiate the requested scheduler from configuration mode."""
    normalized = (mode or "").strip().lower()
    if normalized == "static":
        return StaticScheduler()
    if normalized == "round_robin":
        return RoundRobinScheduler()
    if normalized in ("resource_aware", "ml_ect"):
        weights = (
            ResourceAwareWeights(
                benchmark=settings.ra_weight_benchmark,
                free_cpu=settings.ra_weight_free_cpu,
                free_ram=settings.ra_weight_free_ram,
                gpu=settings.ra_weight_gpu,
                queue=settings.ra_weight_queue,
            )
            if settings is not None
            else ResourceAwareWeights()
        )
        if normalized == "resource_aware":
            return ResourceAwareScheduler(weights=weights)
        if predictor is None:
            from machine_learning.predict import get_predictor

            predictor = get_predictor()
        default_d = settings.ml_default_overhead_d_seconds if settings is not None else 0.5
        return MLEctScheduler(
            predictor=predictor,
            default_overhead_d=default_d,
            fallback_weights=weights,
        )
    raise ValueError(
        f"Unsupported scheduler mode '{mode}'. Expected one of: {', '.join(SCHEDULER_MODES)}."
    )
