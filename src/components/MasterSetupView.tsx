import type { EnvironmentProfile } from '../types/setup';
import {
  buildEnvPreview,
  formatBlenderOutputFilename,
  getBlenderTestCommands,
  getCopyEnvCommand,
  getFirewallCommands,
  getLanIpCommand,
  getVenvCommands,
  isValidIpv4,
  sanitizePort,
} from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface MasterSetupViewProps {
  profile: EnvironmentProfile;
}

export function MasterSetupView({ profile }: MasterSetupViewProps) {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const redisPort = sanitizePort(profile.redisPort, 6379);
  const ip = isValidIpv4(profile.masterLanIp) ? profile.masterLanIp.trim() : '192.168.1.10';
  const isWin = profile.masterOs === 'windows';
  const expectedFrame = formatBlenderOutputFilename('frame_', 1, 'png');

  const toolInstall = isWin
    ? [
        `# Blender ${profile.blenderVersion} (must match every worker exactly)`,
        'winget install BlenderFoundation.Blender',
        '',
        '# FFmpeg',
        'winget install Gyan.FFmpeg',
        '',
        '# Redis on Windows — pick ONE option:',
        '# Option A (Recommended): WSL2 Ubuntu',
        '#   wsl --install -d Ubuntu',
        '#   sudo apt update && sudo apt install -y redis-server',
        '#   sudo service redis-server start',
        '# Option B: Docker Desktop',
        `docker run -d --name rendergrid-redis -p ${redisPort}:6379 redis:7-alpine`,
        '# Option C: Memurai Developer Edition (native Windows service)',
        '#   https://www.memurai.com/',
      ].join('\n')
    : [
        `# Blender ${profile.blenderVersion} (must match every worker exactly)`,
        '# Download official Linux tarball from https://www.blender.org/download/',
        '# Extract to /opt/blender and symlink:',
        'sudo ln -sf /opt/blender/blender /usr/local/bin/blender',
        '',
        '# FFmpeg and Redis',
        'sudo apt update',
        'sudo apt install -y ffmpeg redis-server',
        'sudo systemctl enable --now redis-server',
        'redis-cli ping   # Expected: PONG',
      ].join('\n');

  const runMasterCommands = [
    '# 1. Verify environment (all 6 checks must PASS)',
    'python scripts/check_env.py --role master',
    '',
    '# 2. Run the /health unit test',
    'pytest -v',
    '',
    '# 3. Start the minimal FastAPI health server on all LAN interfaces',
    `uvicorn backend.main:app --host 0.0.0.0 --port ${apiPort}`,
    '',
    `# Local smoke test: http://127.0.0.1:${apiPort}/health`,
    `# LAN target for workers: http://${ip}:${apiPort}/health`,
  ].join('\n');

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Master node · {isWin ? 'Windows 10/11' : 'Linux (Ubuntu/Debian)'} · Blender {profile.blenderVersion} · {profile.hardwareProfile}
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          Master Computer Setup
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Run these steps in order on the single master machine. Redis runs only on the master during Phase 1.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          01. Create virtual environment and install pinned packages
        </h2>
        <CodeBlock
          title={isWin ? 'PowerShell (Master)' : 'Bash (Master)'}
          content={getVenvCommands(profile.masterOs)}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          02. Create .env and generate SECRET_KEY
        </h2>
        <CodeBlock title="Copy template and generate secret" content={getCopyEnvCommand(profile.masterOs)} />
        <CodeBlock
          title="Master .env values"
          filename=".env.master.example"
          content={buildEnvPreview(profile, 'master')}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          03. Install Blender, FFmpeg, and Redis
        </h2>
        <p className="text-sm text-slate-600">
          Confirm <span className="font-mono text-slate-800">blender --version</span> matches exactly across the master and every worker node.
        </p>
        <CodeBlock
          title={isWin ? 'Windows installation & Redis options' : 'Ubuntu/Debian installation'}
          content={toolInstall}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          04. Find Master LAN IP and open firewall ports
        </h2>
        <CodeBlock title="Find Master LAN IP" content={getLanIpCommand(profile.masterOs)} />
        <CodeBlock
          title={`Inbound firewall rules (TCP ${apiPort} and TCP ${redisPort})`}
          content={getFirewallCommands(profile)}
        />
        <p className="text-sm text-slate-600">
          Redis binds to <span className="font-mono text-slate-800">127.0.0.1</span> by default. Only open TCP{' '}
          <span className="font-mono tabular-nums text-slate-800">{redisPort}</span> to your trusted private LAN subnet
          when Phase 2 workers connect directly to Redis, and enable <span className="font-mono text-slate-800">requirepass</span> in{' '}
          <span className="font-mono text-slate-800">redis.conf</span>.
        </p>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          05. Test headless Blender rendering
        </h2>
        <p className="text-sm text-slate-600">
          Blender appends a zero-padded 4-digit frame number automatically, so{' '}
          <span className="font-mono text-slate-800">-o ./storage/frames/frame_ -F PNG -f 1</span> saves{' '}
          <span className="font-mono font-medium text-slate-900">{expectedFrame}</span>.
        </p>
        <CodeBlock title="Create cube scene, render frame 1, verify output" content={getBlenderTestCommands(profile.masterOs)} />
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          06. Verify environment, run pytest, and start /health API
        </h2>
        <CodeBlock title="Check environment, test, and start server" content={runMasterCommands} />
      </section>
    </div>
  );
}
