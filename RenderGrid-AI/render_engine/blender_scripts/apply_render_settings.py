"""Blender-side script applied headless before rendering a single frame.

Reads JSON settings from the RENDERGRID_SETTINGS_JSON environment variable so
no untrusted user strings are appended to the Blender command line.

NOTE: Exact GPU backend names and EEVEE enum identifiers vary across Blender
versions (e.g. BLENDER_EEVEE in 3.6 vs BLENDER_EEVEE_NEXT in 4.2). This script
inspects runtime enum items and logs warnings when falling back to CPU.
"""

import json
import os
import sys

import bpy

ALLOWED_GPU_BACKENDS = {"CUDA", "OPTIX", "HIP", "METAL"}


def _emit(key: str, value: str) -> None:
    """Print structured key=value lines parsed by the parent Python executor."""
    print(f"RENDERGRID_{key}={value}", flush=True)


def _select_engine(scene: bpy.types.Scene, requested_engine: str | None) -> None:
    if not requested_engine:
        return
    enum_ids = {
        item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items
    }
    if requested_engine in enum_ids:
        scene.render.engine = requested_engine
        return

    # Handle EEVEE rename cleanly across 3.x / 4.x when possible.
    if requested_engine == "BLENDER_EEVEE_NEXT" and "BLENDER_EEVEE" in enum_ids:
        scene.render.engine = "BLENDER_EEVEE"
        _emit("WARNING", "BLENDER_EEVEE_NEXT unavailable in this Blender build; used BLENDER_EEVEE.")
        return
    if requested_engine == "BLENDER_EEVEE" and "BLENDER_EEVEE_NEXT" in enum_ids:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
        _emit("WARNING", "BLENDER_EEVEE unavailable in this Blender build; used BLENDER_EEVEE_NEXT.")
        return

    _emit("WARNING", f"Requested engine '{requested_engine}' unavailable; kept '{scene.render.engine}'.")


def _configure_device(scene: bpy.types.Scene, requested_device: str) -> str:
    """Configure Cycles CPU or GPU rendering, falling back to CPU if no GPU is usable."""
    normalized = (requested_device or "CPU").strip().upper()
    if normalized == "CPU":
        if hasattr(scene, "cycles"):
            scene.cycles.device = "CPU"
        return "CPU"

    if scene.render.engine != "CYCLES":
        _emit("WARNING", f"Device '{normalized}' requested for non-Cycles engine '{scene.render.engine}'; using CPU.")
        return "CPU"

    try:
        cycles_addon = bpy.context.preferences.addons.get("cycles")
        if cycles_addon is None:
            scene.cycles.device = "CPU"
            _emit("WARNING", "Cycles addon preferences unavailable; fell back to CPU.")
            return "CPU"

        prefs = cycles_addon.preferences
        candidates = (
            [normalized]
            if normalized in ALLOWED_GPU_BACKENDS
            else ["OPTIX", "CUDA", "HIP", "METAL"]
        )

        for backend in candidates:
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                usable = [d for d in prefs.devices if getattr(d, "type", "CPU") == backend]
                if usable:
                    for dev in prefs.devices:
                        dev.use = getattr(dev, "type", "CPU") == backend
                    scene.cycles.device = "GPU"
                    return backend
            except Exception:
                continue

        scene.cycles.device = "CPU"
        _emit("WARNING", f"No usable GPU found for '{normalized}'; fell back to CPU.")
        return "CPU"
    except Exception as exc:
        scene.cycles.device = "CPU"
        _emit("WARNING", f"GPU detection error ({exc}); fell back to CPU.")
        return "CPU"


def main() -> None:
    raw = os.environ.get("RENDERGRID_SETTINGS_JSON", "{}")
    try:
        settings = json.loads(raw)
    except json.JSONDecodeError as exc:
        _emit("WARNING", f"Invalid RENDERGRID_SETTINGS_JSON: {exc}")
        sys.exit(1)

    scene = bpy.context.scene
    _select_engine(scene, settings.get("engine"))

    samples = settings.get("samples")
    if isinstance(samples, int) and samples > 0:
        if scene.render.engine == "CYCLES" and hasattr(scene, "cycles"):
            scene.cycles.samples = samples
        elif hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples

    resolution_x = settings.get("resolution_x")
    resolution_y = settings.get("resolution_y")
    if isinstance(resolution_x, int) and resolution_x > 0:
        scene.render.resolution_x = resolution_x
    if isinstance(resolution_y, int) and resolution_y > 0:
        scene.render.resolution_y = resolution_y
    scene.render.resolution_percentage = 100

    # Ensure deterministic PNG output format.
    scene.render.image_settings.file_format = "PNG"

    device_used = _configure_device(scene, settings.get("device", "CPU"))
    _emit("DEVICE_USED", device_used)
    _emit("BLENDER_VERSION", bpy.app.version_string)


if __name__ == "__main__":
    main()
