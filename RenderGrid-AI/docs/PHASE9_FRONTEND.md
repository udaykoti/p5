# RenderGrid AI — Phase 9 Frontend Documentation

## 1. Framework Decision
- The active web frontend in this workspace is **React 19 + TypeScript + Vite 8 + Tailwind CSS v4 + Recharts + lucide-react** under `/src/`, served on port `3000`.
- `/RenderGrid-AI/frontend/app.py` remains a Phase 1 placeholder docstring (`streamlit` and `plotly` are not installed in this sandbox). Rather than creating a competing second frontend, Phase 9 was implemented in the existing `/src/` web application.

## 2. Visual Design System
- **Deep Violet (`#6941C6`)**: primary navigation active states, buttons, AI/ML accents (`#5331A3` hover, `#F3EEFD` soft surface, `#D9CDF6` hairline border).
- **Mint Green (`#10B981`)**: active nodes, progress bars, verified/completed states (`#059669` accessible text variant, `#ECFDF5` soft surface).
- **Porcelain White (`#F8F7FC`)**: global canvas with `#FFFFFF` cards and `#E6E2F0` hairline borders.
- **Typography**: `Inter` paired with `JetBrains Mono` / `tabular-nums` for numeric metrics, IDs, timestamps, formulas, and checksums.
- **Logo**: Original geometric isometric 3D cube surrounded by distributed computing node vertices (`src/components/BrandLogo.tsx`) plus inline SVG favicon in `index.html`.
- **Pinterest Reference Access Note**: Direct Pinterest browsing is unavailable in this environment; web design-research summaries were used as directional input instead of claiming to have inspected inaccessible Pinterest boards.

## 3. Preserved Phase 8 Backend Fixes & Retry Policy Clarification
- Preserved `render_complete -> running` transition (clearing `finished_at`) when post-render frame validation re-queues bad/missing frames (`backend/services/status_service.py`, `backend/services/video_service.py`).
- Preserved `frame_0001.png` + `frame_1.png` duplicate-frame validation test (`tests/test_phase8_fault_tolerance.py`).
- Updated `MAX_RETRIES` semantics in `backend/services/recovery.py` from `retry_count < max_retries` to `retry_count <= max_retries` (and updated `test_retry_limit_marks_task_failed_and_sets_job_warning`) so `MAX_RETRIES=3` means **three retries after the initial attempt (4 total attempts)** before marking a task permanently `FAILED`.
- **Single-master limitation**: Master high availability / active-active failover is **not** solved. On restart, `rebuild_queue_on_startup()` rebuilds Redis queues from SQLite.

## 4. Implemented Views (`/src/pages/`)
1. `LandingPage.tsx` — Hero with bespoke 3D cluster artwork, architecture overview, ECT formula, workflow, tech stack, honest scope note, and sign-in/register CTAs.
2. `AuthPage.tsx` — JWT Login & Registration with password strength validation, confirm password, visibility toggle, session expiry banner, and editable master URL.
3. `DashboardPage.tsx` — Live KPI cards, Recharts worker utilization bar chart, quick actions, and recent jobs table.
4. `ProjectUploadPage.tsx` — Drag-and-drop `.blend` + optional `.zip`, client validation, XHR upload progress, and uploaded project list.
5. `RenderConfigPage.tsx` — Frame range, FPS, resolution, samples, engine, device, 4 schedulers (`static`, `round_robin`, `resource_aware`, `ml_ect`), optional scene analysis, and duplicate submit guard.
6. `LiveRenderPage.tsx` — Non-blocking 5s auto-polling, progress/counts/elapsed/ETA, frame task table, validation trigger, MP4 assembly, and cancel confirm dialog.
7. `WorkersPage.tsx` — Registered workers, hardware/Blender specs, `N/A` sensor fallbacks, and historical utilization line chart.
8. `JobHistoryPage.tsx` — Search, status filter, pagination, and inspect/video actions.
9. `MLAnalyticsPage.tsx` — Live `GET /ml/accuracy` metrics and predicted vs actual scatter plot; honest notice for missing offline evaluation endpoints.
10. `SchedulerECTPage.tsx` — `ECT = Q + T̂ + D` breakdown, missing trace API notice, and live `POST /ml/predict` probe.
11. `PerformanceComparisonPage.tsx` — Real makespan and utilization aggregation across completed jobs (`GET /jobs/{id}/metrics`).
12. `DatasetPage.tsx` — Client-side CSV loader for inspecting, searching, filtering, and exporting real `render_performance.csv` files.
13. `FaultTolerancePage.tsx` — Offline workers, retried/failed tasks, `MAX_RETRIES=3` (4 total attempts) policy, job warnings, and single-master limitation notice.
14. `VideoResultsPage.tsx` — Owner-authorized JWT MP4 preview/download (`GET /jobs/{id}/download`), SHA-256 checksum header, validation, and assembly trigger.
15. `AdminDashboardPage.tsx` — Role-gated admin view, `POST /workers/metrics/cleanup`, basic master health, and explicit catalog of missing admin APIs.
16. `ProfileSettingsPage.tsx` — Account metadata, editable `VITE_API_BASE_URL`, system info, and logout.

## 5. Missing Backend API Endpoints (Phases 1–8 → Phase 10 Status)
- **Implemented in Phase 10**:
  - `GET /admin/users` · `PATCH /admin/users/{id}/role` · `DELETE /admin/workers/{id}`
  - `GET /admin/system-health` (Redis, SQLite, Blender, FFmpeg, ffprobe, and ML probes)
  - `GET /admin/logs` · `GET /admin/config` · `GET /admin/storage`
  - `GET /jobs/{id}/attempts` · `GET /jobs/{id}/frames` · `GET /jobs/{id}/frames/{frame}`
  - `GET /ml/evaluation` · `GET /ml/feature-importance`
  - `GET /research/dataset` · `GET /research/dataset/download` · `GET /research/experiments` · `GET /research/experiments/{filename}`
  - `PATCH /auth/me` · `POST /auth/change-password`
- **Still pending (not yet persisted as a dedicated DB table)**:
  - `GET /jobs/{id}/ect-decisions` (per-worker ECT decision trace per scheduled assignment)

## 6. Verification & Local Runtime Notes
- Verified in this sandbox: `tsc --noEmit`, `vite build`, 6/6 `node:test` unit tests (`src/utils/validation.test.ts`), `python3 -m py_compile` on edited Python files, and Playwright UI verification on port `3000`.
- Blocked in this sandbox (dependencies not installed): `fastapi`, `sqlalchemy`, `alembic`, `redis`, `PIL`, `pytest`, `blender`, `streamlit`, `plotly`. Run backend migrations and pytest locally inside your Python 3.11 `.venv`:
  ```bash
  cd RenderGrid-AI
  alembic upgrade head
  pytest -v
  uvicorn backend.main:app --host 0.0.0.0 --port 8000
  ```
- Run the frontend:
  ```bash
  # Optional: create .env.local with VITE_API_BASE_URL=http://127.0.0.1:8000
  npm run dev
  ```
  Ensure the master `.env` includes `http://localhost:3000` (or your browser origin) in `CORS_ORIGINS`.
