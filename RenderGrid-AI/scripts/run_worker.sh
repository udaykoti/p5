#!/usr/bin/env bash
set -euo pipefail

# Launch a RenderGrid AI worker agent on Linux/macOS using worker/.env.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${1:-${PROJECT_ROOT}/worker/.env}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Error: ${ENV_FILE} not found."
  echo "Copy worker/.env.worker.example to worker/.env and set MASTER_URL, WORKER_TOKEN, STORAGE_DIR, and BLENDER_PATH."
  exit 1
fi

cd "${PROJECT_ROOT}"
if [[ -f ".venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

exec python -m worker.worker_agent --env-file "${ENV_FILE}"
