"""Worker-facing wrapper around the shared single-frame Blender CLI executor."""

from render_engine.blender_runner import RenderResult, render_frame

__all__ = ["RenderResult", "render_frame"]
