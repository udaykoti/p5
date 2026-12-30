# RenderGrid AI — Scene Collection Inventory

Verify every external scene's exact licence and Blender version compatibility **before** committing, redistributing, or publishing results. Licences below are intentionally marked `VERIFY LICENCE` rather than assumed.

| Scene ID | Source | Licence | Blender Version Compatibility | Frame Count | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `cube_anim` | Custom (`scripts/create_test_scene.py` / `tests/assets/build_cube_scene.py`) | Self-created (confirm team licence) | Matches lab Blender version (e.g., 4.2 LTS) | 30–60 | Baseline animated cube |
| `bmw27` | Blender Benchmark / Demo Files (verify download URL) | VERIFY LICENCE (often CC0/CC-BY — check bundle README) | Check Cycles/EEVEE enums against lab version | Static → animate with `add_camera_animation.py` (e.g., 30) | Automotive hard-surface benchmark |
| `classroom` | Blender Demo Files (verify download URL) | VERIFY LICENCE | Check Cycles/EEVEE enums against lab version | Static → animate with `add_camera_animation.py` (e.g., 30) | Interior global-illumination scene |
| `cozy_kitchen` | External source (record exact URL) | VERIFY LICENCE | Check Cycles/EEVEE enums against lab version | Static → animate with `add_camera_animation.py` (e.g., 30) | Interior lighting & material density |
| `dogwalk` | External source (record exact URL) | VERIFY LICENCE | Check Cycles/EEVEE enums against lab version | Verify native frame range | Animated character/outdoor scene |
| `synth_01` .. `synth_15` | Generated (`machine_learning/generate_synthetic_scenes.py`) | Self-generated (MIT/project repo) | Generated using lab Blender binary directly | 24 per scene | Procedural variants (objects, polys, lights, materials, textures, samples, resolution) |

## Verification Action Required
1. Download each external scene manually into `datasets/scenes/<scene_id>/`.
2. Record exact source URL and licence text inside each scene folder and update this table.
3. Run `add_camera_animation.py` on static scenes (`bmw27`, `classroom`, `cozy_kitchen`) so consecutive frames differ.
4. Generate `synth_01..synth_15` using the **same** Blender version installed on all workers.
