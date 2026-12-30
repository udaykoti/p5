"""Pytest suite for Phase 8 fault tolerance, recovery, cancellation, validation, and video."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import struct
from unittest.mock import MagicMock
import zlib

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models.enums import JobStatus, TaskStatus, WorkerStatus
from backend.models.tables import RenderJob, RenderOutput, RenderTask, TaskAttempt, Worker
from backend.services.heartbeat import detect_offline_workers, detect_timed_out_tasks
from backend.services.recovery import (
    compute_task_timeout_seconds,
    rebuild_queue_on_startup,
    recover_offline_worker_tasks,
)
from render_engine.frame_validator import validate_job_frames
from render_engine.video_generator import (
    VideoGenerationError,
    generate_video,
    verify_video_ffprobe,
)

WORKER_TOKEN = os.environ.get("WORKER_API_KEY", "test-worker-shared-token-phase4")
WORKER_HEADERS = {"X-Worker-Token": WORKER_TOKEN}


class _FakePipeline:
    def __init__(self, redis_store: "_FakeRedis") -> None:
        self._store = redis_store
        self._ops: list[tuple[str, tuple]] = []

    def delete(self, key: str) -> None:
        self._ops.append(("delete", (key,)))

    def rpush(self, key: str, *values: str) -> None:
        self._ops.append(("rpush", (key, *values)))

    def execute(self) -> list:
        for op, args in self._ops:
            getattr(self._store, op)(*args)
        self._ops.clear()
        return []


class _FakeRedis:
    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        items = self.lists.get(key, [])
        if end == -1:
            return list(items[start:])
        return list(items[start : end + 1])

    def rpush(self, key: str, *values: str) -> int:
        bucket = self.lists.setdefault(key, [])
        bucket.extend(str(v) for v in values)
        return len(bucket)

    def lpop(self, key: str) -> str | None:
        bucket = self.lists.get(key, [])
        return bucket.pop(0) if bucket else None

    def lrem(self, key: str, count: int, value: str) -> int:
        bucket = self.lists.get(key, [])
        if count != 0:
            raise NotImplementedError
        before = len(bucket)
        self.lists[key] = [v for v in bucket if v != str(value)]
        return before - len(self.lists[key])

    def delete(self, key: str) -> int:
        return 1 if self.lists.pop(key, None) is not None else 0

    def llen(self, key: str) -> int:
        return len(self.lists.get(key, []))

    def pipeline(self, transaction: bool = True) -> _FakePipeline:  # noqa: ARG002
        return _FakePipeline(self)


def _png_bytes(width: int = 8, height: int = 8) -> bytes:
    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + (b"\x20\x40\x60" * width) for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )


def _auth_headers(client: TestClient, email: str = "p8@example.com") -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"name": "User P8", "email": email, "password": "StrongPassword123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPassword123!"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _register_worker(client: TestClient, hostname: str) -> int:
    resp = client.post(
        "/workers/register",
        json={
            "hostname": hostname,
            "ip_address": "192.168.1.60",
            "os": "Linux 6.8",
            "cpu_model": "Test CPU",
            "cpu_cores": 8,
            "total_ram_gb": 16.0,
            "blender_version": "4.2.3 LTS",
            "cpu_benchmark": 1.0,
        },
        headers=WORKER_HEADERS,
    )
    assert resp.status_code == 200, resp.text
    wid = int(resp.json()["worker_id"])
    hb = client.post(
        "/workers/heartbeat",
        json={
            "worker_id": wid,
            "cpu": 10.0,
            "ram": 30.0,
            "ram_total_gb": 16.0,
            "ram_available_gb": 11.2,
            "status": "idle",
        },
        headers=WORKER_HEADERS,
    )
    assert hb.status_code == 200, hb.text
    return wid


def _create_job(
    client: TestClient,
    headers: dict[str, str],
    frame_end: int = 3,
    resolution_x: int = 64,
    resolution_y: int = 64,
) -> int:
    blend_bytes = b"BLENDER-v402" + b"\x00" * 128
    up = client.post(
        "/projects/upload",
        data={"name": "P8 Scene"},
        files={"blend_file": ("p8.blend", io.BytesIO(blend_bytes), "application/octet-stream")},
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
            "resolution_x": resolution_x,
            "resolution_y": resolution_y,
            "scheduler_mode": "round_robin",
        },
        headers=headers,
    )
    assert job.status_code in (200, 201), job.text
    return int(job.json()["job_id"])


def test_timeout_marks_offline_requeues_once_and_keeps_completed_untouched(
    client: TestClient,
    db_session: Session,
) -> None:
    fake_redis = _FakeRedis()
    headers = _auth_headers(client)
    w1 = _register_worker(client, "p8-w1")
    job_id = _create_job(client, headers, frame_end=2)
    client.post(f"/jobs/{job_id}/start", headers=headers)

    # Worker 1 claims frame 1 and completes it.
    c1 = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
    assert c1 is not None
    done_resp = client.post(
        f"/tasks/{c1['task_id']}/complete",
        data={
            "worker_id": str(w1),
            "attempt_id": str(c1["attempt_id"]),
            "duration_seconds": "1.5",
            "device_used": "CPU",
        },
        files={"frame_file": ("f1.png", io.BytesIO(_png_bytes(64, 64)), "image/png")},
        headers=WORKER_HEADERS,
    )
    assert done_resp.status_code == 200 and done_resp.json()["status"] == "completed"
    completed_frame_path = Path(
        db_session.scalar(select(RenderTask.output_path).where(RenderTask.task_id == c1["task_id"]))
    )
    assert completed_frame_path.exists()

    # Worker 1 claims frame 2 and then stops sending heartbeats.
    c2 = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
    assert c2 is not None
    w2 = _register_worker(client, "p8-w2")
    worker_row = db_session.scalar(select(Worker).where(Worker.worker_id == w1))
    worker_row.last_seen = datetime.now(timezone.utc) - timedelta(seconds=60)
    db_session.commit()

    result = detect_offline_workers(db_session, worker_timeout_seconds=20, max_retries=3, redis_client=fake_redis)
    assert w1 in result["offline_worker_ids"]
    assert result["requeued_tasks"] == 1
    assert db_session.scalar(select(Worker.status).where(Worker.worker_id == w1)) == WorkerStatus.OFFLINE

    # Running recovery twice is idempotent and does NOT duplicate tasks in Redis.
    second = recover_offline_worker_tasks(db_session, worker_id=w1, max_retries=3, redis_client=fake_redis)
    assert second["requeued"] == 0
    assert fake_redis.lrange(get_settings().redis_task_queue_key, 0, -1) == [str(c2["task_id"])]

    # Completed task and frame remain untouched.
    t1 = db_session.scalar(select(RenderTask).where(RenderTask.task_id == c1["task_id"]))
    assert t1.status == TaskStatus.COMPLETED
    assert completed_frame_path.exists()

    # Attempt for timed-out task closed with reason "worker_timeout".
    att = db_session.scalar(select(TaskAttempt).where(TaskAttempt.attempt_id == c2["attempt_id"]))
    assert att.status == "failed" and att.error == "worker_timeout"

    # Returning offline worker sends heartbeat -> flagged reregister_required=True.
    hb_back = client.post(
        "/workers/heartbeat",
        json={"worker_id": w1, "cpu": 5.0, "ram": 20.0, "status": "idle"},
        headers=WORKER_HEADERS,
    )
    assert hb_back.status_code == 200
    assert hb_back.json()["reregister_required"] is True

    # Worker 2 claims the recovered task and recovery latency is recorded.
    c2_retry = client.post("/tasks/claim", json={"worker_id": w2}, headers=WORKER_HEADERS).json()["task"]
    assert c2_retry is not None and c2_retry["task_id"] == c2["task_id"]
    t2 = db_session.scalar(select(RenderTask).where(RenderTask.task_id == c2["task_id"]))
    assert t2.recovery_latency_seconds is not None and t2.recovery_latency_seconds >= 0.0


def test_retry_limit_marks_task_failed_and_sets_job_warning(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers(client, email="retry@example.com")
    w1 = _register_worker(client, "retry-w1")
    job_id = _create_job(client, headers, frame_end=1)
    client.post(f"/jobs/{job_id}/start", headers=headers)

    # MAX_RETRIES=3 means 3 retries after the initial attempt (4 total attempts).
    for idx in range(4):
        claimed = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
        assert claimed is not None
        resp = client.post(
            f"/tasks/{claimed['task_id']}/fail",
            json={
                "worker_id": w1,
                "attempt_id": claimed["attempt_id"],
                "error_message": f"boom-{idx + 1}",
                "duration_seconds": 0.5,
            },
            headers=WORKER_HEADERS,
        )
        assert resp.status_code == 200
        expected = "requeued" if idx < 3 else "failed_permanently"
        assert resp.json()["status"] == expected

    task = db_session.scalar(select(RenderTask).where(RenderTask.job_id == job_id))
    assert task.status == TaskStatus.FAILED
    assert task.retry_count == 4
    job = db_session.scalar(select(RenderJob).where(RenderJob.job_id == job_id))
    assert job.warning_message is not None and "failed permanently" in job.warning_message


def test_per_task_execution_timeout_scaling_and_detection(
    client: TestClient,
    db_session: Session,
) -> None:
    assert compute_task_timeout_seconds(None, min_timeout_seconds=60, multiplier=3.0) == 60.0
    assert compute_task_timeout_seconds(10.0, min_timeout_seconds=60, multiplier=3.0) == 60.0
    assert compute_task_timeout_seconds(40.0, min_timeout_seconds=60, multiplier=3.0) == 120.0

    fake_redis = _FakeRedis()
    headers = _auth_headers(client, email="hung@example.com")
    w1 = _register_worker(client, "hung-w1")
    job_id = _create_job(client, headers, frame_end=1)
    client.post(f"/jobs/{job_id}/start", headers=headers)
    claimed = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]

    att = db_session.scalar(select(TaskAttempt).where(TaskAttempt.attempt_id == claimed["attempt_id"]))
    att.started_at = datetime.now(timezone.utc) - timedelta(seconds=120)
    db_session.commit()

    res = detect_timed_out_tasks(db_session, min_timeout_seconds=60, multiplier=3.0, max_retries=3, redis_client=fake_redis)
    assert res["requeued_tasks"] == 1
    assert db_session.scalar(select(RenderTask.status).where(RenderTask.task_id == claimed["task_id"])) == TaskStatus.PENDING


def test_late_duplicate_and_stale_attempt_are_discarded(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers(client, email="late@example.com")
    w1 = _register_worker(client, "late-w1")
    w2 = _register_worker(client, "late-w2")
    job_id = _create_job(client, headers, frame_end=1)
    client.post(f"/jobs/{job_id}/start", headers=headers)

    c1 = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
    # Simulate worker 1 failing/timing out and worker 2 claiming a new attempt.
    w1_row = db_session.scalar(select(Worker).where(Worker.worker_id == w1))
    w1_row.last_seen = datetime.now(timezone.utc) - timedelta(seconds=60)
    db_session.commit()
    detect_offline_workers(db_session, worker_timeout_seconds=20, max_retries=3, redis_client=_FakeRedis())

    c2 = client.post("/tasks/claim", json={"worker_id": w2}, headers=WORKER_HEADERS).json()["task"]
    assert c2 is not None and c2["attempt_id"] != c1["attempt_id"]

    # Late result from worker 1 with stale attempt_id is discarded safely.
    late_resp = client.post(
        f"/tasks/{c1['task_id']}/complete",
        data={
            "worker_id": str(w1),
            "attempt_id": str(c1["attempt_id"]),
            "duration_seconds": "9.0",
            "device_used": "CPU",
        },
        files={"frame_file": ("late.png", io.BytesIO(_png_bytes(64, 64)), "image/png")},
        headers=WORKER_HEADERS,
    )
    assert late_resp.status_code == 200
    assert late_resp.json()["status"] == "discarded_late"

    # Worker 2 submits valid winning result.
    win_resp = client.post(
        f"/tasks/{c2['task_id']}/complete",
        data={
            "worker_id": str(w2),
            "attempt_id": str(c2["attempt_id"]),
            "duration_seconds": "2.0",
            "device_used": "CPU",
        },
        files={"frame_file": ("win.png", io.BytesIO(_png_bytes(64, 64)), "image/png")},
        headers=WORKER_HEADERS,
    )
    assert win_resp.status_code == 200 and win_resp.json()["status"] == "completed"

    # Duplicate submit after completion is ignored cleanly.
    dup_resp = client.post(
        f"/tasks/{c2['task_id']}/complete",
        data={
            "worker_id": str(w2),
            "attempt_id": str(c2["attempt_id"]),
            "duration_seconds": "2.5",
            "device_used": "CPU",
        },
        files={"frame_file": ("dup.png", io.BytesIO(_png_bytes(64, 64)), "image/png")},
        headers=WORKER_HEADERS,
    )
    assert dup_resp.status_code == 200 and dup_resp.json()["status"] == "duplicate_ignored"


def test_master_restart_rebuilds_queue_without_duplicates(
    client: TestClient,
    db_session: Session,
) -> None:
    fake_redis = _FakeRedis()
    key = get_settings().redis_task_queue_key
    headers = _auth_headers(client, email="restart@example.com")
    w1 = _register_worker(client, "restart-w1")
    job_id = _create_job(client, headers, frame_end=3)
    client.post(f"/jobs/{job_id}/start", headers=headers)

    claimed = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
    # Simulate stale worker and dirty duplicate queue in Redis.
    w1_row = db_session.scalar(select(Worker).where(Worker.worker_id == w1))
    w1_row.last_seen = datetime.now(timezone.utc) - timedelta(seconds=60)
    db_session.commit()
    fake_redis.rpush(key, str(claimed["task_id"]), str(claimed["task_id"]), "99999")

    summary = rebuild_queue_on_startup(db_session, worker_timeout_seconds=20, max_retries=3, redis_client=fake_redis)
    assert summary["recovered_jobs"] == 1
    assert summary["reset_stale_tasks"] == 1
    assert summary["recovered_tasks"] == 3
    q = fake_redis.lrange(key, 0, -1)
    assert len(q) == 3 and len(q) == len(set(q))


def test_cancel_removes_pending_tasks_and_keeps_completed_frames(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_redis = _FakeRedis()
    key = get_settings().redis_task_queue_key
    monkeypatch.setattr("backend.services.queue_service.get_redis_client", lambda: fake_redis)

    headers = _auth_headers(client, email="cancel@example.com")
    w1 = _register_worker(client, "cancel-w1")
    job_id = _create_job(client, headers, frame_end=2)
    client.post(f"/jobs/{job_id}/start", headers=headers)

    c1 = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
    client.post(
        f"/tasks/{c1['task_id']}/complete",
        data={"worker_id": str(w1), "attempt_id": str(c1["attempt_id"]), "duration_seconds": "1.0", "device_used": "CPU"},
        files={"frame_file": ("f1.png", io.BytesIO(_png_bytes(64, 64)), "image/png")},
        headers=WORKER_HEADERS,
    )
    frame_path = Path(db_session.scalar(select(RenderTask.output_path).where(RenderTask.task_id == c1["task_id"])))
    c2 = client.post("/tasks/claim", json={"worker_id": w1}, headers=WORKER_HEADERS).json()["task"]
    fake_redis.rpush(key, str(c2["task_id"]))

    cancel_resp = client.post(f"/jobs/{job_id}/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"
    assert str(c2["task_id"]) not in fake_redis.lrange(key, 0, -1)
    assert frame_path.exists()

    hb = client.post(
        "/workers/heartbeat",
        json={"worker_id": w1, "cpu": 50.0, "ram": 40.0, "status": "busy"},
        headers=WORKER_HEADERS,
    )
    assert hb.status_code == 200
    assert job_id in hb.json()["cancel_job_ids"]
    assert c2["task_id"] in hb.json()["cancel_task_ids"]


def test_frame_validator_detects_missing_corrupt_zero_byte_and_blocks_video(tmp_path: Path) -> None:
    frames_dir = tmp_path / "job_1"
    frames_dir.mkdir(parents=True)
    (frames_dir / "frame_0001.png").write_bytes(_png_bytes(64, 64))
    (frames_dir / "frame_1.png").write_bytes(_png_bytes(64, 64))  # duplicate frame number
    (frames_dir / "frame_0002.png").write_bytes(b"")  # zero byte
    (frames_dir / "frame_0003.png").write_bytes(b"not-a-png-file-content-at-all")  # corrupt
    # frame_0004 missing -> gap
    (frames_dir / "frame_0005.png").write_bytes(_png_bytes(64, 64))

    report = validate_job_frames(
        frames_dir=frames_dir,
        frame_start=1,
        frame_end=5,
        expected_width=64,
        expected_height=64,
        allowed_root=tmp_path,
    )
    assert report.valid is False
    assert report.total_checked == 5
    assert report.missing_frames == [4]
    assert report.gaps == [4]
    assert report.duplicate_frames == [1]
    assert 2 in report.zero_byte_frames
    assert 2 in report.corrupt_frames and 3 in report.corrupt_frames

    with pytest.raises(VideoGenerationError, match="blocked"):
        generate_video(
            frames_dir=frames_dir,
            output_dir=tmp_path / "videos",
            frame_start=1,
            frame_end=5,
            fps=24,
            expected_width=64,
            expected_height=64,
        )


def test_ffprobe_verification_and_owner_only_download(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    video_file = tmp_path / "sample.mp4"
    video_file.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64)

    fake_proc = MagicMock(
        returncode=0,
        stdout=json.dumps(
            {
                "streams": [
                    {
                        "codec_name": "h264",
                        "width": 640,
                        "height": 360,
                        "nb_read_frames": "24",
                        "duration": "1.000",
                    }
                ],
                "format": {"duration": "1.000"},
            }
        ),
        stderr="",
    )
    monkeypatch.setattr("render_engine.video_generator.shutil.which", lambda _exe: "/usr/bin/ffprobe")
    monkeypatch.setattr("render_engine.video_generator.subprocess.run", lambda *a, **kw: fake_proc)

    probe = verify_video_ffprobe(video_file, expected_fps=24, expected_frames=24, expected_codec="libx264")
    assert probe.codec == "h264"
    assert probe.frame_count == 24
    assert probe.duration_seconds == 1.0

    # Owner-only download enforcement
    owner_headers = _auth_headers(client, email="owner@example.com")
    other_headers = _auth_headers(client, email="other@example.com")
    job_id = _create_job(client, owner_headers, frame_end=1)

    videos_root = get_settings().resolved_videos_dir.resolve()
    job_vid_dir = videos_root / str(job_id)
    job_vid_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = job_vid_dir / "output.mp4"
    out_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x01" * 32)
    db_session.add(
        RenderOutput(
            job_id=job_id,
            video_path=str(out_mp4),
            checksum="deadbeef",
            frame_count=1,
            duration_seconds=0.04,
            resolution_x=64,
            resolution_y=64,
            codec="h264",
        )
    )
    db_session.commit()

    denied = client.get(f"/jobs/{job_id}/download", headers=other_headers)
    assert denied.status_code == 403
    ok = client.get(f"/jobs/{job_id}/download", headers=owner_headers)
    assert ok.status_code == 200
    assert ok.headers["x-file-checksum-sha256"] == "deadbeef"
