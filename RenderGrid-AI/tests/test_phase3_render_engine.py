"""Phase 3 pytest suite: Blender executor, scene analyzer, asset validation, idempotent tasks, and APIs."""

import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zlib
import zipfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from backend.models.enums import JobStatus, TaskStatus
from backend.models.tables import Project, RenderJob, User
from backend.services.job_service import create_tasks_for_job
from backend.services.security import hash_password
from render_engine.asset_validator import validate_scene_dependencies
from render_engine.blender_runner import render_frame
from render_engine.frame_validator import validate_png_frame
from render_engine.scene_analyzer import (
    END_MARKER,
    START_MARKER,
    SceneAnalysisError,
    parse_analysis_output,
)

TINY_CUBE_BLEND = Path(__file__).resolve().parent / "assets" / "tiny_cube.blend"


def _make_minimal_png(width: int = 2, height: int = 2) -> bytes:
    """Create a valid minimal RGB PNG purely with stdlib for validator tests."""
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows))
        + chunk(b"IEND", b"")
    )


def test_render_frame_missing_file(tmp_path: Path) -> None:
    result = render_frame(
        blend_path=tmp_path / "does_not_exist.blend",
        frame_number=1,
        output_dir=tmp_path / "frames",
        allowed_storage_root=tmp_path,
    )
    assert result.success is False
    assert "not found" in (result.error_message or "").lower()


def test_render_frame_bad_frame_number(tmp_path: Path) -> None:
    fake_blend = tmp_path / "scene.blend"
    fake_blend.write_bytes(b"BLENDER-v402TEST")
    result = render_frame(
        blend_path=fake_blend,
        frame_number=-5,
        output_dir=tmp_path / "frames",
        allowed_storage_root=tmp_path,
    )
    assert result.success is False
    assert "invalid frame number" in (result.error_message or "").lower()


def test_render_frame_timeout_kills_hung_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify timeout handling kills a hung subprocess cleanly without requiring Blender."""
    fake_blend = tmp_path / "scene.blend"
    fake_blend.write_bytes(b"BLENDER-v402TEST")
    out_dir = tmp_path / "frames"

    class HangingPopen:
        def __init__(self, *args, **kwargs):
            self.pid = 999999
            self.returncode = -9

        def communicate(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired(cmd="blender", timeout=timeout)
            return "", ""

    monkeypatch.setattr("render_engine.blender_runner.shutil.which", lambda _: sys.executable)
    monkeypatch.setattr("render_engine.blender_runner.subprocess.Popen", HangingPopen)
    monkeypatch.setattr("render_engine.blender_runner._kill_process_tree", lambda pid: None)

    result = render_frame(
        blend_path=fake_blend,
        frame_number=1,
        output_dir=out_dir,
        timeout_seconds=1,
        allowed_storage_root=tmp_path,
    )
    assert result.success is False
    assert "timed out" in (result.error_message or "").lower()


def test_parse_scene_analysis_json_markers() -> None:
    sample = {
        "blender_version": "4.2.0",
        "frame_start": 1,
        "frame_end": 10,
        "frame_step": 2,
        "fps": 24.0,
        "resolution_x": 1280,
        "resolution_y": 720,
        "resolution_percentage": 100,
        "engine": "CYCLES",
        "samples": 32,
        "object_count": 4,
        "mesh_count": 2,
        "total_polygon_count": 12,
        "light_count": 1,
        "light_types": {"POINT": 1},
        "texture_count": 1,
        "image_count": 1,
        "material_count": 1,
        "external_dependencies": [],
    }
    noisy_stdout = f"Blender loading...\n{START_MARKER}\n{json.dumps(sample)}\n{END_MARKER}\nDone."
    parsed = parse_analysis_output(noisy_stdout)
    assert parsed["total_polygon_count"] == 12
    assert parsed["light_types"] == {"POINT": 1}

    with pytest.raises(SceneAnalysisError):
        parse_analysis_output("no markers here")


def test_missing_texture_and_zip_dependency_validation(tmp_path: Path) -> None:
    blend_path = tmp_path / "scene.blend"
    blend_path.write_bytes(b"BLENDER-v402TEST")

    assets_zip = tmp_path / "assets.zip"
    with zipfile.ZipFile(assets_zip, "w") as zf:
        zf.writestr("textures/wood.png", b"dummy")

    deps = [
        {
            "kind": "image",
            "name": "wood.png",
            "raw_path": "//textures/wood.png",
            "is_packed": False,
            "is_relative": True,
            "is_absolute": False,
        },
        {
            "kind": "image",
            "name": "missing.png",
            "raw_path": "/abs/path/missing.png",
            "is_packed": False,
            "is_relative": False,
            "is_absolute": True,
        },
    ]

    report = validate_scene_dependencies(blend_path, deps, assets_zip_path=assets_zip)
    assert report["is_valid"] is False
    assert len(report["missing_assets"]) == 1
    assert report["missing_assets"][0]["name"] == "missing.png"
    assert any("Absolute" in w for w in report["warnings"])
    assert any("Relative" in w for w in report["warnings"])


def test_frame_validator_accepts_valid_png_and_rejects_corrupt(tmp_path: Path) -> None:
    good = tmp_path / "frame_0001.png"
    good.write_bytes(_make_minimal_png(4, 4))
    ok, err = validate_png_frame(good, allowed_root=tmp_path)
    assert ok is True
    assert err is None

    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    ok_empty, _ = validate_png_frame(empty, allowed_root=tmp_path)
    assert ok_empty is False

    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"not a real png file at all")
    ok_corrupt, _ = validate_png_frame(corrupt, allowed_root=tmp_path)
    assert ok_corrupt is False


def test_create_tasks_for_job_is_idempotent_with_step(db_session: Session, tmp_path: Path) -> None:
    user = User(name="U", email="u@example.com", password_hash=hash_password("Pass1234"))
    db_session.add(user)
    db_session.flush()

    project = Project(
        user_id=user.user_id,
        name="StepTest",
        file_path=str(tmp_path / "s.blend"),
        file_size=100,
    )
    db_session.add(project)
    db_session.flush()

    job = RenderJob(
        project_id=project.project_id,
        status=JobStatus.QUEUED,
        frame_start=1,
        frame_end=10,
        frame_step=3,
        frame_count=4,
        fps=24,
        engine="CYCLES",
        device="CPU",
        samples=8,
        resolution_x=320,
        resolution_y=180,
    )
    db_session.add(job)
    db_session.commit()

    first = create_tasks_for_job(db_session, job.job_id)
    second = create_tasks_for_job(db_session, job.job_id)
    assert [t.frame_number for t in first] == [1, 4, 7, 10]
    assert len(second) == 4
    assert all(t.status == TaskStatus.PENDING for t in second)


def test_phase3_api_routes_analyze_render_local_and_tasks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.post(
        "/auth/register",
        json={"name": "Alice", "email": "alice3@example.com", "password": "StrongPass1"},
    )
    token = client.post(
        "/auth/login",
        json={"email": "alice3@example.com", "password": "StrongPass1"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    upload = client.post(
        "/projects/upload",
        data={"name": "Cube"},
        files={"blend_file": ("cube.blend", io.BytesIO(b"BLENDER-v402" + b"\x00" * 32), "application/octet-stream")},
        headers=headers,
    )
    project_id = upload.json()["project"]["project_id"]

    job_res = client.post(
        "/jobs",
        json={
            "project_id": project_id,
            "frame_start": 1,
            "frame_end": 5,
            "frame_step": 2,
            "fps": 24,
            "engine": "CYCLES",
            "device": "CPU",
            "samples": 8,
            "resolution_x": 320,
            "resolution_y": 180,
        },
        headers=headers,
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["job_id"]

    monkeypatch.setattr(
        "backend.api.jobs.analyze_scene",
        lambda *args, **kwargs: {"object_count": 4, "mesh_count": 2, "dependency_validation": {"is_valid": True}},
    )
    analyze_res = client.post(f"/jobs/{job_id}/analyze", headers=headers)
    assert analyze_res.status_code == 200
    assert analyze_res.json()["features"]["object_count"] == 4

    tasks_res = client.get(f"/jobs/{job_id}/tasks", headers=headers)
    assert tasks_res.status_code == 200
    assert [t["frame_number"] for t in tasks_res.json()] == [1, 3, 5]

    monkeypatch.setattr("backend.api.jobs.run_job_locally_background", lambda jid: None)
    start_res = client.post(f"/jobs/{job_id}/render-local", headers=headers)
    assert start_res.status_code == 202
    assert start_res.json()["tasks_total"] == 3


@pytest.mark.skipif(
    shutil.which("blender") is None or not TINY_CUBE_BLEND.exists(),
    reason="Requires local Blender CLI and tests/assets/tiny_cube.blend",
)
def test_live_render_tiny_cube_frame(tmp_path: Path) -> None:
    result = render_frame(
        blend_path=TINY_CUBE_BLEND,
        frame_number=1,
        output_dir=tmp_path / "frames",
        engine="CYCLES",
        device="CPU",
        samples=4,
        resolution=(160, 90),
        allowed_storage_root=tmp_path,
    )
    assert result.success is True, result.error_message
    assert result.duration_seconds > 0
    assert result.output_path is not None
    assert Path(result.output_path).exists()
