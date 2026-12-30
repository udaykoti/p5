import type { EnvironmentProfile } from '../types/setup';
import { sanitizePort } from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface RenderEnginePhase3ViewProps {
  profile: EnvironmentProfile;
}

const MIGRATION_CHANGES = [
  { table: 'projects', added: 'analysis_metadata (JSON, nullable)', purpose: 'Stores scene analyzer output & asset check report' },
  { table: 'render_jobs', added: 'frame_step (Int, default 1), device_used (Str), scene_features (JSON)', purpose: 'Supports step range, actual device, and ML-ready features' },
  { table: 'render_tasks', added: 'duration_seconds (Float), device_used (Str), output_path (Str), error_message (Text), unique(job_id, frame_number)', purpose: 'Tracks per-frame monotonic render time and idempotency' },
];

const API_ADDITIONS = [
  { method: 'POST', path: '/jobs/{job_id}/analyze', desc: 'Runs headless Blender scene analyzer, checks ZIP/external paths, saves JSON report' },
  { method: 'POST', path: '/jobs/{job_id}/render-local', desc: 'Creates missing frame tasks idempotently and renders sequentially in background' },
  { method: 'GET', path: '/jobs/{job_id}/tasks', desc: 'Lists all frame tasks with status, device_used, output_path, duration, and error' },
];

export function RenderEnginePhase3View({ profile }: RenderEnginePhase3ViewProps) {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const commands = [
    '# 1. Create a feature branch for Phase 3',
    'git checkout dev',
    'git checkout -b feature/phase3-blender-engine',
    '',
    '# 2. Apply Alembic migration 0002 (adds Phase 3 columns + unique frame constraint)',
    'alembic upgrade head',
    '',
    '# 3. Generate tiny cube test scene for live Blender render tests',
    'blender -b --factory-startup --python tests/assets/build_cube_scene.py -- tests/assets/tiny_cube.blend',
    '',
    '# 4. Run full pytest suite (Phases 1, 2 & 3)',
    'pytest -v',
    '',
    '# 5. Start the API server',
    `uvicorn backend.main:app --host 0.0.0.0 --port ${apiPort}`,
  ].join('\n');

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Phase 3 · Local headless Blender engine · Blender {profile.blenderVersion} · No workers, Redis, or ML
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          Blender Render Engine
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Subprocess-safe single-frame execution (<span className="font-mono text-slate-800">-b -Y</span>),
          CPU/GPU selection with CPU fallback, scene feature JSON extraction, external asset/ZIP validation,
          PNG integrity verification, idempotent frame tasks, and a sequential local render runner.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          01. Migration, test scene, and pytest commands
        </h2>
        <CodeBlock title="Phase 3 commands" content={commands} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          02. Phase 3 API additions
        </h2>
        <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
          <table className="w-full text-left text-sm min-w-[600px]">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Method</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Path</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Behavior</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {API_ADDITIONS.map((row) => (
                <tr key={`${row.method}-${row.path}`}>
                  <td className="px-4 py-2.5 font-mono text-xs font-semibold text-[#C2410C] whitespace-nowrap">
                    {row.method}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-900 whitespace-nowrap">
                    {row.path}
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
          03. Schema migration 0002 additions
        </h2>
        <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
          <table className="w-full text-left text-sm min-w-[620px]">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Table</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Added columns / constraints</th>
                <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Purpose</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {MIGRATION_CHANGES.map((item) => (
                <tr key={item.table}>
                  <td className="px-4 py-2.5 font-mono text-xs font-semibold text-slate-900 whitespace-nowrap align-top">
                    {item.table}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-700 align-top">
                    {item.added}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-500 align-top">
                    {item.purpose}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-2">
        <h2 className="text-sm font-semibold text-slate-900">Execution safety & version note</h2>
        <p className="text-sm text-slate-600 leading-relaxed">
          Blender always launches with an argument list (no <span className="font-mono text-slate-800">shell=True</span>),
          embedded script auto-execution disabled (<span className="font-mono text-slate-800">-Y</span>), settings passed via
          environment JSON, output paths confined to <span className="font-mono text-slate-800">storage/frames/</span>,
          timeout process-tree termination, and lowered CPU priority (plus optional POSIX memory limit).
          Disabling auto-exec alone does not make untrusted <span className="font-mono text-slate-800">.blend</span> files completely safe;
          isolate untrusted renders inside containers or VMs in production.
        </p>
        <p className="text-sm text-slate-600 leading-relaxed">
          GPU backends (<span className="font-mono text-slate-800">CUDA</span>, <span className="font-mono text-slate-800">OPTIX</span>,{' '}
          <span className="font-mono text-slate-800">HIP</span>, <span className="font-mono text-slate-800">METAL</span>) and EEVEE enum names
          vary across Blender 3.x and 4.x — the scripts inspect runtime enums and fall back to CPU with a warning if no GPU is usable.
        </p>
      </section>
    </div>
  );
}
