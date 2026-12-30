"""Dataset validation, cleaning, encoding, versioning, and leakage-safe splitting (Phase 6).

Note: Random Forest does not require feature scaling, so numeric features are left
unscaled for interpretability. Individual repeats are preserved by default so repeat
noise can be inspected across evaluation splits.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import pickle
import subprocess
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.preprocessing import OrdinalEncoder

REQUIRED_RAW_COLUMNS = [
    "scene_id",
    "frame_number",
    "worker_id",
    "repeat_index",
    "cpu_cores",
    "cpu_benchmark",
    "gpu_benchmark",
    "gpu_model",
    "gpu_vram_gb",
    "total_ram_gb",
    "cpu_usage",
    "gpu_usage",
    "available_ram_gb",
    "object_count",
    "polygon_count",
    "texture_count",
    "light_count",
    "material_count",
    "resolution_width",
    "resolution_height",
    "samples",
    "render_engine",
    "render_device",
    "actual_render_time",
    "transfer_time_d",
    "success",
    "error_text",
    "blender_version",
    "timestamp",
]

CATEGORICAL_COLUMNS = ["render_engine", "render_device", "gpu_model"]
GPU_SENTINEL_MODEL = "NONE"
GPU_SENTINEL_BENCHMARK = -1.0


def validate_raw_schema(df: pd.DataFrame) -> None:
    """Validate raw dataset columns, types, and physical ranges; fail loudly on invalid data."""
    missing = [col for col in REQUIRED_RAW_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Raw dataset missing required columns: {missing}")

    numeric_positive = ["cpu_cores", "total_ram_gb", "resolution_width", "resolution_height", "samples"]
    for col in numeric_positive:
        series = pd.to_numeric(df[col], errors="coerce")
        if series.isna().any() or (series <= 0).any():
            raise ValueError(f"Column '{col}' must contain strictly positive numbers.")

    usage = pd.to_numeric(df["cpu_usage"], errors="coerce")
    if usage.notna().any() and ((usage.dropna() < 0) | (usage.dropna() > 100)).any():
        raise ValueError("Column 'cpu_usage' must be within [0, 100].")

    ok_mask = df["success"].astype(str).str.lower().isin({"true", "1", "yes"})
    target = pd.to_numeric(df.loc[ok_mask, "actual_render_time"], errors="coerce")
    if ok_mask.any() and (target.isna().any() or (target <= 0).any()):
        raise ValueError("Successful rows must have strictly positive 'actual_render_time'.")


def flag_iqr_outliers(df: pd.DataFrame, group_cols: list[str] | None = None) -> pd.DataFrame:
    """Flag IQR outliers per (scene_id, worker_id) without silently deleting rows."""
    out = df.copy()
    groups = group_cols or ["scene_id", "worker_id"]
    out["is_outlier"] = False
    for _, idx in out.groupby(groups).groups.items():
        vals = out.loc[idx, "actual_render_time"].astype(float)
        if len(vals) < 4:
            continue
        q1 = float(vals.quantile(0.25))
        q3 = float(vals.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        out.loc[idx, "is_outlier"] = (vals < lower) | (vals > upper)
    return out


def compute_repeat_noise(df: pd.DataFrame) -> pd.DataFrame:
    """Compute std across repeats for identical scene/frame/worker/config rows."""
    key_cols = [
        "scene_id",
        "frame_number",
        "worker_id",
        "render_engine",
        "render_device",
        "samples",
        "resolution_width",
        "resolution_height",
    ]
    noise = (
        df.groupby(key_cols, dropna=False)["actual_render_time"]
        .agg(repeat_mean_seconds="mean", repeat_std_seconds="std", repeat_count="count")
        .reset_index()
    )
    noise["repeat_std_seconds"] = noise["repeat_std_seconds"].fillna(0.0).round(6)
    return df.merge(noise, on=key_cols, how="left")


def _git_commit_short() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "unknown"
    except OSError:
        return "unknown"


def preprocess_dataset(
    raw_df: pd.DataFrame,
    encoder_path: Path | None = None,
    aggregate_repeats: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Clean raw render measurements deterministically and fit/save categorical encoder.

    Returns (processed_df, failed_df, summary_dict).
    """
    validate_raw_schema(raw_df)
    df = raw_df.copy()
    ok_mask = df["success"].astype(str).str.lower().isin({"true", "1", "yes"})
    failed_df = df.loc[~ok_mask].copy().reset_index(drop=True)
    clean = df.loc[ok_mask].copy().reset_index(drop=True)

    if clean.empty:
        raise ValueError("No successful render rows available after removing failures/timeouts.")

    # Deterministic sort order
    clean = clean.sort_values(
        by=["scene_id", "worker_id", "frame_number", "samples", "resolution_width", "repeat_index"]
    ).reset_index(drop=True)

    # Explicit GPU missing-value handling with documented sentinel + has_gpu flag.
    clean["has_gpu"] = (
        clean["gpu_model"].notna()
        & (clean["gpu_model"].astype(str).str.strip() != "")
        & (clean["gpu_model"].astype(str).str.upper() != GPU_SENTINEL_MODEL)
    ).astype(int)
    clean["gpu_model"] = clean["gpu_model"].fillna(GPU_SENTINEL_MODEL).replace("", GPU_SENTINEL_MODEL)
    clean["gpu_benchmark"] = pd.to_numeric(clean["gpu_benchmark"], errors="coerce").fillna(GPU_SENTINEL_BENCHMARK)
    clean["gpu_vram_gb"] = pd.to_numeric(clean["gpu_vram_gb"], errors="coerce").fillna(0.0)
    clean["gpu_usage"] = pd.to_numeric(clean["gpu_usage"], errors="coerce").fillna(0.0)

    # Numeric coercion & derived non-scaled complexity features.
    for col in [
        "frame_number",
        "cpu_cores",
        "cpu_benchmark",
        "total_ram_gb",
        "cpu_usage",
        "available_ram_gb",
        "object_count",
        "polygon_count",
        "texture_count",
        "light_count",
        "material_count",
        "resolution_width",
        "resolution_height",
        "samples",
        "actual_render_time",
    ]:
        clean[col] = pd.to_numeric(clean[col], errors="coerce")

    clean["pixel_count"] = clean["resolution_width"] * clean["resolution_height"]
    clean["sample_pixel_work"] = clean["pixel_count"] * clean["samples"]
    clean["available_ram_gb"] = clean["available_ram_gb"].fillna(clean["total_ram_gb"])
    clean["cpu_usage"] = clean["cpu_usage"].fillna(0.0)

    clean = flag_iqr_outliers(clean)
    clean = compute_repeat_noise(clean)

    # Encode categorical features with OrdinalEncoder (tree-friendly, no scaling applied).
    encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
    encoded_values = encoder.fit_transform(clean[CATEGORICAL_COLUMNS].astype(str))
    for i, col in enumerate(CATEGORICAL_COLUMNS):
        clean[f"{col}_encoded"] = encoded_values[:, i].astype(int)

    if encoder_path is not None:
        encoder_path.parent.mkdir(parents=True, exist_ok=True)
        with encoder_path.open("wb") as handle:
            pickle.dump(encoder, handle)

    outlier_count = int(clean["is_outlier"].sum())
    mean_repeat_std = round(float(clean["repeat_std_seconds"].mean()), 6)

    if aggregate_repeats:
        group_cols = [
            "scene_id",
            "frame_number",
            "worker_id",
            "render_engine",
            "render_device",
            "samples",
            "resolution_width",
            "resolution_height",
        ]
        clean = clean.groupby(group_cols, as_index=False).first()

    summary = {
        "raw_rows": int(len(raw_df)),
        "failed_rows_removed": int(len(failed_df)),
        "processed_rows": int(len(clean)),
        "outlier_rows_flagged": outlier_count,
        "mean_repeat_std_seconds": mean_repeat_std,
        "scaling_applied": False,
        "scaling_note": "Random Forest is invariant to monotonic feature scaling; raw units kept.",
        "repeat_policy": "aggregated_mean" if aggregate_repeats else "kept_all_repeats",
        "categorical_encoder": "sklearn.preprocessing.OrdinalEncoder",
        "gpu_missing_sentinel": {
            "has_gpu_flag": 0,
            "gpu_model": GPU_SENTINEL_MODEL,
            "gpu_benchmark": GPU_SENTINEL_BENCHMARK,
            "gpu_vram_gb": 0.0,
            "gpu_usage": 0.0,
        },
    }
    return clean, failed_df, summary


def create_leakage_safe_splits(
    df: pd.DataFrame,
    splits_dir: Path,
    holdout_worker_id: int | str | None = None,
    n_folds: int = 5,
    seed: int = 42,
) -> dict[str, Any]:
    """Save grouped scene splits (~70/15/15), grouped K-fold, and unseen-hardware worker split."""
    splits_dir.mkdir(parents=True, exist_ok=True)
    scenes = sorted(df["scene_id"].astype(str).unique().tolist())
    if len(scenes) < 3:
        raise ValueError(f"Need at least 3 distinct scenes for grouped split, found {len(scenes)}.")

    # 70 / 15 / 15 grouped by scene_id
    gss1 = GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=seed)
    train_idx, temp_idx = next(gss1.split(df, groups=df["scene_id"]))
    train_scenes = sorted(df.iloc[train_idx]["scene_id"].astype(str).unique().tolist())

    temp_df = df.iloc[temp_idx]
    gss2 = GroupShuffleSplit(n_splits=1, test_size=0.50, random_state=seed)
    val_rel, test_rel = next(gss2.split(temp_df, groups=temp_df["scene_id"]))
    val_scenes = sorted(temp_df.iloc[val_rel]["scene_id"].astype(str).unique().tolist())
    test_scenes = sorted(temp_df.iloc[test_rel]["scene_id"].astype(str).unique().tolist())

    grouped_split = {
        "seed": seed,
        "strategy": "GroupShuffleSplit(scene_id)",
        "train_scenes": train_scenes,
        "val_scenes": val_scenes,
        "test_scenes": test_scenes,
    }
    (splits_dir / "grouped_scene_split.json").write_text(json.dumps(grouped_split, indent=2), encoding="utf-8")

    # Grouped K-fold option
    folds_actual = min(max(2, n_folds), len(scenes))
    gkf = GroupKFold(n_splits=folds_actual)
    kfold_def: list[dict[str, Any]] = []
    for fold_idx, (tr, va) in enumerate(gkf.split(df, groups=df["scene_id"])):
        kfold_def.append(
            {
                "fold": fold_idx,
                "train_scenes": sorted(df.iloc[tr]["scene_id"].astype(str).unique().tolist()),
                "val_scenes": sorted(df.iloc[va]["scene_id"].astype(str).unique().tolist()),
            }
        )
    (splits_dir / "grouped_kfold_splits.json").write_text(
        json.dumps({"seed": seed, "n_splits": folds_actual, "folds": kfold_def}, indent=2),
        encoding="utf-8",
    )

    # Unseen-hardware split holding out one entire worker
    workers = sorted(df["worker_id"].astype(str).unique().tolist())
    held_out = str(holdout_worker_id) if holdout_worker_id is not None else workers[-1]
    unseen_split = {
        "seed": seed,
        "held_out_worker_id": held_out,
        "train_worker_ids": [w for w in workers if w != held_out],
        "test_worker_ids": [held_out],
    }
    (splits_dir / "unseen_hardware_split.json").write_text(
        json.dumps(unseen_split, indent=2), encoding="utf-8"
    )

    return {
        "grouped_scene_split": grouped_split,
        "kfold_folds": folds_actual,
        "unseen_hardware_split": unseen_split,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean raw render dataset and generate leakage-safe splits.")
    parser.add_argument("--raw-csv", type=Path, default=Path("datasets/render_performance_raw.csv"))
    parser.add_argument("--output-csv", type=Path, default=Path("datasets/render_performance.csv"))
    parser.add_argument("--failed-csv", type=Path, default=Path("datasets/render_performance_failed.csv"))
    parser.add_argument("--encoder-path", type=Path, default=Path("machine_learning/saved_models/categorical_encoder.pkl"))
    parser.add_argument("--splits-dir", type=Path, default=Path("datasets/splits"))
    parser.add_argument("--metadata-json", type=Path, default=Path("datasets/dataset_metadata.json"))
    parser.add_argument("--holdout-worker-id", default=None)
    parser.add_argument("--aggregate-repeats", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    raw_df = pd.read_csv(args.raw_csv)
    clean_df, failed_df, summary = preprocess_dataset(
        raw_df,
        encoder_path=args.encoder_path,
        aggregate_repeats=args.aggregate_repeats,
    )
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(args.output_csv, index=False)
    failed_df.to_csv(args.failed_csv, index=False)

    splits_info = create_leakage_safe_splits(
        clean_df,
        splits_dir=args.splits_dir,
        holdout_worker_id=args.holdout_worker_id,
        seed=args.seed,
    )
    metadata = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit_short(),
        "blender_versions": sorted(clean_df["blender_version"].dropna().astype(str).unique().tolist()),
        "worker_ids": sorted(clean_df["worker_id"].astype(str).unique().tolist()),
        "scene_ids": sorted(clean_df["scene_id"].astype(str).unique().tolist()),
        **summary,
        "splits": splits_info,
    }
    args.metadata_json.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Processed dataset saved to {args.output_csv} ({len(clean_df)} rows).")
    print(f"Failed rows saved to {args.failed_csv} ({len(failed_df)} rows).")
    print(f"Metadata written to {args.metadata_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
