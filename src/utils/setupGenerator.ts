import type { ChecklistItem, EnvironmentProfile, TargetOS } from '../types/setup';

export const DEFAULT_PROFILE: EnvironmentProfile = {
  masterOs: 'windows',
  workerOs: 'linux',
  blenderVersion: '4.2 LTS',
  hardwareProfile: 'CPU only (update per node)',
  masterLanIp: '192.168.1.10',
  subnetCidr: '192.168.1.0/24',
  apiPort: 8000,
  redisPort: 6379,
  repoUrl: 'https://github.com/<your-username>/RenderGrid-AI.git',
};

/**
 * Validate an IPv4 address string for LAN configuration inputs.
 */
export function isValidIpv4(ip: string): boolean {
  const trimmed = ip.trim();
  const parts = trimmed.split('.');
  if (parts.length !== 4) {
    return false;
  }
  return parts.every((part) => {
    if (!/^\d{1,3}$/.test(part)) {
      return false;
    }
    const num = Number(part);
    return num >= 0 && num <= 255;
  });
}

/**
 * Derive a sensible /24 CIDR block from a master IPv4 address.
 */
export function deriveSubnetCidr(ip: string): string {
  if (!isValidIpv4(ip)) {
    return '192.168.1.0/24';
  }
  const octets = ip.trim().split('.');
  return `${octets[0]}.${octets[1]}.${octets[2]}.0/24`;
}

/**
 * Sanitize port input into valid TCP range (1..65535), falling back if invalid.
 */
export function sanitizePort(value: number, fallback: number): number {
  if (!Number.isInteger(value) || value < 1 || value > 65535) {
    return fallback;
  }
  return value;
}

/**
 * Build the Blender headless render filename matching Blender's default 4-digit padding.
 */
export function formatBlenderOutputFilename(prefix: string, frameNumber: number, ext = 'png'): string {
  const safeFrame = Math.max(0, Math.floor(frameNumber));
  const padded = String(safeFrame).padStart(4, '0');
  const cleanExt = ext.replace(/^\./, '').toLowerCase();
  return `${prefix}${padded}.${cleanExt}`;
}

/**
 * Return Python 3.11 virtual environment setup commands for a target OS.
 */
export function getVenvCommands(os: TargetOS): string {
  if (os === 'windows') {
    return [
      'py -3.11 -m venv .venv',
      '.\\.venv\\Scripts\\Activate.ps1',
      'python -m pip install --upgrade pip',
      'pip install -r requirements.txt',
    ].join('\n');
  }
  return [
    'python3.11 -m venv .venv',
    'source .venv/bin/activate',
    'python -m pip install --upgrade pip',
    'pip install -r requirements.txt',
  ].join('\n');
}

/**
 * Return LAN IP lookup command for a target OS.
 */
export function getLanIpCommand(os: TargetOS): string {
  if (os === 'windows') {
    return 'ipconfig   # Check "IPv4 Address" under your active Wi-Fi or Ethernet adapter';
  }
  return 'hostname -I   # Or: ip -4 addr show | grep -E "inet "';
}

/**
 * Return OS-specific inbound firewall commands for API and Redis ports.
 */
export function getFirewallCommands(profile: EnvironmentProfile): string {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const redisPort = sanitizePort(profile.redisPort, 6379);
  const subnet = profile.subnetCidr.trim() || deriveSubnetCidr(profile.masterLanIp);

  if (profile.masterOs === 'windows') {
    return [
      '# Run PowerShell as Administrator on the master machine',
      `New-NetFirewallRule -DisplayName "RenderGrid API (${apiPort})" -Direction Inbound -Protocol TCP -LocalPort ${apiPort} -Action Allow -Profile Private`,
      `New-NetFirewallRule -DisplayName "RenderGrid Redis (${redisPort})" -Direction Inbound -Protocol TCP -LocalPort ${redisPort} -Action Allow -Profile Private`,
      `Get-NetFirewallRule -DisplayName "RenderGrid*" | Select-Object DisplayName, Enabled, Profile`,
    ].join('\n');
  }

  return [
    '# Restrict both ports to your private LAN subnet (UFW)',
    `sudo ufw allow from ${subnet} to any port ${apiPort} proto tcp`,
    `sudo ufw allow from ${subnet} to any port ${redisPort} proto tcp`,
    'sudo ufw status numbered',
  ].join('\n');
}

/**
 * Return copy-env command tailored to the target OS.
 */
export function getCopyEnvCommand(os: TargetOS): string {
  if (os === 'windows') {
    return [
      'Copy-Item .env.example .env',
      'python -c "import secrets; print(secrets.token_hex(32))"',
    ].join('\n');
  }
  return [
    'cp .env.example .env',
    'python -c "import secrets; print(secrets.token_hex(32))"',
  ].join('\n');
}

/**
 * Generate a role-specific .env snippet using the selected profile values.
 */
export function buildEnvPreview(profile: EnvironmentProfile, role: 'master' | 'worker'): string {
  const apiPort = sanitizePort(profile.apiPort, 8000);
  const redisPort = sanitizePort(profile.redisPort, 6379);
  const ip = isValidIpv4(profile.masterLanIp) ? profile.masterLanIp.trim() : '192.168.1.10';
  const os = role === 'master' ? profile.masterOs : profile.workerOs;
  const blenderVersionShort = profile.blenderVersion.replace(/\s*LTS$/i, '').trim() || '4.2';

  const blenderPath =
    os === 'windows'
      ? `C:\\\\Program Files\\\\Blender Foundation\\\\Blender ${blenderVersionShort}\\\\blender.exe`
      : 'blender';

  const redisUrl =
    role === 'master'
      ? `redis://localhost:${redisPort}/0`
      : `redis://${ip}:${redisPort}/0`;

  return [
    `MASTER_HOST=${role === 'master' ? '0.0.0.0' : ip}`,
    `MASTER_PORT=${apiPort}`,
    `REDIS_URL=${redisUrl}`,
    'DATABASE_URL=sqlite:///./storage/rendergrid.db',
    `BLENDER_PATH=${blenderPath}`,
    'FFMPEG_PATH=ffmpeg',
    'HEARTBEAT_INTERVAL=5',
    'WORKER_TIMEOUT=20',
    'MAX_RETRIES=3',
    'SECRET_KEY=REPLACE_WITH_SECURE_RANDOM_SECRET',
    'LOG_LEVEL=INFO',
    'LOG_FILE=logs/app.log',
  ].join('\n');
}

/**
 * Generate the Blender create-scene + headless render + verification commands.
 */
export function getBlenderTestCommands(os: TargetOS): string {
  const prefix = os === 'windows' ? '.\\storage\\uploads\\scene.blend' : './storage/uploads/scene.blend';
  const outPrefix = os === 'windows' ? '.\\storage\\frames\\frame_' : './storage/frames/frame_';
  const framesDir = os === 'windows' ? '.\\storage\\frames' : './storage/frames';

  return [
    `blender -b --factory-startup --python scripts/create_test_scene.py -- ${prefix}`,
    `blender -b -Y ${prefix} -o ${outPrefix} -F PNG -f 1`,
    `python scripts/verify_render_output.py --dir ${framesDir} --prefix frame_ --frame 1`,
  ].join('\n');
}

/**
 * Compute completion summary for the Phase 1 verification checklist.
 */
export function computeChecklistProgress(
  items: ChecklistItem[],
  checkedIds: Record<string, boolean>,
): { completed: number; total: number; percent: number } {
  const total = items.length;
  if (total === 0) {
    return { completed: 0, total: 0, percent: 0 };
  }
  const completed = items.reduce((count, item) => count + (checkedIds[item.id] ? 1 : 0), 0);
  const percent = Math.round((completed / total) * 100);
  return { completed, total, percent };
}
