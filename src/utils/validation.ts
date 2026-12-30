import type { JobCreateRequest, JobResponse, TaskCounts } from '../types/api';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const UPPER_RE = /[A-Z]/;
const LOWER_RE = /[a-z]/;
const DIGIT_RE = /\d/;

export interface FieldErrors {
  [field: string]: string;
}

export function validateEmail(email: string): string | null {
  const trimmed = email.trim();
  if (!trimmed) return 'Email address is required.';
  if (!EMAIL_RE.test(trimmed)) return 'Enter a valid email address.';
  return null;
}

export function validatePasswordStrength(password: string): string | null {
  if (!password) return 'Password is required.';
  if (password.length < 8) return 'Password must be at least 8 characters long.';
  if (!UPPER_RE.test(password)) return 'Include at least one uppercase letter.';
  if (!LOWER_RE.test(password)) return 'Include at least one lowercase letter.';
  if (!DIGIT_RE.test(password)) return 'Include at least one number.';
  return null;
}

export function validateRegistrationForm(input: {
  name: string;
  email: string;
  password: string;
  confirmPassword: string;
}): FieldErrors {
  const errors: FieldErrors = {};
  const cleanedName = input.name.trim();
  if (cleanedName.length < 2) {
    errors.name = 'Name must be at least 2 characters.';
  } else if (cleanedName.length > 120) {
    errors.name = 'Name must be 120 characters or fewer.';
  }

  const emailErr = validateEmail(input.email);
  if (emailErr) errors.email = emailErr;

  const pwErr = validatePasswordStrength(input.password);
  if (pwErr) errors.password = pwErr;

  if (input.confirmPassword !== input.password) {
    errors.confirmPassword = 'Passwords do not match.';
  }
  return errors;
}

export function validateLoginForm(input: { email: string; password: string }): FieldErrors {
  const errors: FieldErrors = {};
  const emailErr = validateEmail(input.email);
  if (emailErr) errors.email = emailErr;
  if (!input.password) errors.password = 'Password is required.';
  return errors;
}

export function validateApiBaseUrl(rawUrl: string): string | null {
  const trimmed = rawUrl.trim();
  if (!trimmed) return 'API base URL is required.';
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return 'URL must start with http:// or https://.';
    }
    return null;
  } catch {
    return 'Enter a valid HTTP or HTTPS URL (for example, http://127.0.0.1:8000).';
  }
}

export function validateProjectUpload(input: {
  name: string;
  blendFile: { name: string; size: number } | null;
  assetsZip?: { name: string; size: number } | null;
  maxUploadMb?: number;
}): FieldErrors {
  const errors: FieldErrors = {};
  const maxBytes = (input.maxUploadMb ?? 500) * 1024 * 1024;
  if (input.name.trim().length < 2) {
    errors.name = 'Project name must be at least 2 characters.';
  }
  if (!input.blendFile) {
    errors.blendFile = 'Select a .blend scene file to upload.';
  } else {
    if (!input.blendFile.name.toLowerCase().endsWith('.blend')) {
      errors.blendFile = 'Scene file must have a .blend extension.';
    } else if (input.blendFile.size <= 0) {
      errors.blendFile = 'Scene file is empty.';
    } else if (input.blendFile.size > maxBytes) {
      errors.blendFile = `Scene file exceeds ${input.maxUploadMb ?? 500} MB limit.`;
    }
  }
  if (input.assetsZip) {
    if (!input.assetsZip.name.toLowerCase().endsWith('.zip')) {
      errors.assetsZip = 'Optional assets archive must be a .zip file.';
    } else if (input.assetsZip.size > maxBytes) {
      errors.assetsZip = `Assets archive exceeds ${input.maxUploadMb ?? 500} MB limit.`;
    }
  }
  return errors;
}

export function computeFrameCount(start: number, end: number, step: number): number {
  if (!Number.isInteger(start) || !Number.isInteger(end) || !Number.isInteger(step)) return 0;
  if (start < 1 || end < start || step < 1) return 0;
  return Math.floor((end - start) / step) + 1;
}

export function validateJobConfig(cfg: Partial<JobCreateRequest>): FieldErrors {
  const errors: FieldErrors = {};
  if (!cfg.project_id || cfg.project_id < 1) {
    errors.project_id = 'Select an uploaded project.';
  }
  const start = Number(cfg.frame_start);
  const end = Number(cfg.frame_end);
  const step = Number(cfg.frame_step ?? 1);
  if (!Number.isInteger(start) || start < 1) {
    errors.frame_start = 'Start frame must be a whole number >= 1.';
  }
  if (!Number.isInteger(end) || end < 1) {
    errors.frame_end = 'End frame must be a whole number >= 1.';
  } else if (Number.isInteger(start) && end < start) {
    errors.frame_end = 'End frame must be >= start frame.';
  }
  if (!Number.isInteger(step) || step < 1 || step > 1000) {
    errors.frame_step = 'Frame step must be between 1 and 1000.';
  }
  const count = computeFrameCount(start, end, step);
  if (count > 10000) {
    errors.frame_end = `Frame count (${count}) exceeds the 10,000-frame job limit.`;
  }
  const fps = Number(cfg.fps);
  if (!Number.isInteger(fps) || fps < 1 || fps > 240) {
    errors.fps = 'FPS must be between 1 and 240.';
  }
  const samples = Number(cfg.samples);
  if (!Number.isInteger(samples) || samples < 1 || samples > 16384) {
    errors.samples = 'Samples must be between 1 and 16384.';
  }
  const rx = Number(cfg.resolution_x);
  const ry = Number(cfg.resolution_y);
  if (!Number.isInteger(rx) || rx < 64 || rx > 15360) {
    errors.resolution_x = 'Width must be between 64 and 15360 px.';
  }
  if (!Number.isInteger(ry) || ry < 64 || ry > 8640) {
    errors.resolution_y = 'Height must be between 64 and 8640 px.';
  }
  return errors;
}

export function computeJobProgressPercent(job: Pick<JobResponse, 'frame_count' | 'task_counts'>): number | null {
  const counts: TaskCounts | null = job.task_counts;
  if (!counts) return null;
  const total = counts.pending + counts.running + counts.completed + counts.failed + counts.cancelled;
  const denom = total > 0 ? total : job.frame_count;
  if (!denom || denom <= 0) return null;
  return Math.min(100, Math.round((counts.completed / denom) * 1000) / 10);
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return 'N/A';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return 'N/A';
  }
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  if (mins < 60) return `${mins}m ${rem}s`;
  const hrs = Math.floor(mins / 60);
  const rmins = mins % 60;
  return `${hrs}h ${rmins}m`;
}

export function formatMetric(value: number | null | undefined, suffix = '', decimals = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return 'N/A';
  return `${value.toFixed(decimals)}${suffix}`;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return 'N/A';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'N/A';
  return d.toLocaleString(undefined, {
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export function schedulerLabel(mode: string | null | undefined): string {
  switch (mode) {
    case 'static':
      return 'Static Partitioning';
    case 'round_robin':
      return 'Round Robin';
    case 'resource_aware':
      return 'Resource-Aware';
    case 'ml_ect':
      return 'ML-Assisted ECT';
    default:
      return mode || 'N/A';
  }
}

export function computeElapsedSeconds(startedAt: string | null | undefined, finishedAt?: string | null): number | null {
  if (!startedAt) return null;
  const startMs = new Date(startedAt).getTime();
  if (Number.isNaN(startMs)) return null;
  const endMs = finishedAt ? new Date(finishedAt).getTime() : Date.now();
  if (Number.isNaN(endMs)) return null;
  return Math.max(0, (endMs - startMs) / 1000);
}

export function csvEscape(val: unknown): string {
  if (val === null || val === undefined) return '';
  const str = String(val);
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}
