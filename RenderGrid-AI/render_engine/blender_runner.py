"""Safe single-frame Blender CLI executor using subprocess without shell=True.

Security note: Passing -Y disables embedded script auto-execution, but untrusted
.blend files can still exploit Blender or GPU driver bugs or exhaust memory/CPU.
Run untrusted scenes inside isolated OS containers or VMs in production.
"""

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

import psutil

from render_engine.frame_validator import validate_png_frame

logger = logging.getLogger("rendergrid.blender_executor")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APPLY_SETTINGS_SCRIPT = (
    PROJECT_ROOT / "render_engine" / "blender_scripts" / "apply_render_settings.py"
)


@dataclass(frozen=True)
class RenderResult:
    """Structured outcome returned by render_frame."""

    success: bool
    output_path: str | None
    duration_seconds: float
    error_message: str | None
    return_code: int
    device_used: str = "CPU"
    warnings: list[str] = field(default_factory=list)


def _find_rendered_frame(output_dir: Path, prefix: str, frame_number: int) -> Path | None:
    """Locate a Blender-rendered PNG regardless of zero-padding width."""
    pattern = re.compile(rf"^{re.escape(prefix)}0*{frame_number}\.png$", re.IGNORECASE)
    if not output_dir.exists():
        return None
    for entry in sorted(output_dir.iterdir()):
        if entry.is_file() and pattern.match(entry.name):
            return entry
    return None


def _kill_process_tree(pid: int) -> None:
    """Terminate a hung Blender process and any spawned child processes."""
    try:
        parent = psutil.Process(pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
        parent.kill()
    except psutil.Error:
        pass


def _build_preexec_fn(memory_limit_mb: int):
    """Return a POSIX preexec hook applying lower CPU priority and optional RAM cap."""
    if sys.platform == "win32":
        return None

    def _apply_limits() -> None:
        try:
            os.nice(10)
        except OSError:
            pass
        if memory_limit_mb > 0:
            try:
                import resource

                limit_bytes = memory_limit_mb * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))
            except (ImportError, OSError, ValueError):
                pass

    return _apply_limits


def _lower_windows_priority(pid: int) -> None:
    if sys.platform != "win32":
        return
    try:
        proc = psutil.Process(pid)
        proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except (psutil.Error, AttributeError):
        pass


def _parse_structured_lines(output: str) -> tuple[str, list[str]]:
    device_used = "CPU"
    warnings: list[str] = []
    for line in output.splitlines():
        if line.startswith("RENDERGRID_DEVICE_USED="):
            device_used = line.split("=", 1)[1].strip() or "CPU"
        elif line.startswith("RENDERGRID_WARNING="):
            warnings.append(line.split("=", 1)[1].strip())
    return device_used, warnings


def render_frame(
    blend_path: str | Path,
    frame_number: int,
    output_dir: str | Path,
    engine: str | None = None,
    device: str = "CPU",
    samples: int | None = None,
    resolution: tuple[int, int] | None = None,
    timeout_seconds: int | None = None,
    blender_bin: str | None = None,
    allowed_storage_root: str | Path | None = None,
    memory_limit_mb: int | None = None,
    cancel_event: threading.Event | None = None,
) -> RenderResult:
    """Render a single frame headlessly via Blender CLI with -Y auto-exec disabled."""
    if not isinstance(frame_number, int) or isinstance(frame_number, bool) or frame_number < 0:
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=0.0,
            error_message=f"Invalid frame number: {frame_number}. Must be a non-negative integer.",
            return_code=-1,
        )

    blend_file = Path(blend_path).resolve()
    if not blend_file.exists() or not blend_file.is_file():
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=0.0,
            error_message=f"Blend file not found: {blend_file}",
            return_code=-1,
        )

    needs_master_settings = (
        allowed_storage_root is None
        or blender_bin is None
        or timeout_seconds is None
        or memory_limit_mb is None
    )
    settings = None
    if needs_master_settings:
        from backend.config import get_settings

        settings = get_settings()

    resolved_output_dir = Path(output_dir).resolve()
    storage_root = (
        Path(allowed_storage_root).resolve()
        if allowed_storage_root is not None
        else settings.resolved_frames_dir.resolve()
    )
    if not resolved_output_dir.is_relative_to(storage_root):
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=0.0,
            error_message=f"Output directory '{resolved_output_dir}' must stay inside '{storage_root}'.",
            return_code=-1,
        )
    resolved_output_dir.mkdir(parents=True, exist_ok=True)

    exe = blender_bin if blender_bin is not None else settings.blender_path
    resolved_exe = shutil.which(exe) or (exe if Path(exe).exists() else None)
    if not resolved_exe:
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=0.0,
            error_message=f"Blender executable not found: '{exe}'. Set BLENDER_PATH in .env.",
            return_code=-1,
        )

    if not APPLY_SETTINGS_SCRIPT.exists():
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=0.0,
            error_message=f"Render settings script missing: {APPLY_SETTINGS_SCRIPT}",
            return_code=-1,
        )

    timeout = timeout_seconds if timeout_seconds is not None else settings.render_timeout_seconds
    mem_limit = (
        memory_limit_mb if memory_limit_mb is not None else settings.render_memory_limit_mb
    )

    output_pattern = resolved_output_dir / "frame_####"
    cmd = [
        str(resolved_exe),
        "-b",
        "-Y",
        str(blend_file),
        "--python",
        str(APPLY_SETTINGS_SCRIPT),
        "--python-exit-code",
        "1",
        "-o",
        str(output_pattern),
        "-F",
        "PNG",
        "-f",
        str(frame_number),
    ]

    render_settings = {
        "engine": engine,
        "device": device,
        "samples": samples,
        "resolution_x": resolution[0] if resolution else None,
        "resolution_y": resolution[1] if resolution else None,
    }
    env = os.environ.copy()
    env["RENDERGRID_SETTINGS_JSON"] = json.dumps(render_settings)

    logger.info(
        "Starting headless render: file=%s frame=%d engine=%s device=%s",
        blend_file.name,
        frame_number,
        engine or "scene-default",
        device,
    )

    start = time.monotonic()
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=False,
            env=env,
            preexec_fn=_build_preexec_fn(mem_limit),
        )
        _lower_windows_priority(proc.pid)

        try:
            if cancel_event is None:
                stdout, stderr = proc.communicate(timeout=timeout)
            else:
                deadline = start + timeout
                while proc.poll() is None:
                    if cancel_event.is_set():
                        _kill_process_tree(proc.pid)
                        proc.communicate()
                        duration = round(time.monotonic() - start, 4)
                        logger.info("Cancelled Blender render for frame %d (pid=%d).", frame_number, proc.pid)
                        return RenderResult(
                            success=False,
                            output_path=None,
                            duration_seconds=duration,
                            error_message="Render cancelled by master.",
                            return_code=-2,
                        )
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)
                    time.sleep(0.2)
                stdout, stderr = proc.communicate()
            duration = round(time.monotonic() - start, 4)
        except subprocess.TimeoutExpired:
            _kill_process_tree(proc.pid)
            stdout, stderr = proc.communicate()
            duration = round(time.monotonic() - start, 4)
            msg = f"Blender render timed out after {timeout}s for frame {frame_number}."
            logger.error(msg)
            return RenderResult(
                success=False,
                output_path=None,
                duration_seconds=duration,
                error_message=msg,
                return_code=-1,
            )
    except OSError as exc:
        duration = round(time.monotonic() - start, 4)
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=duration,
            error_message=f"Failed to start Blender subprocess: {exc}",
            return_code=-1,
        )

    combined = f"{stdout}\n{stderr}"
    device_used, warnings = _parse_structured_lines(combined)
    for warn in warnings:
        logger.warning("Blender render warning (frame %d): %s", frame_number, warn)

    if proc.returncode != 0:
        err_tail = (stderr.strip() or stdout.strip())[-600:]
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=duration,
            error_message=f"Blender exited with code {proc.returncode}: {err_tail}",
            return_code=proc.returncode,
            device_used=device_used,
            warnings=warnings,
        )

    output_file = _find_rendered_frame(resolved_output_dir, "frame_", frame_number)
    if output_file is None:
        return RenderResult(
            success=False,
            output_path=None,
            duration_seconds=duration,
            error_message=f"Blender succeeded but frame {frame_number} PNG was not found in {resolved_output_dir}.",
            return_code=proc.returncode,
            device_used=device_used,
            warnings=warnings,
        )

    is_valid, invalid_reason = validate_png_frame(output_file, allowed_root=storage_root)
    if not is_valid:
        return RenderResult(
            success=False,
            output_path=str(output_file),
            duration_seconds=duration,
            error_message=invalid_reason,
            return_code=proc.returncode,
            device_used=device_used,
            warnings=warnings,
        )

    logger.info(
        "Rendered frame %d in %.3fs using %s -> %s",
        frame_number,
        duration,
        device_used,
        output_file.name,
    )
    return RenderResult(
        success=True,
        output_path=str(output_file),
        duration_seconds=duration,
        error_message=None,
        return_code=0,
        device_used=device_used,
        warnings=warnings,
    )
