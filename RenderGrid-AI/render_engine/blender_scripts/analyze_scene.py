"""Blender-side headless scene analyzer outputting structured JSON markers.

Run via Blender CLI:
    blender -b -Y <file.blend> --python render_engine/blender_scripts/analyze_scene.py --python-exit-code 1
"""

import json

import bpy

START_MARKER = "RENDERGRID_ANALYSIS_JSON_START"
END_MARKER = "RENDERGRID_ANALYSIS_JSON_END"


def _classify_path(raw_path: str) -> dict[str, bool]:
    return {
        "is_relative": raw_path.startswith("//"),
        "is_absolute": bool(raw_path) and not raw_path.startswith("//"),
    }


def _collect_dependencies() -> list[dict]:
    deps: list[dict] = []

    for img in bpy.data.images:
        if img.source == "GENERATED" or not img.filepath:
            continue
        raw_path = img.filepath
        flags = _classify_path(raw_path)
        deps.append(
            {
                "kind": "image",
                "name": img.name,
                "raw_path": raw_path,
                "is_packed": img.packed_file is not None,
                **flags,
            }
        )

    for font in bpy.data.fonts:
        if not font.filepath or font.filepath == "<builtin>":
            continue
        raw_path = font.filepath
        flags = _classify_path(raw_path)
        deps.append(
            {
                "kind": "font",
                "name": font.name,
                "raw_path": raw_path,
                "is_packed": getattr(font, "packed_file", None) is not None,
                **flags,
            }
        )

    for lib in bpy.data.libraries:
        if not lib.filepath:
            continue
        raw_path = lib.filepath
        flags = _classify_path(raw_path)
        deps.append(
            {
                "kind": "library",
                "name": lib.name,
                "raw_path": raw_path,
                "is_packed": False,
                **flags,
            }
        )

    # Check common simulation/point cache file paths if present.
    cache_files = getattr(bpy.data, "cache_files", [])
    for cache in cache_files:
        raw_path = getattr(cache, "filepath", "") or ""
        if not raw_path:
            continue
        flags = _classify_path(raw_path)
        deps.append(
            {
                "kind": "cache",
                "name": cache.name,
                "raw_path": raw_path,
                "is_packed": False,
                **flags,
            }
        )

    return deps


def _extract_samples(scene: bpy.types.Scene) -> int | None:
    if scene.render.engine == "CYCLES" and hasattr(scene, "cycles"):
        return int(scene.cycles.samples)
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        return int(scene.eevee.taa_render_samples)
    return None


def main() -> None:
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()

    mesh_count = 0
    total_polygons = 0
    light_count = 0
    light_types: dict[str, int] = {}

    for obj in scene.objects:
        if obj.type == "MESH":
            mesh_count += 1
            try:
                eval_obj = obj.evaluated_get(depsgraph)
                mesh_data = eval_obj.to_mesh()
                total_polygons += len(mesh_data.polygons)
                eval_obj.to_mesh_clear()
            except Exception:
                if obj.data and hasattr(obj.data, "polygons"):
                    total_polygons += len(obj.data.polygons)
        elif obj.type == "LIGHT" and obj.data is not None:
            light_count += 1
            ltype = str(obj.data.type)
            light_types[ltype] = light_types.get(ltype, 0) + 1

    fps_base = float(scene.render.fps_base) if scene.render.fps_base else 1.0
    effective_fps = round(float(scene.render.fps) / fps_base, 3)

    payload = {
        "blender_version": bpy.app.version_string,
        "frame_start": int(scene.frame_start),
        "frame_end": int(scene.frame_end),
        "frame_step": int(scene.frame_step),
        "fps": effective_fps,
        "resolution_x": int(scene.render.resolution_x),
        "resolution_y": int(scene.render.resolution_y),
        "resolution_percentage": int(scene.render.resolution_percentage),
        "engine": str(scene.render.engine),
        "samples": _extract_samples(scene),
        "object_count": len(scene.objects),
        "mesh_count": mesh_count,
        "total_polygon_count": total_polygons,
        "light_count": light_count,
        "light_types": light_types,
        "texture_count": len(bpy.data.textures),
        "image_count": len(bpy.data.images),
        "material_count": len(bpy.data.materials),
        "external_dependencies": _collect_dependencies(),
    }

    print(START_MARKER, flush=True)
    print(json.dumps(payload), flush=True)
    print(END_MARKER, flush=True)


if __name__ == "__main__":
    main()
