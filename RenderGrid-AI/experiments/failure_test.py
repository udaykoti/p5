"""Failure-injection experiment runner for RenderGrid AI (Phase 8).

Starts a render job, injects a worker failure mid-job (killing a worker process
or pausing for manual network cable/Wi-Fi unplug), waits for job completion, and
records detection time, recovery latency, reassigned task count, makespan vs a
no-failure baseline, and frames rendered more than once into CSV.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import time
from typing import Any

import requests
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.models.tables import RenderTask, TaskAttempt, Worker


def _login(session: requests.Session, base_url: str, email: str, password: str) -> None:
    resp = session.post(f"{base_url}/auth/login", json={"email": email, "password": password}, timeout=30)
    resp.raise_for_status()
    token = resp.json()["access_token"]
    session.headers.update({"Authorization": f"Bearer {token}"})


def _collect_db_recovery_stats(database_url: str, job_id: int) -> dict[str, Any]:
    engine = create_engine(database_url, future=True)
    Session = sessionmaker(bind=engine, future=True)
    try:
        with Session() as db:
            tasks = list(db.scalars(select(RenderTask).where(RenderTask.job_id == job_id)).all())
            task_ids = [t.task_id for t in tasks]
            latencies = [
                float(t.recovery_latency_seconds)
                for t in tasks
                if t.recovery_latency_seconds is not None
            ]
            reassigned_tasks = [t.task_id for t in tasks if int(t.retry_count or 0) > 0]
            detected_times = [t.detected_at.isoformat() for t in tasks if t.detected_at is not None]

            dup_rows = db.execute(
                select(RenderTask.frame_number, func.count(TaskAttempt.attempt_id))
                .join(TaskAttempt, TaskAttempt.task_id == RenderTask.task_id)
                .where(RenderTask.task_id.in_(task_ids))
                .group_by(RenderTask.frame_number)
                .having(func.count(TaskAttempt.attempt_id) > 1)
            ).all() if task_ids else []
            frames_rendered_twice = sorted(int(row[0]) for row in dup_rows)

            offline_workers = list(
                db.scalars(select(Worker).where(Worker.status == "offline")).all()
            )
            return {
                "reassigned_count": len(reassigned_tasks),
                "avg_recovery_latency_s": round(sum(latencies) / len(latencies), 4) if latencies else None,
                "max_recovery_latency_s": round(max(latencies), 4) if latencies else None,
                "first_detected_at": min(detected_times) if detected_times else "",
                "frames_rendered_twice": frames_rendered_twice,
                "offline_worker_count": len(offline_workers),
            }
    finally:
        engine.dispose()


def _inject_failure(mode: str, worker_pid: int | None) -> float:
    inject_ts = time.monotonic()
    if mode == "kill":
        if worker_pid is None or worker_pid <= 0:
            raise ValueError("--worker-pid is required when --mode kill is used.")
        print(f"[failure_test] Killing worker PID={worker_pid} (SIGKILL/SIGTERM)...")
        sig = getattr(signal, "SIGKILL", signal.SIGTERM)
        os.kill(worker_pid, sig)
    elif mode == "unplug":
        print("[failure_test] ACTION REQUIRED: Unplug the target worker's LAN cable / disable Wi-Fi NOW.")
        input("[failure_test] Press Enter once disconnected to continue monitoring... ")
    else:
        raise ValueError(f"Unsupported failure mode '{mode}'. Expected 'kill' or 'unplug'.")
    return inject_ts


def run_failure_experiments(
    master_url: str,
    database_url: str,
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
    scheduler_mode: str,
    mode: str,
    worker_pid: int | None,
    inject_after_seconds: float,
    baseline_makespan_seconds: float | None,
    repeats: int,
    output_csv: Path,
    poll_seconds: float = 2.0,
    max_wait_seconds: int = 1800,
) -> Path:
    base_url = master_url.rstrip("/")
    session = requests.Session()
    _login(session, base_url, email, password)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "timestamp",
        "repeat_index",
        "failure_mode",
        "job_id",
        "scheduler_mode",
        "job_completed",
        "final_status",
        "detection_time_seconds",
        "first_detected_at",
        "avg_recovery_latency_seconds",
        "max_recovery_latency_seconds",
        "tasks_reassigned",
        "frames_rendered_twice_json",
        "makespan_seconds",
        "baseline_makespan_seconds",
        "makespan_overhead_seconds",
    ]
    write_header = not output_csv.exists() or output_csv.stat().st_size == 0

    with output_csv.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for repeat_idx in range(1, repeats + 1):
            print(f"\n[failure_test] repeat={repeat_idx}/{repeats} mode={mode}")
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
                    "scheduler_mode": scheduler_mode,
                },
                timeout=30,
            )
            job_resp.raise_for_status()
            job_id = int(job_resp.json()["job_id"])

            start_resp = session.post(
                f"{base_url}/jobs/{job_id}/start",
                params={"scheduler_mode": scheduler_mode},
                timeout=30,
            )
            start_resp.raise_for_status()

            start_mono = time.monotonic()
            injected = False
            inject_wall_utc: datetime | None = None
            final_status = "timeout"

            while (time.monotonic() - start_mono) < max_wait_seconds:
                if not injected and (time.monotonic() - start_mono) >= inject_after_seconds:
                    current_pid = worker_pid
                    if mode == "kill" and repeat_idx > 1:
                        raw = input(
                            "[failure_test] Restart the killed worker and enter its new PID (or blank to skip kill): "
                        ).strip()
                        current_pid = int(raw) if raw else None
                    if current_pid is not None or mode == "unplug":
                        _inject_failure(mode, current_pid)
                        inject_wall_utc = datetime.now(timezone.utc)
                    injected = True

                poll = session.get(f"{base_url}/jobs/{job_id}", timeout=30)
                poll.raise_for_status()
                status = str(poll.json()["status"])
                if status in {"render_complete", "completed", "failed", "cancelled"}:
                    final_status = status
                    break
                time.sleep(poll_seconds)

            metrics_resp = session.get(f"{base_url}/jobs/{job_id}/metrics", timeout=30)
            metrics_resp.raise_for_status()
            makespan = metrics_resp.json().get("makespan_seconds")

            db_stats = _collect_db_recovery_stats(database_url, job_id)
            detection_time_s: float | None = None
            if inject_wall_utc is not None and db_stats["first_detected_at"]:
                detected_dt = datetime.fromisoformat(db_stats["first_detected_at"])
                detection_time_s = round(max(0.0, (detected_dt - inject_wall_utc).total_seconds()), 4)

            overhead_s = None
            if makespan is not None and baseline_makespan_seconds is not None:
                overhead_s = round(float(makespan) - float(baseline_makespan_seconds), 4)

            row = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "repeat_index": repeat_idx,
                "failure_mode": mode,
                "job_id": job_id,
                "scheduler_mode": scheduler_mode,
                "job_completed": final_status in {"render_complete", "completed"},
                "final_status": final_status,
                "detection_time_seconds": detection_time_s,
                "first_detected_at": db_stats["first_detected_at"],
                "avg_recovery_latency_seconds": db_stats["avg_recovery_latency_s"],
                "max_recovery_latency_seconds": db_stats["max_recovery_latency_s"],
                "tasks_reassigned": db_stats["reassigned_count"],
                "frames_rendered_twice_json": json.dumps(db_stats["frames_rendered_twice"]),
                "makespan_seconds": makespan,
                "baseline_makespan_seconds": baseline_makespan_seconds,
                "makespan_overhead_seconds": overhead_s,
            }
            writer.writerow(row)
            handle.flush()
            print(
                f"[failure_test] done job={job_id} status={final_status} "
                f"detection={detection_time_s}s recovery_avg={db_stats['avg_recovery_latency_s']}s "
                f"reassigned={db_stats['reassigned_count']} twice={db_stats['frames_rendered_twice']}"
            )

    return output_csv


def main() -> int:
    parser = argparse.ArgumentParser(description="Run RenderGrid AI worker failure-injection experiments.")
    parser.add_argument("--master-url", required=True)
    parser.add_argument("--database-url", default="sqlite:///./storage/rendergrid.db")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--frame-start", type=int, default=1)
    parser.add_argument("--frame-end", type=int, default=30)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--engine", default="CYCLES")
    parser.add_argument("--device", default="CPU")
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--resolution-x", type=int, default=640)
    parser.add_argument("--resolution-y", type=int, default=360)
    parser.add_argument("--scheduler-mode", default="ml_ect")
    parser.add_argument("--mode", choices=["kill", "unplug"], default="kill")
    parser.add_argument("--worker-pid", type=int, default=None)
    parser.add_argument("--inject-after-seconds", type=float, default=10.0)
    parser.add_argument("--baseline-makespan-seconds", type=float, default=None)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output-csv", type=Path, default=Path("experiments/results/failure_recovery.csv"))
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--max-wait-seconds", type=int, default=1800)
    args = parser.parse_args()

    out = run_failure_experiments(
        master_url=args.master_url,
        database_url=args.database_url,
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
        scheduler_mode=args.scheduler_mode,
        mode=args.mode,
        worker_pid=args.worker_pid,
        inject_after_seconds=args.inject_after_seconds,
        baseline_makespan_seconds=args.baseline_makespan_seconds,
        repeats=args.repeats,
        output_csv=args.output_csv,
        poll_seconds=args.poll_seconds,
        max_wait_seconds=args.max_wait_seconds,
    )
    print(f"Saved failure experiment results to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
