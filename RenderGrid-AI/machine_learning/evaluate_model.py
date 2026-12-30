"""Evaluate trained Phase 7 models and baselines across unseen-scene & unseen-hardware splits.

Reports honestly — never forces Random Forest to beat simpler baselines.
MAPE uses safe denominator max(|y_true|, epsilon) (default epsilon=0.1s) to prevent
division blow-ups on very short frames.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from machine_learning.train_model import TARGET_COLUMN, regression_metrics

MODEL_NAMES = ("linear_regression", "decision_tree", "random_forest", "gradient_boosting")


def _extract_rf_importances(bundle: dict[str, Any]) -> list[tuple[str, float]] | None:
    model = bundle["model"]
    features = bundle["feature_names"]
    est = model.regressor_ if hasattr(model, "regressor_") else model
    if not hasattr(est, "feature_importances_"):
        return None
    pairs = sorted(zip(features, est.feature_importances_), key=lambda kv: kv[1], reverse=True)
    return [(str(k), round(float(v), 5)) for k, v in pairs]


def _predict_benchmark_baseline(train_df: pd.DataFrame, eval_df: pd.DataFrame) -> np.ndarray:
    """Phase 5 benchmark-only baseline: mean(render_time / cpu_benchmark) * worker cpu_benchmark."""
    train_bench = train_df["cpu_benchmark"].astype(float).clip(lower=0.001)
    scale = float((train_df[TARGET_COLUMN].astype(float) / train_bench).median())
    eval_bench = eval_df["cpu_benchmark"].astype(float).clip(lower=0.001)
    return np.clip(eval_bench.to_numpy() * scale, 0.001, None)


def _group_breakdown(df: pd.DataFrame, y_pred: np.ndarray, group_col: str, epsilon: float) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    tmp = df[[group_col, TARGET_COLUMN]].copy()
    tmp["pred"] = y_pred
    for key, grp in tmp.groupby(group_col):
        out[str(key)] = regression_metrics(grp[TARGET_COLUMN].to_numpy(), grp["pred"].to_numpy(), epsilon=epsilon)
    return out


def evaluate_models(
    dataset_csv: Path,
    grouped_split_json: Path,
    unseen_hw_json: Path,
    models_dir: Path,
    output_dir: Path,
    mape_epsilon: float = 0.1,
) -> dict[str, Any]:
    df = pd.read_csv(dataset_csv)
    split = json.loads(grouped_split_json.read_text(encoding="utf-8"))
    uh = json.loads(unseen_hw_json.read_text(encoding="utf-8"))

    train_scenes = set(split["train_scenes"])
    val_scenes = set(split["val_scenes"])
    test_scenes = set(split["test_scenes"])
    held_out_worker = str(uh["held_out_worker_id"])

    # Sanity check: zero scene overlap between train and test.
    if not train_scenes.isdisjoint(test_scenes) or not train_scenes.isdisjoint(val_scenes):
        raise ValueError("Leakage detected: overlapping scenes in grouped split.")

    is_held_hw = df["worker_id"].astype(str) == held_out_worker
    train_df = df[df["scene_id"].astype(str).isin(train_scenes) & (~is_held_hw)].copy()
    val_df = df[df["scene_id"].astype(str).isin(val_scenes) & (~is_held_hw)].copy()
    unseen_scene_df = df[df["scene_id"].astype(str).isin(test_scenes) & (~is_held_hw)].copy()
    unseen_hw_df = df[df["scene_id"].astype(str).isin(train_scenes | val_scenes) & is_held_hw].copy()
    both_unseen_df = df[df["scene_id"].astype(str).isin(test_scenes) & is_held_hw].copy()

    scenarios = {
        "val_unseen_scenes": val_df,
        "test_unseen_scenes": unseen_scene_df,
        "test_unseen_hardware": unseen_hw_df,
        "test_both_unseen": both_unseen_df,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    global_mean = float(train_df[TARGET_COLUMN].mean())
    comparison_rows: list[dict[str, Any]] = []
    detailed: dict[str, Any] = {
        "mape_epsilon": mape_epsilon,
        "mape_formula": f"mean(|y - y_hat| / max(|y|, {mape_epsilon})) * 100",
        "scenarios": {},
        "per_scene": {},
        "per_worker": {},
    }

    best_bundle: dict[str, Any] | None = None
    best_meta_path = models_dir / "best_model_metadata.json"
    selected_name = "random_forest"
    if best_meta_path.exists():
        selected_name = str(json.loads(best_meta_path.read_text(encoding="utf-8")).get("model_name", "random_forest"))

    loaded_models: dict[str, dict[str, Any]] = {}
    for name in MODEL_NAMES:
        p = models_dir / f"{name}.joblib"
        if p.exists():
            loaded_models[name] = joblib.load(p)
            if name == selected_name:
                best_bundle = loaded_models[name]

    for scenario_name, sdf in scenarios.items():
        if sdf.empty:
            continue
        y_true = sdf[TARGET_COLUMN].astype(float).to_numpy()
        scen_out: dict[str, Any] = {}

        # Baseline 1: global mean
        mean_pred = np.full(shape=len(sdf), fill_value=global_mean)
        m_mean = regression_metrics(y_true, mean_pred, epsilon=mape_epsilon)
        scen_out["baseline_global_mean"] = m_mean
        comparison_rows.append({"scenario": scenario_name, "model": "baseline_global_mean", **m_mean})

        # Baseline 2: Phase 5 benchmark-only heuristic
        bench_pred = _predict_benchmark_baseline(train_df, sdf)
        m_bench = regression_metrics(y_true, bench_pred, epsilon=mape_epsilon)
        scen_out["baseline_benchmark_only"] = m_bench
        comparison_rows.append({"scenario": scenario_name, "model": "baseline_benchmark_only", **m_bench})

        # 4 ML models
        for name, bundle in loaded_models.items():
            features = bundle["feature_names"]
            pred = np.clip(bundle["model"].predict(sdf[features].fillna(0.0)), 0.001, None)
            metrics = regression_metrics(y_true, pred, epsilon=mape_epsilon)
            scen_out[name] = metrics
            comparison_rows.append({"scenario": scenario_name, "model": name, **metrics})

            if name == selected_name and scenario_name in ("test_unseen_scenes", "test_both_unseen"):
                detailed["per_scene"][scenario_name] = _group_breakdown(sdf, pred, "scene_id", mape_epsilon)
                detailed["per_worker"][scenario_name] = _group_breakdown(sdf, pred, "worker_id", mape_epsilon)

        detailed["scenarios"][scenario_name] = scen_out

    comp_df = pd.DataFrame(comparison_rows)
    comp_df.to_csv(output_dir / "model_comparison.csv", index=False)

    # Honest RF comparison note on unseen scenes test split.
    test_scen = detailed["scenarios"].get("test_unseen_scenes", {})
    rf_mae = test_scen.get("random_forest", {}).get("mae")
    mean_mae = test_scen.get("baseline_global_mean", {}).get("mae")
    bench_mae = test_scen.get("baseline_benchmark_only", {}).get("mae")
    if rf_mae is not None and mean_mae is not None and bench_mae is not None:
        if rf_mae < min(mean_mae, bench_mae):
            detailed["rf_vs_baselines_note"] = (
                f"Random Forest MAE ({rf_mae:.4f}s) beat both global mean ({mean_mae:.4f}s) "
                f"and benchmark heuristic ({bench_mae:.4f}s) on unseen test scenes."
            )
        else:
            detailed["rf_vs_baselines_note"] = (
                f"HONEST REPORT: Random Forest MAE ({rf_mae:.4f}s) did NOT beat all baselines "
                f"(global mean={mean_mae:.4f}s, benchmark heuristic={bench_mae:.4f}s) on unseen test scenes."
            )

    # Plot 1: Bar chart comparison on test_unseen_scenes
    if not comp_df.empty:
        test_comp = comp_df[comp_df["scenario"] == "test_unseen_scenes"]
        if not test_comp.empty:
            fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
            axes[0].bar(test_comp["model"], test_comp["mae"], color="#EA580C")
            axes[0].set_title("Unseen Scenes Test MAE (s)")
            axes[0].tick_params(axis="x", rotation=30)
            axes[1].bar(test_comp["model"], test_comp["rmse"], color="#0F172A")
            axes[1].set_title("Unseen Scenes Test RMSE (s)")
            axes[1].tick_params(axis="x", rotation=30)
            fig.tight_layout()
            fig.savefig(output_dir / "model_comparison_mae_rmse.png", dpi=140)
            plt.close(fig)

    # Plot 2 & 3: Actual vs predicted + residuals for selected model on test_unseen_scenes
    if best_bundle is not None and not unseen_scene_df.empty:
        feats = best_bundle["feature_names"]
        y_t = unseen_scene_df[TARGET_COLUMN].astype(float).to_numpy()
        y_p = np.clip(best_bundle["model"].predict(unseen_scene_df[feats].fillna(0.0)), 0.001, None)

        fig, ax = plt.subplots(figsize=(6, 5.5))
        ax.scatter(y_t, y_p, alpha=0.7, color="#EA580C", edgecolors="none")
        lim = max(float(y_t.max()), float(y_p.max()))
        ax.plot([0, lim], [0, lim], "--", color="#334155")
        ax.set_xlabel("Actual render time (s)")
        ax.set_ylabel("Predicted render time (s)")
        ax.set_title(f"Actual vs Predicted ({selected_name})")
        fig.tight_layout()
        fig.savefig(output_dir / "actual_vs_predicted.png", dpi=140)
        plt.close(fig)

        residuals = y_t - y_p
        fig, ax = plt.subplots(figsize=(7, 4.5))
        ax.scatter(y_p, residuals, alpha=0.7, color="#0F172A", edgecolors="none")
        ax.axhline(0.0, linestyle="--", color="#EA580C")
        ax.set_xlabel("Predicted render time (s)")
        ax.set_ylabel("Residual (actual - predicted, s)")
        ax.set_title(f"Residuals ({selected_name})")
        fig.tight_layout()
        fig.savefig(output_dir / "residuals.png", dpi=140)
        plt.close(fig)

    # Plot 4: Random Forest feature importance
    if "random_forest" in loaded_models:
        imps = _extract_rf_importances(loaded_models["random_forest"])
        if imps:
            detailed["rf_feature_importance"] = imps
            top = imps[:15]
            labels = [k for k, _ in reversed(top)]
            vals = [v for _, v in reversed(top)]
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.barh(labels, vals, color="#EA580C")
            ax.set_title("Random Forest Feature Importance (Top 15)")
            ax.set_xlabel("Importance")
            fig.tight_layout()
            fig.savefig(output_dir / "rf_feature_importance.png", dpi=140)
            plt.close(fig)

    (output_dir / "evaluation_report.json").write_text(json.dumps(detailed, indent=2), encoding="utf-8")
    return detailed


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Phase 7 models across unseen scenes & hardware.")
    parser.add_argument("--dataset-csv", type=Path, default=Path("datasets/render_performance.csv"))
    parser.add_argument("--grouped-split", type=Path, default=Path("datasets/splits/grouped_scene_split.json"))
    parser.add_argument("--unseen-hw-split", type=Path, default=Path("datasets/splits/unseen_hardware_split.json"))
    parser.add_argument("--models-dir", type=Path, default=Path("machine_learning/saved_models"))
    parser.add_argument("--output-dir", type=Path, default=Path("docs/ml"))
    parser.add_argument("--mape-epsilon", type=float, default=0.1)
    args = parser.parse_args()

    report = evaluate_models(
        dataset_csv=args.dataset_csv,
        grouped_split_json=args.grouped_split,
        unseen_hw_json=args.unseen_hw_split,
        models_dir=args.models_dir,
        output_dir=args.output_dir,
        mape_epsilon=args.mape_epsilon,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
