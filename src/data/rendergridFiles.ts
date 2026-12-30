import type { ProjectFileEntry } from '../types/setup';

import gitignoreContent from '../../RenderGrid-AI/.gitignore?raw';
import envExampleContent from '../../RenderGrid-AI/.env.example?raw';
import workerEnvExampleContent from '../../RenderGrid-AI/worker/.env.worker.example?raw';
import requirementsContent from '../../RenderGrid-AI/requirements.txt?raw';
import readmeContent from '../../RenderGrid-AI/README.md?raw';
import alembicIniContent from '../../RenderGrid-AI/alembic.ini?raw';
import alembicEnvContent from '../../RenderGrid-AI/alembic/env.py?raw';
import alembicMigrationContent from '../../RenderGrid-AI/alembic/versions/0001_initial_schema.py?raw';
import alembicMigration2Content from '../../RenderGrid-AI/alembic/versions/0002_phase3_analysis_and_durations.py?raw';
import alembicMigration3Content from '../../RenderGrid-AI/alembic/versions/0003_phase4_render_complete_status.py?raw';
import alembicMigration4Content from '../../RenderGrid-AI/alembic/versions/0004_phase5_scheduling_and_metrics.py?raw';

import backendConfigContent from '../../RenderGrid-AI/backend/config.py?raw';
import backendLoggingContent from '../../RenderGrid-AI/backend/logging_config.py?raw';
import backendDbSessionContent from '../../RenderGrid-AI/backend/database/session.py?raw';
import backendEnumsContent from '../../RenderGrid-AI/backend/models/enums.py?raw';
import backendTablesContent from '../../RenderGrid-AI/backend/models/tables.py?raw';
import backendSchemasCommonContent from '../../RenderGrid-AI/backend/schemas/common.py?raw';
import backendSchemasAuthContent from '../../RenderGrid-AI/backend/schemas/auth.py?raw';
import backendSchemasProjectContent from '../../RenderGrid-AI/backend/schemas/project.py?raw';
import backendSchemasJobContent from '../../RenderGrid-AI/backend/schemas/job.py?raw';
import backendSchemasWorkerContent from '../../RenderGrid-AI/backend/schemas/worker.py?raw';
import backendErrorsContent from '../../RenderGrid-AI/backend/services/errors.py?raw';
import backendSecurityContent from '../../RenderGrid-AI/backend/services/security.py?raw';
import backendRedisContent from '../../RenderGrid-AI/backend/services/redis_client.py?raw';
import backendChecksumContent from '../../RenderGrid-AI/backend/services/checksum_service.py?raw';
import backendQueueContent from '../../RenderGrid-AI/backend/services/queue_service.py?raw';
import backendWorkerStateContent from '../../RenderGrid-AI/backend/services/worker_state.py?raw';
import backendMetricsServiceContent from '../../RenderGrid-AI/backend/services/metrics_service.py?raw';
import backendWorkerServiceContent from '../../RenderGrid-AI/backend/services/worker_service.py?raw';
import backendStatusContent from '../../RenderGrid-AI/backend/services/status_service.py?raw';
import backendAuthServiceContent from '../../RenderGrid-AI/backend/services/auth_service.py?raw';
import backendStorageServiceContent from '../../RenderGrid-AI/backend/services/storage_service.py?raw';
import backendJobServiceContent from '../../RenderGrid-AI/backend/services/job_service.py?raw';
import backendLocalRenderContent from '../../RenderGrid-AI/backend/services/local_render_service.py?raw';
import backendDepsContent from '../../RenderGrid-AI/backend/api/deps.py?raw';
import backendApiAuthContent from '../../RenderGrid-AI/backend/api/auth.py?raw';
import backendApiProjectsContent from '../../RenderGrid-AI/backend/api/projects.py?raw';
import backendApiJobsContent from '../../RenderGrid-AI/backend/api/jobs.py?raw';
import backendApiWorkersContent from '../../RenderGrid-AI/backend/api/workers.py?raw';
import backendApiTasksContent from '../../RenderGrid-AI/backend/api/tasks.py?raw';
import backendMainContent from '../../RenderGrid-AI/backend/main.py?raw';

import schedBaseContent from '../../RenderGrid-AI/backend/scheduler/base.py?raw';
import schedStaticContent from '../../RenderGrid-AI/backend/scheduler/static_scheduler.py?raw';
import schedRRContent from '../../RenderGrid-AI/backend/scheduler/round_robin_scheduler.py?raw';
import schedRAContent from '../../RenderGrid-AI/backend/scheduler/resource_aware_scheduler.py?raw';
import schedRegistryContent from '../../RenderGrid-AI/backend/scheduler/registry.py?raw';

import workerAgentContent from '../../RenderGrid-AI/worker/worker_agent.py?raw';
import resourceMonitorContent from '../../RenderGrid-AI/worker/resource_monitor.py?raw';
import blenderExecutorContent from '../../RenderGrid-AI/worker/blender_executor.py?raw';
import workerCheckMasterContent from '../../RenderGrid-AI/worker/check_master.py?raw';
import runExperimentContent from '../../RenderGrid-AI/experiments/run_experiment.py?raw';

import scenesMdContent from '../../RenderGrid-AI/datasets/scenes/SCENES.md?raw';
import genSyntheticContent from '../../RenderGrid-AI/machine_learning/generate_synthetic_scenes.py?raw';
import addCamAnimContent from '../../RenderGrid-AI/machine_learning/add_camera_animation.py?raw';
import collectDataContent from '../../RenderGrid-AI/machine_learning/collect_data.py?raw';
import mlPreprocessContent from '../../RenderGrid-AI/machine_learning/preprocessing.py?raw';
import datasetReportContent from '../../RenderGrid-AI/machine_learning/dataset_report.py?raw';
import mlTrainContent from '../../RenderGrid-AI/machine_learning/train_model.py?raw';
import mlEvalContent from '../../RenderGrid-AI/machine_learning/evaluate_model.py?raw';

import applySettingsScriptContent from '../../RenderGrid-AI/render_engine/blender_scripts/apply_render_settings.py?raw';
import analyzeSceneScriptContent from '../../RenderGrid-AI/render_engine/blender_scripts/analyze_scene.py?raw';
import blenderRunnerContent from '../../RenderGrid-AI/render_engine/blender_runner.py?raw';
import sceneAnalyzerContent from '../../RenderGrid-AI/render_engine/scene_analyzer.py?raw';
import assetValidatorContent from '../../RenderGrid-AI/render_engine/asset_validator.py?raw';
import frameValidatorContent from '../../RenderGrid-AI/render_engine/frame_validator.py?raw';
import videoGeneratorContent from '../../RenderGrid-AI/render_engine/video_generator.py?raw';

import runWorkerShContent from '../../RenderGrid-AI/scripts/run_worker.sh?raw';
import runWorkerPs1Content from '../../RenderGrid-AI/scripts/run_worker.ps1?raw';
import checkEnvContent from '../../RenderGrid-AI/scripts/check_env.py?raw';
import createTestSceneContent from '../../RenderGrid-AI/scripts/create_test_scene.py?raw';
import verifyRenderOutputContent from '../../RenderGrid-AI/scripts/verify_render_output.py?raw';
import conftestContent from '../../RenderGrid-AI/tests/conftest.py?raw';
import testHealthContent from '../../RenderGrid-AI/tests/test_health.py?raw';
import testPhase2Content from '../../RenderGrid-AI/tests/test_phase2_api.py?raw';
import testPhase3Content from '../../RenderGrid-AI/tests/test_phase3_render_engine.py?raw';
import testPhase4Content from '../../RenderGrid-AI/tests/test_phase4_distributed.py?raw';
import testPhase5Content from '../../RenderGrid-AI/tests/test_phase5_scheduling.py?raw';
import testPhase6Content from '../../RenderGrid-AI/tests/test_phase6_data_pipeline.py?raw';
import buildCubeSceneContent from '../../RenderGrid-AI/tests/assets/build_cube_scene.py?raw';
import postmanContent from '../../RenderGrid-AI/docs/RenderGrid-AI-Phase2.postman_collection.json?raw';
import frontendAppContent from '../../RenderGrid-AI/frontend/app.py?raw';

export const PROJECT_FILES: ProjectFileEntry[] = [
  { path: 'RenderGrid-AI/.gitignore', order: 1, category: 'config', language: 'gitignore', summary: 'Excludes venvs, .env, storage outputs, *.db, saved models, rendered frames, and logs.', content: gitignoreContent },
  { path: 'RenderGrid-AI/.env.example', order: 2, category: 'config', language: 'ini', summary: 'Master environment template including Phase 5 scheduler mode, thresholds, and weights.', content: envExampleContent },
  { path: 'RenderGrid-AI/worker/.env.worker.example', order: 3, category: 'config', language: 'ini', summary: 'Worker-only environment template (MASTER_URL, WORKER_TOKEN, STORAGE_DIR, BLENDER_PATH).', content: workerEnvExampleContent },
  { path: 'RenderGrid-AI/requirements.txt', order: 4, category: 'config', language: 'text', summary: 'Pinned Python 3.11 dependencies including nvidia-ml-py and matplotlib.', content: requirementsContent },
  { path: 'RenderGrid-AI/backend/config.py', order: 5, category: 'code', language: 'python', summary: 'Strict .env loader with zero hardcoded fallback values.', content: backendConfigContent },
  { path: 'RenderGrid-AI/backend/logging_config.py', order: 6, category: 'code', language: 'python', summary: 'Shared timestamped logger writing to console and logs/app.log.', content: backendLoggingContent },
  { path: 'RenderGrid-AI/backend/database/session.py', order: 7, category: 'code', language: 'python', summary: 'SQLAlchemy 2.x engine, Base, get_db dependency, and SQLite FK pragma.', content: backendDbSessionContent },
  { path: 'RenderGrid-AI/backend/models/enums.py', order: 8, category: 'code', language: 'python', summary: 'Enums including JobStatus.RENDER_COMPLETE.', content: backendEnumsContent },
  { path: 'RenderGrid-AI/backend/models/tables.py', order: 9, category: 'code', language: 'python', summary: 'ORM tables including expanded ResourceMetric, TaskAttempt tracking, and SchedulerState.', content: backendTablesContent },
  { path: 'RenderGrid-AI/backend/scheduler/base.py', order: 10, category: 'code', language: 'python', summary: 'Abstract Scheduler ABC, snapshots, and shared eligibility filter.', content: schedBaseContent },
  { path: 'RenderGrid-AI/backend/scheduler/static_scheduler.py', order: 11, category: 'code', language: 'python', summary: 'Baseline 1: equal contiguous frame range scheduler.', content: schedStaticContent },
  { path: 'RenderGrid-AI/backend/scheduler/round_robin_scheduler.py', order: 12, category: 'code', language: 'python', summary: 'Baseline 2: persistent Round Robin scheduler skipping ineligible workers.', content: schedRRContent },
  { path: 'RenderGrid-AI/backend/scheduler/resource_aware_scheduler.py', order: 13, category: 'code', language: 'python', summary: 'Baseline 3: non-ML resource-aware ECT scheduler with configurable weights.', content: schedRAContent },
  { path: 'RenderGrid-AI/backend/scheduler/registry.py', order: 14, category: 'code', language: 'python', summary: 'Registry mapping static, round_robin, and resource_aware modes.', content: schedRegistryContent },
  { path: 'RenderGrid-AI/backend/services/worker_state.py', order: 15, category: 'code', language: 'python', summary: 'Worker state machine transitions and CPU/RAM usage policy check.', content: backendWorkerStateContent },
  { path: 'RenderGrid-AI/backend/services/metrics_service.py', order: 16, category: 'code', language: 'python', summary: 'Metrics retention cleanup, history lookup, and job makespan/utilisation calculator.', content: backendMetricsServiceContent },
  { path: 'RenderGrid-AI/backend/services/worker_service.py', order: 17, category: 'code', language: 'python', summary: 'Scheduler-aware atomic task claiming, telemetry ingestion, and PNG completion.', content: backendWorkerServiceContent },
  { path: 'RenderGrid-AI/backend/services/queue_service.py', order: 18, category: 'code', language: 'python', summary: 'FCFS Redis task ID queue.', content: backendQueueContent },
  { path: 'RenderGrid-AI/backend/services/checksum_service.py', order: 19, category: 'code', language: 'python', summary: 'Streaming SHA-256 checksum helper.', content: backendChecksumContent },
  { path: 'RenderGrid-AI/backend/services/errors.py', order: 20, category: 'code', language: 'python', summary: 'AppError hierarchy and global FastAPI JSON exception handlers.', content: backendErrorsContent },
  { path: 'RenderGrid-AI/backend/services/security.py', order: 21, category: 'code', language: 'python', summary: 'bcrypt password hashing and PyJWT helpers.', content: backendSecurityContent },
  { path: 'RenderGrid-AI/backend/services/redis_client.py', order: 22, category: 'code', language: 'python', summary: 'Redis client factory configured from REDIS_URL.', content: backendRedisContent },
  { path: 'RenderGrid-AI/backend/services/status_service.py', order: 23, category: 'code', language: 'python', summary: 'Allowed status transitions for jobs and tasks.', content: backendStatusContent },
  { path: 'RenderGrid-AI/backend/services/auth_service.py', order: 24, category: 'code', language: 'python', summary: 'User registration and JWT login service.', content: backendAuthServiceContent },
  { path: 'RenderGrid-AI/backend/services/storage_service.py', order: 25, category: 'code', language: 'python', summary: 'Safe .blend/ZIP storage with magic-byte and path checks.', content: backendStorageServiceContent },
  { path: 'RenderGrid-AI/backend/services/job_service.py', order: 26, category: 'code', language: 'python', summary: 'Job CRUD, task generation, cancellation, and scheduler_mode persistence.', content: backendJobServiceContent },
  { path: 'RenderGrid-AI/backend/services/local_render_service.py', order: 27, category: 'code', language: 'python', summary: 'Sequential local render runner.', content: backendLocalRenderContent },
  { path: 'RenderGrid-AI/backend/schemas/common.py', order: 28, category: 'code', language: 'python', summary: 'Shared JSON error envelope and health schema.', content: backendSchemasCommonContent },
  { path: 'RenderGrid-AI/backend/schemas/auth.py', order: 29, category: 'code', language: 'python', summary: 'Auth request/response schemas.', content: backendSchemasAuthContent },
  { path: 'RenderGrid-AI/backend/schemas/project.py', order: 30, category: 'code', language: 'python', summary: 'Project metadata schemas.', content: backendSchemasProjectContent },
  { path: 'RenderGrid-AI/backend/schemas/job.py', order: 31, category: 'code', language: 'python', summary: 'Job schemas with optional scheduler_mode and static_ranges.', content: backendSchemasJobContent },
  { path: 'RenderGrid-AI/backend/schemas/worker.py', order: 32, category: 'code', language: 'python', summary: 'Worker telemetry, retention cleanup, and experiment metrics schemas.', content: backendSchemasWorkerContent },
  { path: 'RenderGrid-AI/backend/api/deps.py', order: 33, category: 'code', language: 'python', summary: 'JWT, admin, and constant-time X-Worker-Token dependencies.', content: backendDepsContent },
  { path: 'RenderGrid-AI/backend/api/auth.py', order: 34, category: 'code', language: 'python', summary: 'Auth API routes.', content: backendApiAuthContent },
  { path: 'RenderGrid-AI/backend/api/projects.py', order: 35, category: 'code', language: 'python', summary: 'Project upload, list, and worker SHA-256 download routes.', content: backendApiProjectsContent },
  { path: 'RenderGrid-AI/backend/api/jobs.py', order: 36, category: 'code', language: 'python', summary: 'Job routes including /start (static ranges) and /metrics.', content: backendApiJobsContent },
  { path: 'RenderGrid-AI/backend/api/workers.py', order: 37, category: 'code', language: 'python', summary: 'Worker register, heartbeat, list, /metrics, and /metrics/cleanup routes.', content: backendApiWorkersContent },
  { path: 'RenderGrid-AI/backend/api/tasks.py', order: 38, category: 'code', language: 'python', summary: 'Atomic claim, complete, and fail/re-queue routes.', content: backendApiTasksContent },
  { path: 'RenderGrid-AI/backend/main.py', order: 39, category: 'code', language: 'python', summary: 'FastAPI app (v0.5.0) mounting all routers and explicit CORS.', content: backendMainContent },
  { path: 'RenderGrid-AI/worker/resource_monitor.py', order: 40, category: 'code', language: 'python', summary: 'Full CPU/RAM/disk/latency/NVML GPU monitor and startup benchmarks.', content: resourceMonitorContent },
  { path: 'RenderGrid-AI/worker/worker_agent.py', order: 41, category: 'code', language: 'python', summary: 'HTTP pull worker agent with SHA-256 cache and full telemetry heartbeats.', content: workerAgentContent },
  { path: 'RenderGrid-AI/worker/blender_executor.py', order: 42, category: 'code', language: 'python', summary: 'Worker re-export of render_frame().', content: blenderExecutorContent },
  { path: 'RenderGrid-AI/worker/check_master.py', order: 43, category: 'code', language: 'python', summary: 'LAN /health connectivity check script.', content: workerCheckMasterContent },
  { path: 'RenderGrid-AI/experiments/run_experiment.py', order: 44, category: 'code', language: 'python', summary: 'Runs static, round_robin, and resource_aware repeats and exports CSV.', content: runExperimentContent },
  { path: 'RenderGrid-AI/datasets/scenes/SCENES.md', order: 45, category: 'config', language: 'markdown', summary: 'Scene inventory and licence verification table.', content: scenesMdContent },
  { path: 'RenderGrid-AI/machine_learning/generate_synthetic_scenes.py', order: 46, category: 'code', language: 'python', summary: 'Generates 15–20 diverse animated synthetic .blend scenes.', content: genSyntheticContent },
  { path: 'RenderGrid-AI/machine_learning/add_camera_animation.py', order: 47, category: 'code', language: 'python', summary: 'Adds camera orbit animation to static .blend scenes.', content: addCamAnimContent },
  { path: 'RenderGrid-AI/machine_learning/collect_data.py', order: 48, category: 'code', language: 'python', summary: 'Resumable real-render collector with pilot, warm-ups, cooldown, and separate overhead D.', content: collectDataContent },
  { path: 'RenderGrid-AI/machine_learning/preprocessing.py', order: 49, category: 'code', language: 'python', summary: 'Strict schema validation, GPU sentinel, IQR flags, encoder, and leakage-safe splits.', content: mlPreprocessContent },
  { path: 'RenderGrid-AI/machine_learning/dataset_report.py', order: 50, category: 'code', language: 'python', summary: 'Dataset summary JSON and matplotlib histograms/boxplots in docs/dataset/.', content: datasetReportContent },
  { path: 'RenderGrid-AI/alembic/versions/0001_initial_schema.py', order: 51, category: 'code', language: 'python', summary: 'Initial 9-table migration.', content: alembicMigrationContent },
  { path: 'RenderGrid-AI/alembic/versions/0002_phase3_analysis_and_durations.py', order: 52, category: 'code', language: 'python', summary: 'Phase 3 scene analysis & duration columns migration.', content: alembicMigration2Content },
  { path: 'RenderGrid-AI/alembic/versions/0003_phase4_render_complete_status.py', order: 53, category: 'code', language: 'python', summary: 'Phase 4 render_complete enum migration.', content: alembicMigration3Content },
  { path: 'RenderGrid-AI/alembic/versions/0004_phase5_scheduling_and_metrics.py', order: 54, category: 'code', language: 'python', summary: 'Phase 5 detailed metrics, scheduler columns, and scheduler_state table.', content: alembicMigration4Content },
  { path: 'RenderGrid-AI/alembic.ini', order: 55, category: 'config', language: 'ini', summary: 'Alembic configuration.', content: alembicIniContent },
  { path: 'RenderGrid-AI/alembic/env.py', order: 56, category: 'code', language: 'python', summary: 'Alembic migration environment.', content: alembicEnvContent },
  { path: 'RenderGrid-AI/render_engine/blender_runner.py', order: 57, category: 'code', language: 'python', summary: 'Decoupled safe headless Blender executor.', content: blenderRunnerContent },
  { path: 'RenderGrid-AI/render_engine/blender_scripts/apply_render_settings.py', order: 58, category: 'code', language: 'python', summary: 'Blender-side render settings & CPU/GPU fallback script.', content: applySettingsScriptContent },
  { path: 'RenderGrid-AI/render_engine/blender_scripts/analyze_scene.py', order: 59, category: 'code', language: 'python', summary: 'Blender-side scene analysis script.', content: analyzeSceneScriptContent },
  { path: 'RenderGrid-AI/render_engine/scene_analyzer.py', order: 60, category: 'code', language: 'python', summary: 'Scene analyzer runner.', content: sceneAnalyzerContent },
  { path: 'RenderGrid-AI/render_engine/asset_validator.py', order: 61, category: 'code', language: 'python', summary: 'Asset & ZIP central-directory validator.', content: assetValidatorContent },
  { path: 'RenderGrid-AI/render_engine/frame_validator.py', order: 62, category: 'code', language: 'python', summary: 'Stdlib PNG integrity check.', content: frameValidatorContent },
  { path: 'RenderGrid-AI/scripts/run_worker.sh', order: 63, category: 'config', language: 'bash', summary: 'Linux/macOS worker launcher.', content: runWorkerShContent },
  { path: 'RenderGrid-AI/scripts/run_worker.ps1', order: 64, category: 'config', language: 'powershell', summary: 'Windows worker launcher.', content: runWorkerPs1Content },
  { path: 'RenderGrid-AI/scripts/check_env.py', order: 65, category: 'code', language: 'python', summary: 'Environment verification tool.', content: checkEnvContent },
  { path: 'RenderGrid-AI/scripts/create_test_scene.py', order: 66, category: 'code', language: 'python', summary: 'Cube test scene generator.', content: createTestSceneContent },
  { path: 'RenderGrid-AI/scripts/verify_render_output.py', order: 67, category: 'code', language: 'python', summary: 'Frame output verifier.', content: verifyRenderOutputContent },
  { path: 'RenderGrid-AI/tests/conftest.py', order: 68, category: 'code', language: 'python', summary: 'Pytest fixtures with Phase 1–5 env defaults.', content: conftestContent },
  { path: 'RenderGrid-AI/tests/test_health.py', order: 69, category: 'code', language: 'python', summary: '/health test (phase 5).', content: testHealthContent },
  { path: 'RenderGrid-AI/tests/test_phase2_api.py', order: 70, category: 'code', language: 'python', summary: 'Phase 2 API & RBAC tests.', content: testPhase2Content },
  { path: 'RenderGrid-AI/tests/test_phase3_render_engine.py', order: 71, category: 'code', language: 'python', summary: 'Phase 3 render engine tests.', content: testPhase3Content },
  { path: 'RenderGrid-AI/tests/test_phase4_distributed.py', order: 72, category: 'code', language: 'python', summary: 'Phase 4 distributed worker & atomic claim tests.', content: testPhase4Content },
  { path: 'RenderGrid-AI/tests/test_phase5_scheduling.py', order: 73, category: 'code', language: 'python', summary: 'Phase 5 state machine, schedulers, retention, and metrics tests.', content: testPhase5Content },
  { path: 'RenderGrid-AI/tests/test_phase6_data_pipeline.py', order: 74, category: 'code', language: 'python', summary: 'Phase 6 schema, GPU sentinel, outlier, split, and resume tests.', content: testPhase6Content },
  { path: 'RenderGrid-AI/tests/assets/build_cube_scene.py', order: 75, category: 'code', language: 'python', summary: 'Generates tiny_cube.blend via Blender CLI.', content: buildCubeSceneContent },
  { path: 'RenderGrid-AI/docs/RenderGrid-AI-Phase2.postman_collection.json', order: 76, category: 'config', language: 'json', summary: 'Postman collection.', content: postmanContent },
  { path: 'RenderGrid-AI/README.md', order: 77, category: 'config', language: 'markdown', summary: 'Phase 1–6 documentation and checklists.', content: readmeContent },
  { path: 'RenderGrid-AI/machine_learning/train_model.py', order: 78, category: 'placeholder', language: 'python', summary: 'Placeholder for Phase 7 Random Forest training.', content: mlTrainContent },
  { path: 'RenderGrid-AI/machine_learning/evaluate_model.py', order: 79, category: 'placeholder', language: 'python', summary: 'Placeholder for Phase 7 model evaluation.', content: mlEvalContent },
  { path: 'RenderGrid-AI/render_engine/video_generator.py', order: 80, category: 'placeholder', language: 'python', summary: 'Placeholder for future FFmpeg video assembly.', content: videoGeneratorContent },
  { path: 'RenderGrid-AI/frontend/app.py', order: 81, category: 'placeholder', language: 'python', summary: 'Placeholder for future Streamlit dashboard.', content: frontendAppContent },
];

export const FOLDER_TREE_TEXT = `RenderGrid-AI/
├── alembic/versions/   (0001 -> 0002 -> 0003 -> 0004_phase5_scheduling_and_metrics)
├── backend/
│   ├── scheduler/      (base, static_scheduler, round_robin_scheduler, resource_aware_scheduler, registry)
│   ├── api/            (deps, auth, projects, jobs, workers, tasks)
│   ├── services/       (worker_state, metrics_service, worker_service, queue_service, ...)
│   ├── models/         (enums, tables + SchedulerState)
│   └── schemas/        (common, auth, project, job, worker)
├── worker/             (.env.worker.example, resource_monitor, worker_agent, blender_executor, check_master)
├── experiments/        (run_experiment.py)
├── datasets/scenes/    (SCENES.md)
├── machine_learning/   (generate_synthetic_scenes, add_camera_animation, collect_data, preprocessing, dataset_report, placeholders)
├── render_engine/      (blender_runner, scene_analyzer, asset_validator, frame_validator, blender_scripts/)
├── scripts/            (run_worker.sh, run_worker.ps1, check_env, create_test_scene, verify_render_output)
├── tests/              (conftest, test_health, test_phase2..6)
├── docs/               (RenderGrid-AI-Phase2.postman_collection.json)
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md`;
