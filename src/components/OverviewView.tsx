import { FOLDER_TREE_TEXT } from '../data/rendergridFiles';
import type { ActiveSection, EnvironmentProfile, TargetOS } from '../types/setup';
import { deriveSubnetCidr, isValidIpv4, sanitizePort } from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface OverviewViewProps {
  profile: EnvironmentProfile;
  onChangeProfile: (patch: Partial<EnvironmentProfile>) => void;
  onNavigate: (section: ActiveSection) => void;
  completedCount: number;
  totalCount: number;
}

const OS_OPTIONS: { value: TargetOS; label: string }[] = [
  { value: 'windows', label: 'Windows 10/11' },
  { value: 'linux', label: 'Linux (Ubuntu/Debian)' },
];

const BLENDER_PRESETS = ['4.2 LTS', '4.3', '3.6 LTS'];

export function OverviewView({
  profile,
  onChangeProfile,
  onNavigate,
  completedCount,
  totalCount,
}: OverviewViewProps) {
  const ipInvalid = !isValidIpv4(profile.masterLanIp);
  const gitCommands = [
    'cd RenderGrid-AI',
    'git init',
    'git branch -M main',
    'git add .',
    'git status   # Confirm .env, .venv/, logs/, *.db, and *.png are ignored',
    'git commit -m "chore: Phase 1 project structure, environment checks, and health API"',
    `git remote add origin ${profile.repoUrl || 'https://github.com/<your-username>/RenderGrid-AI.git'}`,
    'git push -u origin main',
    '',
    '# Create integration branch for Phase 2+ work',
    'git checkout -b dev',
    'git push -u origin dev',
  ].join('\n');

  const safeApiPort = sanitizePort(profile.apiPort, 8000);
  const safeRedisPort = sanitizePort(profile.redisPort, 6379);

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Phase 1 · Project setup and environment · No scheduling, ML, DB tables, or UI logic
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          RenderGrid AI Cluster Setup
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Configure your machine profile below to tailor every Master and Worker command, firewall rule,
          and environment template. Defaults are editable placeholders until you confirm your OS, Blender
          version, and hardware specs.
        </p>

        <div className="mt-5 flex flex-wrap items-center gap-x-8 gap-y-3 text-sm text-slate-600">
          <div>
            <span className="text-slate-500">Checklist progress </span>
            <span className="font-semibold text-slate-900 tabular-nums">
              {completedCount} / {totalCount}
            </span>
          </div>
          <div>
            <span className="text-slate-500">API port </span>
            <span className="font-mono font-semibold text-slate-900 tabular-nums">{safeApiPort}</span>
          </div>
          <div>
            <span className="text-slate-500">Redis port </span>
            <span className="font-mono font-semibold text-slate-900 tabular-nums">{safeRedisPort}</span>
          </div>
          <div>
            <span className="text-slate-500">Target topology </span>
            <span className="font-semibold text-slate-900">1 master · 2+ workers</span>
          </div>
        </div>
      </div>

      {/* Environment profile configuration */}
      <section aria-labelledby="profile-heading" className="bg-white border border-slate-200 rounded-lg p-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-5 border-b border-slate-200">
          <div>
            <h2 id="profile-heading" className="text-base font-semibold text-slate-900">
              01. Confirm target environment
            </h2>
            <p className="mt-0.5 text-sm text-slate-600">
              Changing these fields updates all generated Master Setup, Worker Setup, and .env commands.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => onNavigate('master')}
              className="px-4 py-2 text-xs font-semibold text-white bg-[#EA580C] hover:bg-[#C2410C] rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#EA580C]"
            >
              Open Master Setup
            </button>
            <button
              type="button"
              onClick={() => onNavigate('worker')}
              className="px-4 py-2 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#EA580C]"
            >
              Open Worker Setup
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          <div>
            <label htmlFor="master-os" className="block text-xs font-medium text-slate-700 mb-1.5">
              Master OS
            </label>
            <select
              id="master-os"
              value={profile.masterOs}
              onChange={(e) => onChangeProfile({ masterOs: e.target.value as TargetOS })}
              className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C]"
            >
              {OS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="worker-os" className="block text-xs font-medium text-slate-700 mb-1.5">
              Worker OS
            </label>
            <select
              id="worker-os"
              value={profile.workerOs}
              onChange={(e) => onChangeProfile({ workerOs: e.target.value as TargetOS })}
              className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C]"
            >
              {OS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="blender-version" className="block text-xs font-medium text-slate-700 mb-1.5">
              Blender version (identical on all nodes)
            </label>
            <input
              id="blender-version"
              type="text"
              value={profile.blenderVersion}
              onChange={(e) => onChangeProfile({ blenderVersion: e.target.value })}
              list="blender-version-presets"
              placeholder="e.g. 4.2 LTS"
              className="w-full px-3 py-2 text-sm font-mono bg-white border border-slate-300 rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C]"
            />
            <datalist id="blender-version-presets">
              {BLENDER_PRESETS.map((ver) => (
                <option key={ver} value={ver} />
              ))}
            </datalist>
          </div>

          <div>
            <label htmlFor="master-ip" className="block text-xs font-medium text-slate-700 mb-1.5">
              Master LAN IPv4 address
            </label>
            <input
              id="master-ip"
              type="text"
              value={profile.masterLanIp}
              onChange={(e) => {
                const nextIp = e.target.value;
                const patch: Partial<EnvironmentProfile> = { masterLanIp: nextIp };
                if (isValidIpv4(nextIp)) {
                  patch.subnetCidr = deriveSubnetCidr(nextIp);
                }
                onChangeProfile(patch);
              }}
              placeholder="192.168.1.10"
              className={`w-full px-3 py-2 text-sm font-mono bg-white border rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C] ${
                ipInvalid ? 'border-red-500' : 'border-slate-300'
              }`}
            />
            {ipInvalid && (
              <p className="mt-1 text-xs text-red-700">Enter a valid IPv4 address (e.g. 192.168.1.10).</p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="api-port" className="block text-xs font-medium text-slate-700 mb-1.5">
                API port
              </label>
              <input
                id="api-port"
                type="number"
                min={1}
                max={65535}
                value={profile.apiPort}
                onChange={(e) => onChangeProfile({ apiPort: Number(e.target.value) })}
                className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-300 rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C]"
              />
            </div>
            <div>
              <label htmlFor="redis-port" className="block text-xs font-medium text-slate-700 mb-1.5">
                Redis port
              </label>
              <input
                id="redis-port"
                type="number"
                min={1}
                max={65535}
                value={profile.redisPort}
                onChange={(e) => onChangeProfile({ redisPort: Number(e.target.value) })}
                className="w-full px-3 py-2 text-sm font-mono tabular-nums bg-white border border-slate-300 rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="hardware-profile" className="block text-xs font-medium text-slate-700 mb-1.5">
              Hardware profile note
            </label>
            <input
              id="hardware-profile"
              type="text"
              value={profile.hardwareProfile}
              onChange={(e) => onChangeProfile({ hardwareProfile: e.target.value })}
              placeholder="e.g. i5 12-core, 16GB RAM, CPU only"
              className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-md text-slate-900 focus-visible:outline-2 focus-visible:outline-[#EA580C]"
            />
          </div>
        </div>
      </section>

      {/* Folder tree and Git workflow */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-8 items-start">
        <section aria-labelledby="tree-heading" className="space-y-3">
          <div>
            <h2 id="tree-heading" className="text-base font-semibold text-slate-900">
              02. Project folder structure
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Generated directly under <span className="font-mono text-slate-800">RenderGrid-AI/</span> in
              this workspace with empty placeholders and <span className="font-mono text-slate-800">__init__.py</span> files.
            </p>
          </div>
          <CodeBlock title="RenderGrid-AI directory tree" content={FOLDER_TREE_TEXT} maxHeightClass="max-h-[420px]" />
        </section>

        <section aria-labelledby="git-heading" className="space-y-5">
          <div>
            <h2 id="git-heading" className="text-base font-semibold text-slate-900">
              03. Git repository and branch plan
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Initialize the repository inside <span className="font-mono text-slate-800">RenderGrid-AI/</span> so
              <span className="font-mono text-slate-800"> .env</span>, virtual environments, rendered frames, and models stay excluded.
            </p>
          </div>
          <CodeBlock title="First commit commands" content={gitCommands} />

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Branch</th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-slate-600">Purpose</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                <tr>
                  <td className="px-4 py-2.5 font-mono text-xs font-medium text-slate-900 whitespace-nowrap">main</td>
                  <td className="px-4 py-2.5 text-slate-600">Stable verified milestones only (tag each phase, e.g. v0.1-phase1).</td>
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-mono text-xs font-medium text-slate-900 whitespace-nowrap">dev</td>
                  <td className="px-4 py-2.5 text-slate-600">Integration branch where tested feature branches merge before main.</td>
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-mono text-xs font-medium text-slate-900 whitespace-nowrap">feature/*</td>
                  <td className="px-4 py-2.5 text-slate-600">Short-lived work branches (e.g. feature/db-schema, feature/worker-heartbeat).</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
