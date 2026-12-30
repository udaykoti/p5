"""Blender Python helper adding a smooth camera orbit animation to static .blend scenes.

Usage:
    blender -b -Y input.blend --python machine_learning/add_camera_animation.py -- \
        --output output_animated.blend --frames 30 --degrees 60
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import bpy  # type: ignore[import-not-found]


def _parse_args() -> argparse.Namespace:
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Add camera orbit animation to a static .blend scene.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=30)
    parser.add_argument("--degrees", type=float, default=60.0)
    return parser.parse_args(raw)


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    cam = scene.camera
    if cam is None:
        raise RuntimeError("No active camera found in the loaded .blend scene.")

    scene.frame_start = 1
    scene.frame_end = max(2, args.frames)

    pivot = bpy.data.objects.new("RenderGrid_OrbitPivot", None)
    bpy.context.collection.objects.link(pivot)
    pivot.location = (0.0, 0.0, 0.0)

    # Parent camera to pivot while preserving current world transform.
    world_mat = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    cam.matrix_world = world_mat

    pivot.rotation_euler = (0.0, 0.0, 0.0)
    pivot.keyframe_insert(data_path="rotation_euler", frame=1)
    pivot.rotation_euler = (0.0, 0.0, math.radians(args.degrees))
    pivot.keyframe_insert(data_path="rotation_euler", frame=scene.frame_end)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()))
    print(f"Saved animated scene to {args.output} ({scene.frame_end} frames, {args.degrees} deg orbit).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
