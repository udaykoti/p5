import { Download } from 'lucide-react';
import postmanCollectionRaw from '../../RenderGrid-AI/docs/RenderGrid-AI-Phase2.postman_collection.json?raw';
import type { EnvironmentProfile } from '../types/setup';
import { sanitizePort } from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface BackendPhase2ViewProps {
  profile: EnvironmentProfile;
}

const TABLES = [
  {
    name: 'users',
    columns: 'user_id, name, email (unique), password_hash, role, created_at',
    notes: 'Enum role (admin / user); indexed email',
  },
  {
    name: 'projects',
    columns: 'project_id, user_id (FK), name, file_path, file_size, created_at',
    notes: 'Owner cascade delete; indexed user_id',
  },
  {
    name: 'render_jobs',
    columns:
      'job_id, project_id (FK), status, frame_start, frame_end, frame_count, fps, engine, device, samples, resolution_x, resolution_y, created_at, started_at, finished_at',
    notes: 'Enum status; indexed project_id, status, composite',
  },
  {
    name: 'workers',
    columns: 'worker_id, hostname (unique), ip_address, hardware (JSON), status, last_seen',
    notes: 'Enum status (online / idle / busy / offline)',
  },
  {
    name: 'resource_metrics',
    columns: 'metric_id, worker_id (FK), cpu, gpu, ram, timestamp',
    notes: 'Indexed worker_id, timestamp',
  },
  {
    name: 'render_tasks',
    columns: 'task_id, job_id (FK), frame_number, worker_id (FK), status, retry_count',
    notes: 'Enum status; indexed job_id, worker_id, status',
  },
  {
    name: 'task_attempts',
    columns: 'attempt_id, task_id (FK), worker_id (FK), duration, error, started_at',
    notes: 'Indexed task_id, worker_id',
  },
  {
    name: 'ml_predictions',
    columns: 'prediction_id, task_id (FK), worker_id (FK), predicted_time',
    notes: 'Indexed task_id, worker_id',
  },
  {
    name: 'render_outputs',
    columns: 'output_id, job_id (FK), video_path, checksum',
    notes: 'Indexed job_id',
  },
];

const ENDPOINTS = [
  { method: 'GET', path: '/health', auth: 'Public', desc: 'Health check and active phase' },
  { method: 'POST', path: '/auth/register', auth: 'Public', desc: 'Register user (validates email & strong password)' },
  { method: 'POST', path: '/auth/login', auth: 'Public', desc: 'Returns signed JWT access token and expiry' },
  { method: 'GET', path: '/auth/me', auth: 'Bearer JWT', desc: 'Current authenticated user profile' },
  { method: 'POST', path: '/projects/upload', auth: 'Bearer JWT', desc: 'Multipart .blend + optional ZIP (magic-byte check)' },
  { method: 'GET', path: '/projects', auth: 'Bearer JWT', desc: 'List own projects (all for admins)' },
  { method: 'GET', path: '/projects/{project_id}', auth: 'Bearer JWT', desc: 'Fetch project metadata (owner or admin)' },
  { method: 'POST', path: '/jobs', auth: 'Bearer JWT', desc: 'Create queued job + pending frame tasks' },
  { method: 'GET', path: '/jobs', auth: 'Bearer JWT', desc: 'Paginated job list with task counts' },
  { method: 'GET', path: '/jobs/{job_id}', auth: 'Bearer JWT', desc: 'Job status and task counts (owner or admin)' },
  { method: 'POST', path: '/jobs/{job_id}/cancel', auth: 'Bearer JWT', desc: 'Cancel job & pending tasks (owner or admin)' },
];

const TRANSITIONS = [
  { entity: 'Job', from: 'queued', to: 'running, cancelled, failed' },
  { entity: 'Job', from: 'running', to: 'completed, failed, cancelled' },
  { entity: 'Job', from: 'completed / failed / cancelled', to: 'None (terminal states)' },
  { entity: 'Task', from: 'pending', to: 'running, cancelled, failed' },
  { entity: 'Task', from: 'running', to: 'completed, failed, cancelled' },
  { entity: 'Task', from: 'failed', to: 'pending (retry), cancelled' },
  { entity: 'Task', from: 'completed / cancelled', to: 'None (terminal states)' },
];

export function BackendPhase2View({ profile }: BackendPhase2ViewProps) {
  const apiPort = sanitizePort(profile.apiPort, 8000);

  const runCommands = [
    '# 1. Create a feature branch for Phase 2',
    'git checkout dev',
    'git checkout -b feature/phase2-backend-db',
    '',
    '# 2. Install new pinned dependencies (FastAPI, SQLAlchemy, Alembic, PyJWT, bcrypt)',
    'pip install -r requirements.txt',
    '',
    '# 3. Run initial Alembic migration (creates all 9 SQLite tables)',
    'alembic upgrade head',
    '',
    '# 4. Run full pytest suite (isolated in-memory SQLite)',
    'pytest -v',
    '',
    '# 5. Start the master API server',
    `uvicorn backend.main:app --host 0.0.0.0 --port ${apiPort}`,
    '',
    `# Swagger UI: http://127.0.0.1:${apiPort}/docs`,
  ].join('\n');

  const handleDownloadPostman = () => {
    const blob = new Blob([postmanCollectionRaw], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'RenderGrid-AI-Phase2.postman_collection.json';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-slate-500">
            Phase 2 · FastAPI layered backend · SQLAlchemy 2.x + SQLite · Alembic · JWT + bcrypt
          </p>
          <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Backend & Database
          </h1>
          <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
            Covers all 9 relational tables, Alembic migration, auth & roles, safe .blend/ZIP uploads,
            job management APIs, explicit status transition guards, and pytest tests.
          </p>
        </div>

        <button
          type="button"
          onClick={handleDownloadPostman}
          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-[#EA580C] hover:bg-[#C2410C] rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#EA580C]"
        >
          <Download className="w-3.5 h-3.5" aria-hidden="true" />
          Download Postman JSON
        </button>
      </div>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          01. Migration, test, and server commands
        </h2>
        <CodeBlock title="Phase 2 commands" content={runCommands} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          02. SQLite database schema (9 tables)
        </h2>
        <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
          <table className="w-full text-left text-sm min-w-[680px]">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Table</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Columns</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Constraints & indexes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {TABLES.map((table) => (
                <tr key={table.name}>
                  <td className="px-4 py-2.5 font-mono text-xs font-semibold text-slate-900 whitespace-nowrap align-top">
                    {table.name}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-700 align-top">
                    {table.columns}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-500 align-top">
                    {table.notes}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-8 items-start">
        <section className="xl:col-span-7 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            03. API endpoints
          </h2>
          <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
            <table className="w-full text-left text-sm min-w-[540px]">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Method</th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Path</th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Auth</th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Purpose</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {ENDPOINTS.map((ep) => (
                  <tr key={`${ep.method}-${ep.path}`}>
                    <td className="px-4 py-2.5 font-mono text-xs font-semibold text-[#C2410C] whitespace-nowrap">
                      {ep.method}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-900 whitespace-nowrap">
                      {ep.path}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500 whitespace-nowrap">
                      {ep.auth}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">{ep.desc}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="xl:col-span-5 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            04. Allowed status transitions
          </h2>
          <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Type</th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">From</th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Allowed next</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {TRANSITIONS.map((row) => (
                  <tr key={`${row.entity}-${row.from}`}>
                    <td className="px-4 py-2.5 text-xs font-medium text-slate-700 whitespace-nowrap">
                      {row.entity}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-900 whitespace-nowrap">
                      {row.from}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-600">{row.to}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
