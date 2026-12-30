import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_PROFILE,
  buildEnvPreview,
  computeChecklistProgress,
  deriveSubnetCidr,
  formatBlenderOutputFilename,
  getFirewallCommands,
  isValidIpv4,
  sanitizePort,
} from './setupGenerator';
import type { ChecklistItem } from '../types/setup';

test('isValidIpv4 validates standard LAN addresses and rejects malformed input', () => {
  assert.equal(isValidIpv4('192.168.1.10'), true);
  assert.equal(isValidIpv4('10.0.0.25'), true);
  assert.equal(isValidIpv4('256.168.1.1'), false);
  assert.equal(isValidIpv4('192.168.1'), false);
  assert.equal(isValidIpv4('not-an-ip'), false);
});

test('deriveSubnetCidr produces /24 subnet from valid IPv4', () => {
  assert.equal(deriveSubnetCidr('10.20.30.42'), '10.20.30.0/24');
  assert.equal(deriveSubnetCidr('invalid'), '192.168.1.0/24');
});

test('sanitizePort clamps invalid values to fallback', () => {
  assert.equal(sanitizePort(8080, 8000), 8080);
  assert.equal(sanitizePort(0, 8000), 8000);
  assert.equal(sanitizePort(70000, 6379), 6379);
});

test('formatBlenderOutputFilename applies 4-digit zero padding', () => {
  assert.equal(formatBlenderOutputFilename('frame_', 1), 'frame_0001.png');
  assert.equal(formatBlenderOutputFilename('frame_', 42, 'PNG'), 'frame_0042.png');
  assert.equal(formatBlenderOutputFilename('shot_', 12345, '.png'), 'shot_12345.png');
});

test('getFirewallCommands switches between Windows PowerShell and Linux UFW', () => {
  const winCmds = getFirewallCommands({
    ...DEFAULT_PROFILE,
    masterOs: 'windows',
    apiPort: 8001,
    redisPort: 6380,
  });
  assert.match(winCmds, /New-NetFirewallRule/);
  assert.match(winCmds, /8001/);
  assert.match(winCmds, /6380/);

  const linuxCmds = getFirewallCommands({
    ...DEFAULT_PROFILE,
    masterOs: 'linux',
    subnetCidr: '10.0.0.0/24',
    apiPort: 9000,
    redisPort: 6379,
  });
  assert.match(linuxCmds, /sudo ufw allow from 10\.0\.0\.0\/24 to any port 9000 proto tcp/);
});

test('buildEnvPreview points worker REDIS_URL to master LAN IP', () => {
  const workerEnv = buildEnvPreview(
    { ...DEFAULT_PROFILE, masterLanIp: '10.0.0.25', workerOs: 'windows', blenderVersion: '4.3' },
    'worker',
  );
  assert.match(workerEnv, /REDIS_URL=redis:\/\/10\.0\.0\.25:6379\/0/);
  assert.match(workerEnv, /Blender 4\.3/);

  const masterEnv = buildEnvPreview(
    { ...DEFAULT_PROFILE, masterLanIp: '10.0.0.25', masterOs: 'linux' },
    'master',
  );
  assert.match(masterEnv, /MASTER_HOST=0\.0\.0\.0/);
  assert.match(masterEnv, /REDIS_URL=redis:\/\/localhost:6379\/0/);
});

test('computeChecklistProgress counts checked items accurately', () => {
  const sample: ChecklistItem[] = [
    { id: 'a', group: 'Master Node', label: 'A', detail: '', role: 'master' },
    { id: 'b', group: 'Master Node', label: 'B', detail: '', role: 'master' },
    { id: 'c', group: 'Worker Nodes', label: 'C', detail: '', role: 'worker' },
    { id: 'd', group: 'Blender & LAN', label: 'D', detail: '', role: 'both' },
  ];
  assert.deepEqual(computeChecklistProgress(sample, { a: true, c: true }), {
    completed: 2,
    total: 4,
    percent: 50,
  });
  assert.deepEqual(computeChecklistProgress([], {}), {
    completed: 0,
    total: 0,
    percent: 0,
  });
});
