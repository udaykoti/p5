"""Worker-side LAN verification script that calls the master's /health endpoint.

Usage:
    python worker/check_master.py http://192.168.1.10:8000
    python worker/check_master.py  # Uses MASTER_HOST and MASTER_PORT from .env
"""

import argparse
import os
from pathlib import Path
import sys

from dotenv import load_dotenv
import requests

# Ensure project root is importable when executed directly as a script.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

ENV_FILE = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=False)


def resolve_base_url(cli_url: str | None) -> str:
    """Resolve the master base URL from CLI argument or .env values."""
    if cli_url:
        return cli_url.rstrip("/")

    host = os.getenv("MASTER_HOST", "").strip()
    port = os.getenv("MASTER_PORT", "").strip()
    if not host or not port or host == "0.0.0.0":
        raise SystemExit(
            "ERROR: Pass the master LAN URL explicitly, e.g.\n"
            "  python worker/check_master.py http://192.168.1.10:8000\n"
            "Or set MASTER_HOST (LAN IP, not 0.0.0.0) and MASTER_PORT in .env."
        )
    return f"http://{host}:{port}"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify LAN connectivity from a worker to the RenderGrid AI master."
    )
    parser.add_argument(
        "master_url",
        nargs="?",
        help="Master base URL over LAN (e.g. http://192.168.1.10:8000)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="Request timeout in seconds (default: 5.0)",
    )
    args = parser.parse_args()

    base_url = resolve_base_url(args.master_url)
    health_url = f"{base_url}/health"

    print(f"Checking master health endpoint: {health_url}")
    try:
        response = requests.get(health_url, timeout=args.timeout)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        print(f"FAIL | Could not reach master at {health_url}: {exc}")
        print(
            "Check that:\n"
            "  1. Master FastAPI server is running with --host 0.0.0.0\n"
            "  2. Master firewall allows inbound TCP on MASTER_PORT\n"
            "  3. Both computers are on the same LAN / subnet"
        )
        return 1

    print(f"PASS | HTTP {response.status_code} | Response: {payload}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
