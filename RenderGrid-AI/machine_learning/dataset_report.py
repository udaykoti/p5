"""Dataset quality report generator with plots saved to docs/dataset/ (Phase 6)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def generate_report(
    dataset_csv: Path,
    output_dir: Path,
    min_rows_per_scene: int = 10,
    min_rows_per_worker: int = 20,
) -> dict[str, Any]:
    """Compute summary statistics, warnings, and plots for render_performance.csv."""
    df = pd.read_csv(dataset_csv)
    output_dir.mkdir(parents=True, exist_ok=True)

    rows_per_scene = df["scene_id"].value_counts().sort_index().to_dict()
    rows_per_worker = df["worker_id"].astype(str).value_counts().sort_index().to_dict()
    scene_ranges = (
        df.groupby("scene_id")["actual_render_time"]
        .agg(["min", "median", "mean", "max", "std"])
        .round(4)
        .to_dict(orient="index")
    )

    num_cols = df.select_dtypes(include="number").columns.tolist()
    correlations = (
        df[num_cols]
        .corr()["actual_render_time"]
        .drop(labels=["actual_render_time"], errors="ignore")
        .dropna()
        .round(4)
        .sort_values(key=abs, ascending=False)
        .to_dict()
    )

    outlier_count = int(df["is_outlier"].sum()) if "is_outlier" in df.columns else 0
    mean_noise = (
        round(float(df["repeat_std_seconds"].mean()), 4)
        if "repeat_std_seconds" in df.columns
        else None
    )

    warnings: list[str] = []
    for scene_id, cnt in rows_per_scene.items():
        if cnt < min_rows_per_scene:
            warnings.append(f"Low row count for scene '{scene_id}': {cnt} (< {min_rows_per_scene}).")
    for worker_id, cnt in rows_per_worker.items():
        if cnt < min_rows_per_worker:
            warnings.append(f"Low row count for worker '{worker_id}': {cnt} (< {min_rows_per_worker}).")

    # 1. Target histogram
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(df["actual_render_time"].dropna(), bins=25, color="#EA580C", edgecolor="#FFFFFF")
    ax.set_title("Distribution of Actual Render Time (seconds)")
    ax.set_xlabel("actual_render_time (s)")
    ax.set_ylabel("Row count")
    fig.tight_layout()
    fig.savefig(output_dir / "render_time_histogram.png", dpi=140)
    plt.close(fig)

    # 2. Boxplot per scene
    fig, ax = plt.subplots(figsize=(10, 5))
    df.boxplot(column="actual_render_time", by="scene_id", ax=ax, rot=45)
    ax.set_title("Render Time by Scene")
    fig.suptitle("")
    ax.set_xlabel("scene_id")
    ax.set_ylabel("actual_render_time (s)")
    fig.tight_layout()
    fig.savefig(output_dir / "render_time_by_scene.png", dpi=140)
    plt.close(fig)

    # 3. Boxplot per worker
    fig, ax = plt.subplots(figsize=(8, 4.5))
    df.boxplot(column="actual_render_time", by="worker_id", ax=ax)
    ax.set_title("Render Time by Worker")
    fig.suptitle("")
    ax.set_xlabel("worker_id")
    ax.set_ylabel("actual_render_time (s)")
    fig.tight_layout()
    fig.savefig(output_dir / "render_time_by_worker.png", dpi=140)
    plt.close(fig)

    report = {
        "total_rows": int(len(df)),
        "rows_per_scene": rows_per_scene,
        "rows_per_worker": rows_per_worker,
        "target_summary": df["actual_render_time"].describe().round(4).to_dict(),
        "scene_render_ranges": scene_ranges,
        "feature_correlations_with_target": correlations,
        "mean_repeat_std_seconds": mean_noise,
        "outlier_count": outlier_count,
        "warnings": warnings,
    }
    report_path = output_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Phase 6 dataset report and plots.")
    parser.add_argument("--dataset-csv", type=Path, default=Path("datasets/render_performance.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("docs/dataset"))
    parser.add_argument("--min-rows-per-scene", type=int, default=10)
    parser.add_argument("--min-rows-per-worker", type=int, default=20)
    args = parser.parse_args()

    report = generate_report(
        dataset_csv=args.dataset_csv,
        output_dir=args.output_dir,
        min_rows_per_scene=args.min_rows_per_scene,
        min_rows_per_worker=args.min_rows_per_worker,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
