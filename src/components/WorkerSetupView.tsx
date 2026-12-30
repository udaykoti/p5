import type { EnvironmentProfile } from '../types/setup';
import {
  buildEnvPreview,
  getBlenderTestCommands,
  getCopyEnvCommand,
  getLanIpCommand,
  getVenvCommands,
  isValidIpv4,
  sanitizePort,
} from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface WorkerSetupViewProps {
  profile: EnvironmentProfile;
}

export function WorkerSetupView({ profile }: WorkerSetupViewProps) {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const ip = isValidIpv4(profile.masterLanIp) ? profile.masterLanIp.trim() : '192.168.1.10';
  const isWin = profile.workerOs === 'windows';

  const cloneCommands = [
    `git clone ${profile.repoUrl || 'https://github.com/<your-username>/RenderGrid-AI.git'}`,
    'cd RenderGrid-AI',
    'git checkout dev   # Or stay on main for tagged Phase 1 release',
  ].join('\n');

  const toolInstall = isWin
    ? [
        `# Install exact same Blender version as Master (${profile.blenderVersion})`,
        'winget install BlenderFoundation.Blender',
        '',
        '# Install FFmpeg (Redis server is NOT required on workers)',
        'winget install Gyan.FFmpeg',
      ].join('\n')
    : [
        `# Install exact same Blender version as Master (${profile.blenderVersion})`,
        '# Extract official tarball to /opt/blender and symlink:',
        'sudo ln -sf /opt/blender/blender /usr/local/bin/blender',
        '',
        '# Install FFmpeg (Redis server is NOT required on workers)',
        'sudo apt update && sudo apt install -y ffmpeg',
      ].join('\n');

  const lanCheckCommands = [
    '# 1. Confirm worker environment (skips Redis until master Redis is LAN-accessible)',
    'python scripts/check_env.py --role worker --skip-redis',
    '',
    '# 2. Call the master /health endpoint over the LAN',
    `python worker/check_master.py http://${ip}:${apiPort}`,
    '',
    '# Expected output:',
    "# PASS | HTTP 200 | Response: {'status': 'ok', 'service': 'rendergrid-master', 'phase': '1', 'timestamp': '...'}",
  ].join('\n');

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Worker nodes (2 or more) · {isWin ? 'Windows 10/11' : 'Linux (Ubuntu/Debian)'} · Target master http://{ip}:{apiPort}
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          Worker Computer Setup
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Repeat these steps on every worker machine on the same LAN. Workers run Blender CLI and FFmpeg
          locally but do not install a Redis server.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          01. Clone repository on the worker
        </h2>
        <CodeBlock title="Clone RenderGrid-AI" content={cloneCommands} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          02. Create virtual environment and install pinned packages
        </h2>
        <CodeBlock
          title={isWin ? 'PowerShell (Worker)' : 'Bash (Worker)'}
          content={getVenvCommands(profile.workerOs)}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          03. Configure worker .env pointing to master LAN IP
        </h2>
        <CodeBlock title="Copy .env template" content={getCopyEnvCommand(profile.workerOs)} />
        <CodeBlock
          title="Worker .env values"
          filename=".env.worker.example"
          content={buildEnvPreview(profile, 'worker')}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          04. Install matching Blender version and FFmpeg
        </h2>
        <CodeBlock
          title={isWin ? 'Windows worker tools' : 'Linux worker tools'}
          content={toolInstall}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          05. Confirm worker LAN IP and run headless Blender test
        </h2>
        <CodeBlock title="Find Worker LAN IP" content={getLanIpCommand(profile.workerOs)} />
        <CodeBlock title="Headless cube render test (Worker)" content={getBlenderTestCommands(profile.workerOs)} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          06. Run environment check and call Master /health over LAN
        </h2>
        <CodeBlock title="Verify worker and LAN reachability" content={lanCheckCommands} />

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <h3 className="text-sm font-semibold text-slate-900">If LAN verification fails</h3>
          <ul className="mt-2.5 space-y-1.5 text-sm text-slate-600 list-disc pl-5">
            <li>Confirm the master FastAPI server was started with <span className="font-mono text-slate-800">--host 0.0.0.0</span>, not <span className="font-mono text-slate-800">127.0.0.1</span>.</li>
            <li>Check that both computers share the same subnet and Wi-Fi AP client isolation is disabled on the router.</li>
            <li>Verify inbound TCP port <span className="font-mono tabular-nums text-slate-800">{apiPort}</span> is allowed in the master firewall on the Private profile.</li>
            <li>On Windows, make sure the network connection profile is set to Private rather than Public.</li>
          </ul>
        </div>
      </section>
    </div>
  );
}
