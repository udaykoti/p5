"""Thread-safe ML render-time prediction service with safe missing-model fallback (Phase 7)."""

from __future__ import annotations

import logging
from pathlib import Path
import pickle
import threading
from typing import Any

import joblib
import pandas as pd

logger = logging.getLogger("rendergrid.ml_predict")


class RenderTimePredictor:
    """Loads the saved joblib model bundle once and predicts render time safely."""

    def __init__(
        self,
        model_path: str | Path,
        encoder_path: str | Path | None = None,
        min_prediction_seconds: float = 0.05,
    ) -> None:
        self.model_path = Path(model_path)
        self.encoder_path = Path(encoder_path) if encoder_path else (
            self.model_path.parent / "categorical_encoder.pkl"
        )
        self.min_prediction_seconds = max(0.001, float(min_prediction_seconds))
        self.model: Any = None
        self.feature_names: list[str] = []
        self.medians: dict[str, float] = {}
        self.model_version: str = "unavailable"
        self.encoder: Any = None
        self._lock = threading.Lock()
        self.load()

    @property
    def is_available(self) -> bool:
        return self.model is not None and len(self.feature_names) > 0

    def load(self) -> bool:
        with self._lock:
            self.model = None
            self.feature_names = []
            self.medians = {}
            self.model_version = "unavailable"
            self.encoder = None

            if not self.model_path.exists():
                logger.warning(
                    "ML model file not found at '%s'. Falling back to Phase 5 resource_aware scheduler.",
                    self.model_path,
                )
                return False

            try:
                bundle = joblib.load(self.model_path)
                self.model = bundle["model"]
                self.feature_names = list(bundle["feature_names"])
                self.medians = {k: float(v) for k, v in (bundle.get("training_feature_medians") or {}).items()}
                self.model_version = str(bundle.get("model_version") or bundle.get("model_name") or "unknown")
            except Exception as exc:
                logger.warning("Failed to load ML model '%s': %s. Using fallback.", self.model_path, exc)
                self.model = None
                return False

            if self.encoder_path.exists():
                try:
                    with self.encoder_path.open("rb") as handle:
                        self.encoder = pickle.load(handle)
                except Exception as exc:
                    logger.warning("Failed to load categorical encoder '%s': %s.", self.encoder_path, exc)
                    self.encoder = None

            logger.info(
                "Loaded ML predictor model_version=%s (%d features).",
                self.model_version,
                len(self.feature_names),
            )
            return True

    def _encode_categoricals(self, merged: dict[str, Any]) -> None:
        engine = str(merged.get("render_engine") or merged.get("engine") or "CYCLES")
        device = str(merged.get("render_device") or merged.get("device") or "CPU")
        gpu_model = str(merged.get("gpu_model") or "NONE").strip() or "NONE"

        if self.encoder is not None:
            try:
                enc_df = pd.DataFrame(
                    [[engine, device, gpu_model]],
                    columns=["render_engine", "render_device", "gpu_model"],
                )
                encoded = self.encoder.transform(enc_df)[0]
                merged.setdefault("render_engine_encoded", int(encoded[0]))
                merged.setdefault("render_device_encoded", int(encoded[1]))
                merged.setdefault("gpu_model_encoded", int(encoded[2]))
                return
            except Exception as exc:
                logger.warning("Categorical encoding fallback triggered (%s); using -1.", exc)

        merged.setdefault("render_engine_encoded", -1)
        merged.setdefault("render_device_encoded", -1)
        merged.setdefault("gpu_model_encoded", -1)

    def build_feature_row(
        self,
        task_features: dict[str, Any],
        worker_features: dict[str, Any],
    ) -> pd.DataFrame:
        """Build a single-row DataFrame matching saved feature_names with safe fallbacks."""
        merged: dict[str, Any] = {}
        merged.update(task_features or {})
        merged.update(worker_features or {})

        res_w = float(merged.get("resolution_width") or merged.get("resolution_x") or 0.0)
        res_h = float(merged.get("resolution_height") or merged.get("resolution_y") or 0.0)
        samples = float(merged.get("samples") or 0.0)
        merged["resolution_width"] = res_w
        merged["resolution_height"] = res_h
        merged.setdefault("pixel_count", res_w * res_h)
        merged.setdefault("sample_pixel_work", res_w * res_h * samples)

        gpu_raw = merged.get("gpu_model")
        has_gpu = bool(gpu_raw and str(gpu_raw).strip() and str(gpu_raw).strip().upper() != "NONE")
        merged.setdefault("has_gpu", 1 if has_gpu else 0)
        merged["gpu_model"] = str(gpu_raw) if has_gpu else "NONE"
        if not has_gpu:
            merged.setdefault("gpu_benchmark", -1.0)
            merged.setdefault("gpu_vram_gb", 0.0)
            merged.setdefault("gpu_usage", 0.0)
        elif merged.get("gpu_vram_gb") is None and merged.get("gpu_vram_mb") is not None:
            merged["gpu_vram_gb"] = round(float(merged["gpu_vram_mb"]) / 1024.0, 2)

        self._encode_categoricals(merged)

        row_values: dict[str, float] = {}
        missing_used: list[str] = []
        for col in self.feature_names:
            val = merged.get(col)
            if val is None or (isinstance(val, str) and not val.strip()):
                fallback = self.medians.get(col, 0.0)
                row_values[col] = fallback
                missing_used.append(col)
            else:
                try:
                    row_values[col] = float(val)
                except (TypeError, ValueError):
                    row_values[col] = self.medians.get(col, 0.0)
                    missing_used.append(col)

        if missing_used:
            logger.debug("Missing/non-numeric features filled with medians/0: %s", missing_used)
        return pd.DataFrame([row_values], columns=self.feature_names)

    def predict(
        self,
        task_features: dict[str, Any],
        worker_features: dict[str, Any],
    ) -> float:
        """Return predicted render time in seconds clipped strictly above zero."""
        if not self.is_available:
            raise RuntimeError("ML model is not loaded; caller must fall back to resource_aware.")
        row_df = self.build_feature_row(task_features, worker_features)
        raw_pred = float(self.model.predict(row_df)[0])
        return round(max(self.min_prediction_seconds, raw_pred), 4)


_PREDICTOR_LOCK = threading.Lock()
_PREDICTOR_INSTANCE: RenderTimePredictor | None = None


def init_predictor(model_path: str | Path, min_prediction_seconds: float = 0.05) -> RenderTimePredictor:
    """Initialize (or reload) the process-wide predictor singleton once at master startup."""
    global _PREDICTOR_INSTANCE
    with _PREDICTOR_LOCK:
        _PREDICTOR_INSTANCE = RenderTimePredictor(
            model_path=model_path,
            min_prediction_seconds=min_prediction_seconds,
        )
        return _PREDICTOR_INSTANCE


def get_predictor() -> RenderTimePredictor | None:
    return _PREDICTOR_INSTANCE
