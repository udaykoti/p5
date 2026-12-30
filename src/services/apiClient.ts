const STORAGE_KEY_API_URL = 'rendergrid_api_base_url_v1';
const STORAGE_KEY_TOKEN = 'rendergrid_auth_token_v1';
const DEFAULT_API_BASE_URL =
  (typeof import.meta !== 'undefined' &&
    (import.meta as unknown as { env?: Record<string, string | undefined> }).env
      ?.VITE_API_BASE_URL) ||
  'http://127.0.0.1:8000';

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  isNetworkError: boolean;

  constructor(options: {
    message: string;
    status: number;
    code?: string;
    details?: unknown;
    isNetworkError?: boolean;
  }) {
    super(options.message);
    this.name = 'ApiError';
    this.status = options.status;
    this.code = options.code ?? `http_${options.status}`;
    this.details = options.details;
    this.isNetworkError = Boolean(options.isNetworkError);
  }
}

export function getApiBaseUrl(): string {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY_API_URL);
    return (stored || DEFAULT_API_BASE_URL).replace(/\/+$/, '');
  } catch {
    return DEFAULT_API_BASE_URL.replace(/\/+$/, '');
  }
}

export function setApiBaseUrl(url: string): void {
  const normalized = url.trim().replace(/\/+$/, '');
  try {
    window.localStorage.setItem(STORAGE_KEY_API_URL, normalized);
  } catch {
    // Ignore storage errors in private mode
  }
}

export function getAuthToken(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY_TOKEN);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(STORAGE_KEY_TOKEN, token);
    } else {
      window.localStorage.removeItem(STORAGE_KEY_TOKEN);
    }
  } catch {
    // Ignore storage errors in private mode
  }
}

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorized = handler;
}

function humanizeStatus(status: number): string {
  switch (status) {
    case 400:
      return 'Invalid request parameters.';
    case 401:
      return 'Session expired or authentication required. Please sign in again.';
    case 403:
      return 'You do not have permission to access this resource.';
    case 404:
      return 'The requested resource was not found on the master server.';
    case 409:
      return 'The action conflicts with the current server state.';
    case 422:
      return 'Validation failed. Check the submitted values.';
    case 500:
      return 'Internal server error on the FastAPI master.';
    case 503:
      return 'A required backend dependency (Redis, database, or Blender) is temporarily unavailable.';
    default:
      return `Request failed with HTTP ${status}.`;
  }
}

function parseErrorBody(status: number, body: unknown): { message: string; code: string; details: unknown } {
  if (body && typeof body === 'object') {
    const obj = body as Record<string, unknown>;
    if (obj.error && typeof obj.error === 'object') {
      const err = obj.error as Record<string, unknown>;
      return {
        message: typeof err.message === 'string' && err.message.trim() ? err.message : humanizeStatus(status),
        code: typeof err.code === 'string' ? err.code : `http_${status}`,
        details: err.details,
      };
    }
    if (typeof obj.detail === 'string') {
      return { message: obj.detail, code: `http_${status}`, details: null };
    }
    if (Array.isArray(obj.detail)) {
      const msgs = obj.detail
        .map((item) => {
          if (item && typeof item === 'object' && 'msg' in item) {
            return String((item as Record<string, unknown>).msg);
          }
          return '';
        })
        .filter(Boolean);
      return {
        message: msgs.length ? msgs.join('; ') : humanizeStatus(status),
        code: 'validation_error',
        details: obj.detail,
      };
    }
  }
  return { message: humanizeStatus(status), code: `http_${status}`, details: null };
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  auth?: boolean;
  timeoutMs?: number;
  retries?: number;
  signal?: AbortSignal;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    auth = true,
    timeoutMs = 15000,
    retries = method === 'GET' ? 1 : 0,
    signal,
  } = options;

  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;
  const headers: Record<string, string> = {};

  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (auth) {
    const token = getAuthToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let lastError: unknown = null;
  for (let attempt = 0; attempt <= retries; attempt++) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    const onAbort = () => controller.abort();
    signal?.addEventListener('abort', onAbort, { once: true });

    try {
      const res = await fetch(url, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });

      const contentType = res.headers.get('content-type') || '';
      const parsed = contentType.includes('application/json') ? await res.json().catch(() => null) : null;

      if (!res.ok) {
        const { message, code, details } = parseErrorBody(res.status, parsed);
        if (res.status === 401 && auth && path !== '/auth/login') {
          onUnauthorized?.();
        }
        throw new ApiError({ status: res.status, message, code, details });
      }

      return parsed as T;
    } catch (err) {
      if (err instanceof ApiError) {
        throw err;
      }
      lastError = err;
      const abortedByCaller = Boolean(signal?.aborted);
      if (abortedByCaller) {
        throw new ApiError({ status: 0, message: 'Request cancelled.', code: 'aborted', isNetworkError: true });
      }
      if (attempt < retries) {
        await new Promise((r) => window.setTimeout(r, 350));
        continue;
      }
      const isTimeout = err instanceof DOMException && err.name === 'AbortError';
      throw new ApiError({
        status: 0,
        code: isTimeout ? 'timeout' : 'network_error',
        message: isTimeout
          ? `Request to ${baseUrl} timed out after ${Math.round(timeoutMs / 1000)}s.`
          : `Unable to reach the FastAPI master at ${baseUrl}. Ensure the server is running and CORS allows this origin.`,
        isNetworkError: true,
      });
    } finally {
      window.clearTimeout(timer);
      signal?.removeEventListener('abort', onAbort);
    }
  }

  throw lastError instanceof Error
    ? lastError
    : new ApiError({ status: 0, message: 'Unknown network failure.', isNetworkError: true });
}

export function apiUploadWithProgress<T>(
  path: string,
  formData: FormData,
  onProgress?: (percent: number) => void,
  timeoutMs = 180000,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const baseUrl = getApiBaseUrl();
    const url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url);
    xhr.timeout = timeoutMs;

    const token = getAuthToken();
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && onProgress) {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };

    xhr.onload = () => {
      let json: unknown = null;
      try {
        json = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        json = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(json as T);
      } else {
        const { message, code, details } = parseErrorBody(xhr.status, json);
        if (xhr.status === 401) {
          onUnauthorized?.();
        }
        reject(new ApiError({ status: xhr.status, message, code, details }));
      }
    };

    xhr.onerror = () => {
      reject(
        new ApiError({
          status: 0,
          code: 'network_error',
          isNetworkError: true,
          message: `Upload failed. Verify the FastAPI master at ${baseUrl} is running and allows CORS.`,
        }),
      );
    };

    xhr.ontimeout = () => {
      reject(
        new ApiError({
          status: 0,
          code: 'timeout',
          isNetworkError: true,
          message: 'Upload timed out before completing.',
        }),
      );
    };

    xhr.send(formData);
  });
}

export async function apiDownloadAuthorizedBlob(
  path: string,
): Promise<{ blob: Blob; checksum: string | null; filename: string | null }> {
  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;
  const token = getAuthToken();
  const headers: Record<string, string> = {};
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(url, { method: 'GET', headers });
  } catch {
    throw new ApiError({
      status: 0,
      code: 'network_error',
      isNetworkError: true,
      message: `Unable to reach the FastAPI master at ${baseUrl}.`,
    });
  }

  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const { message, code, details } = parseErrorBody(res.status, body);
    if (res.status === 401) {
      onUnauthorized?.();
    }
    throw new ApiError({ status: res.status, message, code, details });
  }

  const blob = await res.blob();
  const checksum = res.headers.get('x-file-checksum-sha256');
  const cd = res.headers.get('content-disposition');
  const match = cd?.match(/filename="?([^"]+)"?/i);
  return { blob, checksum, filename: match?.[1] ?? null };
}
