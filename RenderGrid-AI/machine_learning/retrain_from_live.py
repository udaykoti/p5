"""Optional manual retraining script using live recorded feedback (never runs during a job)."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models.tables import MLPrediction
from machine_learning.preprocessing import create_leakage_safe_splits, preprocess_dataset
from machine_learning.train_model import train_all_models


def export_live_feedback_count(database_url: str) -> int:
    engine = create_engine(database_url, future=True)
    with Session(engine) as session:
        rows = list(
            session.scalars(
                select(MLPrediction).where(MLPrediction.actual_time.is_not(None))
            ).all()
        )
    engine.dispose()
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Manually retrain Phase 7 models from updated measured CSV.")
    parser.add_argument("--raw-csv", type=Path, default=Path("datasets/render_performance_raw.csv"))
    parser.add_argument("--processed-csv", type=Path, default=Path("datasets/render_performance.csv"))
    parser.add_argument("--failed-csv", type=Path, default=Path("datasets/render_performance_failed.csv"))
    parser.add_argument("--splits-dir", type=Path, default=Path("datasets/splits"))
    parser.add_argument("--models-dir", type=Path, default=Path("machine_learning/saved_models"))
    parser.add_argument("--holdout-worker-id", default=None)
    parser.add_argument("--database-url", default=None, help="Optional DB URL to report completed live feedback rows.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.database_url:
        live_count = export_live_feedback_count(args.database_url)
        print(f"Found {live_count} completed live prediction feedback rows in DB.")

    raw_df = pd.read_csv(args.raw_csv)
    clean_df, failed_df, _ = preprocess_dataset(
        raw_df,
        encoder_path=args.models_dir / "categorical_encoder.pkl",
    )
    clean_df.to_csv(args.processed_csv, index=False)
    failed_df.to_csv(args.failed_csv, index=False)
    create_leakage_safe_splits(
        clean_df,
        splits_dir=args.splits_dir,
        holdout_worker_id=args.holdout_worker_id,
        seed=args.seed,
    )
    summary = train_all_models(
        dataset_csv=args.processed_csv,
        grouped_split_json=args.splits_dir / "grouped_scene_split.json",
        unseen_hw_json=args.splits_dir / "unseen_hardware_split.json",
        output_dir=args.models_dir,
        seed=args.seed,
    )
    print(f"Manual retrain complete. New best model (by validation MAE): {summary['best_model']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
