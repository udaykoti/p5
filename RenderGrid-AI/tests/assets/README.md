# Test Scene Assets

Binary `.blend` files are git-ignored by default in Phase 1. Generate the tiny cube test scene locally with your installed Blender version:

```bash
blender -b --factory-startup --python tests/assets/build_cube_scene.py -- tests/assets/tiny_cube.blend
```

Pytest tests in `tests/test_phase3_render_engine.py` will automatically run live headless renders when both `blender` and `tests/assets/tiny_cube.blend` are present, and will skip those specific integration tests otherwise.
