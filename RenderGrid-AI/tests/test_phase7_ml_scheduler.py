"""Pytest suite for Phase 7 ML prediction service, ECT scheduling, and accuracy APIs.

Note: Training data inside these tests uses tiny synthetic fixtures placed strictly in
tmp_path to verify software mechanics (serialization, feature handling, ECT math,
atomic claiming, and API contracts) — never for scientific model evaluation.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
import struct
import zlib

from fastapi.testclient import TestClient
import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import OrdinalEncoder
from sqlalchemy import select
from sqlalchemy.orm import Session
import pickle

from backend.models.enums import WorkerStatus
from backend.models.tables import MLPrediction, TaskAttempt
from backend.scheduler import (
    EligibilityPolicy,
    MLEctScheduler,
    TaskSnapshot,
    WorkerSnapshot,
    compute_ect,
    compute_remaining_queue_time,
    filter_eligible_workers,
    load_worker_overhead_map,
    update_worker_overhead_d,
)
from machine_learning.predict import RenderTimePredictor, init_predictor
from machine_learning.preprocessing import create_leakage_safe_splits

WORKER_TOKEN = os.environ.get("WORKER_API_KEY", "test-worker-shared-token-phase4")
WORKER_HEADERS = {"X-Worker-Token": WORKER_TOKEN}


def _png_bytes() -> bytes:
    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw = b"\x00" + b"\x10\x30\x50" * 4
    ihdr = struct.pack(">IIBBBBB", 4, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def _auth_headers(client: TestClient) -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"name": "Admin P7", "email": "p7@example.com", "password": "StrongPassword123!"},
    )
    login = client.post("/auth/login", json={"email": "p7@example.com", "password": "StrongPassword123!"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _register_worker(
    client: TestClient,
    hostname: str,
    cpu_cores: int = 8,
    cpu_benchmark: float = 1.0,
    gpu_model: str | None = None,
) -> int:
    resp = client.post(
        "/workers/register",
        json={
            "hostname": hostname,
            "ip_address": "192.168.1.50",
            "os": "Linux 6.8",
            "cpu_model": "Test CPU",
            "cpu_cores": cpu_cores,
            "total_ram_gb": 16.0,
            "gpu_model": gpu_model,
            "gpu_vram_mb": 8192 if gpu_model else None,
            "blender_version": "4.2.3 LTS",
            "cpu_benchmark": cpu_benchmark,
        },
        headers=WORKER_HEADERS,
    )
    assert resp.status_code == 200, resp.text
    wid = int(resp.json()["worker_id"])
    client.post(
        "/workers/heartbeat",
        json={
            "worker_id": wid,
            "cpu": 10.0,
            "cpu_per_core": [10.0, 10.0],
            "cpu_freq_mhz": 3600.0,
            "ram": 30.0,
            "ram_total_gb": 16.0,
            "ram_available_gb": 11.2,
            "disk_free_gb": 100.0,
            "network_latency_ms": 1.8,
            "status": "idle",
        },
        headers=WORKER_HEADERS,
    )
    return wid


def _create_project_and_job(
    client: TestClient,
    headers: dict[str, str],
    frame_end: int = 4,
    scheduler_mode: str = "ml_ect",
) -> int:
    blend_bytes = b"BLENDER-v402" + b"\x00" * 128
    up = client.post(
        "/projects/upload",
        data={"name": "P7 Scene"},
        files={"blend_file": ("p7.blend", io.BytesIO(blend_bytes), "application/octet-stream")},
        headers=headers,
    )
    assert up.status_code in (200, 201), up.text
    job = client.post(
        "/jobs",
        json={
            "project_id": up.json()["project"]["project_id"],
            "frame_start": 1,
            "frame_end": frame_end,
            "fps": 24,
            "engine": "CYCLES",
            "device": "CPU",
            "samples": 16,
            "resolution_x": 640,
            "resolution_y": 360,
            "scheduler_mode": scheduler_mode,
        },
        headers=headers,
    )
    assert job.status_code in (200, 201), job.text
    return int(job.json()["job_id"])


def _write_temp_model_bundle(tmp_path: Path) -> Path:
    features = [
        "cpu_cores",
        "cpu_benchmark",
        "gpu_benchmark",
        "gpu_vram_gb",
        "total_ram_gb",
        "has_gpu",
        "cpu_usage",
        "resolution_width",
        "resolution_height",
        "pixel_count",
        "samples",
        "sample_pixel_work",
        "render_engine_encoded",
        "render_device_encoded",
        "gpu_model_encoded",
    ]
    rows = [
        [4, 2.0, -1.0, 0.0, 8.0, 0, 20.0, 640, 360, 230400, 16, 3686400, 0, 0, 0],
        [8, 1.0, 1.5, 8.0, 16.0, 1, 15.0, 640, 360, 230400, 16, 3686400, 0, 0, 1],
        [16, 0.5, 0.8, 12.0, 32.0, 1, 10.0, 1280, 720, 921600, 32, 29491200, 0, 0, 1],
        [4, 2.2, -1.0, 0.0, 8.0, 0, 40.0, 320, 240, 76800, 8, 614400, 0, 0, 0],
    ]
    X = pd.DataFrame(rows, columns=features)
    y = np.array([8.0, 4.0, 10.0, 3.0])

    model = RandomForestRegressor(n_estimators=10, random_state=42)
    model.fit(X, y)

    encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
    encoder.fit(
        pd.DataFrame(
            [["CYCLES", "CPU", "NONE"], ["CYCLES", "CPU", "RTX 3060"]],
            columns=["render_engine", "render_device", "gpu_model"],
        )
    )
    with (tmp_path / "categorical_encoder.pkl").open("wb") as handle:
        pickle.dump(encoder, handle)

    model_path = tmp_path / "best_model.joblib"
    joblib.dump(
        {
            "model_name": "random_forest",
            "model_version": "test_rf_v1",
            "model": model,
            "feature_names": features,
            "training_feature_medians": {col: float(X[col].median()) for col in features},
        },
        model_path,
    )
    return model_path


class _StubPredictor:
    def __init__(self, predictions: dict[int, float], available: bool = True) -> None:
        self._predictions = predictions
        self.is_available = available
        self.model_version = "stub_v1"

    def predict(self, task_features: dict, worker_features: dict) -> float:
        return self._predictions[int(worker_features["worker_id"])]


def test_predictor_load_positive_clip_missing_features_and_unknown_gpu(tmp_path: Path) -> None:
    model_path = _write_temp_model_bundle(tmp_path)
    predictor = RenderTimePredictor(model_path=model_path, min_prediction_seconds=0.25)
    assert predictor.is_available is True
    assert predictor.model_version == "test_rf_v1"

    # Missing features fall back to saved medians/0; unknown GPU encodes to -1 cleanly.
    row_df = predictor.build_feature_row(
        task_features={"render_engine": "CYCLES", "render_device": "CPU"},
        worker_features={"gpu_model": "UNKNOWN_FUTURE_GPU_9999", "cpu_cores": None},
    )
    assert list(row_df.columns) == predictor.feature_names
    assert int(row_df["gpu_model_encoded"].iloc[0]) == -1
    assert not row_df.isna().any().any()

    pred = predictor.predict(
        task_features={"render_engine": "CYCLES", "render_device": "CPU", "samples": 16},
        worker_features={"gpu_model": "UNKNOWN_FUTURE_GPU_9999", "cpu_cores": 8},
    )
    assert pred >= 0.25

    # Clipped positive floor check even if underlying estimator returns negative value.
    class _NegModel:
        def predict(self, _df):
            return np.array([-5.0])

    predictor.model = _NegModel()
    assert predictor.predict({}, {}) == 0.25


def test_grouped_scene_split_zero_overlap(tmp_path: Path) -> None:
    rows = []
    for s in range(1, 13):
        for w in (1, 2, 3):
            rows.append(
                {
                    "scene_id": f"scene_{s:02d}",
                    "worker_id": w,
                    "actual_render_time": float(s + w),
                }
            )
    df = pd.DataFrame(rows)
    res = create_leakage_safe_splits(df, tmp_path / "splits", holdout_worker_id=3, n_folds=4, seed=42)
    gs = res["grouped_scene_split"]
    tr, va, te = set(gs["train_scenes"]), set(gs["val_scenes"]), set(gs["test_scenes"])
    assert tr.isdisjoint(va)
    assert tr.isdisjoint(te)
    assert va.isdisjoint(te)
    assert tr | va | te == set(df["scene_id"].unique())


def test_exact_ect_math_faster_worker_loses_due_to_queue() -> None:
    assert compute_ect(queue_remaining_seconds=10.0, predicted_render_seconds=2.5, overhead_d_seconds=0.5) == 13.0
    assert compute_ect(queue_remaining_seconds=-3.0, predicted_render_seconds=2.0, overhead_d_seconds=-1.0) == 2.0
    assert compute_remaining_queue_time(
        queued_predicted_times=[4.0, 3.0],
        running_predicted_time=5.0,
        running_elapsed_seconds=2.0,
    ) == 10.0
    assert compute_remaining_queue_time([], running_predicted_time=3.0, running_elapsed_seconds=9.0) == 0.0

    # Worker 1 is faster (T_hat=2.0s) but busy (Q_1=12.0s -> ECT=14.5s).
    # Worker 2 is slower (T_hat=5.0s) but idle (Q_2=0.0s -> ECT=5.5s).
    # Worker 2 MUST win because of Worker 1's remaining queue Q_1.
    fast_busy = WorkerSnapshot(1, "fast-busy", WorkerStatus.IDLE, "4.2", cpu_benchmark=0.5)
    slow_idle = WorkerSnapshot(2, "slow-idle", WorkerStatus.IDLE, "4.2", cpu_benchmark=2.0)
    task = TaskSnapshot(task_id=101, job_id=1, frame_number=1, device="CPU")

    scheduler = MLEctScheduler(predictor=_StubPredictor({1: 2.0, 2: 5.0}), default_overhead_d=0.5)
    ctx = {
        "worker_queue_q": {1: 12.0, 2: 0.0},
        "worker_overhead_d": {1: 0.5, 2: 0.5},
        "prediction_cache": {},
    }
    winner = scheduler.select_worker(task, [fast_busy, slow_idle], context=ctx)
    assert winner is not None and winner.worker_id == 2
    assert ctx["last_ect_scores"][0]["worker_id"] == 2
    assert ctx["last_ect_scores"][0]["ECT_ij"] == 5.5
    assert ctx["last_ect_scores"][1]["ECT_ij"] == 14.5


def test_ml_ect_tie_breaking_uses_round_robin(db_session: Session) -> None:
    w1 = WorkerSnapshot(1, "w1", WorkerStatus.IDLE, "4.2")
    w2 = WorkerSnapshot(2, "w2", WorkerStatus.IDLE, "4.2")
    task = TaskSnapshot(task_id=1, job_id=1, frame_number=1)
    scheduler = MLEctScheduler(predictor=_StubPredictor({1: 4.0, 2: 4.0}), default_overhead_d=0.5)

    p1 = scheduler.select_worker(task, [w1, w2], context={"db": db_session, "worker_queue_q": {1: 0.0, 2: 0.0}})
    p2 = scheduler.select_worker(task, [w1, w2], context={"db": db_session, "worker_queue_q": {1: 0.0, 2: 0.0}})
    assert p1 is not None and p2 is not None
    assert {p1.worker_id, p2.worker_id} == {1, 2}


def test_ineligible_workers_excluded_before_ect() -> None:
    eligible_w = WorkerSnapshot(1, "ok", WorkerStatus.IDLE, "4.2.3", cpu_usage=20.0, ram_available_gb=8.0, has_gpu=True)
    hot_w = WorkerSnapshot(2, "hot", WorkerStatus.IDLE, "4.2.3", cpu_usage=95.0, ram_available_gb=8.0, has_gpu=True)
    policy = EligibilityPolicy(max_cpu_percent=80.0, min_free_ram_gb=1.0, required_blender_version="4.2", require_gpu=True)
    filtered = filter_eligible_workers([eligible_w, hot_w], policy)
    assert [w.worker_id for w in filtered] == [1]

    scheduler = MLEctScheduler(predictor=_StubPredictor({1: 6.0, 2: 0.5}))
    winner = scheduler.select_worker(TaskSnapshot(1, 1, 1), filtered, context={})
    assert winner is not None and winner.worker_id == 1


def test_missing_model_falls_back_to_resource_aware(tmp_path: Path) -> None:
    missing_predictor = RenderTimePredictor(model_path=tmp_path / "does_not_exist.joblib")
    assert missing_predictor.is_available is False

    w_slow = WorkerSnapshot(1, "slow", WorkerStatus.IDLE, "4.2", cpu_benchmark=4.0, cpu_usage=50.0, ram_available_gb=4.0)
    w_fast = WorkerSnapshot(2, "fast", WorkerStatus.IDLE, "4.2", cpu_benchmark=0.5, cpu_usage=10.0, ram_available_gb=12.0)
    scheduler = MLEctScheduler(predictor=missing_predictor)
    winner = scheduler.select_worker(TaskSnapshot(1, 1, 1), [w_slow, w_fast], context={})
    assert winner is not None and winner.worker_id == 2


def test_ml_endpoints_feedback_overhead_and_atomic_claims(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    model_path = _write_temp_model_bundle(tmp_path)
    init_predictor(model_path=model_path, min_prediction_seconds=0.05)

    headers = _auth_headers(client)
    w1 = _register_worker(client, "ml-node-1", cpu_cores=8, cpu_benchmark=1.0, gpu_model="RTX 3060")
    w2 = _register_worker(client, "ml-node-2", cpu_cores=4, cpu_benchmark=2.0, gpu_model=None)
    job_id = _create_project_and_job(client, headers, frame_end=4, scheduler_mode="ml_ect")

    start = client.post(f"/jobs/{job_id}/start", params={"scheduler_mode": "ml_ect"}, headers=headers)
    assert start.status_code == 200, start.text

    def _claim(wid: int) -> dict | None:
        r = client.post("/tasks/claim", json={"worker_id": wid}, headers=WORKER_HEADERS)
        assert r.status_code == 200, r.text
        return r.json()["task"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_claim, [w1, w2, w1, w2, w1, w2]))

    claimed = [t for t in results if t is not None]
    claimed_ids = [int(t["task_id"]) for t in claimed]
    assert len(claimed_ids) == len(set(claimed_ids))
    assert len(claimed) >= 1

    attempts = list(db_session.scalars(select(TaskAttempt)).all())
    assert all(a.assigned_scheduler == "ml_ect" for a in attempts)
    assert any(isinstance(a.queue_state, dict) and "ect_scores" in a.queue_state for a in attempts)

    # POST /ml/predict stores a prediction row.
    first_task = claimed[0]
    pred_resp = client.post(
        "/ml/predict",
        json={"task_id": first_task["task_id"], "worker_id": w1},
        headers=headers,
    )
    assert pred_resp.status_code == 200, pred_resp.text
    pred_body = pred_resp.json()
    assert pred_body["predicted_time"] > 0
    assert pred_body["used_fallback"] is False
    assert pred_body["model_version"] == "test_rf_v1"

    # Completing the task records actual_time and updates running-average D_ij.
    claimed_worker_id = db_session.scalar(
        select(TaskAttempt.worker_id).where(TaskAttempt.attempt_id == first_task["attempt_id"])
    )
    assert claimed_worker_id is not None
    complete_resp = client.post(
        f"/tasks/{first_task['task_id']}/complete",
        data={
            "worker_id": str(claimed_worker_id),
            "attempt_id": str(first_task["attempt_id"]),
            "duration_seconds": "5.25",
            "device_used": "CPU",
            "transfer_time_d": "1.2",
        },
        files={"frame_file": ("f.png", io.BytesIO(_png_bytes()), "image/png")},
        headers=WORKER_HEADERS,
    )
    assert complete_resp.status_code == 200, complete_resp.text

    # Running average overhead D_ij updated in SchedulerState.
    overhead = load_worker_overhead_map(db_session)
    assert abs(overhead[str(claimed_worker_id)] - 1.2) < 1e-4
    avg2 = update_worker_overhead_d(db_session, claimed_worker_id, 2.0)
    db_session.commit()
    assert abs(avg2 - 1.6) < 1e-4

    # Live accuracy endpoint reflects completed prediction(s).
    acc_resp = client.get("/ml/accuracy", headers=headers)
    assert acc_resp.status_code == 200, acc_resp.text
    acc = acc_resp.json()
    assert acc["completed_predictions"] >= 1
    assert acc["mae_seconds"] is not None
    assert acc["mape_percent"] is not None
    assert len(acc["recent_samples"]) >= 1

    # Verify ML_PREDICTIONS has actual_time populated.
    completed_rows = list(
        db_session.scalars(select(MLPrediction).where(MLPrediction.actual_time.is_not(None))).all()
    )
    assert len(completed_rows) >= 1
