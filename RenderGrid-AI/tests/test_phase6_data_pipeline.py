"""Pytest suite for Phase 6 schema validation, cleaning, outlier flagging, splitting, and resume.

Note: Uses a tiny in-memory fake DataFrame strictly for unit tests. Never used as the real dataset.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd
import pytest

from machine_learning.collect_data import RAW_COLUMNS, load_completed_keys
from machine_learning.preprocessing import (
    GPU_SENTINEL_BENCHMARK,
    GPU_SENTINEL_MODEL,
    create_leakage_safe_splits,
    preprocess_dataset,
    validate_raw_schema,
)


def _sample_test_df() -> pd.DataFrame:
    rows = []
    scenes = ["scene_a", "scene_b", "scene_c", "scene_d", "scene_e", "scene_f"]
    for s_idx, scene in enumerate(scenes):
        for worker_id, has_gpu in [(1, True), (2, False)]:
            for repeat_idx in (1, 2, 3):
                base_time = 2.0 + s_idx * 1.5 + (0.0 if worker_id == 1 else 2.5)
                rows.append(
                    {
                        "scene_id": scene,
                        "frame_number": 1,
                        "worker_id": worker_id,
                        "repeat_index": repeat_idx,
                        "cpu_cores": 16 if worker_id == 1 else 8,
                        "cpu_benchmark": 0.9 if worker_id == 1 else 1.8,
                        "gpu_benchmark": 0.3 if has_gpu else None,
                        "gpu_model": "RTX 4070" if has_gpu else None,
                        "gpu_vram_gb": 12.0 if has_gpu else None,
                        "total_ram_gb": 32.0 if worker_id == 1 else 16.0,
                        "cpu_usage": 15.0 + repeat_idx,
                        "gpu_usage": 20.0 if has_gpu else None,
                        "available_ram_gb": 20.0 if worker_id == 1 else 10.0,
                        "object_count": 5 + s_idx,
                        "polygon_count": 500 * (s_idx + 1),
                        "texture_count": s_idx,
                        "light_count": 2,
                        "material_count": 3,
                        "resolution_width": 640,
                        "resolution_height": 360,
                        "samples": 16,
                        "render_engine": "CYCLES",
                        "render_device": "CPU",
                        "actual_render_time": base_time + repeat_idx * 0.05,
                        "transfer_time_d": 0.4,
                        "success": True,
                        "error_text": "",
                        "blender_version": "4.2.3 LTS",
                        "timestamp": "2026-12-30T06:00:00+00:00",
                    }
                )
    # Add one outlier and one failed render
    rows.append({**rows[0], "repeat_index": 4, "actual_render_time": 99.0})
    rows.append({**rows[0], "repeat_index": 5, "success": False, "actual_render_time": None, "error_text": "Timeout"})
    return pd.DataFrame(rows)


def test_schema_validation_fails_loudly_on_missing_or_bad_values() -> None:
    df = _sample_test_df()
    validate_raw_schema(df)

    with pytest.raises(ValueError, match="missing required columns"):
        validate_raw_schema(df.drop(columns=["samples"]))

    bad_cpu = df.copy()
    bad_cpu.loc[0, "cpu_usage"] = 140.0
    with pytest.raises(ValueError, match="cpu_usage"):
        validate_raw_schema(bad_cpu)


def test_preprocessing_missing_gpu_outliers_and_determinism(tmp_path: Path) -> None:
    raw = _sample_test_df()
    enc_path = tmp_path / "encoder.pkl"
    clean1, failed1, summary1 = preprocess_dataset(raw, encoder_path=enc_path)
    clean2, failed2, summary2 = preprocess_dataset(raw, encoder_path=enc_path)

    assert len(failed1) == 1
    assert enc_path.exists()
    assert summary1["outlier_rows_flagged"] >= 1
    assert summary1["scaling_applied"] is False

    no_gpu_rows = clean1[clean1["worker_id"] == 2]
    assert (no_gpu_rows["has_gpu"] == 0).all()
    assert (no_gpu_rows["gpu_model"] == GPU_SENTINEL_MODEL).all()
    assert (no_gpu_rows["gpu_benchmark"] == GPU_SENTINEL_BENCHMARK).all()

    pd.testing.assert_frame_equal(clean1, clean2)
    assert summary1 == summary2
    assert len(failed1) == len(failed2)


def test_grouped_split_has_no_scene_overlap_and_unseen_hardware_excludes_worker(tmp_path: Path) -> None:
    raw = _sample_test_df()
    clean, _, _ = preprocess_dataset(raw)
    info = create_leakage_safe_splits(clean, splits_dir=tmp_path / "splits", holdout_worker_id=2, seed=42)

    gs = info["grouped_scene_split"]
    train_s, val_s, test_s = set(gs["train_scenes"]), set(gs["val_scenes"]), set(gs["test_scenes"])
    assert train_s.isdisjoint(val_s)
    assert train_s.isdisjoint(test_s)
    assert val_s.isdisjoint(test_s)

    uh = info["unseen_hardware_split"]
    assert uh["held_out_worker_id"] == "2"
    assert "2" not in uh["train_worker_ids"]


def test_resume_skips_recorded_combinations(tmp_path: Path) -> None:
    raw_csv = tmp_path / "raw.csv"
    df = _sample_test_df().head(1)
    with raw_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
        writer.writeheader()
        writer.writerow(df.iloc[0].to_dict())

    keys = load_completed_keys(raw_csv)
    assert len(keys) == 1
    first = df.iloc[0]
    expected_key = (
        str(first["scene_id"]),
        str(first["frame_number"]),
        str(first["worker_id"]),
        str(first["render_engine"]),
        str(first["render_device"]),
        str(first["samples"]),
        str(first["resolution_width"]),
        str(first["resolution_height"]),
        str(first["repeat_index"]),
    )
    assert expected_key in keys
