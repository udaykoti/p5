"""FFmpeg video generator and ffprobe output verifier (Phase 8).

Runs FFmpeg only after full frame validation passes, uses safe argument lists
(never shell=True), enforces a timeout, pads odd dimensions safely for yuv420p,
verifies output with ffprobe, and returns the SHA-256 checksum.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging
from pathlib import Path
import shutil
import subprocess
from typing import Any

from render_engine.frame_validator import FrameValidationReport, validate_job_frames

logger = logging.getLogger("rendergrid.video_generator")
CHUNK_SIZE = 1024 * 1024


class VideoGenerationError(RuntimeError):
    """Raised when frame validation fails, FFmpeg fails/times out, or ffprobe rejects the MP4."""

    def __init__(self, message: str, validation_report: FrameValidationReport | None = None) -> None:
        super().__init__(message)
        self.validation_report = validation_report


@dataclass(frozen=True)
class VideoProbeResult:
    codec: str
    width: int
    height: int
    frame_count: int
    duration_seconds: float


@dataclass(frozen=True)
class VideoGenerationResult:
    output_path: str
    checksum: str
    probe: VideoProbeResult


def _compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_fps(raw_rate: str | None) -> float:
    if not raw_rate:
        return 0.0
    if "/" in raw_rate:
        num_s, den_s = raw_rate.split("/", 1)
        den = float(den_s)
        return float(num_s) / den if den > 0 else 0.0
    return float(raw_rate)


def verify_video_ffprobe(
    video_path: Path,
    expected_fps: int,
    expected_frames: int,
    expected_codec: str = "h264",
    ffprobe_bin: str = "ffprobe",
    timeout_seconds: int = 30,
) -> VideoProbeResult:
    """Inspect generated MP4 with ffprobe and verify codec, frame count, duration, and resolution."""
    resolved_exe = shutil.which(ffprobe_bin) or (ffprobe_bin if Path(ffprobe_bin).exists() else None)
    if not resolved_exe:
        raise VideoGenerationError(
            f"ffprobe executable not found: '{ffprobe_bin}'. Set FFPROBE_PATH in .env."
        )
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise VideoGenerationError(f"Generated video is missing or empty: {video_path}")

    cmd = [
        str(resolved_exe),
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-count_frames",
        "-show_entries",
        "stream=codec_name,width,height,nb_read_frames,nb_frames,r_frame_rate,duration",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video_path),
    ]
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
        raise VideoGenerationError(f"ffprobe timed out after {timeout_seconds}s.") from exc
    except OSError as exc:
        raise VideoGenerationError(f"Failed to run ffprobe: {exc}") from exc

    if proc.returncode != 0:
        raise VideoGenerationError(
            f"ffprobe failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
        )

    try:
        payload: dict[str, Any] = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise VideoGenerationError(f"ffprobe returned invalid JSON: {exc}") from exc

    streams = payload.get("streams") or []
    if not streams:
        raise VideoGenerationError("ffprobe found no video stream in generated MP4.")

    stream = streams[0]
    codec = str(stream.get("codec_name") or "").lower()
    width = int(stream.get("width") or 0)
    height = int(stream.get("height") or 0)
    raw_frames = stream.get("nb_read_frames") or stream.get("nb_frames") or 0
    actual_frames = int(raw_frames)
    duration_val = stream.get("duration") or (payload.get("format") or {}).get("duration") or 0.0
    duration = float(duration_val)

    if width <= 0 or height <= 0:
        raise VideoGenerationError(f"ffprobe reported invalid dimensions: {width}x{height}.")
    if actual_frames != expected_frames:
        raise VideoGenerationError(
            f"Video frame count mismatch: ffprobe counted {actual_frames}, expected {expected_frames}."
        )

    expected_duration = expected_frames / max(1.0, float(expected_fps))
    tolerance = max(0.1, 1.5 / max(1.0, float(expected_fps)))
    if abs(duration - expected_duration) > tolerance:
        raise VideoGenerationError(
            f"Video duration mismatch: got {duration:.3f}s, expected ~{expected_duration:.3f}s "
            f"({expected_frames} frames @ {expected_fps} fps)."
        )

    codec_norm = "h264" if expected_codec.lower() in {"libx264", "h264"} else expected_codec.lower()
    if codec_norm and codec_norm not in codec:
        raise VideoGenerationError(
            f"Video codec mismatch: got '{codec}', expected '{codec_norm}'."
        )

    return VideoProbeResult(
        codec=codec,
        width=width,
        height=height,
        frame_count=actual_frames,
        duration_seconds=round(duration, 4),
    )


def generate_video(
    frames_dir: Path,
    output_dir: Path,
    frame_start: int,
    frame_end: int,
    fps: int,
    frame_step: int = 1,
    expected_width: int | None = None,
    expected_height: int | None = None,
    allowed_frames_root: Path | None = None,
    allowed_videos_root: Path | None = None,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    video_codec: str = "libx264",
    pix_fmt: str = "yuv420p",
    timeout_seconds: int = 300,
    output_filename: str = "output.mp4",
) -> VideoGenerationResult:
    """Validate all frames, assemble MP4 with FFmpeg, verify via ffprobe, and compute SHA-256."""
    report = validate_job_frames(
        frames_dir=frames_dir,
        frame_start=frame_start,
        frame_end=frame_end,
        frame_step=frame_step,
        expected_width=expected_width,
        expected_height=expected_height,
        allowed_root=allowed_frames_root,
    )
    if not report.valid:
        raise VideoGenerationError(
            f"Video generation blocked: frame validation failed "
            f"(missing={len(report.missing_frames)}, corrupt={len(report.corrupt_frames)}, "
            f"duplicates={len(report.duplicate_frames)}).",
            validation_report=report,
        )

    resolved_ffmpeg = shutil.which(ffmpeg_bin) or (ffmpeg_bin if Path(ffmpeg_bin).exists() else None)
    if not resolved_ffmpeg:
        raise VideoGenerationError(
            f"FFmpeg executable not found: '{ffmpeg_bin}'. Set FFMPEG_PATH in .env."
        )

    resolved_out_dir = output_dir.resolve()
    if allowed_videos_root is not None and not resolved_out_dir.is_relative_to(allowed_videos_root.resolve()):
        raise VideoGenerationError(
            f"Video output directory '{resolved_out_dir}' escapes allowed root '{allowed_videos_root}'."
        )
    resolved_out_dir.mkdir(parents=True, exist_ok=True)
    output_path = (resolved_out_dir / output_filename).resolve()
    if not output_path.is_relative_to(resolved_out_dir):
        raise VideoGenerationError("Invalid video output filename.")

    input_pattern = str(frames_dir.resolve() / "frame_%04d.png")
    # Pad odd dimensions cleanly up to the next even integer required by yuv420p.
    cmd = [
        str(resolved_ffmpeg),
        "-y",
        "-framerate",
        str(int(fps)),
        "-start_number",
        str(int(frame_start)),
        "-i",
        input_pattern,
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-c:v",
        video_codec,
        "-pix_fmt",
        pix_fmt,
        str(output_path),
    ]

    logger.info(
        "Running FFmpeg: fps=%d start=%d codec=%s pix_fmt=%s output=%s",
        fps,
        frame_start,
        video_codec,
        pix_fmt,
        output_path,
    )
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
        output_path.unlink(missing_ok=True)
        raise VideoGenerationError(f"FFmpeg timed out after {timeout_seconds}s.") from exc
    except OSError as exc:
        raise VideoGenerationError(f"Failed to execute FFmpeg: {exc}") from exc

    if proc.returncode != 0:
        output_path.unlink(missing_ok=True)
        raise VideoGenerationError(
            f"FFmpeg failed (exit {proc.returncode}): {proc.stderr.strip()[-1000:]}"
        )

    probe = verify_video_ffprobe(
        video_path=output_path,
        expected_fps=fps,
        expected_frames=report.total_checked,
        expected_codec=video_codec,
        ffprobe_bin=ffprobe_bin,
        timeout_seconds=min(60, max(15, timeout_seconds // 2)),
    )
    checksum = _compute_sha256(output_path)
    logger.info(
        "Video verified: path=%s frames=%d duration=%.3fs res=%dx%d codec=%s sha256=%s...",
        output_path,
        probe.frame_count,
        probe.duration_seconds,
        probe.width,
        probe.height,
        probe.codec,
        checksum[:12],
    )
    return VideoGenerationResult(output_path=str(output_path), checksum=checksum, probe=probe)
