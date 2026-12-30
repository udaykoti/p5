"""Phase 2 API tests covering auth, uploads, jobs, RBAC, and status transitions."""

import io

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from backend.models.enums import JobStatus, UserRole
from backend.models.tables import User
from backend.services.errors import ConflictError
from backend.services.security import hash_password
from backend.services.status_service import validate_job_transition

VALID_BLEND_BYTES = b"BLENDER-v402REND" + b"\x00" * 64
VALID_ZIP_BYTES = b"PK\x03\x04" + b"\x00" * 32


def _register_and_login(
    client: TestClient, name: str, email: str, password: str = "StrongPass1"
) -> tuple[dict, str]:
    reg = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    user_data = reg.json()
    assert "password_hash" not in user_data
    assert user_data["role"] == "user"

    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return user_data, token


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _upload_blend(
    client: TestClient,
    token: str,
    name: str = "Cube Scene",
    filename: str = "scene.blend",
    content: bytes = VALID_BLEND_BYTES,
    assets_zip: tuple[str, bytes] | None = None,
):
    files: dict[str, tuple[str, io.BytesIO, str]] = {
        "blend_file": (filename, io.BytesIO(content), "application/octet-stream")
    }
    if assets_zip is not None:
        files["assets_zip"] = (assets_zip[0], io.BytesIO(assets_zip[1]), "application/zip")

    return client.post(
        "/projects/upload",
        data={"name": name},
        files=files,
        headers=_auth_header(token),
    )


def test_register_login_and_duplicate_email(client: TestClient) -> None:
    user, token = _register_and_login(client, "Alice", "alice@example.com")
    assert user["email"] == "alice@example.com"

    dup = client.post(
        "/auth/register",
        json={"name": "Alice Two", "email": "alice@example.com", "password": "StrongPass1"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "email_already_exists"

    me = client.get("/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_reject_weak_password(client: TestClient) -> None:
    res = client.post(
        "/auth/register",
        json={"name": "Bob", "email": "bob@example.com", "password": "weak"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "request_validation_error"


def test_wrong_password_and_unauthorized_access(client: TestClient) -> None:
    _register_and_login(client, "Alice", "alice@example.com")

    bad_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword9"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "invalid_credentials"

    no_token = client.get("/jobs")
    assert no_token.status_code == 401
    assert no_token.json()["error"]["code"] == "missing_token"

    bad_token = client.get("/jobs", headers={"Authorization": "Bearer not-a-real-jwt"})
    assert bad_token.status_code == 401


def test_valid_project_upload_with_optional_zip(client: TestClient) -> None:
    _, token = _register_and_login(client, "Alice", "alice@example.com")

    res = _upload_blend(
        client,
        token,
        name="Living Room",
        filename="living_room.blend",
        assets_zip=("textures.zip", VALID_ZIP_BYTES),
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["project"]["name"] == "Living Room"
    assert body["project"]["file_size"] == len(VALID_BLEND_BYTES)
    assert body["assets_file_size"] == len(VALID_ZIP_BYTES)


def test_invalid_uploads_rejected(client: TestClient) -> None:
    _, token = _register_and_login(client, "Alice", "alice@example.com")

    bad_ext = _upload_blend(client, token, filename="notes.txt", content=VALID_BLEND_BYTES)
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "invalid_extension"

    bad_magic = _upload_blend(client, token, filename="fake.blend", content=b"NOT_A_BLEND_FILE")
    assert bad_magic.status_code == 400
    assert bad_magic.json()["error"]["code"] == "invalid_blender_header"

    traversal = _upload_blend(client, token, filename="../evil.blend", content=VALID_BLEND_BYTES)
    assert traversal.status_code == 400
    assert traversal.json()["error"]["code"] == "invalid_filename"


def test_job_creation_status_listing_and_cancellation(client: TestClient) -> None:
    _, token = _register_and_login(client, "Alice", "alice@example.com")
    upload = _upload_blend(client, token, name="Turntable")
    project_id = upload.json()["project"]["project_id"]

    created = client.post(
        "/jobs",
        json={
            "project_id": project_id,
            "frame_start": 1,
            "frame_end": 5,
            "fps": 24,
            "engine": "CYCLES",
            "device": "CPU",
            "samples": 32,
            "resolution_x": 1280,
            "resolution_y": 720,
        },
        headers=_auth_header(token),
    )
    assert created.status_code == 201, created.text
    job = created.json()
    job_id = job["job_id"]
    assert job["status"] == "queued"
    assert job["frame_count"] == 5
    assert job["task_counts"]["pending"] == 5

    status_res = client.get(f"/jobs/{job_id}", headers=_auth_header(token))
    assert status_res.status_code == 200
    assert status_res.json()["task_counts"]["pending"] == 5

    listing = client.get("/jobs?page=1&page_size=10", headers=_auth_header(token))
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert len(listing.json()["items"]) == 1

    cancelled = client.post(f"/jobs/{job_id}/cancel", headers=_auth_header(token))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["task_counts"]["cancelled"] == 5

    # Re-cancelling a cancelled job must fail with an invalid transition error.
    invalid_repeat = client.post(f"/jobs/{job_id}/cancel", headers=_auth_header(token))
    assert invalid_repeat.status_code == 409
    assert invalid_repeat.json()["error"]["code"] == "invalid_job_transition"


def test_cross_user_access_denied_and_admin_allowed(
    client: TestClient, db_session: Session
) -> None:
    _, alice_token = _register_and_login(client, "Alice", "alice@example.com")
    _, bob_token = _register_and_login(client, "Bob", "bob@example.com")

    upload = _upload_blend(client, alice_token, name="Alice Scene")
    project_id = upload.json()["project"]["project_id"]

    job = client.post(
        "/jobs",
        json={
            "project_id": project_id,
            "frame_start": 1,
            "frame_end": 2,
            "fps": 24,
            "engine": "CYCLES",
            "device": "CPU",
            "samples": 16,
            "resolution_x": 640,
            "resolution_y": 360,
        },
        headers=_auth_header(alice_token),
    ).json()
    job_id = job["job_id"]

    assert client.get(f"/projects/{project_id}", headers=_auth_header(bob_token)).status_code == 403
    assert client.get(f"/jobs/{job_id}", headers=_auth_header(bob_token)).status_code == 403
    assert client.post(f"/jobs/{job_id}/cancel", headers=_auth_header(bob_token)).status_code == 403

    # Seed an admin user directly and confirm full visibility.
    admin = User(
        name="Admin",
        email="admin@example.com",
        password_hash=hash_password("AdminPass1"),
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()

    admin_login = client.post(
        "/auth/login", json={"email": "admin@example.com", "password": "AdminPass1"}
    )
    admin_token = admin_login.json()["access_token"]

    assert client.get(f"/jobs/{job_id}", headers=_auth_header(admin_token)).status_code == 200
    assert client.post(f"/jobs/{job_id}/cancel", headers=_auth_header(admin_token)).status_code == 200


def test_invalid_job_status_transition_rejected() -> None:
    validate_job_transition(JobStatus.QUEUED, JobStatus.RUNNING)
    with pytest.raises(ConflictError):
        validate_job_transition(JobStatus.COMPLETED, JobStatus.RUNNING)
