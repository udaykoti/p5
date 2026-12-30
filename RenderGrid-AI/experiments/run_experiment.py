"""Benchmark runner comparing static, round_robin, resource_aware, and ml_ect schedulers.

Cleans previous rendered frames per run so comparisons use identical render settings,
repeats each scheduler mode N times (default 3), exports results to CSV, reports
mean/std per mode, and runs a paired t-test between ml_ect and round_robin.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import shutil
import statistics
import time
from typing import Any

import requests

DEFAULT_MODES = ("static", "round_robin", "resource_aware", "ml_ect")


def _cleanup_job_frames(frames_dir: Path, job_id: int) -> None:
    target = (frames_dir.resolve() / str(job_id)).resolve()
    if not target.is_relative_to(frames_dir.resolve()):
        raise RuntimeError(f"Refusing to remove directory outside frames root: {target}")
    if target.exists():
        shutil.rmtree(target)


def _login(session: requests.Session, base_url: str, email: str, password: str) -> None:
    resp = session.post(f"{base_url}/auth/login", json={"email": email, "password": password}, timeout=30)
    resp.raise_for_status()
    token = resp.json()["access_token"]
    session.headers.update({"Authorization": f"Bearer {token}"})


def _fetch_ml_accuracy(session: requests.Session, base_url: str) -> tuple[float | None, float | None]:
    try:
        resp = session.get(f"{base_url}/ml/accuracy", timeout=15)
        if resp.status_code != 200:
            return None, None
        data = resp.json()
        return data.get("mae_seconds"), data.get("mape_percent")
    except Exception:
        return None, None


def _summarize_and_compare(rows: list[dict[str, Any]]) -> None:
    by_mode: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("makespan_seconds") is None:
            continue
        by_mode.setdefault(str(row["scheduler_mode"]), []).append(row)

    print("\n=== Experiment Summary (makespan_seconds) ===")
    for mode, mode_rows in by_mode.items():
        makespans = [float(r["makespan_seconds"]) for r in mode_rows]
        mean_ms = statistics.mean(makespans)
        std_ms = statistics.stdev(makespans) if len(makespans) >= 2 else 0.0
        speedups = [float(r["speedup"]) for r in mode_rows if r.get("speedup") is not None]
        mean_su = statistics.mean(speedups) if speedups else None
        su_str = f", speedup={mean_su:.3f}x" if mean_su is not None else ""
        print(f"  {mode:16s} n={len(makespans)} mean={mean_ms:.3f}s std={std_ms:.3f}s{su_str}")

    ml_rows = sorted(by_mode.get("ml_ect", []), key=lambda r: int(r["repeat_index"]))
    rr_rows = sorted(by_mode.get("round_robin", []), key=lambda r: int(r["repeat_index"]))
    rr_by_rep = {int(r["repeat_index"]): float(r["makespan_seconds"]) for r in rr_rows}
    pairs = [
        (float(r["makespan_seconds"]), rr_by_rep[int(r["repeat_index"])])
        for r in ml_rows
        if int(r["repeat_index"]) in rr_by_rep
    ]
    if len(pairs) < 2:
        print(
            "\nPaired t-test (ml_ect vs round_robin): skipped "
            f"(need >=2 paired repeats, found {len(pairs)})."
        )
        return

    ml_vals = [p[0] for p in pairs]
    rr_vals = [p[1] for p in pairs]
    if all(abs(a - b) < 1e-12 for a, b in pairs):
        print("\nPaired t-test (ml_ect vs round_robin): no difference across repeats (t=0.0, p=1.0).")
        return

    try:
        from scipy import stats

        t_stat, p_val = stats.ttest_rel(ml_vals, rr_vals)
        if math.isnan(float(t_stat)) or math.isnan(float(p_val)):
            print("\nPaired t-test (ml_ect vs round_robin): insufficient variance to compute p-value.")
            return
        mean_diff = statistics.mean(a - b for a, b in pairs)
        if float(p_val) < 0.05 and mean_diff < 0:
            verdict = "ml_ect significantly faster than round_robin (p < 0.05)."
        elif float(p_val) < 0.05 and mean_diff > 0:
            verdict = "ml_ect significantly slower than round_robin (p < 0.05)."
        else:
            verdict = "no statistically significant difference (p >= 0.05)."
        print(
            f"\nPaired t-test (ml_ect vs round_robin, n={len(pairs)}): "
            f"mean_diff={mean_diff:+.3f}s t={float(t_stat):.4f} p={float(p_val):.4f} -> {verdict}"
        )
    except ImportError:
        print("\nPaired t-test skipped: install scipy to compute ttest_rel.")


def run_benchmark(
    master_url: str,
    email: str,
    password: str,
    project_id: int,
    frame_start: int,
    frame_end: int,
    fps: int,
    engine: str,
    device: str,
    samples: int,
    resolution_x: int,
    resolution_y: int,
    repeats: int,
    modes: list[str],
    output_csv: Path,
    frames_dir: Path,
    poll_seconds: float = 2.0,
    max_wait_seconds: int = 1800,
    unseen_scene_id: str = "",
) -> Path:
    base_url = master_url.rstrip("/")
    session = requests.Session()
    _login(session, base_url, email, password)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "timestamp",
        "scheduler_mode",
        "unseen_scene_id",
        "repeat_index",
        "job_id",
        "status",
        "frame_count",
        "worker_count",
        "makespan_seconds",
        "serial_sum_duration_seconds",
        "speedup",
        "parallel_efficiency",
        "ml_mae_seconds",
        "ml_mape_percent",
        "tasks_per_worker_json",
        "utilization_per_worker_json",
        "idle_seconds_per_worker_json",
        "avg_task_duration_seconds",
    ]

    recorded_rows: list[dict[str, Any]] = []
    write_header = not output_csv.exists() or output_csv.stat().st_size == 0
    with output_csv.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for mode in modes:
            for repeat_idx in range(1, repeats + 1):
                print(
                    f"[experiment] mode={mode} repeat={repeat_idx}/{repeats}"
                    + (f" unseen_scene={unseen_scene_id}" if unseen_scene_id else "")
                )
                job_resp = session.post(
                    f"{base_url}/jobs",
                    json={
                        "project_id": project_id,
                        "frame_start": frame_start,
                        "frame_end": frame_end,
                        "fps": fps,
                        "engine": engine,
                        "device": device,
                        "samples": samples,
                        "resolution_x": resolution_x,
                        "resolution_y": resolution_y,
                        "scheduler_mode": mode,
                    },
                    timeout=30,
                )
                job_resp.raise_for_status()
                job_id = int(job_resp.json()["job_id"])

                # Remove any stale frame output directory for clean comparability.
                _cleanup_job_frames(frames_dir, job_id)

                start_resp = session.post(
                    f"{base_url}/jobs/{job_id}/start",
                    params={"scheduler_mode": mode},
                    timeout=30,
                )
                start_resp.raise_for_status()

                deadline = time.monotonic() + max_wait_seconds
                final_status = "timeout"
                while time.monotonic() < deadline:
                    poll = session.get(f"{base_url}/jobs/{job_id}", timeout=30)
                    poll.raise_for_status()
                    status = str(poll.json()["status"])
                    if status in {"render_complete", "completed", "failed", "cancelled"}:
                        final_status = status
                        break
                    time.sleep(poll_seconds)

                metrics_resp = session.get(f"{base_url}/jobs/{job_id}/metrics", timeout=30)
                metrics_resp.raise_for_status()
                metrics: dict[str, Any] = metrics_resp.json()

                workers_list = metrics.get("workers", [])
                worker_count = len(workers_list)
                tasks_per_worker = {
                    str(w["worker_id"]): w["tasks_completed"] for w in workers_list
                }
                util_per_worker = {
                    str(w["worker_id"]): w["utilization"] for w in workers_list
                }
                idle_per_worker = {
                    str(w["worker_id"]): w["idle_time_seconds"] for w in workers_list
                }
                durations = [
                    float(t["duration_seconds"])
                    for t in metrics.get("tasks", [])
                    if t.get("duration_seconds") is not None
                ]
                avg_dur = round(sum(durations) / len(durations), 4) if durations else None
                serial_sum = round(sum(durations), 4) if durations else None
                makespan = metrics.get("makespan_seconds")
                speedup = None
                efficiency = None
                if serial_sum is not None and makespan is not None and float(makespan) > 0:
                    speedup = round(serial_sum / float(makespan), 4)
                    if worker_count > 0:
                        efficiency = round(speedup / worker_count, 4)

                ml_mae, ml_mape = _fetch_ml_accuracy(session, base_url) if mode == "ml_ect" else (None, None)

                row_data = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "scheduler_mode": mode,
                    "unseen_scene_id": unseen_scene_id,
                    "repeat_index": repeat_idx,
                    "job_id": job_id,
                    "status": final_status,
                    "frame_count": metrics.get("tasks_total"),
                    "worker_count": worker_count,
                    "makespan_seconds": makespan,
                    "serial_sum_duration_seconds": serial_sum,
                    "speedup": speedup,
                    "parallel_efficiency": efficiency,
                    "ml_mae_seconds": ml_mae,
                    "ml_mape_percent": ml_mape,
                    "tasks_per_worker_json": json.dumps(tasks_per_worker),
                    "utilization_per_worker_json": json.dumps(util_per_worker),
                    "idle_seconds_per_worker_json": json.dumps(idle_per_worker),
                    "avg_task_duration_seconds": avg_dur,
                }
                writer.writerow(row_data)
                recorded_rows.append(row_data)
                handle.flush()

                # Clean up frames after recording metrics so storage stays clean across repeats.
                _cleanup_job_frames(frames_dir, job_id)
                print(
                    f"[experiment] done job={job_id} status={final_status} "
                    f"makespan={makespan}s speedup={speedup} eff={efficiency}"
                )

    _summarize_and_compare(recorded_rows)
    return output_csv


def main() -> int:
    parser = argparse.ArgumentParser(description="Run RenderGrid AI scheduler comparison experiments.")
    parser.add_argument("--master-url", required=True, help="Master API base URL, e.g. http://127.0.0.1:8000")
    parser.add_argument("--email", required=True, help="User email for JWT login")
    parser.add_argument("--password", required=True, help="User password for JWT login")
    parser.add_argument("--project-id", type=int, required=True, help="Uploaded project ID to benchmark")
    parser.add_argument("--frame-start", type=int, default=1)
    parser.add_argument("--frame-end", type=int, default=30)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--engine", default="CYCLES")
    parser.add_argument("--device", default="CPU")
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--resolution-x", type=int, default=640)
    parser.add_argument("--resolution-y", type=int, default=360)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--modes", nargs="+", default=list(DEFAULT_MODES))
    parser.add_argument(
        "--unseen-scene-id",
        default="",
        help="Optional label marking an unseen test scene excluded from model training.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("experiments/results/scheduler_comparison.csv"),
    )
    parser.add_argument("--frames-dir", type=Path, default=Path("storage/frames"))
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--max-wait-seconds", type=int, default=1800)
    args = parser.parse_args()

    out_path = run_benchmark(
        master_url=args.master_url,
        email=args.email,
        password=args.password,
        project_id=args.project_id,
        frame_start=args.frame_start,
        frame_end=args.frame_end,
        fps=args.fps,
        engine=args.engine,
        device=args.device,
        samples=args.samples,
        resolution_x=args.resolution_x,
        resolution_y=args.resolution_y,
        repeats=args.repeats,
        modes=args.modes,
        output_csv=args.output_csv,
        frames_dir=args.frames_dir,
        poll_seconds=args.poll_seconds,
        max_wait_seconds=args.max_wait_seconds,
        unseen_scene_id=args.unseen_scene_id,
    )
    print(f"Saved experiment results to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
