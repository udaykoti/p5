"""Generate the tiny test cube scene stored at tests/assets/tiny_cube.blend.

Run once locally with your installed Blender version:
    blender -b --factory-startup --python tests/assets/build_cube_scene.py -- tests/assets/tiny_cube.blend
"""

from pathlib import Path
import sys

import bpy


def _target_path() -> Path:
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1 :]
        if args:
            return Path(args[0]).resolve()
    return Path(__file__).resolve().parent / "tiny_cube.blend"


def main() -> None:
    out_path = _target_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, 1.0))
    bpy.ops.mesh.primitive_plane_add(size=6.0, location=(0.0, 0.0, 0.0))

    bpy.ops.object.camera_add(location=(4.8, -4.8, 3.6))
    cam = bpy.context.active_object
    cam.rotation_euler = (1.1, 0.0, 0.78)
    bpy.context.scene.camera = cam

    bpy.ops.object.light_add(type="POINT", location=(2.5, -2.0, 4.5))
    bpy.context.active_object.data.energy = 600.0

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.render.resolution_x = 160
    scene.render.resolution_y = 90
    scene.frame_start = 1
    scene.frame_end = 3
    scene.frame_step = 1
    scene.render.fps = 24
    scene.render.image_settings.file_format = "PNG"

    bpy.ops.wm.save_as_mainfile(filepath=str(out_path))
    print(f"Created tiny test scene: {out_path}")


if __name__ == "__main__":
    main()
