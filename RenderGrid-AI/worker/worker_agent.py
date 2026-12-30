"""Standalone RenderGrid AI worker agent (HTTP pull model over LAN).

Communicates strictly with the FastAPI master via HTTP REST using X-Worker-Token.
Never accesses SQLite, Redis, or backend.* modules directly.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import sys
import threading
import time
import zipfile

from dotenv import load_dotenv
import requests

from worker.blender_executor import render_frame
from worker.resource_monitor import collect_hardware_info, collect_usage_metrics

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
CHUNK_SIZE = 1024 * 1024


class FatalMasterError(RuntimeError):
    """Raised on non-retryable auth or version mismatch responses from the master."""


@dataclass(frozen=True)
class WorkerConfig:
    master_url: str
    worker_token: str
    storage_dir: Path
    blender_path: str
    heartbeat_interval: int
    worker_concurrency: int
    request_timeout_seconds: int
    idle_poll_seconds: float
    render_timeout_seconds: int
    render_memory_limit_mb: int


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required worker setting '{name}' in worker .env file.")
    return value


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    parsed = int(raw)
    if parsed < minimum:
        raise RuntimeError(f"Worker setting '{name}' must be >= {minimum}, got {parsed}.")
    return parsed


def _env_float(name: str, default: float, minimum: float = 0.1) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    parsed = float(raw)
    if parsed < minimum:
        raise RuntimeError(f"Worker setting '{name}' must be >= {minimum}, got {parsed}.")
    return parsed


def load_worker_config(env_file: Path | None = None) -> WorkerConfig:
    """Load worker configuration from worker/.env (or explicit path)."""
    target = env_file or (Path(__file__).resolve().parent / ".env")
    if target.exists():
        load_dotenv(dotenv_path=target, override=False)

    master_url = _require_env("MASTER_URL").rstrip("/")
    worker_token = _require_env("WORKER_TOKEN")
    storage_dir = Path(_require_env("STORAGE_DIR")).resolve()
    blender_path = _require_env("BLENDER_PATH")

    return WorkerConfig(
        master_url=master_url,
        worker_token=worker_token,
        storage_dir=storage_dir,
        blender_path=blender_path,
        heartbeat_interval=_env_int("HEARTBEAT_INTERVAL", 5, minimum=1),
        worker_concurrency=_env_int("WORKER_CONCURRENCY", 1, minimum=1),
        request_timeout_seconds=_env_int("REQUEST_TIMEOUT_SECONDS", 30, minimum=5),
        idle_poll_seconds=_env_float("IDLE_POLL_SECONDS", 2.0, minimum=0.2),
        render_timeout_seconds=_env_int("RENDER_TIMEOUT_SECONDS", 600, minimum=10),
        render_memory_limit_mb=_env_int("RENDER_MEMORY_LIMIT_MB", 0, minimum=0),
    )


def configure_worker_logging(storage_dir: Path) -> logging.Logger:
    log_dir = storage_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "worker.log"

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root = logging.getLogger("rendergrid")
    root.setLevel(logging.INFO)
    if not root.handlers:
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(formatter)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(console)
        root.addHandler(file_handler)

    return logging.getLogger("rendergrid.worker_agent")


def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sanitize_name(filename: str) -> str:
    cleaned = SAFE_FILENAME_RE.sub("_", Path(filename).name).strip("._")
    return cleaned or "scene.blend"


def _safe_extract_zip(zip_path: Path, extract_dir: Path) -> None:
    """Extract ZIP entries safely while blocking path traversal and symlinks."""
    extract_root = extract_dir.resolve()
    extract_root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as archive:
        for info in archive.infolist():
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise RuntimeError(f"Blocked symlink entry inside assets archive: {info.filename}")
            target = (extract_root / info.filename).resolve()
            if not target.is_relative_to(extract_root):
                raise RuntimeError(f"Blocked path traversal entry in assets ZIP: {info.filename}")
        archive.extractall(extract_root)


class MasterClient:
    """Thin HTTP REST wrapper authenticated with X-Worker-Token."""

    def __init__(self, config: WorkerConfig) -> None:
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({"X-Worker-Token": config.worker_token})

    def _url(self, path: str) -> str:
        return f"{self.config.master_url}{path if path.startswith('/') else '/' + path}"

    def register(self, hardware: dict) -> int:
        response = self.session.post(
            self._url("/workers/register"),
            json=hardware,
            timeout=self.config.request_timeout_seconds,
        )
        if response.status_code in (401, 403, 409):
            raise FatalMasterError(
                f"Worker registration rejected ({response.status_code}): {response.text}"
            )
        response.raise_for_status()
        return int(response.json()["worker_id"])

    def heartbeat(self, worker_id: int, status: str, metrics: dict) -> dict:
        payload = {
            "worker_id": worker_id,
            "cpu": metrics["cpu"],
            "cpu_per_core": metrics.get("cpu_per_core"),
            "cpu_freq_mhz": metrics.get("cpu_freq_mhz"),
            "ram": metrics["ram"],
            "ram_total_gb": metrics.get("ram_total_gb"),
            "ram_available_gb": metrics.get("ram_available_gb"),
            "disk_free_gb": metrics.get("disk_free_gb"),
            "network_latency_ms": metrics.get("network_latency_ms"),
            "gpu": metrics.get("gpu"),
            "gpu_name": metrics.get("gpu_name"),
            "gpu_vram_used_mb": metrics.get("gpu_vram_used_mb"),
            "gpu_vram_total_mb": metrics.get("gpu_vram_total_mb"),
            "gpu_temp_c": metrics.get("gpu_temp_c"),
            "status": status,
        }
        response = self.session.post(
            self._url("/workers/heartbeat"),
            json=payload,
            timeout=self.config.request_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()

    def claim_task(self, worker_id: int) -> dict | None:
        response = self.session.post(
            self._url("/tasks/claim"),
            json={"worker_id": worker_id},
            timeout=self.config.request_timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("task")

    def download_file(
        self,
        download_url: str,
        destination: Path,
        expected_checksum: str | None,
        logger: logging.Logger,
    ) -> float:
        """Download a project file with SHA-256 verification and return duration D (seconds)."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_path = destination.with_suffix(destination.suffix + ".part")
        start = time.monotonic()
        with self.session.get(
            self._url(download_url),
            stream=True,
            timeout=max(self.config.request_timeout_seconds, 60),
        ) as response:
            response.raise_for_status()
            header_checksum = response.headers.get("X-File-Checksum-SHA256", "").strip()
            with temp_path.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                    if chunk:
                        handle.write(chunk)
        elapsed = round(time.monotonic() - start, 4)

        actual_checksum = compute_sha256(temp_path)
        reference = (expected_checksum or header_checksum).lower()
        if reference and actual_checksum.lower() != reference:
            temp_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"Checksum mismatch for {destination.name}: expected {reference}, got {actual_checksum}"
            )
        temp_path.replace(destination)
        logger.info("Downloaded %s in D=%.3fs (sha256=%s...)", destination.name, elapsed, actual_checksum[:12])
        return elapsed

    def complete_task(
        self,
        task_id: int,
        worker_id: int,
        attempt_id: int,
        duration_seconds: float,
        device_used: str,
        frame_path: Path,
    ) -> dict:
        with frame_path.open("rb") as handle:
            response = self.session.post(
                self._url(f"/tasks/{task_id}/complete"),
                data={
                    "worker_id": str(worker_id),
                    "attempt_id": str(attempt_id),
                    "duration_seconds": str(duration_seconds),
                    "device_used": device_used,
                },
                files={"frame_file": (frame_path.name, handle, "image/png")},
                timeout=max(self.config.request_timeout_seconds, 60),
            )
        response.raise_for_status()
        return response.json()

    def fail_task(
        self,
        task_id: int,
        worker_id: int,
        attempt_id: int,
        error_message: str,
        duration_seconds: float,
    ) -> dict:
        response = self.session.post(
            self._url(f"/tasks/{task_id}/fail"),
            json={
                "worker_id": worker_id,
                "attempt_id": attempt_id,
                "error_message": error_message[:1000],
                "duration_seconds": duration_seconds,
            },
            timeout=self.config.request_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()


class WorkerAgent:
    """Coordinates registration, heartbeats, local SHA-256 caching, and render slots."""

    def __init__(self, config: WorkerConfig, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger
        self.client = MasterClient(config)
        self.stop_event = threading.Event()
        self.worker_id: int | None = None
        self._active_lock = threading.Lock()
        self._active_slots = 0
        self._active_tasks: dict[int, tuple[int, threading.Event]] = {}
        self._cache_lock = threading.Lock()

        self.cache_root = (config.storage_dir / "cache").resolve()
        self.renders_root = (config.storage_dir / "renders").resolve()
        self.cache_root.mkdir(parents=True, exist_ok=True)
        self.renders_root.mkdir(parents=True, exist_ok=True)

    def _adjust_active(self, delta: int) -> None:
        with self._active_lock:
            self._active_slots = max(0, self._active_slots + delta)

    def _current_status(self) -> str:
        with self._active_lock:
            return "busy" if self._active_slots > 0 else "idle"

    def register_with_backoff(self) -> int:
        hardware = collect_hardware_info(self.config.blender_path, self.config.master_url)
        delay = 1.0
        while not self.stop_event.is_set():
            try:
                worker_id = self.client.register(hardware)
                self.worker_id = worker_id
                self.logger.info(
                    "Registered as worker_id=%d host=%s blender=%s concurrency=%d",
                    worker_id,
                    hardware["hostname"],
                    hardware["blender_version"],
                    self.config.worker_concurrency,
                )
                return worker_id
            except FatalMasterError:
                raise
            except requests.RequestException as exc:
                self.logger.warning(
                    "Master unreachable during registration (%s). Retrying in %.1fs...",
                    exc,
                    delay,
                )
                self.stop_event.wait(delay)
                delay = min(30.0, delay * 2.0)
        raise RuntimeError("Worker stopped before registration completed.")

    def _ensure_project_files(self, task: dict) -> tuple[Path, float]:
        """Cache .blend (and optional assets ZIP) locally by SHA-256 and return (blend_path, D)."""
        project_id = int(task["project_id"])
        blend_sha = (task.get("project_checksum") or "").strip().lower()
        safe_name = _sanitize_name(task.get("project_filename") or "scene.blend")
        prefix = f"{blend_sha[:16]}_" if blend_sha else ""

        project_dir = self.cache_root / str(project_id)
        local_blend = project_dir / f"{prefix}{safe_name}"
        transfer_seconds = 0.0

        with self._cache_lock:
            cache_hit = (
                local_blend.exists()
                and bool(blend_sha)
                and compute_sha256(local_blend).lower() == blend_sha
            )
            if cache_hit:
                self.logger.info(
                    "Cache hit for project %d (%s), D=0.000s",
                    project_id,
                    local_blend.name,
                )
            else:
                transfer_seconds += self.client.download_file(
                    download_url=task["project_download_url"],
                    destination=local_blend,
                    expected_checksum=blend_sha or None,
                    logger=self.logger,
                )

            assets_url = task.get("assets_download_url")
            assets_sha = (task.get("assets_checksum") or "").strip().lower()
            if assets_url:
                zip_name = f"{assets_sha[:16]}_assets.zip" if assets_sha else "assets.zip"
                local_zip = project_dir / zip_name
                zip_hit = (
                    local_zip.exists()
                    and bool(assets_sha)
                    and compute_sha256(local_zip).lower() == assets_sha
                )
                if not zip_hit:
                    transfer_seconds += self.client.download_file(
                        download_url=assets_url,
                        destination=local_zip,
                        expected_checksum=assets_sha or None,
                        logger=self.logger,
                    )
                    extract_dir = project_dir / (
                        f"assets_{assets_sha[:12]}" if assets_sha else "assets"
                    )
                    _safe_extract_zip(local_zip, extract_dir)

        return local_blend, round(transfer_seconds, 4)

    def _heartbeat_loop(self) -> None:
        assert self.worker_id is not None
        while not self.stop_event.is_set():
            try:
                metrics = collect_usage_metrics(
                    master_url=self.config.master_url,
                    storage_dir=self.config.storage_dir,
                )
                status = self._current_status()
                hb = self.client.heartbeat(self.worker_id, status, metrics) or {}

                cancel_jobs = {int(jid) for jid in (hb.get("cancel_job_ids") or [])}
                cancel_tasks = {int(tid) for tid in (hb.get("cancel_task_ids") or [])}
                if cancel_jobs or cancel_tasks:
                    with self._active_lock:
                        for tid, (jid, ev) in list(self._active_tasks.items()):
                            if tid in cancel_tasks or jid in cancel_jobs:
                                self.logger.warning(
                                    "Cancel directive received from master for task=%d job=%d",
                                    tid,
                                    jid,
                                )
                                ev.set()

                if hb.get("reregister_required"):
                    self.logger.info("Master requested re-registration after offline period.")
                    self.register_with_backoff()
            except requests.RequestException as exc:
                self.logger.warning("Heartbeat failed: %s", exc)
            self.stop_event.wait(self.config.heartbeat_interval)

    def _slot_loop(self, slot_index: int) -> None:
        assert self.worker_id is not None
        while not self.stop_event.is_set():
            try:
                task = self.client.claim_task(self.worker_id)
            except requests.RequestException as exc:
                self.logger.warning("[slot %d] Claim request failed: %s", slot_index, exc)
                self.stop_event.wait(self.config.idle_poll_seconds)
                continue

            if task is None:
                self.stop_event.wait(self.config.idle_poll_seconds)
                continue

            self._process_task(slot_index, task)

    def _process_task(self, slot_index: int, task: dict) -> None:
        assert self.worker_id is not None
        task_id = int(task["task_id"])
        job_id = int(task["job_id"])
        frame_number = int(task["frame_number"])
        attempt_id = int(task["attempt_id"])
        render_cfg = task.get("render_settings") or {}

        cancel_event = threading.Event()
        output_dir = (self.renders_root / str(job_id) / f"task_{task_id}").resolve()
        self._adjust_active(1)
        with self._active_lock:
            self._active_tasks[task_id] = (job_id, cancel_event)
        try:
            self.logger.info(
                "[slot %d] Claimed task=%d job=%d frame=%d attempt=%d",
                slot_index,
                task_id,
                job_id,
                frame_number,
                attempt_id,
            )
            try:
                blend_path, transfer_seconds = self._ensure_project_files(task)
            except Exception as exc:
                self.logger.error("[slot %d] File fetch failed for task %d: %s", slot_index, task_id, exc)
                self.client.fail_task(task_id, self.worker_id, attempt_id, f"Download error: {exc}", 0.0)
                return

            resolution = (
                (int(render_cfg["resolution_x"]), int(render_cfg["resolution_y"]))
                if render_cfg.get("resolution_x") and render_cfg.get("resolution_y")
                else None
            )
            result = render_frame(
                blend_path=blend_path,
                frame_number=frame_number,
                output_dir=output_dir,
                engine=render_cfg.get("engine"),
                device=render_cfg.get("device") or "CPU",
                samples=render_cfg.get("samples"),
                resolution=resolution,
                timeout_seconds=self.config.render_timeout_seconds,
                blender_bin=self.config.blender_path,
                allowed_storage_root=self.renders_root,
                memory_limit_mb=self.config.render_memory_limit_mb,
                cancel_event=cancel_event,
            )

            if cancel_event.is_set() or result.return_code == -2:
                self.logger.info("[slot %d] Task %d cancelled; cleaning up local temp files.", slot_index, task_id)
                shutil.rmtree(output_dir, ignore_errors=True)
                return

            if not result.success or not result.output_path:
                err = result.error_message or "Unknown Blender render failure."
                self.logger.error("[slot %d] Render failed for task %d: %s", slot_index, task_id, err)
                self.client.fail_task(task_id, self.worker_id, attempt_id, err, result.duration_seconds)
                return

            frame_file = Path(result.output_path)
            upload_start = time.monotonic()
            response = self.client.complete_task(
                task_id=task_id,
                worker_id=self.worker_id,
                attempt_id=attempt_id,
                duration_seconds=result.duration_seconds,
                device_used=result.device_used,
                frame_path=frame_file,
            )
            upload_seconds = round(time.monotonic() - upload_start, 4)
            self.logger.info(
                "[slot %d] Completed task=%d frame=%d render=%.3fs D_fetch=%.3fs D_upload=%.3fs status=%s",
                slot_index,
                task_id,
                frame_number,
                result.duration_seconds,
                transfer_seconds,
                upload_seconds,
                response.get("status"),
            )
            frame_file.unlink(missing_ok=True)
        except requests.RequestException as exc:
            self.logger.error("[slot %d] Master communication error on task %d: %s", slot_index, task_id, exc)
            try:
                self.client.fail_task(task_id, self.worker_id, attempt_id, str(exc), 0.0)
            except requests.RequestException:
                pass
        finally:
            with self._active_lock:
                self._active_tasks.pop(task_id, None)
            if output_dir.exists() and output_dir.is_relative_to(self.renders_root):
                shutil.rmtree(output_dir, ignore_errors=True)
            self._adjust_active(-1)

    def run(self) -> None:
        self.register_with_backoff()
        hb_thread = threading.Thread(target=self._heartbeat_loop, name="worker-heartbeat", daemon=True)
        hb_thread.start()

        slot_threads: list[threading.Thread] = []
        for idx in range(self.config.worker_concurrency):
            thread = threading.Thread(
                target=self._slot_loop,
                args=(idx + 1,),
                name=f"worker-slot-{idx + 1}",
                daemon=True,
            )
            thread.start()
            slot_threads.append(thread)

        try:
            while not self.stop_event.is_set():
                time.sleep(0.5)
        except KeyboardInterrupt:
            self.logger.info("Shutdown requested (KeyboardInterrupt).")
            self.stop_event.set()

        hb_thread.join(timeout=3)
        for thread in slot_threads:
            thread.join(timeout=3)
        self.logger.info("Worker stopped cleanly.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the RenderGrid AI distributed worker agent.")
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(__file__).resolve().parent / ".env",
        help="Path to worker .env configuration file (default: worker/.env).",
    )
    args = parser.parse_args()

    config = load_worker_config(args.env_file)
    logger = configure_worker_logging(config.storage_dir)
    agent = WorkerAgent(config, logger)

    def _handle_signal(_signum, _frame) -> None:
        logger.info("Shutdown signal received.")
        agent.stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    if hasattr(signal, "SIGINT"):
        signal.signal(signal.SIGINT, _handle_signal)

    try:
        agent.run()
        return 0
    except FatalMasterError as exc:
        logger.error("Fatal worker startup error: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
