"""Verify that Blender's headless render saved frame 1, handling frame-number padding.

Blender appends zero-padded digits (default 4 digits: ####) when rendering with
"-o ./storage/frames/frame_ -F PNG -f 1", producing frame_0001.png.

Usage:
    python scripts/verify_render_output.py --dir ./storage/frames --prefix frame_ --frame 1
"""

import argparse
from pathlib import Path
import re


def find_rendered_frame(output_dir: Path, prefix: str, frame: int, ext: str = "png") -> Path | None:
    """Locate a rendered frame regardless of Blender's zero-padding width (e.g. 0001 vs 00001)."""
    pattern = re.compile(rf"^{re.escape(prefix)}0*{frame}\.{re.escape(ext)}$", re.IGNORECASE)
    if not output_dir.exists():
        return None
    for candidate in sorted(output_dir.iterdir()):
        if candidate.is_file() and pattern.match(candidate.name):
            return candidate
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Confirm Blender saved a padded PNG frame.")
    parser.add_argument("--dir", default="./storage/frames", help="Frames output directory")
    parser.add_argument("--prefix", default="frame_", help="Filename prefix passed to Blender -o")
    parser.add_argument("--frame", type=int, default=1, help="Frame number rendered")
    args = parser.parse_args()

    output_dir = Path(args.dir)
    match = find_rendered_frame(output_dir, args.prefix, args.frame, "png")

    if match is None:
        print(
            f"FAIL | No PNG matching '{args.prefix}*{args.frame}.png' found in {output_dir.resolve()}"
        )
        return 1

    size_bytes = match.stat().st_size
    if size_bytes == 0:
        print(f"FAIL | Found empty file (0 bytes): {match}")
        return 1

    print(f"PASS | Rendered frame found: {match} ({size_bytes:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
