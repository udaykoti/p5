"""Blender Python script generating 15-20 diverse animated synthetic .blend scenes.

Run with Blender headless mode:
    blender -b --factory-startup --python machine_learning/generate_synthetic_scenes.py -- \
        --output-dir datasets/scenes/synthetic --count 15 --seed 42
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import random
import sys

import bpy  # type: ignore[import-not-found]


def _parse_args() -> argparse.Namespace:
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Generate synthetic animated Blender scenes.")
    parser.add_argument("--output-dir", type=Path, default=Path("datasets/scenes/synthetic"))
    parser.add_argument("--count", type=int, default=15)
    parser.add_argument("--frames", type=int, default=24)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args(raw)


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _build_material(index: int, rng: random.Random, textured: bool):
    mat = bpy.data.materials.new(name=f"SynthMat_{index}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (
        rng.uniform(0.1, 0.95),
        rng.uniform(0.1, 0.95),
        rng.uniform(0.1, 0.95),
        1.0,
    )
    bsdf.inputs["Roughness"].default_value = rng.uniform(0.05, 0.95)
    bsdf.inputs["Metallic"].default_value = rng.choice([0.0, 0.0, 0.5, 1.0])
    if textured:
        noise = nodes.new(type="ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = rng.uniform(2.0, 16.0)
        links.new(noise.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _build_scene_variant(variant_idx: int, frames: int, rng: random.Random, out_path: Path) -> dict:
    _clear_scene()
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames

    obj_count = rng.randint(4, 28)
    subdiv_levels = rng.choice([0, 1, 2])
    light_count = rng.randint(1, 5)
    mat_count = rng.randint(2, 8)
    use_proc_tex = rng.choice([True, False])
    samples = rng.choice([8, 16, 32, 64])
    res_x, res_y = rng.choice([(320, 180), (640, 360), (960, 540), (1280, 720)])

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100

    materials = [_build_material(i, rng, use_proc_tex) for i in range(mat_count)]

    # Ground plane
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.data.materials.append(materials[0])

    for i in range(obj_count):
        shape = rng.choice(["cube", "sphere", "monkey", "torus"])
        x = rng.uniform(-6.0, 6.0)
        y = rng.uniform(-6.0, 6.0)
        z = rng.uniform(0.5, 2.5)
        if shape == "cube":
            bpy.ops.mesh.primitive_cube_add(size=rng.uniform(0.5, 1.5), location=(x, y, z))
        elif shape == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(radius=rng.uniform(0.35, 0.9), location=(x, y, z))
        elif shape == "monkey":
            bpy.ops.mesh.primitive_monkey_add(size=rng.uniform(0.6, 1.2), location=(x, y, z))
        else:
            bpy.ops.mesh.primitive_torus_add(
                major_radius=rng.uniform(0.4, 0.8),
                minor_radius=rng.uniform(0.12, 0.28),
                location=(x, y, z),
            )
        obj = bpy.context.active_object
        obj.data.materials.append(rng.choice(materials))
        if subdiv_levels > 0:
            mod = obj.modifiers.new(name="Subsurf", type="SUBSURF")
            mod.levels = subdiv_levels
            mod.render_levels = subdiv_levels
        # Animate gentle bob/rotation so frames differ.
        obj.location.z = z
        obj.keyframe_insert(data_path="location", frame=1)
        obj.keyframe_insert(data_path="rotation_euler", frame=1)
        obj.location.z = z + rng.uniform(0.4, 1.4)
        obj.rotation_euler = (rng.uniform(0, 1.5), rng.uniform(0, 1.5), rng.uniform(0, 3.14))
        obj.keyframe_insert(data_path="location", frame=max(2, frames // 2))
        obj.keyframe_insert(data_path="rotation_euler", frame=frames)

    for i in range(light_count):
        ltype = rng.choice(["POINT", "AREA", "SUN"])
        bpy.ops.object.light_add(
            type=ltype,
            location=(rng.uniform(-7, 7), rng.uniform(-7, 7), rng.uniform(3.5, 8.5)),
        )
        light = bpy.context.active_object
        light.data.energy = rng.uniform(1.5, 6.0) if ltype == "SUN" else rng.uniform(120.0, 900.0)

    # Orbiting camera
    bpy.ops.object.camera_add(location=(10.0, 0.0, 5.0))
    cam = bpy.context.active_object
    scene.camera = cam
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 0.0, 1.2))
    target = bpy.context.active_object
    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    radius = rng.uniform(8.5, 13.5)
    height = rng.uniform(3.5, 7.0)
    for frame in (1, max(2, frames // 3), max(3, (2 * frames) // 3), frames):
        angle = 2.0 * math.pi * ((frame - 1) / max(1, frames))
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), height)
        cam.keyframe_insert(data_path="location", frame=frame)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path.resolve()))
    return {
        "scene_id": out_path.stem,
        "path": str(out_path),
        "object_count": obj_count + 1,
        "subdiv_levels": subdiv_levels,
        "light_count": light_count,
        "material_count": mat_count,
        "procedural_texture": use_proc_tex,
        "samples": samples,
        "resolution": [res_x, res_y],
        "frames": frames,
    }


def main() -> int:
    args = _parse_args()
    rng = random.Random(args.seed)
    count = max(1, min(args.count, 40))
    manifest: list[dict] = []
    for idx in range(1, count + 1):
        scene_path = args.output_dir / f"synth_{idx:02d}.blend"
        info = _build_scene_variant(idx, args.frames, rng, scene_path)
        manifest.append(info)
        print(f"Generated {scene_path} ({info['object_count']} objs, {info['samples']} spp)")

    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved manifest to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
