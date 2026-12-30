"""Train and tune four render-time regression models using grouped CV (Phase 7).

Trains on the grouped training split ONLY — the test split is never touched here.
Compares raw target vs log1p(render_time) converted back via expm1, saves each model
and its exact feature list with joblib, and selects best_model.joblib strictly by
validation MAE.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor

DEFAULT_FEATURE_COLUMNS = [
    "cpu_cores",
    "cpu_benchmark",
    "gpu_benchmark",
    "gpu_vram_gb",
    "total_ram_gb",
    "has_gpu",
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
    "pixel_count",
    "samples",
    "sample_pixel_work",
    "render_engine_encoded",
    "render_device_encoded",
    "gpu_model_encoded",
]

TARGET_COLUMN = "actual_render_time"


def safe_mape(y_true: np.ndarray, y_pred: np.ndarray, epsilon: float = 0.1) -> float:
    """Percentage error guarded by max(|y_true|, epsilon) so near-zero frames stay stable."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    denom = np.maximum(np.abs(yt), float(epsilon))
    return float(np.mean(np.abs(yt - yp) / denom) * 100.0)


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray, epsilon: float = 0.1) -> dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(yt, yp))
    rmse = float(np.sqrt(mean_squared_error(yt, yp)))
    r2 = float(r2_score(yt, yp)) if len(yt) >= 2 else 0.0
    mape = safe_mape(yt, yp, epsilon=epsilon)
    return {
        "mae": round(mae, 5),
        "rmse": round(rmse, 5),
        "r2": round(r2, 5),
        "mape": round(mape, 4),
    }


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


def _build_model_specs(seed: int) -> list[tuple[str, Any, dict[str, list[Any]]]]:
    """Small, documented hyperparameter grids tuned with GroupKFold on train split only."""
    return [
        (
            "linear_regression",
            Pipeline([("scaler", StandardScaler()), ("reg", LinearRegression())]),
            {"reg__fit_intercept": [True]},
        ),
        (
            "decision_tree",
            DecisionTreeRegressor(random_state=seed),
            {
                "max_depth": [None, 6, 12],
                "min_samples_leaf": [1, 3, 5],
            },
        ),
        (
            "random_forest",
            RandomForestRegressor(n_estimators=100, random_state=seed, n_jobs=-1),
            {
                "n_estimators": [100],
                "max_depth": [None, 12, 20],
                "min_samples_leaf": [1, 2],
            },
        ),
        (
            "gradient_boosting",
            GradientBoostingRegressor(random_state=seed),
            {
                "n_estimators": [100, 200],
                "learning_rate": [0.05, 0.1],
                "max_depth": [3, 5],
            },
        ),
    ]


def _wrap_log_target(estimator: Any, param_grid: dict[str, list[Any]]) -> tuple[Any, dict[str, list[Any]]]:
    wrapped = TransformedTargetRegressor(
        regressor=estimator,
        func=np.log1p,
        inverse_func=np.expm1,
        check_inverse=False,
    )
    prefixed = {f"regressor__{k}": v for k, v in param_grid.items()}
    return wrapped, prefixed


def train_all_models(
    dataset_csv: Path,
    grouped_split_json: Path,
    unseen_hw_json: Path | None,
    output_dir: Path,
    feature_columns: list[str] | None = None,
    seed: int = 42,
    mape_epsilon: float = 0.1,
    metadata_json_path: Path | None = None,
) -> dict[str, Any]:
    """Train all 4 regressors (raw vs log target) and select best model strictly from validation."""
    df = pd.read_csv(dataset_csv)
    features = feature_columns or [c for c in DEFAULT_FEATURE_COLUMNS if c in df.columns]
    if not features:
        raise ValueError("No matching feature columns found in dataset CSV.")

    split = json.loads(grouped_split_json.read_text(encoding="utf-8"))
    train_scenes = set(split["train_scenes"])
    val_scenes = set(split["val_scenes"])

    held_out_worker: str | None = None
    if unseen_hw_json is not None and unseen_hw_json.exists():
        uh = json.loads(unseen_hw_json.read_text(encoding="utf-8"))
        held_out_worker = str(uh["held_out_worker_id"])

    work_df = df.copy()
    if held_out_worker is not None:
        # Exclude held-out worker from training/validation so unseen-hardware eval stays pure.
        work_df = work_df[work_df["worker_id"].astype(str) != held_out_worker].copy()

    train_df = work_df[work_df["scene_id"].astype(str).isin(train_scenes)].copy()
    val_df = work_df[work_df["scene_id"].astype(str).isin(val_scenes)].copy()
    if train_df.empty or val_df.empty:
        raise ValueError("Grouped train or validation split is empty after filtering.")

    X_train = train_df[features].fillna(0.0)
    y_train = train_df[TARGET_COLUMN].astype(float).to_numpy()
    groups_train = train_df["scene_id"].astype(str).to_numpy()

    X_val = val_df[features].fillna(0.0)
    y_val = val_df[TARGET_COLUMN].astype(float).to_numpy()

    n_unique_groups = len(set(groups_train))
    n_splits = min(5, max(2, n_unique_groups))
    gkf = GroupKFold(n_splits=n_splits)

    dataset_version = "unknown"
    if metadata_json_path and metadata_json_path.exists():
        ds_meta = json.loads(metadata_json_path.read_text(encoding="utf-8"))
        dataset_version = str(ds_meta.get("created_at") or ds_meta.get("git_commit") or "unknown")

    output_dir.mkdir(parents=True, exist_ok=True)
    git_commit = _git_commit_short()
    trained_at = datetime.now(timezone.utc).isoformat()
    results: dict[str, Any] = {}
    best_model_name = ""
    best_val_mae = float("inf")

    for name, base_est, grid in _build_model_specs(seed):
        candidates: list[tuple[str, Any, dict[str, float], dict[str, Any]]] = []
        for target_mode in ("raw", "log1p"):
            if target_mode == "log1p":
                est, search_grid = _wrap_log_target(base_est, grid)
            else:
                est, search_grid = base_est, grid

            search = GridSearchCV(
                estimator=est,
                param_grid=search_grid,
                cv=gkf,
                scoring="neg_mean_absolute_error",
                n_jobs=1,
            )
            search.fit(X_train, y_train, groups=groups_train)
            best_est = search.best_estimator_
            val_pred = np.clip(best_est.predict(X_val), 0.001, None)
            val_metrics = regression_metrics(y_val, val_pred, epsilon=mape_epsilon)
            candidates.append((target_mode, best_est, val_metrics, search.best_params_))

        raw_entry = candidates[0]
        log_entry = candidates[1]
        log_helped = log_entry[2]["mae"] < raw_entry[2]["mae"]
        chosen_mode, chosen_est, chosen_val_metrics, chosen_params = log_entry if log_helped else raw_entry

        model_path = output_dir / f"{name}.joblib"
        meta_path = output_dir / f"{name}_metadata.json"
        bundle = {
            "model_name": name,
            "model": chosen_est,
            "feature_names": features,
            "target_transform": chosen_mode,
            "seed": seed,
            "mape_epsilon": mape_epsilon,
            "training_feature_medians": {col: float(X_train[col].median()) for col in features},
            "trained_at": trained_at,
            "model_version": f"{name}:{git_commit}:{trained_at[:10]}",
        }
        joblib.dump(bundle, model_path)

        model_meta = {
            "model_name": name,
            "model_version": bundle["model_version"],
            "training_date": trained_at,
            "dataset_version": dataset_version,
            "git_commit": git_commit,
            "seed": seed,
            "feature_names": features,
            "selected_target_transform": chosen_mode,
            "log_transform_helped": bool(log_helped),
            "best_params": {k: str(v) if not isinstance(v, (int, float, bool, type(None))) else v for k, v in chosen_params.items()},
            "validation_metrics_selected": chosen_val_metrics,
            "validation_metrics_raw": raw_entry[2],
            "validation_metrics_log1p": log_entry[2],
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "excluded_unseen_worker": held_out_worker,
            "mape_epsilon": mape_epsilon,
        }
        meta_path.write_text(json.dumps(model_meta, indent=2), encoding="utf-8")
        results[name] = model_meta

        if chosen_val_metrics["mae"] < best_val_mae:
            best_val_mae = chosen_val_metrics["mae"]
            best_model_name = name

    # Copy winning model (selected strictly from validation MAE) to best_model.joblib.
    shutil.copy2(output_dir / f"{best_model_name}.joblib", output_dir / "best_model.joblib")
    best_meta = {
        **results[best_model_name],
        "selected_as_best_on": "validation_mae",
        "selection_summary": {k: v["validation_metrics_selected"] for k, v in results.items()},
    }
    (output_dir / "best_model_metadata.json").write_text(json.dumps(best_meta, indent=2), encoding="utf-8")

    return {"best_model": best_model_name, "models": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="Train four Phase 7 regressors with grouped CV.")
    parser.add_argument("--dataset-csv", type=Path, default=Path("datasets/render_performance.csv"))
    parser.add_argument("--grouped-split", type=Path, default=Path("datasets/splits/grouped_scene_split.json"))
    parser.add_argument("--unseen-hw-split", type=Path, default=Path("datasets/splits/unseen_hardware_split.json"))
    parser.add_argument("--metadata-json", type=Path, default=Path("datasets/dataset_metadata.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("machine_learning/saved_models"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mape-epsilon", type=float, default=0.1)
    args = parser.parse_args()

    summary = train_all_models(
        dataset_csv=args.dataset_csv,
        grouped_split_json=args.grouped_split,
        unseen_hw_json=args.unseen_hw_split,
        output_dir=args.output_dir,
        seed=args.seed,
        mape_epsilon=args.mape_epsilon,
        metadata_json_path=args.metadata_json,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
