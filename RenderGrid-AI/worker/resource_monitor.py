"""Standalone worker hardware detection, benchmarks, and live resource monitoring.

Uses psutil and optional NVIDIA NVML (pynvml). Never crashes if a metric is
unavailable — returns None and logs a warning instead.
Does not import backend.*, SQLAlchemy, SQLite, or Redis.
"""

from __future__ import annotations

import logging
import math
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import time
from typing import Any
from urllib.parse import urlparse

import psutil
import requests

try:
    import pynvml  # type: ignore[import-untyped]
except ImportError:
    pynvml = None

logger = logging.getLogger("rendergrid.resource_monitor")
VERSION_RE = re.compile(r"Blender\s+([^\r\n]+)", re.IGNORECASE)
_NVML_INITIALIZED = False


def _clamp_percent(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 2)


def _ensure_nvml() -> bool:
    """Initialize NVML lazily; return False cleanly when unsupported or missing."""
    global _NVML_INITIALIZED
    if pynvml is None:
        return False
    if _NVML_INITIALIZED:
        return True
    try:
        pynvml.nvmlInit()
        _NVML_INITIALIZED = True
        return True
    except Exception as exc:
        logger.warning("NVML unavailable (%s); GPU metrics will be null.", exc)
        return False


def get_local_ip(master_url: str) -> str:
    """Determine the local LAN interface IP used to reach the master."""
    parsed = urlparse(master_url)
    target_host = parsed.hostname or "127.0.0.1"
    target_port = parsed.port or (443 if parsed.scheme == "https" else 80)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((target_host, target_port))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _detect_cpu_model() -> str:
    """Return a human-readable CPU model name across Linux and Windows."""
    if os.path.exists("/proc/cpuinfo"):
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as handle:
                for line in handle:
                    if line.lower().startswith("model name"):
                        parts = line.split(":", 1)
                        if len(parts) == 2 and parts[1].strip():
                            return parts[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "Unknown CPU"


def detect_blender_version(blender_path: str) -> str:
    """Run `<blender> --version` without shell=True and extract the version string."""
    exe = shutil.which(blender_path) or (blender_path if os.path.exists(blender_path) else None)
    if not exe:
        raise RuntimeError(
            f"Blender executable not found: '{blender_path}'. Check BLENDER_PATH in worker .env."
        )
    result = subprocess.run(
        [exe, "--version"],
        capture_output=True,
        text=True,
        timeout=15,
        shell=False,
        check=False,
    )
    output = f"{result.stdout}\n{result.stderr}"
    match = VERSION_RE.search(output)
    if not match:
        raise RuntimeError(
            f"Unable to parse Blender version from '{exe} --version' (exit {result.returncode})."
        )
    return match.group(1).strip()


def run_cpu_benchmark(iterations: int = 350_000) -> float:
    """Time a fixed deterministic CPU workload in seconds (lower is faster)."""
    start = time.monotonic()
    acc = 0.0
    for i in range(1, iterations + 1):
        acc += math.sqrt(float(i)) * math.sin(float(i) * 0.001)
    elapsed = round(max(0.0001, time.monotonic() - start), 4)
    if acc == -1.0:  # Prevent dead-code assumptions; never true.
        logger.debug("Benchmark accumulator: %s", acc)
    logger.info("CPU benchmark completed in %.4fs (%d iterations).", elapsed, iterations)
    return elapsed


def _collect_nvml_gpu_metrics() -> dict[str, Any]:
    """Read GPU telemetry via pynvml, returning None fields safely if unavailable."""
    empty: dict[str, Any] = {
        "gpu": None,
        "gpu_name": None,
        "gpu_vram_used_mb": None,
        "gpu_vram_total_mb": None,
        "gpu_temp_c": None,
    }
    if not _ensure_nvml():
        return empty
    try:
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        name_raw = pynvml.nvmlDeviceGetName(handle)
        gpu_name = name_raw.decode("utf-8", errors="ignore") if isinstance(name_raw, bytes) else str(name_raw)
        util = pynvml.nvmlDeviceGetUtilizationRates(handle)
        mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
        try:
            temp_c: float | None = float(pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU))
        except Exception:
            temp_c = None
        return {
            "gpu": _clamp_percent(float(util.gpu)),
            "gpu_name": gpu_name,
            "gpu_vram_used_mb": round(mem.used / (1024 * 1024), 2),
            "gpu_vram_total_mb": round(mem.total / (1024 * 1024), 2),
            "gpu_temp_c": temp_c,
        }
    except Exception as exc:
        logger.warning("Failed to read NVML GPU metrics: %s", exc)
        return empty


def detect_gpu_info() -> tuple[str | None, int | None]:
    """Detect NVIDIA GPU model and total VRAM (MB) via NVML or nvidia-smi fallback."""
    nvml_data = _collect_nvml_gpu_metrics()
    if nvml_data["gpu_name"] is not None:
        vram_mb = int(nvml_data["gpu_vram_total_mb"]) if nvml_data["gpu_vram_total_mb"] is not None else None
        return str(nvml_data["gpu_name"]), vram_mb

    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None, None
    try:
        result = subprocess.run(
            [nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return None, None
        parts = [part.strip() for part in result.stdout.strip().splitlines()[0].split(",")]
        gpu_model = parts[0] if parts else None
        gpu_vram = int(float(parts[1])) if len(parts) > 1 and parts[1] else None
        return gpu_model, gpu_vram
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.warning("nvidia-smi GPU detection failed: %s", exc)
        return None, None


def run_gpu_benchmark(gpu_model: str | None) -> float | None:
    """Measure a lightweight GPU probe when CUDA/NVIDIA is present, else return None.

    Returns elapsed seconds (lower is faster) or None if no supported GPU runtime is installed.
    """
    if not gpu_model:
        return None
    try:
        import importlib

        torch_mod = importlib.import_module("torch")
        if torch_mod.cuda.is_available():
            a = torch_mod.randn((1024, 1024), device="cuda")
            b = torch_mod.randn((1024, 1024), device="cuda")
            torch_mod.cuda.synchronize()
            start = time.monotonic()
            _ = torch_mod.matmul(a, b)
            torch_mod.cuda.synchronize()
            elapsed = round(max(0.0001, time.monotonic() - start), 4)
            logger.info("GPU benchmark completed in %.4fs on %s.", elapsed, gpu_model)
            return elapsed
    except Exception:
        pass
    logger.warning("No CUDA benchmark backend available for %s; gpu_benchmark recorded as null.", gpu_model)
    return None


def measure_master_latency_ms(master_url: str, timeout_seconds: float = 3.0) -> float | None:
    """Measure HTTP round-trip latency (ms) to the master /health endpoint."""
    url = f"{master_url.rstrip('/')}/health"
    start = time.monotonic()
    try:
        resp = requests.get(url, timeout=timeout_seconds)
        resp.raise_for_status()
        return round((time.monotonic() - start) * 1000.0, 2)
    except requests.RequestException as exc:
        logger.warning("Could not measure master latency (%s): %s", url, exc)
        return None


def collect_hardware_info(blender_path: str, master_url: str) -> dict[str, Any]:
    """Collect static hardware fingerprint and startup benchmarks for worker registration."""
    gpu_model, gpu_vram_mb = detect_gpu_info()
    total_ram_gb = round(psutil.virtual_memory().total / (1024**3), 2)
    cpu_cores = psutil.cpu_count(logical=True) or 1
    cpu_benchmark = run_cpu_benchmark()
    gpu_benchmark = run_gpu_benchmark(gpu_model)
    return {
        "hostname": socket.gethostname(),
        "ip_address": get_local_ip(master_url),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_model": _detect_cpu_model(),
        "cpu_cores": int(cpu_cores),
        "total_ram_gb": float(total_ram_gb),
        "gpu_model": gpu_model,
        "gpu_vram_mb": gpu_vram_mb,
        "blender_version": detect_blender_version(blender_path),
        "cpu_benchmark": cpu_benchmark,
        "gpu_benchmark": gpu_benchmark,
    }


def collect_usage_metrics(
    master_url: str | None = None,
    storage_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Collect live CPU, RAM, disk, network latency, and GPU metrics safely."""
    try:
        per_core_raw = psutil.cpu_percent(interval=0.2, percpu=True)
        cpu_per_core: list[float] | None = [_clamp_percent(v) for v in per_core_raw]
        cpu_overall = round(sum(per_core_raw) / len(per_core_raw), 2) if per_core_raw else 0.0
    except Exception as exc:
        logger.warning("CPU percent read failed: %s", exc)
        cpu_per_core = None
        cpu_overall = 0.0

    try:
        freq = psutil.cpu_freq()
        cpu_freq_mhz: float | None = round(float(freq.current), 1) if freq and freq.current else None
    except Exception as exc:
        logger.warning("CPU frequency read failed: %s", exc)
        cpu_freq_mhz = None

    try:
        vm = psutil.virtual_memory()
        ram_pct = _clamp_percent(vm.percent)
        ram_total_gb: float | None = round(vm.total / (1024**3), 2)
        ram_available_gb: float | None = round(vm.available / (1024**3), 2)
    except Exception as exc:
        logger.warning("Memory read failed: %s", exc)
        ram_pct = 0.0
        ram_total_gb = None
        ram_available_gb = None

    try:
        disk_target = str(Path(storage_dir).resolve()) if storage_dir else str(Path.cwd())
        disk_free_gb: float | None = round(psutil.disk_usage(disk_target).free / (1024**3), 2)
    except Exception as exc:
        logger.warning("Disk usage read failed: %s", exc)
        disk_free_gb = None

    latency_ms = measure_master_latency_ms(master_url) if master_url else None
    gpu_metrics = _collect_nvml_gpu_metrics()

    return {
        "cpu": cpu_overall,
        "cpu_per_core": cpu_per_core,
        "cpu_freq_mhz": cpu_freq_mhz,
        "ram": ram_pct,
        "ram_total_gb": ram_total_gb,
        "ram_available_gb": ram_available_gb,
        "disk_free_gb": disk_free_gb,
        "network_latency_ms": latency_ms,
        **gpu_metrics,
    }
