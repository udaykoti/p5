"""Master routes for ML render-time predictions and live accuracy tracking (Phase 7)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.api.deps import get_current_user
from backend.config import get_settings
from backend.database.session import get_db
from backend.models.tables import MLPrediction, RenderJob, RenderTask, ResourceMetric, User, Worker
from backend.scheduler.ml_scheduler import build_worker_feature_dict
from backend.scheduler.resource_aware_scheduler import ResourceAwareWeights, estimate_completion_time
from backend.services.errors import NotFoundError
from backend.services.worker_service import build_worker_snapshots
from machine_learning.predict import get_predictor

router = APIRouter(prefix="/ml", tags=["ML"])


class MLPredictRequest(BaseModel):
    task_id: int = Field(..., ge=1)
    worker_id: int = Field(..., ge=1)


class MLPredictResponse(BaseModel):
    prediction_id: int
    task_id: int
    worker_id: int
    predicted_time: float
    model_version: str
    used_fallback: bool


class MLAccuracyResponse(BaseModel):
    completed_predictions: int
    mae_seconds: float | None = None
    mape_percent: float | None = None
    mape_epsilon: float
    recent_samples: list[dict[str, Any]] = Field(default_factory=list)


def _extract_task_features(task: RenderTask) -> dict[str, Any]:
    job: RenderJob = task.job
    feats = dict(job.scene_features or (job.project.analysis_metadata if job.project else {}) or {})
    feats.setdefault("render_engine", job.engine)
    feats.setdefault("render_device", job.device)
    feats.setdefault("samples", job.samples)
    feats.setdefault("resolution_width", job.resolution_x)
    feats.setdefault("resolution_height", job.resolution_y)
    return feats


@router.post(
    "/predict",
    response_model=MLPredictResponse,
    summary="Predict single-frame render time for a task/worker pair and store in ML_PREDICTIONS",
)
def predict_render_time(
    payload: MLPredictRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MLPredictResponse:
    task = db.scalar(
        select(RenderTask)
        .options(joinedload(RenderTask.job).joinedload(RenderJob.project))
        .where(RenderTask.task_id == payload.task_id)
    )
    if task is None:
        raise NotFoundError(f"Task {payload.task_id} not found.", code="task_not_found")

    worker_row = db.scalar(select(Worker).where(Worker.worker_id == payload.worker_id))
    if worker_row is None:
        raise NotFoundError(f"Worker {payload.worker_id} not found.", code="worker_not_found")

    snapshots = build_worker_snapshots(db)
    worker_snap = next((w for w in snapshots if w.worker_id == payload.worker_id), None)
    if worker_snap is None:
        raise NotFoundError(f"Worker {payload.worker_id} not found.", code="worker_not_found")

    settings = get_settings()
    predictor = get_predictor()
    used_fallback = False
    if predictor is not None and predictor.is_available:
        task_feats = _extract_task_features(task)
        worker_feats = build_worker_feature_dict(worker_snap)
        latest_m = db.scalar(
            select(ResourceMetric)
            .where(ResourceMetric.worker_id == payload.worker_id)
            .order_by(ResourceMetric.timestamp.desc(), ResourceMetric.metric_id.desc())
            .limit(1)
        )
        if latest_m is not None:
            worker_feats["cpu_usage"] = latest_m.cpu
            worker_feats["gpu_usage"] = latest_m.gpu
            worker_feats["available_ram_gb"] = latest_m.ram_available_gb
        predicted = predictor.predict(task_feats, worker_feats)
        model_version = predictor.model_version
    else:
        used_fallback = True
        weights = ResourceAwareWeights(
            benchmark=settings.ra_weight_benchmark,
            free_cpu=settings.ra_weight_free_cpu,
            free_ram=settings.ra_weight_free_ram,
            gpu=settings.ra_weight_gpu,
            queue=settings.ra_weight_queue,
        )
        predicted = round(
            max(
                settings.ml_min_prediction_seconds,
                estimate_completion_time(worker_snap, task.job.device.upper() != "CPU", weights),
            ),
            4,
        )
        model_version = "fallback:resource_aware"

    record = MLPrediction(
        task_id=task.task_id,
        worker_id=worker_row.worker_id,
        predicted_time=predicted,
        model_version=model_version,
        created_at=datetime.now(timezone.utc),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return MLPredictResponse(
        prediction_id=record.prediction_id,
        task_id=record.task_id,
        worker_id=record.worker_id,
        predicted_time=record.predicted_time,
        model_version=model_version,
        used_fallback=used_fallback,
    )


@router.get(
    "/accuracy",
    response_model=MLAccuracyResponse,
    summary="Return running MAE and safe MAPE across completed live predictions",
)
def get_live_accuracy(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MLAccuracyResponse:
    epsilon = get_settings().ml_mape_epsilon
    rows = list(
        db.scalars(
            select(MLPrediction)
            .where(MLPrediction.actual_time.is_not(None))
            .order_by(MLPrediction.prediction_id.desc())
        ).all()
    )
    if not rows:
        return MLAccuracyResponse(completed_predictions=0, mape_epsilon=epsilon)

    y_true = np.asarray([float(r.actual_time) for r in rows], dtype=float)
    y_pred = np.asarray([float(r.predicted_time) for r in rows], dtype=float)
    mae = round(float(np.mean(np.abs(y_true - y_pred))), 5)
    denom = np.maximum(np.abs(y_true), float(epsilon))
    mape = round(float(np.mean(np.abs(y_true - y_pred) / denom) * 100.0), 4)

    recent = [
        {
            "prediction_id": r.prediction_id,
            "task_id": r.task_id,
            "worker_id": r.worker_id,
            "predicted_time": r.predicted_time,
            "actual_time": r.actual_time,
            "model_version": r.model_version,
        }
        for r in rows[:20]
    ]
    return MLAccuracyResponse(
        completed_predictions=len(rows),
        mae_seconds=mae,
        mape_percent=mape,
        mape_epsilon=epsilon,
        recent_samples=recent,
    )


@router.get(
    "/evaluation",
    summary="Return real saved ML evaluation artifacts from docs/ml/ or structured unavailable state",
)
def get_ml_evaluation(_: User = Depends(get_current_user)) -> dict[str, Any]:
    import json
    from pathlib import Path
    from backend.config import PROJECT_ROOT

    eval_dir = (PROJECT_ROOT / "docs" / "ml").resolve()
    if not eval_dir.exists() or not eval_dir.is_dir():
        return {
            "available": False,
            "reason": "Offline ML evaluation artifacts have not been generated yet (docs/ml/ missing). Run machine_learning/evaluate_model.py locally.",
            "artifacts": [],
            "metrics": None,
        }

    artifacts = sorted(p.name for p in eval_dir.iterdir() if p.is_file())
    metrics: Any = None
    for candidate_name in ("evaluation_summary.json", "metrics.json"):
        candidate = (eval_dir / candidate_name).resolve()
        if candidate.is_relative_to(eval_dir) and candidate.exists() and candidate.is_file():
            with candidate.open("r", encoding="utf-8", errors="replace") as fh:
                metrics = json.load(fh)
            break

    return {
        "available": metrics is not None or len(artifacts) > 0,
        "reason": None if metrics is not None else "No evaluation summary JSON found in docs/ml/.",
        "artifacts": artifacts,
        "metrics": metrics,
    }


@router.get(
    "/feature-importance",
    summary="Return feature importances from the loaded model when supported",
)
def get_ml_feature_importance(_: User = Depends(get_current_user)) -> dict[str, Any]:
    predictor = get_predictor()
    if predictor is None or not predictor.is_available:
        return {
            "available": False,
            "reason": "No trained ML model is loaded (machine_learning/saved_models/best_model.joblib missing).",
            "features": [],
        }

    model = getattr(predictor, "model", None) or getattr(predictor, "_model", None)
    names = getattr(predictor, "feature_names", None) or getattr(predictor, "_feature_names", None)
    importances = getattr(model, "feature_importances_", None)
    if importances is None:
        return {
            "available": False,
            "model_version": predictor.model_version,
            "reason": "Loaded model does not expose feature_importances_.",
            "features": [],
        }

    pairs = []
    for idx, val in enumerate(importances):
        label = str(names[idx]) if names is not None and idx < len(names) else f"feature_{idx}"
        pairs.append({"feature": label, "importance": round(float(val), 6)})
    pairs.sort(key=lambda x: x["importance"], reverse=True)
    return {
        "available": True,
        "model_version": predictor.model_version,
        "features": pairs,
    }
