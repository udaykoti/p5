"""Environment verification script for RenderGrid AI (Master and Worker nodes).

Reports PASS or FAIL for:
  1. Python version (expects 3.11.x)
  2. Blender version and headless background execution
  3. FFmpeg version
  4. Redis connection (PING)
  5. Required Python packages
  6. Free disk space

Usage:
    python scripts/check_env.py
    python scripts/check_env.py --role worker --skip-redis
    python scripts/check_env.py --min-disk-gb 5.0
"""

import argparse
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=False)

REQUIRED_PACKAGES = [
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("pydantic", "pydantic"),
    ("python-dotenv", "dotenv"),
    ("sqlalchemy", "sqlalchemy"),
    ("redis", "redis"),
    ("requests", "requests"),
    ("httpx", "httpx"),
    ("scikit-learn", "sklearn"),
    ("pandas", "pandas"),
    ("numpy", "numpy"),
    ("psutil", "psutil"),
    ("pytest", "pytest"),
    ("streamlit", "streamlit"),
]


def report(name: str, passed: bool, detail: str) -> bool:
    """Print a single aligned PASS/FAIL line."""
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name:<26} {detail}")
    return passed


def check_python() -> bool:
    """Verify Python 3.11 is active."""
    major, minor, micro = sys.version_info[:3]
    ok = major == 3 and minor == 11
    return report(
        "Python version",
        ok,
        f"{major}.{minor}.{micro} (expected 3.11.x)",
    )


def check_blender(blender_bin: str) -> bool:
    """Verify Blender is installed and executes cleanly in headless mode."""
    resolved = shutil.which(blender_bin) or (blender_bin if Path(blender_bin).exists() else None)
    if not resolved:
        return report(
            "Blender (headless)",
            False,
            f"Executable not found: '{blender_bin}'. Set BLENDER_PATH in .env.",
        )

    try:
        version_proc = subprocess.run(
            [resolved, "-b", "--version"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if version_proc.returncode != 0:
            return report(
                "Blender (headless)",
                False,
                f"--version exited with code {version_proc.returncode}",
            )
        first_line = (version_proc.stdout.strip().splitlines() or ["unknown"])[0]

        headless_proc = subprocess.run(
            [
                resolved,
                "-b",
                "--factory-startup",
                "--python-expr",
                "import bpy; print('RENDERGRID_HEADLESS_OK', bpy.app.version_string)",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if headless_proc.returncode != 0 or "RENDERGRID_HEADLESS_OK" not in headless_proc.stdout:
            return report(
                "Blender (headless)",
                False,
                f"{first_line} found, but headless Python check failed.",
            )
        return report("Blender (headless)", True, f"{first_line} (headless OK)")
    except (OSError, subprocess.SubprocessError) as exc:
        return report("Blender (headless)", False, str(exc))


def check_ffmpeg(ffmpeg_bin: str) -> bool:
    """Verify FFmpeg is installed and returns version info."""
    resolved = shutil.which(ffmpeg_bin) or (ffmpeg_bin if Path(ffmpeg_bin).exists() else None)
    if not resolved:
        return report(
            "FFmpeg version",
            False,
            f"Executable not found: '{ffmpeg_bin}'. Set FFMPEG_PATH in .env.",
        )

    try:
        proc = subprocess.run(
            [resolved, "-version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            return report("FFmpeg version", False, f"Exited with code {proc.returncode}")
        first_line = (proc.stdout.strip().splitlines() or ["unknown"])[0]
        return report("FFmpeg version", True, first_line)
    except (OSError, subprocess.SubprocessError) as exc:
        return report("FFmpeg version", False, str(exc))


def check_redis(redis_url: str, skip: bool) -> bool:
    """Ping the configured Redis instance."""
    if skip:
        return report("Redis connection", True, "Skipped via --skip-redis")
    if not redis_url:
        return report("Redis connection", False, "REDIS_URL is not set in .env")

    try:
        import redis

        client = redis.Redis.from_url(redis_url, socket_connect_timeout=5, socket_timeout=5)
        pong = client.ping()
        return report("Redis connection", bool(pong), f"PING -> {pong} ({redis_url})")
    except Exception as exc:
        return report("Redis connection", False, f"Could not ping {redis_url}: {exc}")


def check_packages() -> bool:
    """Confirm every required Python package is importable."""
    missing: list[str] = []
    for dist_name, import_name in REQUIRED_PACKAGES:
        try:
            importlib.import_module(import_name)
        except ImportError:
            missing.append(dist_name)

    if missing:
        return report(
            "Python packages",
            False,
            f"Missing: {', '.join(missing)}. Run: pip install -r requirements.txt",
        )
    return report(
        "Python packages",
        True,
        f"All {len(REQUIRED_PACKAGES)} required packages installed",
    )


def check_disk_space(min_gb: float) -> bool:
    """Verify sufficient free disk space on the project drive."""
    usage = shutil.disk_usage(PROJECT_ROOT)
    free_gb = usage.free / (1024**3)
    ok = free_gb >= min_gb
    return report(
        "Free disk space",
        ok,
        f"{free_gb:.2f} GB free (minimum {min_gb:.1f} GB)",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify RenderGrid AI Phase 1 environment.")
    parser.add_argument(
        "--role",
        choices=["master", "worker"],
        default="master",
        help="Node role (informational header).",
    )
    parser.add_argument(
        "--skip-redis",
        action="store_true",
        help="Skip Redis PING check (useful when testing a worker before the master starts).",
    )
    parser.add_argument(
        "--min-disk-gb",
        type=float,
        default=2.0,
        help="Minimum required free disk space in GB (default: 2.0).",
    )
    args = parser.parse_args()

    blender_bin = os.getenv("BLENDER_PATH", "blender").strip() or "blender"
    ffmpeg_bin = os.getenv("FFMPEG_PATH", "ffmpeg").strip() or "ffmpeg"
    redis_url = os.getenv("REDIS_URL", "").strip()

    print(f"RenderGrid AI Environment Check (role: {args.role})")
    print("-" * 72)

    results = [
        check_python(),
        check_blender(blender_bin),
        check_ffmpeg(ffmpeg_bin),
        check_redis(redis_url, skip=args.skip_redis),
        check_packages(),
        check_disk_space(args.min_disk_gb),
    ]

    print("-" * 72)
    passed = sum(1 for r in results if r)
    total = len(results)
    print(f"Summary: {passed}/{total} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
