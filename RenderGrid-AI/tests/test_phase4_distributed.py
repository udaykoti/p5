"""Pytest suite for Phase 4 distributed master-worker APIs and atomic claiming."""

from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import os
import struct
import threading
import zlib

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.enums import JobStatus, TaskStatus
from backend.models.tables import RenderJob, RenderTask, ResourceMetric, TaskAttempt, Worker

WORKER_TOKEN = os.environ.get("WORKER_API_KEY", "test-worker-shared-token-phase4")
WORKER_HEADERS = {"X-Worker-Token": WORKER_TOKEN}


class FakeRedisList:
    """Thread-safe in-memory Redis list shim for FCFS queue tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: deque[str] = deque()

    def rpush(self, _key: str, *values: str) -> int:
        with self._lock:
            for value in values:
                self._items.append(str(value))
            return len(self._items)

    def lpop(self, _key: str) -> str | None:
        with self._lock:
            if not self._items:
                return None
            return self._items.popleft()

    def llen(self, _key: str) -> int:
        with self._lock:
            return len(self._items)


def _make_valid_png_bytes(width: int = 8, height: int = 8) -> bytes:
    """Build a minimal valid RGB PNG byte string using Python stdlib only."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + b"\x40\x80\xc0" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows))
        + _chunk(b"IEND", b"")
    )


def _make_minimal_blend_bytes() -> bytes:
    """Minimal valid .blend header bytes matching project upload validation."""
    return b"BLENDER-v402" + b"\x00" * 128


def _auth_headers(client: TestClient) -> dict[str, str]:
    reg = client.post(
        "/auth/register",
        json={
            "name": "Phase4 Admin",
            "email": "phase4@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code in (200, 201), reg.text
    login = client.post(
        "/auth/login",
        json={"email": "phase4@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _register_worker(
    client: TestClient,
    hostname: str = "worker-node-01",
    blender_version: str = "4.2.3 LTS",
) -> dict:
    payload = {
        "hostname": hostname,
        "ip_address": "192.168.1.50",
        "os": "Linux 6.8",
        "cpu_model": "AMD Ryzen 7 7800X3D",
        "cpu_cores": 16,
        "total_ram_gb": 32.0,
        "gpu_model": "NVIDIA RTX 4070",
        "gpu_vram_mb": 12288,
        "blender_version": blender_version,
    }
    resp = client.post("/workers/register", json=payload, headers=WORKER_HEADERS)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def _create_project_and_job(
    client: TestClient,
    user_headers: dict[str, str],
    frame_start: int = 1,
    frame_end: int = 4,
) -> tuple[int, int, bytes]:
    blend_bytes = _make_minimal_blend_bytes()
    upload = client.post(
        "/projects/upload",
        data={"name": "Phase4 Cube"},
        files={"blend_file": ("cube.blend", io.BytesIO(blend_bytes), "application/octet-stream")},
        headers=user_headers,
    )
    assert upload.status_code in (200, 201), upload.text
    project_id = upload.json()["project"]["project_id"]

    job_resp = client.post(
        "/jobs",
        json={
            "project_id": project_id,
            "frame_start": frame_start,
            "frame_end": frame_end,
            "fps": 24,
            "engine": "CYCLES",
            "device": "CPU",
            "samples": 16,
            "resolution_x": 640,
            "resolution_y": 360,
        },
        headers=user_headers,
    )
    assert job_resp.status_code in (200, 201), job_resp.text
    return project_id, job_resp.json()["job_id"], blend_bytes


@pytest.fixture()
def fake_redis(monkeypatch: pytest.MonkeyPatch) -> FakeRedisList:
    queue = FakeRedisList()
    monkeypatch.setattr("backend.services.queue_service.get_redis_client", lambda: queue)
    return queue


def test_worker_auth_rejects_missing_or_invalid_token(client: TestClient) -> None:
    payload = {
        "hostname": "bad-worker",
        "ip_address": "192.168.1.99",
        "os": "Windows 11",
        "cpu_model": "Intel i5",
        "cpu_cores": 8,
        "total_ram_gb": 16.0,
        "blender_version": "4.2.3 LTS",
    }
    missing = client.post("/workers/register", json=payload)
    assert missing.status_code == 401

    invalid = client.post(
        "/workers/register",
        json=payload,
        headers={"X-Worker-Token": "wrong-token"},
    )
    assert invalid.status_code == 401


def test_worker_registration_dedupes_hostname_and_checks_blender_version(
    client: TestClient,
    db_session: Session,
) -> None:
    first = _register_worker(client, hostname="render-pc-a", blender_version="4.2.1")
    second = _register_worker(client, hostname="render-pc-a", blender_version="4.2.5 LTS")
    assert first["worker_id"] == second["worker_id"]

    workers = list(db_session.scalars(select(Worker)).all())
    assert len(workers) == 1

    mismatch = client.post(
        "/workers/register",
        json={
            "hostname": "render-pc-old",
            "ip_address": "192.168.1.77",
            "os": "Linux 6.6",
            "cpu_model": "Intel i7",
            "cpu_cores": 12,
            "total_ram_gb": 32.0,
            "blender_version": "3.6.5 LTS",
        },
        headers=WORKER_HEADERS,
    )
    assert mismatch.status_code == 409


def test_heartbeat_inserts_metric_and_lists_workers(
    client: TestClient,
    db_session: Session,
) -> None:
    worker = _register_worker(client, hostname="hb-node")
    hb = client.post(
        "/workers/heartbeat",
        json={
            "worker_id": worker["worker_id"],
            "cpu": 42.5,
            "ram": 61.0,
            "gpu": 15.2,
            "status": "idle",
        },
        headers=WORKER_HEADERS,
    )
    assert hb.status_code == 200, hb.text

    metrics = list(db_session.scalars(select(ResourceMetric)).all())
    assert len(metrics) == 1
    assert metrics[0].cpu == pytest.approx(42.5)

    user_headers = _auth_headers(client)
    listing = client.get("/workers", headers=user_headers)
    assert listing.status_code == 200, listing.text
    items = listing.json()
    assert len(items) == 1
    assert items[0]["hostname"] == "hb-node"
    assert items[0]["latest_metric"]["ram"] == pytest.approx(61.0)


def test_start_claim_download_complete_duplicate_and_fail_requeue(
    client: TestClient,
    db_session: Session,
    fake_redis: FakeRedisList,
) -> None:
    user_headers = _auth_headers(client)
    worker = _register_worker(client, hostname="worker-full-flow")
    worker_id = worker["worker_id"]
    project_id, job_id, blend_bytes = _create_project_and_job(
        client, user_headers, frame_start=1, frame_end=2
    )

    start_resp = client.post(
        f"/jobs/{job_id}/start?scheduler_mode=resource_aware",
        headers=user_headers,
    )
    assert start_resp.status_code == 200, start_resp.text
    assert start_resp.json()["enqueued_tasks"] == 2
    assert fake_redis.llen("rendergrid:test:queue") == 2

    # Claim frame 1 (FCFS order)
    claim1 = client.post("/tasks/claim", json={"worker_id": worker_id}, headers=WORKER_HEADERS)
    assert claim1.status_code == 200, claim1.text
    task1 = claim1.json()["task"]
    assert task1 is not None
    assert task1["frame_number"] == 1

    # Verify streaming download + SHA-256 checksum header
    download = client.get(
        f"/projects/{project_id}/download?kind=blend",
        headers=WORKER_HEADERS,
    )
    assert download.status_code == 200, download.text
    expected_sha = hashlib.sha256(blend_bytes).hexdigest()
    assert download.headers.get("X-File-Checksum-SHA256") == expected_sha
    assert download.content == blend_bytes

    # Fail task 1 -> re-queues at the back of Redis, increments retry_count
    fail_resp = client.post(
        f"/tasks/{task1['task_id']}/fail",
        json={
            "worker_id": worker_id,
            "attempt_id": task1["attempt_id"],
            "error_message": "Simulated render error",
            "duration_seconds": 1.25,
        },
        headers=WORKER_HEADERS,
    )
    assert fail_resp.status_code == 200, fail_resp.text
    assert fail_resp.json()["status"] == "requeued"

    refreshed_t1 = db_session.get(RenderTask, task1["task_id"])
    assert refreshed_t1 is not None
    assert refreshed_t1.status == TaskStatus.PENDING
    assert refreshed_t1.retry_count == 1

    # Complete both frames -> job auto-transitions to render_complete
    png_bytes = _make_valid_png_bytes()
    claimed_frames: list[int] = []
    last_task_info = None
    for _ in range(2):
        claim = client.post("/tasks/claim", json={"worker_id": worker_id}, headers=WORKER_HEADERS)
        assert claim.status_code == 200
        info = claim.json()["task"]
        assert info is not None
        claimed_frames.append(info["frame_number"])
        last_task_info = info

        done = client.post(
            f"/tasks/{info['task_id']}/complete",
            data={
                "worker_id": str(worker_id),
                "attempt_id": str(info["attempt_id"]),
                "duration_seconds": "2.4",
                "device_used": "CPU",
            },
            files={"frame_file": ("frame.png", io.BytesIO(png_bytes), "image/png")},
            headers=WORKER_HEADERS,
        )
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "completed"

    assert set(claimed_frames) == {1, 2}
    job_row = db_session.get(RenderJob, job_id)
    assert job_row is not None
    assert job_row.status == JobStatus.RENDER_COMPLETE

    # Duplicate completion must be safely ignored
    assert last_task_info is not None
    dup = client.post(
        f"/tasks/{last_task_info['task_id']}/complete",
        data={
            "worker_id": str(worker_id),
            "attempt_id": str(last_task_info["attempt_id"]),
            "duration_seconds": "2.4",
            "device_used": "CPU",
        },
        files={"frame_file": ("frame.png", io.BytesIO(png_bytes), "image/png")},
        headers=WORKER_HEADERS,
    )
    assert dup.status_code == 200
    assert dup.json()["status"] == "duplicate_ignored"

    # Empty queue returns task=None
    empty_claim = client.post("/tasks/claim", json={"worker_id": worker_id}, headers=WORKER_HEADERS)
    assert empty_claim.status_code == 200
    assert empty_claim.json()["task"] is None

    # Attempt history includes the failed attempt + succeeded attempts
    attempts = list(db_session.scalars(select(TaskAttempt)).all())
    assert len(attempts) == 3


def test_concurrent_atomic_claims_never_duplicate(
    client: TestClient,
    fake_redis: FakeRedisList,
) -> None:
    user_headers = _auth_headers(client)
    w1 = _register_worker(client, hostname="concurrent-w1")["worker_id"]
    w2 = _register_worker(client, hostname="concurrent-w2")["worker_id"]
    _, job_id, _ = _create_project_and_job(client, user_headers, frame_start=1, frame_end=10)

    start_resp = client.post(f"/jobs/{job_id}/start", headers=user_headers)
    assert start_resp.status_code == 200

    # Push duplicate task IDs into queue to stress the SQL conditional UPDATE guard.
    first_tasks = client.get(f"/jobs/{job_id}/tasks", headers=user_headers).json()
    for row in first_tasks[:3]:
        fake_redis.rpush("rendergrid:test:queue", str(row["task_id"]))

    worker_ids = [w1, w2] * 7

    def _claim_one(wid: int) -> int | None:
        resp = client.post("/tasks/claim", json={"worker_id": wid}, headers=WORKER_HEADERS)
        assert resp.status_code == 200
        task = resp.json()["task"]
        return int(task["task_id"]) if task is not None else None

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_claim_one, worker_ids))

    claimed_ids = [tid for tid in results if tid is not None]
    assert len(claimed_ids) == 10
    assert len(set(claimed_ids)) == 10
