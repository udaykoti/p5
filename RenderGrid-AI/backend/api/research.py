"""Authenticated routes for real dataset and experiment result inspection."""

from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.api.deps import get_current_user
from backend.config import PROJECT_ROOT
from backend.models.tables import User
from backend.services.errors import NotFoundError, ValidationAppError

router = APIRouter(prefix="/research", tags=["Research"])

DATASET_DIR = (PROJECT_ROOT / "machine_learning" / "datasets").resolve()
DATASET_FILENAME = "render_performance.csv"
EXPERIMENTS_DIRS = (
    (PROJECT_ROOT / "experiments" / "results").resolve(),
    (PROJECT_ROOT / "experiments").resolve(),
)

STANDARD_EXPERIMENT_FILES = (
    "single_pc_results.csv",
    "static_scheduler_results.csv",
    "round_robin_results.csv",
    "resource_aware_results.csv",
    "ml_scheduler_results.csv",
    "failure_recovery_results.csv",
    "scalability_results.csv",
    "unseen_scene_results.csv",
    "energy_cost_results.csv",
    "ml_evaluation_results.csv",
)

ALLOWED_EXTENSIONS = {".csv", ".json"}


class DatasetSummaryResponse(BaseModel):
    available: bool
    filename: str = DATASET_FILENAME
    reason: str | None = None
    row_count: int = 0
    duplicate_rows: int = 0
    columns: list[str] = Field(default_factory=list)
    scene_counts: dict[str, int] = Field(default_factory=dict)
    missing_value_counts: dict[str, int] = Field(default_factory=dict)
    sample_rows: list[dict[str, str]] = Field(default_factory=list)


class ExperimentFileSummary(BaseModel):
    filename: str
    available: bool
    format: str
    size_bytes: int | None = None
    row_count: int | None = None
    columns: list[str] = Field(default_factory=list)


class ExperimentsListResponse(BaseModel):
    items: list[ExperimentFileSummary]
    available_count: int


def _locate_experiment_file(filename: str) -> Path | None:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise ValidationAppError("Invalid experiment filename.", code="invalid_filename")
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValidationAppError("Only .csv and .json experiment files are allowed.", code="invalid_extension")

    for base in EXPERIMENTS_DIRS:
        candidate = (base / filename).resolve()
        if candidate.is_relative_to(base) and candidate.exists() and candidate.is_file():
            return candidate
    return None


@router.get("/dataset", response_model=DatasetSummaryResponse, summary="Inspect real render_performance.csv")
def get_dataset_summary(
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
) -> DatasetSummaryResponse:
    target = (DATASET_DIR / DATASET_FILENAME).resolve()
    if not target.is_relative_to(DATASET_DIR) or not target.exists() or not target.is_file():
        return DatasetSummaryResponse(
            available=False,
            reason="render_performance.csv has not been generated yet. Run machine_learning/collect_data.py locally.",
        )

    columns: list[str] = []
    sample_rows: list[dict[str, str]] = []
    scene_counter: Counter[str] = Counter()
    missing_counter: Counter[str] = Counter()
    seen_hashes: set[tuple[str, ...]] = set()
    duplicate_rows = 0
    row_count = 0

    with target.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        columns = list(reader.fieldnames or [])
        for row in reader:
            row_count += 1
            key = tuple(str(row.get(col, "")).strip() for col in columns)
            if key in seen_hashes:
                duplicate_rows += 1
            else:
                seen_hashes.add(key)

            for col in columns:
                val = str(row.get(col, "")).strip()
                if val == "" or val.lower() in {"nan", "null", "none"}:
                    missing_counter[col] += 1

            scene_id = str(row.get("scene_id") or row.get("scene") or "").strip()
            if scene_id:
                scene_counter[scene_id] += 1

            if len(sample_rows) < limit:
                sample_rows.append({col: str(row.get(col, "")).strip() for col in columns})

    return DatasetSummaryResponse(
        available=True,
        row_count=row_count,
        duplicate_rows=duplicate_rows,
        columns=columns,
        scene_counts=dict(scene_counter),
        missing_value_counts={k: v for k, v in missing_counter.items() if v > 0},
        sample_rows=sample_rows,
    )


@router.get("/dataset/download", summary="Download render_performance.csv when available")
def download_dataset(_: User = Depends(get_current_user)) -> FileResponse:
    target = (DATASET_DIR / DATASET_FILENAME).resolve()
    if not target.is_relative_to(DATASET_DIR) or not target.exists() or not target.is_file():
        raise NotFoundError("render_performance.csv is not available on this master.", code="dataset_not_found")
    return FileResponse(path=str(target), media_type="text/csv", filename=DATASET_FILENAME)


@router.get("/experiments", response_model=ExperimentsListResponse, summary="List measured experiment CSV/JSON files")
def list_experiments(_: User = Depends(get_current_user)) -> ExperimentsListResponse:
    seen_names: set[str] = set()
    names = list(STANDARD_EXPERIMENT_FILES)

    for base in EXPERIMENTS_DIRS:
        if base.exists() and base.is_dir():
            for entry in sorted(base.iterdir()):
                if entry.is_file() and entry.suffix.lower() in ALLOWED_EXTENSIONS:
                    if entry.name not in names:
                        names.append(entry.name)

    items: list[ExperimentFileSummary] = []
    available_count = 0
    for name in names:
        if name in seen_names:
            continue
        seen_names.add(name)
        located = _locate_experiment_file(name)
        if located is None:
            items.append(
                ExperimentFileSummary(
                    filename=name,
                    available=False,
                    format=Path(name).suffix.lower().lstrip("."),
                )
            )
            continue

        available_count += 1
        suffix = located.suffix.lower().lstrip(".")
        size = located.stat().st_size
        row_count: int | None = None
        columns: list[str] = []
        if suffix == "csv":
            with located.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh)
                columns = list(reader.fieldnames or [])
                row_count = sum(1 for _ in reader)
        items.append(
            ExperimentFileSummary(
                filename=name,
                available=True,
                format=suffix,
                size_bytes=size,
                row_count=row_count,
                columns=columns,
            )
        )

    return ExperimentsListResponse(items=items, available_count=available_count)


@router.get("/experiments/{filename}", summary="Return structured content of a real experiment artifact")
def get_experiment_artifact(
    filename: str,
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    located = _locate_experiment_file(filename)
    if located is None:
        return {
            "available": False,
            "filename": filename,
            "reason": f"Experiment file '{filename}' has not been generated yet.",
            "rows": [],
        }

    if located.suffix.lower() == ".json":
        with located.open("r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        return {"available": True, "filename": filename, "format": "json", "data": data}

    with located.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        columns = list(reader.fieldnames or [])
        rows = []
        for idx, row in enumerate(reader):
            if idx >= limit:
                break
            rows.append({c: str(row.get(c, "")).strip() for c in columns})
    return {
        "available": True,
        "filename": filename,
        "format": "csv",
        "columns": columns,
        "rows": rows,
    }
