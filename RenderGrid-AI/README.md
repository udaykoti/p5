# RenderGrid AI — Phases 1–10

A B.Tech final-year project for distributed Blender rendering across idle computers on a LAN, with ML-assisted Earliest Completion Time (`ml_ect`) scheduling, fault-tolerant recovery, verified MP4 assembly, and a React 19 web frontend.

> **Frontend Stack Note:** The active frontend is **React 19 + TypeScript + Vite 8 + Tailwind CSS v4 + Recharts** in `/src/`. References to Streamlit from early Phase 1 planning have been superseded; `/RenderGrid-AI/frontend/app.py` remains only as an archived placeholder so no competing second frontend exists.

> **Single-Master Limitation:** Master high availability and active-active failover are **not** solved. One FastAPI master owns SQLite and Redis; restarting the master rebuilds Redis task queues from SQLite.

## Implemented Backend API Surface (v1.0.0, Phase 10)
- **Health**: `GET /health`
- **Auth & Profile**: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PATCH /auth/me`, `POST /auth/change-password`
- **Projects**: `POST /projects/upload`, `GET /projects`, `GET /projects/{id}`, `GET /projects/{id}/download` (worker token)
- **Jobs, Attempts & Media**: `POST /jobs`, `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/start`, `POST /jobs/{id}/render-local`, `POST /jobs/{id}/analyze`, `POST /jobs/{id}/cancel`, `GET /jobs/{id}/tasks`, `GET /jobs/{id}/attempts`, `GET /jobs/{id}/metrics`, `POST /jobs/{id}/validate-frames`, `POST /jobs/{id}/assemble-video`, `GET /jobs/{id}/frames`, `GET /jobs/{id}/frames/{frame}`, `GET /jobs/{id}/download`
- **Workers & Tasks**: `POST /workers/register`, `POST /workers/heartbeat`, `GET /workers`, `GET /workers/{id}/metrics`, `POST /workers/metrics/cleanup` (admin), `POST /tasks/claim`, `POST /tasks/{id}/complete`, `POST /tasks/{id}/fail`
- **ML & Research**: `POST /ml/predict`, `GET /ml/accuracy`, `GET /ml/evaluation`, `GET /ml/feature-importance`, `GET /research/dataset`, `GET /research/dataset/download`, `GET /research/experiments`, `GET /research/experiments/{filename}`
- **Admin (`require_admin`)**: `GET /admin/users`, `PATCH /admin/users/{id}/role`, `DELETE /admin/workers/{id}`, `GET /admin/system-health`, `GET /admin/logs`, `GET /admin/config`, `GET /admin/storage`

## Retry Policy
`MAX_RETRIES=3` means **three retries after the initial attempt (4 total attempts)** before a task is marked permanently `FAILED` (`backend/services/recovery.py`: `task.retry_count <= max_retries`).

## Local Setup & Run (Python 3.11 + Node.js)
```bash
# 1. Backend environment (inside RenderGrid-AI/)
python3.11 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env             # Generate strong SECRET_KEY and WORKER_API_KEY

# 2. Ensure Redis server, Blender CLI, FFmpeg, and ffprobe are installed and running
redis-cli ping
blender --version
ffmpeg -version && ffprobe -version

# 3. Apply database migrations (0001–0006)
alembic upgrade head

# 4. Run full backend test suite
pytest -v

# 5. Start FastAPI master
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# 6. Start worker agents on LAN machines (same Blender version)
bash scripts/run_worker.sh       # Windows: .\scripts\run_worker.ps1

# 7. Start React frontend (from repository root)
npm install
npm run dev                      # http://localhost:3000 (or build with npm run build)
```

See `docs/PHASE10_DEPLOYMENT_AND_EVALUATION.md` for full LAN deployment, firewall rules, Blender isolation notes, the 9 research experiment protocols, and the final academic documentation outline.
