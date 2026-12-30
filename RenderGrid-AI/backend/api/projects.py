"""Project upload and lookup routes with strict validation and ownership checks."""

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import get_current_user, require_worker_token
from backend.config import get_settings
from backend.database.session import get_db
from backend.models.tables import Project, User
from backend.schemas.project import ProjectResponse, ProjectUploadResponse
from backend.services.checksum_service import compute_sha256
from backend.services.errors import NotFoundError, ValidationAppError
from backend.services.job_service import get_project_for_user, list_projects_for_user
from backend.services.storage_service import save_project_files

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.post(
    "/upload",
    response_model=ProjectUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a .blend scene file and optional assets ZIP",
)
async def upload_project(
    name: str = Form(..., min_length=2, max_length=200),
    blend_file: UploadFile = File(..., description="Blender scene file (.blend)"),
    assets_zip: UploadFile | None = File(default=None, description="Optional textures/assets archive (.zip)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectUploadResponse:
    cleaned_name = name.strip()
    if len(cleaned_name) < 2:
        raise ValidationAppError("Project name must be at least 2 characters.", code="invalid_project_name")

    project = Project(
        user_id=current_user.user_id,
        name=cleaned_name,
        file_path="pending",
        file_size=0,
    )
    db.add(project)
    db.flush()

    try:
        blend_path, blend_size, assets_path, assets_size = await save_project_files(
            user_id=current_user.user_id,
            project_id=project.project_id,
            blend_file=blend_file,
            assets_zip=assets_zip,
        )
    except Exception:
        db.rollback()
        raise

    project.file_path = blend_path
    project.file_size = blend_size
    db.commit()
    db.refresh(project)

    return ProjectUploadResponse(
        project=ProjectResponse.model_validate(project),
        assets_file_path=assets_path,
        assets_file_size=assets_size,
    )


@router.get("", response_model=list[ProjectResponse], summary="List accessible projects")
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Project]:
    return list_projects_for_user(db, current_user)


@router.get("/{project_id}", response_model=ProjectResponse, summary="Get a single project by ID")
def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Project:
    return get_project_for_user(db, project_id, current_user)


@router.get(
    "/{project_id}/download",
    summary="Stream project .blend or optional assets ZIP to an authenticated worker",
)
def download_project_file(
    project_id: int,
    kind: str = Query(default="blend", pattern="^(blend|assets)$"),
    _: str = Depends(require_worker_token),
    db: Session = Depends(get_db),
) -> FileResponse:
    project = db.scalar(select(Project).where(Project.project_id == project_id))
    if project is None:
        raise NotFoundError(f"Project {project_id} not found.", code="project_not_found")

    upload_root = get_settings().resolved_upload_dir.resolve()
    blend_path = Path(project.file_path).resolve()

    if kind == "blend":
        target = blend_path
    else:
        zips = sorted(blend_path.parent.glob("*.zip")) if blend_path.parent.exists() else []
        if not zips:
            raise NotFoundError("No assets ZIP uploaded for this project.", code="assets_not_found")
        target = zips[0].resolve()

    if not target.is_relative_to(upload_root) or not target.exists():
        raise NotFoundError("Requested project file not found.", code="file_not_found")

    checksum = compute_sha256(target)
    return FileResponse(
        path=str(target),
        filename=target.name,
        media_type="application/octet-stream",
        headers={
            "X-File-Checksum-SHA256": checksum,
            "X-File-Name": target.name,
        },
    )
