"""External dependency and uploaded asset ZIP validation.

Never extracts ZIP archives on the server; inspects only the central directory
listing via zipfile.ZipFile.namelist().
"""

from pathlib import Path, PurePosixPath
import zipfile


def _extract_filename(raw_path: str) -> str:
    """Return the normalized basename of a Blender-style path (handling // and \\)."""
    cleaned = raw_path.replace("\\", "/")
    if cleaned.startswith("//"):
        cleaned = cleaned[2:]
    return PurePosixPath(cleaned).name.lower()


def _read_zip_filenames(assets_zip_path: Path | None) -> set[str]:
    """Read lowercase basenames from an optional uploaded assets ZIP without extracting."""
    if assets_zip_path is None or not assets_zip_path.exists():
        return set()
    try:
        with zipfile.ZipFile(assets_zip_path, "r") as zf:
            names: set[str] = set()
            for entry in zf.namelist():
                if entry.endswith("/"):
                    continue
                names.add(PurePosixPath(entry.replace("\\", "/")).name.lower())
            return names
    except (OSError, zipfile.BadZipFile):
        return set()


def validate_scene_dependencies(
    blend_path: Path,
    external_dependencies: list[dict],
    assets_zip_path: Path | None = None,
) -> dict:
    """Flag missing external assets, relative/absolute path issues, and ZIP matches."""
    zip_names = _read_zip_filenames(assets_zip_path)
    blend_dir = blend_path.resolve().parent

    all_paths: list[str] = []
    missing_assets: list[dict] = []
    warnings: list[str] = []

    for dep in external_dependencies:
        kind = str(dep.get("kind", "unknown"))
        raw_path = str(dep.get("raw_path", ""))
        is_packed = bool(dep.get("is_packed", False))
        is_relative = bool(dep.get("is_relative", raw_path.startswith("//")))
        is_absolute = bool(dep.get("is_absolute", False))

        if not raw_path:
            continue
        all_paths.append(raw_path)

        if is_packed:
            continue

        if is_absolute:
            warnings.append(
                f"Absolute {kind} path '{raw_path}' may not exist on other LAN machines; prefer packed or relative paths."
            )
        elif is_relative:
            warnings.append(
                f"Relative {kind} path '{raw_path}' requires matching folder structure relative to the .blend file."
            )

        filename = _extract_filename(raw_path)
        exists_in_zip = bool(filename and filename in zip_names)

        exists_beside_blend = False
        if is_relative:
            rel_part = raw_path[2:].replace("\\", "/")
            candidate = (blend_dir / rel_part).resolve()
            if candidate.is_relative_to(blend_dir) and candidate.exists():
                exists_beside_blend = True
        elif Path(raw_path).is_absolute():
            exists_beside_blend = Path(raw_path).exists()

        if not exists_beside_blend and not exists_in_zip:
            missing_assets.append(
                {
                    "kind": kind,
                    "name": dep.get("name", ""),
                    "raw_path": raw_path,
                    "reason": (
                        "Not found next to .blend file or inside uploaded assets ZIP."
                        if assets_zip_path
                        else "Not found on disk and no assets ZIP was uploaded."
                    ),
                }
            )

    return {
        "external_paths": all_paths,
        "missing_assets": missing_assets,
        "warnings": warnings,
        "is_valid": len(missing_assets) == 0,
        "zip_checked": assets_zip_path is not None and assets_zip_path.exists(),
    }
