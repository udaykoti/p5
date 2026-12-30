"""Create a lightweight test cube scene (.blend) for Blender headless verification.

Run via Blender CLI (no GUI needed):
    blender -b --factory-startup --python scripts/create_test_scene.py -- ./storage/uploads/scene.blend

Then render frame 1 in background mode:
    blender -b -Y ./storage/uploads/scene.blend -o ./storage/frames/frame_ -F PNG -f 1

Note on frame-number padding:
    Blender automatically appends a zero-padded 4-digit frame number before the extension,
    so "-o ./storage/frames/frame_ -F PNG -f 1" produces:
        ./storage/frames/frame_0001.png
"""

from pathlib import Path
import sys

import bpy


def get_output_path() -> Path:
    """Read output .blend path passed after '--', defaulting to ./storage/uploads/scene.blend."""
    if "--" in sys.argv:
        extra_args = sys.argv[sys.argv.index("--") + 1 :]
        if extra_args:
            return Path(extra_args[0]).resolve()
    return (Path.cwd() / "storage" / "uploads" / "scene.blend").resolve()


def main() -> None:
    output_path = get_output_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Clear default objects so the scene is reproducible across Blender versions.
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # Add a simple cube at the origin.
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, 1.0))

    # Add a ground plane under the cube.
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, 0.0))

    # Add a camera aimed at the cube.
    bpy.ops.object.camera_add(location=(5.5, -5.5, 4.0))
    camera = bpy.context.active_object
    camera.rotation_euler = (1.10, 0.0, 0.78)
    bpy.context.scene.camera = camera

    # Add a point light so the rendered PNG is clearly illuminated.
    bpy.ops.object.light_add(type="POINT", location=(3.0, -2.5, 5.0))
    light = bpy.context.active_object
    light.data.energy = 800.0

    # Configure fast CPU-safe Cycles render settings that work headless on Windows and Linux.
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.render.resolution_x = 320
    scene.render.resolution_y = 180
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.frame_start = 1
    scene.frame_end = 1

    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    print(f"Saved test scene to: {output_path}")


if __name__ == "__main__":
    main()
