"""Pydantic v2 schemas for project uploads."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: int
    user_id: int
    name: str
    file_path: str
    file_size: int
    created_at: datetime


class ProjectUploadResponse(BaseModel):
    project: ProjectResponse
    assets_file_path: str | None = None
    assets_file_size: int | None = None
