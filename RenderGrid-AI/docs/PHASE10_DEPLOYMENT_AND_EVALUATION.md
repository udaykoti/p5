# RenderGrid AI — Phase 10: Deployment, Testing, Research Evaluation & Academic Reference

## 1. Environment Status (Sandbox vs Local LAN)

### Sandbox Audit (Verified)
- `python3`: **3.11.2**
- `ffmpeg` / `ffprobe`: **Installed** (`/usr/bin/ffmpeg`, `/usr/bin/ffprobe`)
- `node` / `npm`: **Installed**
- `git`: **Installed** (workspace has no `.git` repository initialized; no push/commit claimed)
- **Not installed in this sandbox**: `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `redis` (neither server nor Python package), `Pillow` (`PIL`), `psutil`, `scikit-learn`, `pandas`, `numpy`, `pytest`, `blender`.
- Therefore, `alembic upgrade head`, live `pytest`, Redis queueing, Blender rendering, and physical multi-computer experiments **must be executed on your local LAN machines** and are explicitly reported as **blocked/incomplete** in this container.

---

## 2. Preserved Phase 8 & 9 Engineering Guarantees
- `render_complete -> running` transition (clearing `finished_at`) when post-render Pillow validation re-queues missing/corrupt frames.
- Duplicate-frame detection (`frame_0001.png` + `frame_1.png` test preserved).
- Corrected retry policy: `MAX_RETRIES=3` allows **3 retries after the initial attempt (4 total attempts)**.
- React 19 + TypeScript + Vite 8 + Tailwind CSS v4 frontend preserving Deep Violet (`#6941C6`), Mint Green (`#10B981`), Porcelain White (`#F8F7FC`), `Inter`, `JetBrains Mono`, and original geometric 3D cube + node SVG logo.
- No duplicate Streamlit frontend created; outdated Streamlit references updated.
- Single-master limitation explicitly documented (no automatic master HA/failover).

---

## 3. Blender Script Isolation & Security Safeguards
- All Blender invocations pass `-Y` (`--disable-autoexec`) so embedded Python scripts in untrusted `.blend` files do not run automatically.
- **Limitation**: `-Y` does not provide OS-level sandboxing against Blender parser exploits, GPU driver hangs, or excessive RAM usage. On shared lab machines, run workers as a low-privilege OS user inside isolated directories with strict `RENDER_TIMEOUT_SECONDS` and `RENDER_MEMORY_LIMIT_MB`.
- All admin endpoints enforce `require_admin`, never return `password_hash` or `.env` secrets, redact bearer/worker tokens from `/admin/logs`, and apply `Path.resolve().is_relative_to(...)` path confinement across uploads, frames, videos, logs, datasets, ML artifacts, and experiment files.
- Never expose FastAPI or Redis directly to the public internet; keep Redis bound to `127.0.0.1` on the master only. For a public frontend demo, terminate HTTPS via a reverse proxy or private VPN/tunnel into the LAN master.

---

## 4. Reproducible Local LAN Deployment

### Master Node (Linux)
```bash
cd RenderGrid-AI
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: set SECRET_KEY, WORKER_API_KEY, CORS_ORIGINS (exact frontend origin), BLENDER_PATH
sudo apt install -y redis-server ffmpeg blender
sudo systemctl enable --now redis-server
alembic upgrade head
uvicorn backend.main:app --host 0.0.0.0 --port 8000
# Allow LAN TCP 8000 (master API) and NEVER expose 6379 externally
sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp
```

### Master Node (Windows PowerShell)
```powershell
cd RenderGrid-AI
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Start Redis (Memurai / WSL2 redis-server), verify blender/ffmpeg/ffprobe on PATH
alembic upgrade head
uvicorn backend.main:app --host 0.0.0.0 --port 8000
New-NetFirewallRule -DisplayName "RenderGrid Master API" -Direction Inbound -Protocol TCP -LocalPort 8000 -Profile Private -Action Allow
```

### Worker Nodes (2+ Physical LAN Computers, Matching Blender Version)
```bash
cp worker/.env.worker.example worker/.env.worker
# Set MASTER_URL=http://<MASTER_LAN_IP>:8000 and identical WORKER_API_KEY
bash scripts/run_worker.sh       # Linux
.\scripts\run_worker.ps1         # Windows
```

### Backup & Recovery
- **SQLite Backup**: stop writes briefly or use `sqlite3 storage/rendergrid.db ".backup storage/backup_rendergrid.db"`.
- **Media Backup**: archive `storage/uploads/`, `storage/videos/`, and `machine_learning/saved_models/`.
- **Master Restart Recovery**: restart `uvicorn backend.main:app`; startup `rebuild_queue_on_startup()` reconciles SQLite pending/stale tasks into Redis without duplicates.

---

## 5. Verification & Experiment Suite (Run on Physical LAN)

### Automated Tests
```bash
pytest -v
pytest -v tests/test_health.py tests/test_phase8_fault_tolerance.py tests/test_phase10_admin_and_research.py
```

### Fault Tolerance Tests (3 repeats each)
```bash
python experiments/failure_test.py \
  --master-url http://<MASTER_LAN_IP>:8000 \
  --database-url sqlite:///./storage/rendergrid.db \
  --email <USER_EMAIL> --password <USER_PASSWORD> \
  --project-id <PROJECT_ID> --mode kill --worker-pid <WORKER_PID> \
  --baseline-makespan-seconds <BASELINE_S> --repeats 3
```

### Research Experiments 1–9 Result File Targets (`experiments/results/`)
Save only **real measured outputs** (no simulated/fabricated values):
1. `single_pc_results.csv` — Single-computer baseline (≥3 repeats)
2. `static_scheduler_results.csv` — Static partitioning (≥3 repeats)
3. `round_robin_results.csv` — Round Robin (≥3 repeats)
4. `resource_aware_results.csv` — Resource-Aware heuristic without ML (≥3 repeats)
5. `ml_scheduler_results.csv` — ML-Assisted `ml_ect` (`ECT = Q + T̂ + D`, ≥3 repeats)
6. `failure_recovery_results.csv` — Worker kill & network unplug (detection vs reassignment latency, ≥3 repeats)
7. `scalability_results.csv` — 1, 2, 3+ workers (makespan, speedup, parallel efficiency, throughput)
8. `unseen_scene_results.csv` — Held-out scene excluded from training/selection
9. `energy_cost_results.csv` — Measured kWh via power meter (or explicitly labeled estimates)
10. `ml_evaluation_results.csv` — MAE, RMSE, R², MAPE across Linear Regression, Decision Tree, Random Forest, Gradient Boosting

### Research Formulas
- `Speedup = T_single / T_distributed`
- `Parallel Efficiency (%) = (Speedup / N_workers) × 100`
- `Throughput (frames/s) = Completed_frames / Total_elapsed_time`
- `Task Completion Rate (%) = (Completed_tasks / Total_tasks) × 100`
- `Energy Cost = Energy_kWh × Tariff_per_kWh`
- `ML Scheduling Improvement (%) = ((T_round_robin − T_ml_ect) / T_round_robin) × 100`

Report **mean ± std dev** and individual runs; use paired t-test only when repeated paired trials justify it.

---

## 6. Final Academic Report Structure (B.Tech Capstone)
1. **Abstract** — Problem, distributed LAN master–worker architecture, ML-assisted ECT scheduling, React 19 frontend, and measured summary (fill only after real LAN experiments finish).
2. **Introduction & Problem Statement** — High cost/energy of single-PC Blender rendering and underutilized LAN workstations.
3. **Research Objectives** — Heterogeneous resource utilization, ML render-time prediction, fault tolerance, verified MP4 output.
4. **Literature Survey** — Distributed rendering frameworks (Flamenco, OpenCue, Deadline), ECT/HEFT scheduling, ML runtime prediction.
5. **Existing vs Proposed System** — Comparison table highlighting HTTP pull workers, Redis atomic queue, ML ECT scheduling, Pillow/`ffprobe` validation.
6. **Requirements** — Functional (auth, uploads, jobs, schedulers, recovery, MP4, admin) and non-functional (security, LAN fault tolerance, usability).
7. **Architecture, UML & ER Diagrams** — Master–worker sequence flow, 9 SQLAlchemy tables + `scheduler_state`, React 19 SPA ↔ FastAPI REST.
8. **Modules, Algorithms & ML Methodology** — Static, Round Robin, Resource-Aware, ML-ECT (`Q + T̂ + D`), grouped scene/hardware splits (`seed=42`), raw vs `log1p`/`expm1`.
9. **Dataset Collection, Implementation & Testing** — Benchmark scenes (`Cube`, `BMW27`, `Classroom`, `Cozy Kitchen`, `DOGWALK`), unit/integration/fault tests.
10. **Experimental Results & Comparison** — Insert only verified CSV outputs, plots from `docs/ml/`, and real UI screenshots.
11. **Limitations, Future Work & Conclusion** — Single-master non-HA limitation, `-Y` Blender isolation limits, future HA/RAFT/multi-master, container sandboxing, active-learning retraining.
12. **Verified References** — Blender CLI docs, FastAPI, SQLAlchemy, Redis, Scikit-learn, FFmpeg, Topcuoglu et al. (HEFT/ECT scheduling), Breiman (Random Forests).
