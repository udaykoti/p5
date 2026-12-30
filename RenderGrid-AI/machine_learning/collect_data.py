"""Resumable real-render dataset collector for RenderGrid AI (Phase 6).

Measures actual single-frame render time through the existing RenderGrid AI API
across real LAN workers, sampled frames, render settings, and repeats.
Never fabricates, interpolates, or augments target values.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import math
import multiprocessing
from pathlib import Path
import threading
import time
from typing import Any

import requests

RAW_COLUMNS = [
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


def _combo_key(row: dict[str, Any]) -> tuple[str, ...]:
    return (
        str(row["scene_id"]),
        str(row["frame_number"]),
        str(row["worker_id"]),
        str(row["render_engine"]),
        str(row["render_device"]),
        str(row["samples"]),
        str(row["resolution_width"]),
        str(row["resolution_height"]),
        str(row["repeat_index"]),
    )


def load_completed_keys(raw_csv: Path) -> set[tuple[str, ...]]:
    """Read already-recorded combinations so interrupted collection resumes cleanly."""
    if not raw_csv.exists() or raw_csv.stat().st_size == 0:
        return set()
    keys: set[tuple[str, ...]] = set()
    with raw_csv.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                keys.add(_combo_key(row))
            except KeyError:
                continue
    return keys


def estimate_collection_time_minutes(
    num_scenes: int,
    num_workers: int,
    frames_per_scene: int,
    configs_per_scene: int,
    repeats: int,
    warmup_renders: int,
    cooldown_seconds: float,
    avg_render_seconds: float,
) -> float:
    """Estimate total wall-clock collection time (minutes) before launching the full run."""
    total_renders = num_scenes * num_workers * frames_per_scene * configs_per_scene * (repeats + warmup_renders)
    total_seconds = total_renders * (max(0.1, avg_render_seconds) + max(0.0, cooldown_seconds))
    return round(total_seconds / 60.0, 2)


def _cpu_stress_worker(stop_event: threading.Event) -> None:
    x = 0.5
    while not stop_event.is_set():
        x = math.sin(x) * math.cos(x) + 1.0001


def _start_optional_load(enable: bool, threads: int = 1) -> tuple[threading.Event | None, list[threading.Thread]]:
    if not enable:
        return None, []
    stop_event = threading.Event()
    workers: list[threading.Thread] = []
    for i in range(max(1, min(threads, max(1, multiprocessing.cpu_count() - 1)))):
        t = threading.Thread(target=_cpu_stress_worker, args=(stop_event,), daemon=True, name=f"bg-load-{i}")
        t.start()
        workers.append(t)
    return stop_event, workers


def _append_row(raw_csv: Path, row: dict[str, Any]) -> None:
    raw_csv.parent.mkdir(parents=True, exist_ok=True)
    write_header = not raw_csv.exists() or raw_csv.stat().st_size == 0
    with raw_csv.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerow({col: row.get(col) for col in RAW_COLUMNS})
        handle.flush()


def collect_from_plan(
    plan_path: Path,
    master_url: str,
    email: str,
    password: str,
    raw_csv: Path,
    repeats: int = 3,
    warmup: int = 1,
    cooldown_seconds: float = 2.0,
    pilot: bool = False,
    background_load: bool = False,
    load_threads: int = 1,
) -> Path:
    """Execute a real data collection plan JSON against the live RenderGrid AI master API."""
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    scenes: list[dict[str, Any]] = plan["scenes"]
    configs: list[dict[str, Any]] = plan["configs"]
    if pilot:
        scenes = scenes[:2]
        configs = configs[:1]
        repeats = min(repeats, 1)

    base_url = master_url.rstrip("/")
    session = requests.Session()
    login = session.post(f"{base_url}/auth/login", json={"email": email, "password": password}, timeout=30)
    login.raise_for_status()
    session.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})

    workers_resp = session.get(f"{base_url}/workers", timeout=30)
    workers_resp.raise_for_status()
    workers = workers_resp.json()
    if not workers:
        raise RuntimeError("No registered workers found on master. Start workers before collection.")

    completed_keys = load_completed_keys(raw_csv)
    stop_evt, load_threads_list = _start_optional_load(background_load, load_threads)
    try:
        for scene in scenes:
            scene_id = str(scene["scene_id"])
            project_id = int(scene["project_id"])
            frames = list(scene["sampled_frames"])
            if pilot:
                frames = frames[:2]

            for cfg in configs:
                engine = str(cfg["engine"])
                device = str(cfg["device"])
                samples = int(cfg["samples"])
                res_x = int(cfg["resolution_width"])
                res_y = int(cfg["resolution_height"])

                for frame_num in frames:
                    for worker in workers:
                        wid = int(worker["worker_id"])
                        hw = worker.get("hardware") or {}
                        metric = worker.get("latest_metric") or {}

                        # Warm-up renders (discarded from raw dataset).
                        for _ in range(max(0, warmup)):
                            _render_single_via_api(
                                session, base_url, project_id, frame_num, engine, device, samples, res_x, res_y
                            )

                        for repeat_idx in range(1, repeats + 1):
                            candidate = {
                                "scene_id": scene_id,
                                "frame_number": frame_num,
                                "worker_id": wid,
                                "render_engine": engine,
                                "render_device": device,
                                "samples": samples,
                                "resolution_width": res_x,
                                "resolution_height": res_y,
                                "repeat_index": repeat_idx,
                            }
                            if _combo_key(candidate) in completed_keys:
                                continue

                            # Refresh worker telemetry right before render start.
                            m_resp = session.get(f"{base_url}/workers/{wid}/metrics", params={"limit": 1}, timeout=30)
                            if m_resp.status_code == 200 and m_resp.json().get("latest"):
                                metric = m_resp.json()["latest"]

                            result = _render_single_via_api(
                                session, base_url, project_id, frame_num, engine, device, samples, res_x, res_y
                            )
                            features = result.get("scene_features") or scene.get("scene_features") or {}
                            row = {
                                **candidate,
                                "cpu_cores": hw.get("cpu_cores"),
                                "cpu_benchmark": hw.get("cpu_benchmark"),
                                "gpu_benchmark": hw.get("gpu_benchmark"),
                                "gpu_model": hw.get("gpu_model"),
                                "gpu_vram_gb": (
                                    round(float(hw["gpu_vram_mb"]) / 1024.0, 2)
                                    if hw.get("gpu_vram_mb") is not None
                                    else None
                                ),
                                "total_ram_gb": hw.get("total_ram_gb"),
                                "cpu_usage": metric.get("cpu"),
                                "gpu_usage": metric.get("gpu"),
                                "available_ram_gb": metric.get("ram_available_gb"),
                                "object_count": features.get("object_count"),
                                "polygon_count": features.get("polygon_count"),
                                "texture_count": features.get("texture_count"),
                                "light_count": features.get("light_count"),
                                "material_count": features.get("material_count"),
                                "actual_render_time": result.get("duration_seconds"),
                                "transfer_time_d": result.get("transfer_time_d"),
                                "success": bool(result.get("success")),
                                "error_text": result.get("error_message") or "",
                                "blender_version": hw.get("blender_version"),
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            }
                            _append_row(raw_csv, row)
                            completed_keys.add(_combo_key(row))
                            if cooldown_seconds > 0:
                                time.sleep(cooldown_seconds)
    finally:
        if stop_evt is not None:
            stop_evt.set()
            for t in load_threads_list:
                t.join(timeout=2)

    return raw_csv


def _render_single_via_api(
    session: requests.Session,
    base_url: str,
    project_id: int,
    frame_number: int,
    engine: str,
    device: str,
    samples: int,
    res_x: int,
    res_y: int,
    poll_seconds: float = 1.5,
    timeout_seconds: int = 900,
) -> dict[str, Any]:
    job_resp = session.post(
        f"{base_url}/jobs",
        json={
            "project_id": project_id,
            "frame_start": frame_number,
            "frame_end": frame_number,
            "fps": 24,
            "engine": engine,
            "device": device,
            "samples": samples,
            "resolution_x": res_x,
            "resolution_y": res_y,
            "scheduler_mode": "round_robin",
        },
        timeout=30,
    )
    job_resp.raise_for_status()
    job_id = int(job_resp.json()["job_id"])
    scene_features = job_resp.json().get("scene_features") or {}

    t_start = time.monotonic()
    start_resp = session.post(f"{base_url}/jobs/{job_id}/start", timeout=30)
    start_resp.raise_for_status()

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        tasks_resp = session.get(f"{base_url}/jobs/{job_id}/tasks", timeout=30)
        tasks_resp.raise_for_status()
        tasks = tasks_resp.json()
        if tasks:
            task = tasks[0]
            if task["status"] in {"completed", "failed", "cancelled"}:
                wall_elapsed = round(time.monotonic() - t_start, 4)
                dur = task.get("duration_seconds")
                # Keep transfer/queue overhead D strictly separate from actual_render_time.
                overhead_d = round(max(0.0, wall_elapsed - float(dur)), 4) if dur is not None else None
                return {
                    "success": task["status"] == "completed",
                    "duration_seconds": dur,
                    "transfer_time_d": overhead_d,
                    "error_message": task.get("error_message"),
                    "scene_features": scene_features,
                }
        time.sleep(poll_seconds)

    return {
        "success": False,
        "duration_seconds": None,
        "transfer_time_d": None,
        "error_message": f"Timed out waiting for job {job_id} after {timeout_seconds}s.",
        "scene_features": scene_features,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect real frame render timings across LAN workers.")
    parser.add_argument("--plan", type=Path, required=True, help="JSON plan listing scenes, project_ids, frames, and configs.")
    parser.add_argument("--master-url", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--output-csv", type=Path, default=Path("datasets/render_performance_raw.csv"))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--cooldown-seconds", type=float, default=2.0)
    parser.add_argument("--pilot", action="store_true", help="Run a tiny subset to estimate full collection time.")
    parser.add_argument("--background-load", action="store_true", help="Add light CPU stress to vary cpu_usage.")
    parser.add_argument("--load-threads", type=int, default=1)
    args = parser.parse_args()

    out = collect_from_plan(
        plan_path=args.plan,
        master_url=args.master_url,
        email=args.email,
        password=args.password,
        raw_csv=args.output_csv,
        repeats=args.repeats,
        warmup=args.warmup,
        cooldown_seconds=args.cooldown_seconds,
        pilot=args.pilot,
        background_load=args.background_load,
        load_threads=args.load_threads,
    )
    print(f"Collection complete. Raw dataset saved to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
