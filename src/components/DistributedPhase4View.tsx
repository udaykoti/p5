import type { EnvironmentProfile } from '../types/setup';
import { isValidIpv4, sanitizePort } from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface DistributedPhase4ViewProps {
  profile: EnvironmentProfile;
}

const API_ENDPOINTS = [
  {
    method: 'POST',
    path: '/workers/register',
    auth: 'X-Worker-Token',
    desc: 'Upserts worker by hostname, stores hardware JSON, rejects Blender version mismatch (409)',
  },
  {
    method: 'POST',
    path: '/workers/heartbeat',
    auth: 'X-Worker-Token',
    desc: 'Updates last_seen and status, appends a RESOURCE_METRICS row',
  },
  {
    method: 'GET',
    path: '/workers',
    auth: 'Bearer JWT',
    desc: 'Lists registered workers with hardware metadata and latest metric snapshot',
  },
  {
    method: 'POST',
    path: '/jobs/{job_id}/start',
    auth: 'Bearer JWT',
    desc: 'Creates pending tasks, pushes task IDs to Redis FCFS queue, transitions job to running',
  },
  {
    method: 'POST',
    path: '/tasks/claim',
    auth: 'X-Worker-Token',
    desc: 'Atomic Redis LPOP + conditional SQL UPDATE pending -> running; opens TASK_ATTEMPTS row',
  },
  {
    method: 'GET',
    path: '/projects/{project_id}/download',
    auth: 'X-Worker-Token',
    desc: 'Streams .blend or assets ZIP with X-File-Checksum-SHA256 verification header',
  },
  {
    method: 'POST',
    path: '/tasks/{task_id}/complete',
    auth: 'X-Worker-Token',
    desc: 'Validates PNG magic bytes, stores atomically, ignores duplicates, sets render_complete',
  },
  {
    method: 'POST',
    path: '/tasks/{task_id}/fail',
    auth: 'X-Worker-Token',
    desc: 'Logs error on TASK_ATTEMPTS, resets task to pending, increments retry count, re-queues ID',
  },
];

const LAN_STEPS = [
  {
    step: '01',
    title: 'Verify Redis & Blender parity',
    detail: 'Confirm Redis is running on the master and the same Blender minor version is installed on every machine.',
  },
  {
    step: '02',
    title: 'Launch master and 2 workers',
    detail: 'Start uvicorn on the master and launch Worker A and Worker B with matching WORKER_TOKEN and MASTER_URL.',
  },
  {
    step: '03',
    title: 'Confirm heartbeats in GET /workers',
    detail: 'Both nodes appear as online/idle with fresh CPU, RAM, and GPU snapshots every 5 seconds.',
  },
  {
    step: '04',
    title: 'Upload & start a 20-frame job',
    detail: 'Upload tiny_cube.blend, create frames 1..20, and call POST /jobs/{id}/start (enqueued_tasks == 20).',
  },
  {
    step: '05',
    title: 'Inspect SHA-256 caching & zero duplicates',
    detail: 'First task per worker logs download time D=...s; later frames log Cache hit D=0.000s with no duplicate claims.',
  },
  {
    step: '06',
    title: 'Verify render_complete & 20 valid PNGs',
    detail: 'Job auto-transitions to render_complete and storage/frames/{job_id}/frame_0001.png..0020.png exist on master.',
  },
];

export function DistributedPhase4View({ profile }: DistributedPhase4ViewProps) {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const redisPort = sanitizePort(profile.redisPort, 6379);
  const masterIp = isValidIpv4(profile.masterLanIp) ? profile.masterLanIp.trim() : '<MASTER_LAN_IP>';
  const workerRunCmd =
    profile.workerOs === 'windows'
      ? '.\\scripts\\run_worker.ps1'
      : 'bash scripts/run_worker.sh';
  const redisHint =
    profile.masterOs === 'windows'
      ? `# Start Redis (Docker option)\ndocker run -d --name rendergrid-redis -p ${redisPort}:6379 redis:7-alpine`
      : '# Start Redis service\nsudo systemctl start redis-server';

  const masterCommands = [
    '# 1. Create a feature branch for Phase 4',
    'git checkout dev',
    'git checkout -b feature/phase4-distributed-workers',
    '',
    redisHint,
    '',
    '# 2. Apply migrations (0001 -> 0002 -> 0003_phase4_render_complete_status)',
    'alembic upgrade head',
    '',
    '# 3. Run full pytest suite (Phases 1-4, includes concurrent claim test)',
    'pytest -v',
    '',
    '# 4. Start the FastAPI master server',
    `uvicorn backend.main:app --host 0.0.0.0 --port ${apiPort}`,
  ].join('\n');

  const workerEnv = [
    `MASTER_URL=http://${masterIp}:${apiPort}`,
    'WORKER_TOKEN=REPLACE_WITH_MASTER_WORKER_API_KEY',
    'STORAGE_DIR=./worker_storage',
    'BLENDER_PATH=blender',
    'HEARTBEAT_INTERVAL=5',
    'WORKER_CONCURRENCY=1',
    'REQUEST_TIMEOUT_SECONDS=30',
    'IDLE_POLL_SECONDS=2.0',
    'RENDER_TIMEOUT_SECONDS=600',
    'RENDER_MEMORY_LIMIT_MB=0',
  ].join('\n');

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Phase 4 · Master-worker pull model · Redis FCFS queue · Blender {profile.blenderVersion} · No ML or video assembly
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          Distributed Master-Worker System
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Workers pull tasks strictly from the FastAPI master over HTTP REST using{' '}
          <span className="font-mono text-slate-800">X-Worker-Token</span>. Redis holds only pending
          task IDs in FCFS order while SQLite enforces atomic claiming as the single source of truth.
        </p>
      </div>

      {/* Architecture key metrics strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Queue model</div>
          <div className="mt-1 text-lg font-bold text-slate-900">Redis FCFS</div>
          <div className="mt-0.5 text-xs text-slate-500">Task IDs only</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Worker auth</div>
          <div className="mt-1 text-lg font-bold text-slate-900 font-mono text-[15px]">X-Worker-Token</div>
          <div className="mt-0.5 text-xs text-slate-500">Constant-time check</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Isolation rule</div>
          <div className="mt-1 text-lg font-bold text-slate-900">HTTP Only</div>
          <div className="mt-0.5 text-xs text-slate-500">No DB or Redis access</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Asset caching</div>
          <div className="mt-1 text-lg font-bold text-slate-900">SHA-256</div>
          <div className="mt-0.5 text-xs text-slate-500">Logs transfer time D</div>
        </div>
      </div>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          01. Master startup & migration commands
        </h2>
        <CodeBlock
          title={`Master (${profile.masterOs === 'windows' ? 'Windows' : 'Linux'})`}
          content={masterCommands}
        />
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            02. Worker environment (worker/.env)
          </h2>
          <CodeBlock title="worker/.env.worker.example" content={workerEnv} />
        </div>
        <div className="space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            03. Start a worker node
          </h2>
          <CodeBlock
            title={`Worker (${profile.workerOs === 'windows' ? 'Windows PowerShell' : 'Linux / macOS'})`}
            content={[
              '# 1. Copy the worker template and paste the master WORKER_API_KEY',
              profile.workerOs === 'windows'
                ? 'Copy-Item worker\\.env.worker.example worker\\.env'
                : 'cp worker/.env.worker.example worker/.env',
              '',
              '# 2. Launch worker agent (default WORKER_CONCURRENCY=1)',
              workerRunCmd,
            ].join('\n')}
          />
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          04. Phase 4 API endpoints
        </h2>
        <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
          <table className="w-full text-left text-sm min-w-[680px]">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Method</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Path</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Auth</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Behavior</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {API_ENDPOINTS.map((row) => (
                <tr key={`${row.method}-${row.path}`}>
                  <td className="px-4 py-2.5 font-mono text-xs font-semibold text-[#C2410C] whitespace-nowrap">
                    {row.method}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-900 whitespace-nowrap">
                    {row.path}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-600 whitespace-nowrap">
                    {row.auth}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{row.desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          05. Manual 20-frame LAN test plan (1 master + 2 workers)
        </h2>
        <div className="bg-white border border-slate-200 rounded-lg divide-y divide-slate-200">
          {LAN_STEPS.map((item) => (
            <div key={item.step} className="flex items-start gap-4 px-5 py-3.5">
              <span className="font-mono text-xs font-semibold text-[#C2410C] tabular-nums pt-0.5 shrink-0">
                {item.step}
              </span>
              <div className="min-w-0">
                <div className="text-sm font-medium text-slate-900">{item.title}</div>
                <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{item.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
