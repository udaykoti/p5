"""Pytest suite for Phase 10 admin, research, profile, attempts, and frame preview APIs."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.enums import UserRole
from backend.models.tables import User


def _register_and_login(client: TestClient, name: str, email: str, password: str) -> tuple[int, dict[str, str]]:
    reg = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    uid = int(reg.json()["user_id"])
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return uid, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_admin_endpoints_reject_standard_users_and_allow_admins(
    client: TestClient,
    db_session: Session,
) -> None:
    _, user_headers = _register_and_login(client, "Regular User", "reg10@example.com", "StrongPass123!")
    admin_id, admin_headers = _register_and_login(client, "Admin User", "admin10@example.com", "StrongPass123!")

    # Standard user is blocked from all /admin/* endpoints.
    for path in ("/admin/users", "/admin/system-health", "/admin/logs", "/admin/config", "/admin/storage"):
        resp = client.get(path, headers=user_headers)
        assert resp.status_code == 403, f"Expected 403 for {path}, got {resp.status_code}"

    # Promote admin via DB directly (no default hardcoded admin account).
    admin_row = db_session.scalar(select(User).where(User.user_id == admin_id))
    assert admin_row is not None
    admin_row.role = UserRole.ADMIN
    db_session.commit()

    users_resp = client.get("/admin/users", headers=admin_headers)
    assert users_resp.status_code == 200
    assert users_resp.json()["total"] >= 2
    for item in users_resp.json()["items"]:
        assert "password_hash" not in item

    cfg_resp = client.get("/admin/config", headers=admin_headers)
    assert cfg_resp.status_code == 200
    cfg_body = cfg_resp.json()
    assert "secret_key" not in cfg_body
    assert "worker_api_key" not in cfg_body
    assert cfg_body["max_retries"] == 3

    health_resp = client.get("/admin/system-health", headers=admin_headers)
    assert health_resp.status_code == 200
    probe_names = {p["name"] for p in health_resp.json()["probes"]}
    assert "SQLite Database" in probe_names
    assert "Redis Queue" in probe_names

    storage_resp = client.get("/admin/storage", headers=admin_headers)
    assert storage_resp.status_code == 200
    assert "buckets" in storage_resp.json()


def test_profile_update_and_password_change(client: TestClient) -> None:
    _, headers = _register_and_login(client, "Old Name", "prof10@example.com", "StrongPass123!")

    patch_resp = client.patch("/auth/me", json={"name": "New Name"}, headers=headers)
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "New Name"

    bad_pw = client.post(
        "/auth/change-password",
        json={"current_password": "WrongPassword1", "new_password": "NewStrongPassword9"},
        headers=headers,
    )
    assert bad_pw.status_code == 401

    ok_pw = client.post(
        "/auth/change-password",
        json={"current_password": "StrongPass123!", "new_password": "NewStrongPassword9"},
        headers=headers,
    )
    assert ok_pw.status_code == 200
    assert ok_pw.json()["updated"] is True

    relogin = client.post("/auth/login", json={"email": "prof10@example.com", "password": "NewStrongPassword9"})
    assert relogin.status_code == 200


def test_research_and_ml_unavailable_states_and_traversal_block(client: TestClient) -> None:
    _, headers = _register_and_login(client, "Research User", "res10@example.com", "StrongPass123!")

    ds_resp = client.get("/research/dataset", headers=headers)
    assert ds_resp.status_code == 200
    assert "available" in ds_resp.json()

    ex_resp = client.get("/research/experiments", headers=headers)
    assert ex_resp.status_code == 200
    assert isinstance(ex_resp.json()["items"], list)

    trav_resp = client.get("/research/experiments/..%2F..%2F.env", headers=headers)
    assert trav_resp.status_code in (400, 404, 422)

    ml_eval = client.get("/ml/evaluation", headers=headers)
    assert ml_eval.status_code == 200
    assert "available" in ml_eval.json()

    ml_fi = client.get("/ml/feature-importance", headers=headers)
    assert ml_fi.status_code == 200
    assert "available" in ml_fi.json()


def test_ect_decisions_endpoint_ownership_and_persistence(
    client: TestClient,
    db_session: Session,
) -> None:
    from backend.models.tables import ECTDecision, Project, RenderJob, RenderTask, Worker
    from backend.models.enums import JobStatus, TaskStatus, WorkerStatus
    from datetime import datetime, timezone

    owner_id, owner_headers = _register_and_login(client, "ECT Owner", "ect_owner@example.com", "StrongPass123!")
    _, other_headers = _register_and_login(client, "Other User", "ect_other@example.com", "StrongPass123!")
    admin_id, admin_headers = _register_and_login(client, "ECT Admin", "ect_admin@example.com", "StrongPass123!")
    admin_row = db_session.scalar(select(User).where(User.user_id == admin_id))
    assert admin_row is not None
    admin_row.role = UserRole.ADMIN
    db_session.commit()

    project = Project(
        user_id=owner_id,
        name="ECT Scene",
        file_path="storage/uploads/ect.blend",
        file_size=1234,
    )
    db_session.add(project)
    db_session.flush()
    job = RenderJob(
        project_id=project.project_id,
        status=JobStatus.RUNNING,
        frame_start=1,
        frame_end=1,
        frame_step=1,
        frame_count=1,
        fps=24,
        engine="CYCLES",
        device="CPU",
        samples=16,
        resolution_x=128,
        resolution_y=128,
        scheduler_mode="ml_ect",
    )
    db_session.add(job)
    db_session.flush()
    task = RenderTask(job_id=job.job_id, frame_number=1, status=TaskStatus.PENDING)
    worker = Worker(
        hostname="ect-node-1",
        ip_address="127.0.0.1",
        hardware={"blender_version": "4.2.3"},
        status=WorkerStatus.IDLE,
    )
    db_session.add_all([task, worker])
    db_session.flush()

    db_session.add(
        ECTDecision(
            job_id=job.job_id,
            task_id=task.task_id,
            candidate_worker_id=worker.worker_id,
            selected_worker_id=worker.worker_id,
            is_selected=True,
            queue_workload_seconds=1.25,
            predicted_render_seconds=3.5,
            transfer_overhead_seconds=0.5,
            estimated_completion_time=5.25,
            model_version="test_model_v1",
            decided_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()

    # Other standard user is denied.
    denied = client.get(f"/jobs/{job.job_id}/ect-decisions", headers=other_headers)
    assert denied.status_code == 403

    # Owner and admin can inspect persisted records.
    for hdr in (owner_headers, admin_headers):
        ok = client.get(f"/jobs/{job.job_id}/ect-decisions", headers=hdr)
        assert ok.status_code == 200, ok.text
        rows = ok.json()
        assert len(rows) == 1
        assert rows[0]["job_id"] == job.job_id
        assert rows[0]["task_id"] == task.task_id
        assert rows[0]["candidate_worker_id"] == worker.worker_id
        assert rows[0]["selected_worker_id"] == worker.worker_id
        assert rows[0]["is_selected"] is True
        assert rows[0]["estimated_completion_time"] == 5.25
        assert rows[0]["model_version"] == "test_model_v1"


def test_cannot_demote_final_admin(client: TestClient, db_session: Session) -> None:
    admin_id, admin_headers = _register_and_login(client, "Solo Admin", "solo_admin@example.com", "StrongPass123!")
    admin_row = db_session.scalar(select(User).where(User.user_id == admin_id))
    assert admin_row is not None
    admin_row.role = UserRole.ADMIN
    db_session.commit()

    demote = client.patch(
        f"/admin/users/{admin_id}/role",
        json={"role": "user"},
        headers=admin_headers,
    )
    assert demote.status_code in (400, 409)
