export type UserRole = 'user' | 'admin';

export type JobStatus =
  | 'queued'
  | 'running'
  | 'render_complete'
  | 'assembling'
  | 'completed'
  | 'failed'
  | 'cancelled';

export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';

export type WorkerStatus = 'idle' | 'busy' | 'offline';

export type RenderEngine = 'CYCLES' | 'EEVEE';

export type RenderDevice = 'CPU' | 'GPU' | 'OPTIX' | 'CUDA' | 'AUTO';

export type SchedulerMode = 'static' | 'round_robin' | 'resource_aware' | 'ml_ect';

export interface UserResponse {
  user_id: number;
  name: string;
  email: string;
  role: UserRole;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserResponse;
}

export interface HealthResponse {
  status: string;
  service: string;
  phase: string;
  timestamp: string;
}

export interface ProjectResponse {
  project_id: number;
  user_id: number;
  name: string;
  file_path: string;
  file_size: number;
  created_at: string;
}

export interface ProjectUploadResponse {
  project: ProjectResponse;
  assets_file_path: string | null;
  assets_file_size: number | null;
}

export interface TaskCounts {
  pending: number;
  running: number;
  completed: number;
  failed: number;
  cancelled: number;
}

export interface JobResponse {
  job_id: number;
  project_id: number;
  status: JobStatus;
  frame_start: number;
  frame_end: number;
  frame_step: number;
  frame_count: number;
  fps: number;
  engine: string;
  device: string;
  device_used: string | null;
  samples: number;
  resolution_x: number;
  resolution_y: number;
  scheduler_mode: SchedulerMode | string | null;
  static_ranges: Record<string, unknown> | null;
  scene_features: Record<string, unknown> | null;
  warning_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  task_counts: TaskCounts | null;
}

export interface JobListResponse {
  items: JobResponse[];
  total: number;
  page: number;
  page_size: number;
}

export interface JobCreateRequest {
  project_id: number;
  frame_start: number;
  frame_end: number;
  frame_step: number;
  fps: number;
  engine: RenderEngine;
  device: RenderDevice;
  samples: number;
  resolution_x: number;
  resolution_y: number;
  scheduler_mode: SchedulerMode;
}

export interface JobStartResponse {
  job_id: number;
  status: string;
  scheduler_mode: string;
  enqueued_tasks: number;
  static_ranges: Record<string, unknown> | null;
}

export interface JobAnalyzeResponse {
  job_id: number;
  project_id: number;
  features: Record<string, unknown>;
}

export interface TaskResponse {
  task_id: number;
  job_id: number;
  frame_number: number;
  worker_id: number | null;
  status: TaskStatus;
  retry_count: number;
  duration_seconds: number | null;
  device_used: string | null;
  output_path: string | null;
  error_message: string | null;
}

export interface LatestMetricResponse {
  cpu: number;
  cpu_per_core: number[] | null;
  cpu_freq_mhz: number | null;
  gpu: number | null;
  gpu_name: string | null;
  gpu_vram_used_mb: number | null;
  gpu_vram_total_mb: number | null;
  gpu_temp_c: number | null;
  ram: number;
  ram_total_gb: number | null;
  ram_available_gb: number | null;
  disk_free_gb: number | null;
  network_latency_ms: number | null;
  timestamp: string;
}

export interface WorkerHardware {
  os?: string;
  cpu_model?: string;
  cpu_cores?: number;
  total_ram_gb?: number;
  gpu_model?: string | null;
  gpu_vram_mb?: number | null;
  blender_version?: string;
  cpu_benchmark?: number | null;
  gpu_benchmark?: number | null;
  [key: string]: unknown;
}

export interface WorkerResponse {
  worker_id: number;
  hostname: string;
  ip_address: string;
  hardware: WorkerHardware;
  status: WorkerStatus;
  last_seen: string | null;
  latest_metric: LatestMetricResponse | null;
}

export interface WorkerMetricsHistoryResponse {
  worker_id: number;
  hostname: string;
  status: string;
  retention_hours: number;
  latest: LatestMetricResponse | null;
  history: LatestMetricResponse[];
}

export interface MetricsCleanupResponse {
  deleted_rows: number;
  retention_hours: number;
}

export interface JobWorkerMetric {
  worker_id: number;
  tasks_completed: number;
  busy_time_seconds: number;
  idle_time_seconds: number;
  utilization: number;
}

export interface JobTaskMetric {
  task_id: number;
  frame_number: number;
  worker_id: number | null;
  status: string;
  duration_seconds: number | null;
}

export interface JobExperimentMetricsResponse {
  job_id: number;
  scheduler_mode: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  makespan_seconds: number | null;
  tasks_total: number;
  workers: JobWorkerMetric[];
  tasks: JobTaskMetric[];
}

export interface FrameValidationResponse {
  job_id: number;
  valid: boolean;
  total_checked: number;
  missing_frames: number[];
  corrupt_frames: number[];
  duplicate_frames: number[];
  zero_byte_frames: number[];
  gaps: number[];
  requeued_frames: number[];
  failed_frames: number[];
  errors: string[];
}

export interface VideoAssemblyResponse {
  job_id: number;
  status: string;
  video_path: string;
  checksum: string;
  frame_count: number;
  duration_seconds: number;
  resolution_x: number;
  resolution_y: number;
  codec: string;
  download_url: string;
}

export interface MLPredictRequest {
  task_id: number;
  worker_id: number;
}

export interface MLPredictResponse {
  prediction_id: number;
  task_id: number;
  worker_id: number;
  predicted_time: number;
  model_version: string;
  used_fallback: boolean;
}

export interface MLAccuracySample {
  prediction_id: number;
  task_id: number;
  worker_id: number;
  predicted_time: number;
  actual_time: number;
  model_version: string;
}

export interface MLAccuracyResponse {
  completed_predictions: number;
  mae_seconds: number | null;
  mape_percent: number | null;
  mape_epsilon: number;
  recent_samples: MLAccuracySample[];
}

export interface MLEvaluationResponse {
  available: boolean;
  reason: string | null;
  artifacts: string[];
  metrics: Record<string, unknown> | null;
}

export interface MLFeatureImportanceResponse {
  available: boolean;
  model_version?: string;
  reason?: string;
  features: { feature: string; importance: number }[];
}

export interface JobAttemptResponse {
  attempt_id: number;
  task_id: number;
  frame_number: number;
  worker_id: number | null;
  status: string;
  assigned_scheduler: string | null;
  duration: number | null;
  error: string | null;
  queue_state: Record<string, unknown> | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface ECTDecisionResponse {
  decision_id: number;
  job_id: number;
  task_id: number;
  frame_number: number | null;
  candidate_worker_id: number | null;
  selected_worker_id: number | null;
  is_selected: boolean;
  queue_workload_seconds: number;
  predicted_render_seconds: number;
  transfer_overhead_seconds: number;
  estimated_completion_time: number;
  model_version: string | null;
  decided_at: string;
}

export interface JobFrameItem {
  task_id: number;
  frame_number: number;
  status: string;
  available: boolean;
  size_bytes: number | null;
  preview_url: string | null;
}

export interface AdminUserListResponse {
  items: UserResponse[];
  total: number;
  page: number;
  page_size: number;
}

export interface DependencyProbe {
  name: string;
  available: boolean;
  status: string;
  detail: string;
}

export interface AdminSystemHealthResponse {
  overall: string;
  probes: DependencyProbe[];
}

export interface AdminLogsResponse {
  available: boolean;
  line_count: number;
  lines: string[];
  reason: string | null;
}

export interface AdminStorageResponse {
  buckets: { name: string; file_count: number; total_bytes: number; available: boolean }[];
  total_bytes: number;
}

export interface AdminConfigResponse {
  master_host: string;
  master_port: number;
  master_blender_version: string;
  heartbeat_interval: number;
  heartbeat_check_interval: number;
  worker_timeout: number;
  max_retries: number;
  task_timeout_min_seconds: number;
  task_timeout_multiplier: number;
  ffmpeg_timeout_seconds: number;
  video_codec: string;
  video_pix_fmt: string;
  scheduler_mode: string;
  worker_max_cpu_percent: number;
  worker_min_free_ram_gb: number;
  metrics_retention_hours: number;
  max_upload_mb: number;
  cors_origins: string[];
  ml_min_prediction_seconds: number;
  ml_default_overhead_d_seconds: number;
  ml_mape_epsilon: number;
}

export interface DatasetSummaryResponse {
  available: boolean;
  filename: string;
  reason: string | null;
  row_count: number;
  duplicate_rows: number;
  columns: string[];
  scene_counts: Record<string, number>;
  missing_value_counts: Record<string, number>;
  sample_rows: Record<string, string>[];
}

export interface ExperimentFileSummary {
  filename: string;
  available: boolean;
  format: string;
  size_bytes: number | null;
  row_count: number | null;
  columns: string[];
}

export interface ExperimentsListResponse {
  items: ExperimentFileSummary[];
  available_count: number;
}

export type AppRoute =
  | 'landing'
  | 'login'
  | 'register'
  | 'dashboard'
  | 'upload'
  | 'configure'
  | 'live'
  | 'workers'
  | 'history'
  | 'ml-analytics'
  | 'scheduler-ect'
  | 'comparison'
  | 'dataset'
  | 'fault-tolerance'
  | 'results'
  | 'admin'
  | 'settings';
