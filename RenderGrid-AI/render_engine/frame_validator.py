"""Rendered PNG frame validator using structural checks and Pillow verification (Phase 8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import struct

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_IEND_TAIL = b"IEND\xaeB`\x82"
FRAME_FILE_RE = re.compile(r"^frame_(\d+)\.png$", re.IGNORECASE)


@dataclass(frozen=True)
class FrameValidationReport:
    """Structured report for a job's rendered frame sequence."""

    valid: bool
    total_checked: int
    missing_frames: list[int] = field(default_factory=list)
    corrupt_frames: list[int] = field(default_factory=list)
    duplicate_frames: list[int] = field(default_factory=list)
    zero_byte_frames: list[int] = field(default_factory=list)
    gaps: list[int] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def validate_png_frame(
    frame_path: Path,
    allowed_root: Path | None = None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    use_pillow: bool = True,
) -> tuple[bool, str | None]:
    """Verify a rendered frame exists, is confined, non-empty, valid PNG, and matches dimensions."""
    resolved = frame_path.resolve()
    if allowed_root is not None:
        root_resolved = allowed_root.resolve()
        if not resolved.is_relative_to(root_resolved):
            return False, f"Frame path '{resolved}' escapes allowed storage directory."

    if not resolved.exists() or not resolved.is_file():
        return False, f"Rendered frame file not found: {resolved}"

    size = resolved.stat().st_size
    if size == 0:
        return False, f"Rendered frame file is zero bytes: {resolved}"
    if size < 24:
        return False, f"Rendered frame file is empty or truncated ({size} bytes): {resolved}"

    try:
        with resolved.open("rb") as fh:
            header = fh.read(24)
            if not header.startswith(PNG_SIGNATURE):
                return False, f"File does not have a valid PNG signature: {resolved}"
            if header[12:16] != b"IHDR":
                return False, f"PNG is missing IHDR chunk: {resolved}"
            width, height = struct.unpack(">II", header[16:24])
            if width == 0 or height == 0:
                return False, f"PNG has invalid zero dimensions ({width}x{height}): {resolved}"

            fh.seek(max(0, size - 16))
            tail = fh.read(16)
            if PNG_IEND_TAIL not in tail:
                return False, f"PNG appears incomplete (missing IEND trailer): {resolved}"
    except OSError as exc:
        return False, f"Could not inspect rendered frame '{resolved}': {exc}"

    if use_pillow:
        try:
            from PIL import Image, UnidentifiedImageError

            with Image.open(resolved) as img:
                if img.format != "PNG":
                    return False, f"Image format is '{img.format}', expected PNG: {resolved}"
                pw, ph = img.size
                img.verify()
            width, height = pw, ph
        except ImportError:
            pass
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            return False, f"Pillow failed to validate PNG '{resolved}': {exc}"

    if expected_width is not None and width != expected_width:
        return False, f"Frame width mismatch: got {width}, expected {expected_width} ({resolved.name})."
    if expected_height is not None and height != expected_height:
        return False, f"Frame height mismatch: got {height}, expected {expected_height} ({resolved.name})."

    return True, None


def validate_job_frames(
    frames_dir: Path,
    frame_start: int,
    frame_end: int,
    frame_step: int = 1,
    expected_width: int | None = None,
    expected_height: int | None = None,
    allowed_root: Path | None = None,
) -> FrameValidationReport:
    """Validate every expected frame in a job range using Pillow and sequence checks.

    Detects missing frames, sequence gaps, duplicate files for the same frame number,
    zero-byte files, corrupt PNGs, and resolution mismatches.
    """
    step = max(1, int(frame_step or 1))
    expected_frames = list(range(int(frame_start), int(frame_end) + 1, step))
    missing: list[int] = []
    corrupt: list[int] = []
    duplicates: list[int] = []
    zero_byte: list[int] = []
    errors: list[str] = []

    resolved_dir = frames_dir.resolve()
    if allowed_root is not None and not resolved_dir.is_relative_to(allowed_root.resolve()):
        return FrameValidationReport(
            valid=False,
            total_checked=0,
            missing_frames=expected_frames,
            gaps=expected_frames,
            errors=[f"Frames directory '{resolved_dir}' escapes allowed storage root."],
        )

    files_by_frame: dict[int, list[Path]] = {}
    if resolved_dir.exists() and resolved_dir.is_dir():
        for entry in sorted(resolved_dir.iterdir()):
            if not entry.is_file():
                continue
            match = FRAME_FILE_RE.match(entry.name)
            if not match:
                continue
            fnum = int(match.group(1))
            files_by_frame.setdefault(fnum, []).append(entry)

    present_frames: set[int] = set()
    for frame_num in expected_frames:
        matches = files_by_frame.get(frame_num, [])
        if not matches:
            missing.append(frame_num)
            errors.append(f"Missing frame {frame_num}.")
            continue

        present_frames.add(frame_num)
        if len(matches) > 1:
            duplicates.append(frame_num)
            errors.append(f"Duplicate files detected for frame {frame_num}: {[m.name for m in matches]}")

        primary = matches[0]
        if primary.stat().st_size == 0:
            zero_byte.append(frame_num)
            corrupt.append(frame_num)
            errors.append(f"Zero-byte file for frame {frame_num}: {primary.name}")
            continue

        ok, err_msg = validate_png_frame(
            primary,
            allowed_root=allowed_root,
            expected_width=expected_width,
            expected_height=expected_height,
            use_pillow=True,
        )
        if not ok:
            corrupt.append(frame_num)
            errors.append(err_msg or f"Corrupt frame {frame_num}.")

    # Gaps are missing frames strictly between the lowest and highest present frame numbers.
    gaps: list[int] = []
    if present_frames:
        low, high = min(present_frames), max(present_frames)
        gaps = [f for f in expected_frames if low < f < high and f not in present_frames]

    is_valid = not (missing or corrupt or duplicates or zero_byte)
    return FrameValidationReport(
        valid=is_valid,
        total_checked=len(expected_frames),
        missing_frames=missing,
        corrupt_frames=corrupt,
        duplicate_frames=duplicates,
        zero_byte_frames=zero_byte,
        gaps=gaps,
        errors=errors,
    )
