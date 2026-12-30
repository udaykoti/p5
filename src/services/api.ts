import type {
  AdminConfigResponse,
  AdminLogsResponse,
  AdminStorageResponse,
  AdminSystemHealthResponse,
  AdminUserListResponse,
  DatasetSummaryResponse,
  ECTDecisionResponse,
  ExperimentsListResponse,
  FrameValidationResponse,
  HealthResponse,
  JobAnalyzeResponse,
  JobAttemptResponse,
  JobCreateRequest,
  JobExperimentMetricsResponse,
  JobFrameItem,
  JobListResponse,
  JobResponse,
  JobStartResponse,
  MetricsCleanupResponse,
  MLAccuracyResponse,
  MLEvaluationResponse,
  MLFeatureImportanceResponse,
  MLPredictRequest,
  MLPredictResponse,
  ProjectResponse,
  ProjectUploadResponse,
  SchedulerMode,
  TaskResponse,
  TokenResponse,
  UserResponse,
  UserRole,
  VideoAssemblyResponse,
  WorkerMetricsHistoryResponse,
  WorkerResponse,
} from '../types/api';
import {
  apiDownloadAuthorizedBlob,
  apiRequest,
  apiUploadWithProgress,
  setAuthToken,
} from './apiClient';

export const healthApi = {
  check: () => apiRequest<HealthResponse>('/health', { auth: false, timeoutMs: 5000, retries: 0 }),
};

export const authApi = {
  register: (payload: { name: string; email: string; password: string }) =>
    apiRequest<UserResponse>('/auth/register', { method: 'POST', body: payload, auth: false }),
  login: async (payload: { email: string; password: string }) => {
    const res = await apiRequest<TokenResponse>('/auth/login', {
      method: 'POST',
      body: payload,
      auth: false,
    });
    setAuthToken(res.access_token);
    return res;
  },
  me: () => apiRequest<UserResponse>('/auth/me', { auth: true }),
  updateMe: (name: string) =>
    apiRequest<UserResponse>('/auth/me', { method: 'PATCH', body: { name } }),
  changePassword: (current_password: string, new_password: string) =>
    apiRequest<{ updated: boolean }>('/auth/change-password', {
      method: 'POST',
      body: { current_password, new_password },
    }),
  logout: () => {
    setAuthToken(null);
  },
};

export const projectApi = {
  list: () => apiRequest<ProjectResponse[]>('/projects'),
  get: (projectId: number) => apiRequest<ProjectResponse>(`/projects/${projectId}`),
  upload: (
    params: { name: string; blendFile: File; assetsZip?: File | null },
    onProgress?: (percent: number) => void,
  ) => {
    const fd = new FormData();
    fd.append('name', params.name.trim());
    fd.append('blend_file', params.blendFile);
    if (params.assetsZip) {
      fd.append('assets_zip', params.assetsZip);
    }
    return apiUploadWithProgress<ProjectUploadResponse>('/projects/upload', fd, onProgress);
  },
};

export const jobApi = {
  list: (page = 1, pageSize = 20) =>
    apiRequest<JobListResponse>(`/jobs?page=${page}&page_size=${pageSize}`),
  get: (jobId: number) => apiRequest<JobResponse>(`/jobs/${jobId}`),
  create: (payload: JobCreateRequest) =>
    apiRequest<JobResponse>('/jobs', { method: 'POST', body: payload }),
  start: (jobId: number, schedulerMode?: SchedulerMode) => {
    const qs = schedulerMode ? `?scheduler_mode=${encodeURIComponent(schedulerMode)}` : '';
    return apiRequest<JobStartResponse>(`/jobs/${jobId}/start${qs}`, { method: 'POST' });
  },
  renderLocal: (jobId: number) =>
    apiRequest<{ job_id: number; status: string; tasks_total: number; message: string }>(
      `/jobs/${jobId}/render-local`,
      { method: 'POST' },
    ),
  analyze: (jobId: number) =>
    apiRequest<JobAnalyzeResponse>(`/jobs/${jobId}/analyze`, { method: 'POST', timeoutMs: 120000 }),
  cancel: (jobId: number) =>
    apiRequest<JobResponse>(`/jobs/${jobId}/cancel`, { method: 'POST' }),
  tasks: (jobId: number) => apiRequest<TaskResponse[]>(`/jobs/${jobId}/tasks`),
  attempts: (jobId: number) => apiRequest<JobAttemptResponse[]>(`/jobs/${jobId}/attempts`),
  ectDecisions: (jobId: number, limit = 200) =>
    apiRequest<ECTDecisionResponse[]>(`/jobs/${jobId}/ect-decisions?limit=${limit}`),
  frames: (jobId: number) => apiRequest<JobFrameItem[]>(`/jobs/${jobId}/frames`),
  fetchFrameBlob: (jobId: number, frameNumber: number) =>
    apiDownloadAuthorizedBlob(`/jobs/${jobId}/frames/${frameNumber}`),
  metrics: (jobId: number) =>
    apiRequest<JobExperimentMetricsResponse>(`/jobs/${jobId}/metrics`),
  validateFrames: (jobId: number, autoRequeue = true) =>
    apiRequest<FrameValidationResponse>(
      `/jobs/${jobId}/validate-frames?auto_requeue=${autoRequeue ? 'true' : 'false'}`,
      { method: 'POST', timeoutMs: 120000 },
    ),
  assembleVideo: (jobId: number) =>
    apiRequest<VideoAssemblyResponse>(`/jobs/${jobId}/assemble-video`, {
      method: 'POST',
      timeoutMs: 300000,
    }),
  downloadVideo: (jobId: number) => apiDownloadAuthorizedBlob(`/jobs/${jobId}/download`),
};

export const workerApi = {
  list: () => apiRequest<WorkerResponse[]>('/workers'),
  metricsHistory: (workerId: number, limit = 120) =>
    apiRequest<WorkerMetricsHistoryResponse>(`/workers/${workerId}/metrics?limit=${limit}`),
  cleanupMetrics: () =>
    apiRequest<MetricsCleanupResponse>('/workers/metrics/cleanup', { method: 'POST' }),
};

export const mlApi = {
  accuracy: () => apiRequest<MLAccuracyResponse>('/ml/accuracy'),
  evaluation: () => apiRequest<MLEvaluationResponse>('/ml/evaluation'),
  featureImportance: () => apiRequest<MLFeatureImportanceResponse>('/ml/feature-importance'),
  predict: (payload: MLPredictRequest) =>
    apiRequest<MLPredictResponse>('/ml/predict', { method: 'POST', body: payload }),
};

export const adminApi = {
  users: (page = 1, pageSize = 25) =>
    apiRequest<AdminUserListResponse>(`/admin/users?page=${page}&page_size=${pageSize}`),
  updateRole: (userId: number, role: UserRole) =>
    apiRequest<UserResponse>(`/admin/users/${userId}/role`, { method: 'PATCH', body: { role } }),
  removeWorker: (workerId: number) =>
    apiRequest<{ deleted: boolean; worker_id: number }>(`/admin/workers/${workerId}`, {
      method: 'DELETE',
    }),
  systemHealth: () => apiRequest<AdminSystemHealthResponse>('/admin/system-health'),
  logs: (lines = 100) => apiRequest<AdminLogsResponse>(`/admin/logs?lines=${lines}`),
  config: () => apiRequest<AdminConfigResponse>('/admin/config'),
  storage: () => apiRequest<AdminStorageResponse>('/admin/storage'),
};

export const researchApi = {
  dataset: (limit = 50) => apiRequest<DatasetSummaryResponse>(`/research/dataset?limit=${limit}`),
  downloadDataset: () => apiDownloadAuthorizedBlob('/research/dataset/download'),
  experiments: () => apiRequest<ExperimentsListResponse>('/research/experiments'),
  experimentArtifact: (filename: string, limit = 100) =>
    apiRequest<{
      available: boolean;
      filename: string;
      format?: string;
      columns?: string[];
      rows?: Record<string, string>[];
      data?: unknown;
      reason?: string;
    }>(`/research/experiments/${encodeURIComponent(filename)}?limit=${limit}`),
};
