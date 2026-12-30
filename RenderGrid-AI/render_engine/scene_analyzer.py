"""Headless Blender scene analyzer returning structured scene features and dependency validation."""

import json
from pathlib import Path
import shutil
import subprocess

from backend.config import PROJECT_ROOT, get_settings
from backend.logging_config import setup_logging
from render_engine.asset_validator import validate_scene_dependencies

logger = setup_logging("rendergrid.scene_analyzer")

START_MARKER = "RENDERGRID_ANALYSIS_JSON_START"
END_MARKER = "RENDERGRID_ANALYSIS_JSON_END"
ANALYZE_SCRIPT = PROJECT_ROOT / "render_engine" / "blender_scripts" / "analyze_scene.py"


class SceneAnalysisError(RuntimeError):
    """Raised when Blender scene analysis fails or returns malformed output."""


def parse_analysis_output(stdout: str) -> dict:
    """Extract and parse JSON emitted between START_MARKER and END_MARKER."""
    start_idx = stdout.find(START_MARKER)
    end_idx = stdout.find(END_MARKER)
    if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
        raise SceneAnalysisError("Blender analysis output did not contain valid JSON markers.")
    raw_json = stdout[start_idx + len(START_MARKER) : end_idx].strip()
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise SceneAnalysisError(f"Malformed scene analysis JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SceneAnalysisError("Expected scene analysis JSON object.")
    return data


def analyze_scene(
    blend_path: str | Path,
    assets_zip_path: str | Path | None = None,
    timeout_seconds: int = 60,
    blender_bin: str | None = None,
) -> dict:
    """Run Blender in background mode (-Y) to inspect scene metadata and external dependencies."""
    blend_file = Path(blend_path).resolve()
    if not blend_file.exists() or not blend_file.is_file():
        raise SceneAnalysisError(f"Blend file not found: {blend_file}")

    settings = get_settings()
    exe = blender_bin or settings.blender_path
    resolved_exe = shutil.which(exe) or (exe if Path(exe).exists() else None)
    if not resolved_exe:
        raise SceneAnalysisError(
            f"Blender executable not found: '{exe}'. Set BLENDER_PATH in .env."
        )

    cmd = [
        str(resolved_exe),
        "-b",
        "-Y",
        str(blend_file),
        "--python",
        str(ANALYZE_SCRIPT),
        "--python-exit-code",
        "1",
    ]
    logger.info("Analyzing Blender scene headlessly: %s", blend_file.name)

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SceneAnalysisError(
            f"Scene analysis timed out after {timeout_seconds}s for '{blend_file.name}'."
        ) from exc
    except OSError as exc:
        raise SceneAnalysisError(f"Failed to execute Blender for analysis: {exc}") from exc

    if proc.returncode != 0:
        err_tail = (proc.stderr.strip() or proc.stdout.strip())[-500:]
        raise SceneAnalysisError(f"Blender analysis exited with code {proc.returncode}: {err_tail}")

    features = parse_analysis_output(proc.stdout)
    zip_path = Path(assets_zip_path).resolve() if assets_zip_path else None
    dependency_report = validate_scene_dependencies(
        blend_path=blend_file,
        external_dependencies=features.get("external_dependencies", []),
        assets_zip_path=zip_path,
    )
    features["dependency_validation"] = dependency_report
    return features
