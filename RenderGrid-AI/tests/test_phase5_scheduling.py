"""Pytest suite for Phase 5 worker state machine, metrics retention, and baseline schedulers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import io
import os
import struct
import zlib

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.enums import WorkerStatus
from backend.models.tables import ResourceMetric, TaskAttempt, Worker
from backend.scheduler import (
    EligibilityPolicy,
    ResourceAwareScheduler,
    ResourceAwareWeights,
    RoundRobinScheduler,
    StaticScheduler,
    TaskSnapshot,
    WorkerSnapshot,
    compute_static_ranges,
    estimate_completion_time,
    filter_eligible_workers,
)
from backend.services.metrics_service import cleanup_old_metrics
from backend.services.worker_state import transition_worker_status

WORKER_TOKEN = os.environ.get("WORKER_API_KEY", "test-worker-shared-token-phase4")
WORKER_HEADERS = {"X-Worker-Token": WORKER_TOKEN}


def _png_bytes() -> bytes:
    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw = b"\x00" + b"\x20\x40\x60" * 4
    ihdr = struct.pack(">IIBBBBB", 4, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def _auth_headers(client: TestClient) -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"name": "Admin P5", "email": "p5@example.com", "password": "StrongPassword123!"},
    )
    login = client.post("/auth/login", json={"email": "p5@example.com", "password": "StrongPassword123!"})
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
            "ip_address": "192.168.1.40",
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
            "cpu": 15.0,
            "cpu_per_core": [10.0, 20.0],
            "cpu_freq_mhz": 3600.0,
            "ram": 35.0,
            "ram_total_gb": 16.0,
            "ram_available_gb": 10.4,
            "disk_free_gb": 120.0,
            "network_latency_ms": 2.4,
            "status": "idle",
        },
        headers=WORKER_HEADERS,
    )
    return wid


def _create_project_and_job(
    client: TestClient,
    headers: dict[str, str],
    frame_end: int = 6,
    scheduler_mode: str = "round_robin",
) -> int:
    blend_bytes = b"BLENDER-v402" + b"\x00" * 128
    up = client.post(
        "/projects/upload",
        data={"name": "P5 Scene"},
        files={"blend_file": ("p5.blend", io.BytesIO(blend_bytes), "application/octet-stream")},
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
            "samples": 8,
            "resolution_x": 320,
            "resolution_y": 240,
            "scheduler_mode": scheduler_mode,
        },
        headers=headers,
    )
    assert job.status_code in (200, 201), job.text
    return int(job.json()["job_id"])


def test_worker_state_transitions() -> None:
    worker = Worker(hostname="w-state", ip_address="127.0.0.1", hardware={}, status=WorkerStatus.OFFLINE)
    transition_worker_status(worker, WorkerStatus.IDLE)
    assert worker.status == WorkerStatus.IDLE
    transition_worker_status(worker, WorkerStatus.BUSY)
    assert worker.status == WorkerStatus.BUSY
    transition_worker_status(worker, WorkerStatus.IDLE)
    transition_worker_status(worker, WorkerStatus.OFFLINE)
    assert worker.status == WorkerStatus.OFFLINE


def test_eligibility_filter_enforces_all_rules() -> None:
    workers = [
        WorkerSnapshot(1, "ok", WorkerStatus.IDLE, "4.2.3", cpu_usage=25.0, ram_available_gb=8.0, has_gpu=True),
        WorkerSnapshot(2, "offline", WorkerStatus.OFFLINE, "4.2.3", cpu_usage=5.0, ram_available_gb=12.0, has_gpu=True),
        WorkerSnapshot(3, "hot-cpu", WorkerStatus.IDLE, "4.2.3", cpu_usage=92.0, ram_available_gb=12.0, has_gpu=True),
        WorkerSnapshot(4, "low-ram", WorkerStatus.IDLE, "4.2.3", cpu_usage=10.0, ram_available_gb=0.4, has_gpu=True),
        WorkerSnapshot(5, "no-gpu", WorkerStatus.IDLE, "4.2.3", cpu_usage=10.0, ram_available_gb=10.0, has_gpu=False),
        WorkerSnapshot(6, "bad-blender", WorkerStatus.IDLE, "3.6.5", cpu_usage=10.0, ram_available_gb=10.0, has_gpu=True),
    ]
    policy = EligibilityPolicy(
        max_cpu_percent=80.0,
        min_free_ram_gb=1.0,
        required_blender_version="4.2",
        require_gpu=True,
    )
    eligible = filter_eligible_workers(workers, policy)
    assert [w.worker_id for w in eligible] == [1]


def test_static_range_splitting_and_claim_restriction() -> None:
    ranges = compute_static_ranges(list(range(1, 11)), [10, 20, 30])
    assert ranges == {
        "10": {"frame_start": 1, "frame_end": 4},
        "20": {"frame_start": 5, "frame_end": 7},
        "30": {"frame_start": 8, "frame_end": 10},
    }
    scheduler = StaticScheduler()
    w20 = WorkerSnapshot(20, "w20", WorkerStatus.IDLE, "4.2")
    tasks = [TaskSnapshot(i, 1, i, static_ranges=ranges) for i in range(1, 11)]
    picked = scheduler.select_task(w20, tasks)
    assert picked is not None
    assert picked.frame_number == 5


def test_round_robin_persists_rotation_and_skips_ineligible(db_session: Session) -> None:
    rr = RoundRobinScheduler()
    workers = [
        WorkerSnapshot(1, "w1", WorkerStatus.IDLE, "4.2"),
        WorkerSnapshot(2, "w2", WorkerStatus.IDLE, "4.2"),
        WorkerSnapshot(3, "w3", WorkerStatus.IDLE, "4.2"),
    ]
    task = TaskSnapshot(1, 1, 1)
    ctx = {"db": db_session}
    first = rr.select_worker(task, workers, context=ctx)
    second = rr.select_worker(task, workers, context=ctx)
    # Remove worker 3 (ineligible) and verify rotation wraps cleanly without breaking.
    third = rr.select_worker(task, workers[:2], context=ctx)
    assert first is not None and second is not None and third is not None
    assert (first.worker_id, second.worker_id) == (1, 2)
    assert third.worker_id in (1, 2)


def test_resource_aware_prefers_fastest_lowest_ect_worker() -> None:
    # Isolated fake metrics solely for unit testing scheduler scoring math.
    slow = WorkerSnapshot(
        worker_id=1,
        hostname="slow",
        status=WorkerStatus.IDLE,
        blender_version="4.2",
        cpu_cores=4,
        cpu_benchmark=4.0,
        cpu_usage=60.0,
        ram_available_gb=4.0,
        active_task_count=1,
    )
    fast = WorkerSnapshot(
        worker_id=2,
        hostname="fast",
        status=WorkerStatus.IDLE,
        blender_version="4.2",
        cpu_cores=16,
        cpu_benchmark=0.8,
        cpu_usage=10.0,
        ram_available_gb=24.0,
        active_task_count=0,
    )
    weights = ResourceAwareWeights()
    assert estimate_completion_time(fast, False, weights) < estimate_completion_time(slow, False, weights)
    scheduler = ResourceAwareScheduler(weights=weights)
    chosen = scheduler.select_worker(TaskSnapshot(1, 1, 1), [slow, fast])
    assert chosen is not None and chosen.worker_id == 2


@pytest.mark.parametrize("mode", ["static", "round_robin", "resource_aware"])
def test_atomic_claims_under_each_scheduler(
    client: TestClient,
    db_session: Session,
    mode: str,
) -> None:
    headers = _auth_headers(client)
    w1 = _register_worker(client, f"w1-{mode}", cpu_cores=8, cpu_benchmark=1.0)
    w2 = _register_worker(client, f"w2-{mode}", cpu_cores=8, cpu_benchmark=1.2)
    job_id = _create_project_and_job(client, headers, frame_end=6, scheduler_mode=mode)

    start = client.post(f"/jobs/{job_id}/start", params={"scheduler_mode": mode}, headers=headers)
    assert start.status_code == 200, start.text

    def _claim(wid: int) -> int | None:
        r = client.post("/tasks/claim", json={"worker_id": wid}, headers=WORKER_HEADERS)
        assert r.status_code == 200, r.text
        task = r.json()["task"]
        return int(task["task_id"]) if task else None

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_claim, [w1, w2, w1, w2, w1, w2]))

    claimed_ids = [tid for tid in results if tid is not None]
    assert len(claimed_ids) == len(set(claimed_ids))
    attempts = list(db_session.scalars(select(TaskAttempt)).all())
    assert all(a.assigned_scheduler == mode for a in attempts)
    assert all(isinstance(a.queue_state, dict) for a in attempts)


def test_metrics_retention_and_experiment_endpoints(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers(client)
    wid = _register_worker(client, "retention-node")
    old_row = ResourceMetric(
        worker_id=wid,
        cpu=12.0,
        ram=20.0,
        timestamp=datetime.now(timezone.utc) - timedelta(hours=48),
    )
    db_session.add(old_row)
    db_session.commit()

    deleted = cleanup_old_metrics(db_session, retention_hours=24)
    assert deleted == 1

    history = client.get(f"/workers/{wid}/metrics", headers=headers)
    assert history.status_code == 200, history.text
    assert history.json()["latest"] is not None
    assert len(history.json()["history"]) == 1

    job_id = _create_project_and_job(client, headers, frame_end=1, scheduler_mode="round_robin")
    client.post(f"/jobs/{job_id}/start", headers=headers)
    claim = client.post("/tasks/claim", json={"worker_id": wid}, headers=WORKER_HEADERS)
    task = claim.json()["task"]
    assert task is not None
    client.post(
        f"/tasks/{task['task_id']}/complete",
        data={
            "worker_id": str(wid),
            "attempt_id": str(task["attempt_id"]),
            "duration_seconds": "1.5",
            "device_used": "CPU",
        },
        files={"frame_file": ("f.png", io.BytesIO(_png_bytes()), "image/png")},
        headers=WORKER_HEADERS,
    )

    exp = client.get(f"/jobs/{job_id}/metrics", headers=headers)
    assert exp.status_code == 200, exp.text
    body = exp.json()
    assert body["scheduler_mode"] == "round_robin"
    assert body["tasks_total"] == 1
    assert len(body["workers"]) == 1
    assert body["workers"][0]["tasks_completed"] == 1
