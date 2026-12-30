import type { EnvironmentProfile } from '../types/setup';
import { isValidIpv4, sanitizePort } from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface SchedulingPhase5ViewProps {
  profile: EnvironmentProfile;
}

const SCHEDULERS = [
  {
    mode: 'static',
    label: 'Static Range',
    strategy: 'Splits job frames into equal contiguous ranges across registered eligible workers at job start. Workers claim only their assigned range.',
    role: 'No-intelligence baseline',
  },
  {
    mode: 'round_robin',
    label: 'Round Robin',
    strategy: 'Cycles across eligible workers using a persistent DB pointer in scheduler_state, skipping ineligible nodes without breaking rotation.',
    role: 'Fair rotation baseline',
  },
  {
    mode: 'resource_aware',
    label: 'Resource-Aware',
    strategy: 'Minimizes (queue_length + 1) / relative_speed using measured cpu_benchmark, free CPU, available RAM, and optional gpu_benchmark with configurable weights.',
    role: 'Non-ML telemetry baseline',
  },
];

const API_ROWS = [
  { method: 'GET', path: '/workers/{id}/metrics', auth: 'Bearer JWT', desc: 'Latest + recent historical telemetry within retention window' },
  { method: 'POST', path: '/workers/metrics/cleanup', auth: 'Admin JWT', desc: 'Deletes RESOURCE_METRICS rows older than METRICS_RETENTION_HOURS' },
  { method: 'POST', path: '/jobs/{id}/start?scheduler_mode=...', auth: 'Bearer JWT', desc: 'Freezes static ranges (if static) and enqueues pending task IDs' },
  { method: 'GET', path: '/jobs/{id}/metrics', auth: 'Bearer JWT', desc: 'Returns makespan, tasks per worker, busy/idle time, and utilisation' },
];

export function SchedulingPhase5View({ profile }: SchedulingPhase5ViewProps) {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const masterIp = isValidIpv4(profile.masterLanIp) ? profile.masterLanIp.trim() : '127.0.0.1';

  const commands = [
    '# 1. Install pynvml & matplotlib and apply migration 0004',
    'pip install -r requirements.txt',
    'alembic upgrade head',
    '',
    '# 2. Run Phase 5 scheduler, state machine, and retention tests',
    'pytest -v tests/test_phase5_scheduling.py',
    '',
    '# 3. Run 30-frame experiment across all 3 baseline schedulers (3 repeats each)',
    'python experiments/run_experiment.py \\',
    `  --master-url http://${masterIp}:${apiPort} \\`,
    '  --email <USER_EMAIL> --password <USER_PASSWORD> \\',
    '  --project-id <PROJECT_ID> --frame-start 1 --frame-end 30 --repeats 3',
  ].join('\n');

  const envSnippet = [
    'SCHEDULER_MODE=round_robin',
    'WORKER_MAX_CPU_PERCENT=80.0',
    'WORKER_MIN_FREE_RAM_GB=1.0',
    'METRICS_RETENTION_HOURS=24',
    'METRICS_CLEANUP_INTERVAL_SECONDS=3600',
    'RA_WEIGHT_BENCHMARK=1.0',
    'RA_WEIGHT_FREE_CPU=0.5',
    'RA_WEIGHT_FREE_RAM=0.3',
    'RA_WEIGHT_GPU=0.5',
    'RA_WEIGHT_QUEUE=1.0',
  ].join('\n');

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Phase 5 · Detailed resource telemetry · 3 baseline schedulers · No ML or fault recovery
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          Monitoring & Baseline Scheduling
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Workers now report per-core CPU, frequency, RAM total/free, disk free space, master latency,
          optional NVML GPU metrics, and startup benchmarks. All three baseline schedulers plug into one
          abstract <span className="font-mono text-slate-800">Scheduler</span> interface ready for Phase 7 ML.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {SCHEDULERS.map((item) => (
          <div key={item.mode} className="bg-white border border-slate-200 rounded-lg p-4 space-y-1.5">
            <div className="font-mono text-xs font-semibold text-[#C2410C]">{item.mode}</div>
            <div className="text-sm font-semibold text-slate-900">{item.label}</div>
            <p className="text-xs leading-relaxed text-slate-600">{item.strategy}</p>
            <div className="pt-1 text-xs text-slate-400">{item.role}</div>
          </div>
        ))}
      </div>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">01. Migration, tests & benchmark commands</h2>
        <CodeBlock title="Phase 5 commands" content={commands} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">02. Policy & weight settings (.env)</h2>
        <CodeBlock title="Confirm thresholds before benchmarking" content={envSnippet} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">03. Phase 5 metrics & scheduling endpoints</h2>
        <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
          <table className="w-full text-left text-sm min-w-[640px]">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Method</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Path</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Auth</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Behavior</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {API_ROWS.map((row) => (
                <tr key={row.path}>
                  <td className="px-4 py-2.5 font-mono text-xs font-semibold text-[#C2410C] whitespace-nowrap">{row.method}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-900 whitespace-nowrap">{row.path}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-600 whitespace-nowrap">{row.auth}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{row.desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
