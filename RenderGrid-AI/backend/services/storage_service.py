"""Safe upload validation and file storage confined under storage/uploads/{user_id}/{project_id}/.

Uploaded files are never executed, parsed, or extracted in Phase 2.
"""

from pathlib import Path
import re
import shutil

from fastapi import UploadFile

from backend.config import get_settings
from backend.services.errors import ValidationAppError

BLENDER_MAGIC = b"BLENDER"
ZIP_MAGIC_PREFIXES = (b"PK\x03\x04", b"PK\x05\x06")
CHUNK_SIZE = 1024 * 1024  # 1 MiB
SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(raw_name: str | None, expected_ext: str) -> str:
    """Strip directory components, reject traversal characters, and verify extension."""
    if not raw_name or not raw_name.strip():
        raise ValidationAppError("Uploaded file is missing a filename.", code="missing_filename")

    if ".." in raw_name or "/" in raw_name or "\\" in raw_name:
        raise ValidationAppError(
            "Filename must not contain path separators or traversal sequences.",
            code="invalid_filename",
        )

    basename = Path(raw_name).name
    if not basename.lower().endswith(expected_ext.lower()):
        raise ValidationAppError(
            f"Invalid file extension. Expected '{expected_ext}'.",
            code="invalid_extension",
        )

    stem = basename[: -len(expected_ext)]
    clean_stem = SAFE_NAME_RE.sub("_", stem).strip("._-")
    if not clean_stem:
        clean_stem = "upload"
    return f"{clean_stem}{expected_ext.lower()}"


def _resolve_confined_path(base_dir: Path, filename: str) -> Path:
    """Ensure the destination path stays strictly inside base_dir."""
    resolved_base = base_dir.resolve()
    resolved_target = (resolved_base / filename).resolve()
    if not resolved_target.is_relative_to(resolved_base):
        raise ValidationAppError("Invalid destination file path.", code="path_traversal_blocked")
    return resolved_target


def get_project_upload_dir(user_id: int, project_id: int) -> Path:
    """Build and confine storage/uploads/{user_id}/{project_id}/."""
    root = get_settings().resolved_upload_dir.resolve()
    target = (root / str(user_id) / str(project_id)).resolve()
    if not target.is_relative_to(root):
        raise ValidationAppError("Invalid upload storage directory.", code="path_traversal_blocked")
    target.mkdir(parents=True, exist_ok=True)
    return target


async def _stream_and_validate_file(
    upload: UploadFile,
    destination: Path,
    max_bytes: int,
    magic_check,
) -> int:
    """Stream upload to disk while enforcing size limits and header magic bytes."""
    total_bytes = 0
    header_checked = False
    header_buf = bytearray()

    try:
        with destination.open("wb") as out_file:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise ValidationAppError(
                        f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
                        code="file_too_large",
                    )

                if not header_checked:
                    header_buf.extend(chunk[:16])
                    if len(header_buf) >= 7:
                        magic_check(bytes(header_buf))
                        header_checked = True

                out_file.write(chunk)

        if total_bytes == 0:
            raise ValidationAppError("Uploaded file is empty.", code="empty_file")

        if not header_checked:
            magic_check(bytes(header_buf))

        return total_bytes
    except Exception:
        if destination.exists():
            destination.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def _check_blender_magic(header: bytes) -> None:
    if not header.startswith(BLENDER_MAGIC):
        raise ValidationAppError(
            "Invalid Blender file: missing 'BLENDER' header magic bytes.",
            code="invalid_blender_header",
        )


def _check_zip_magic(header: bytes) -> None:
    if not any(header.startswith(prefix) for prefix in ZIP_MAGIC_PREFIXES):
        raise ValidationAppError(
            "Invalid ZIP archive: unrecognized ZIP header bytes.",
            code="invalid_zip_header",
        )


async def save_project_files(
    user_id: int,
    project_id: int,
    blend_file: UploadFile,
    assets_zip: UploadFile | None = None,
) -> tuple[str, int, str | None, int | None]:
    """Validate and save a .blend file and optional assets ZIP for a project."""
    max_bytes = get_settings().max_upload_bytes
    blend_name = sanitize_filename(blend_file.filename, ".blend")
    project_dir = get_project_upload_dir(user_id, project_id)
    blend_dest = _resolve_confined_path(project_dir, blend_name)

    try:
        blend_size = await _stream_and_validate_file(
            blend_file, blend_dest, max_bytes, _check_blender_magic
        )
        assets_path: str | None = None
        assets_size: int | None = None

        if assets_zip is not None and assets_zip.filename:
            zip_name = sanitize_filename(assets_zip.filename, ".zip")
            zip_dest = _resolve_confined_path(project_dir, zip_name)
            assets_size = await _stream_and_validate_file(
                assets_zip, zip_dest, max_bytes, _check_zip_magic
            )
            assets_path = str(zip_dest)

        return str(blend_dest), blend_size, assets_path, assets_size
    except Exception:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise
