import assert from 'node:assert/strict';
import test from 'node:test';
import {
  computeFrameCount,
  computeJobProgressPercent,
  csvEscape,
  formatBytes,
  formatDuration,
  formatMetric,
  validateApiBaseUrl,
  validateJobConfig,
  validateProjectUpload,
  validateRegistrationForm,
} from './validation.ts';

test('validateRegistrationForm catches weak password and mismatch', () => {
  const errs = validateRegistrationForm({
    name: 'A',
    email: 'bad-email',
    password: 'weak',
    confirmPassword: 'different',
  });
  assert.ok(errs.name);
  assert.ok(errs.email);
  assert.ok(errs.password);
  assert.ok(errs.confirmPassword);

  const ok = validateRegistrationForm({
    name: 'Alice Render',
    email: 'alice@example.com',
    password: 'StrongPassword1',
    confirmPassword: 'StrongPassword1',
  });
  assert.deepEqual(ok, {});
});

test('validateApiBaseUrl enforces http/https', () => {
  assert.equal(validateApiBaseUrl('http://127.0.0.1:8000'), null);
  assert.equal(validateApiBaseUrl('https://master.lan:8443'), null);
  assert.ok(validateApiBaseUrl('ftp://127.0.0.1:8000'));
  assert.ok(validateApiBaseUrl('not-a-url'));
});

test('validateProjectUpload enforces .blend and optional .zip', () => {
  assert.ok(validateProjectUpload({ name: 'Shot 1', blendFile: null }).blendFile);
  assert.ok(
    validateProjectUpload({ name: 'Shot 1', blendFile: { name: 'scene.obj', size: 100 } }).blendFile,
  );
  assert.ok(
    validateProjectUpload({
      name: 'Shot 1',
      blendFile: { name: 'scene.blend', size: 1024 },
      assetsZip: { name: 'textures.rar', size: 1024 },
    }).assetsZip,
  );
  assert.deepEqual(
    validateProjectUpload({
      name: 'Shot 1',
      blendFile: { name: 'scene.blend', size: 1024 },
      assetsZip: { name: 'textures.zip', size: 2048 },
    }),
    {},
  );
});

test('computeFrameCount and validateJobConfig enforce limits', () => {
  assert.equal(computeFrameCount(1, 10, 1), 10);
  assert.equal(computeFrameCount(1, 10, 3), 4);
  assert.equal(computeFrameCount(10, 5, 1), 0);

  const invalid = validateJobConfig({
    project_id: 1,
    frame_start: 1,
    frame_end: 20000,
    frame_step: 1,
    fps: 24,
    samples: 64,
    resolution_x: 1280,
    resolution_y: 720,
    engine: 'CYCLES',
    device: 'CPU',
    scheduler_mode: 'ml_ect',
  });
  assert.ok(invalid.frame_end);

  const valid = validateJobConfig({
    project_id: 1,
    frame_start: 1,
    frame_end: 24,
    frame_step: 1,
    fps: 24,
    samples: 32,
    resolution_x: 1280,
    resolution_y: 720,
    engine: 'CYCLES',
    device: 'CPU',
    scheduler_mode: 'ml_ect',
  });
  assert.deepEqual(valid, {});
});

test('computeJobProgressPercent handles missing counts honestly', () => {
  assert.equal(computeJobProgressPercent({ frame_count: 10, task_counts: null }), null);
  assert.equal(
    computeJobProgressPercent({
      frame_count: 10,
      task_counts: { pending: 5, running: 2, completed: 3, failed: 0, cancelled: 0 },
    }),
    30,
  );
});

test('formatting helpers return N/A for unavailable values', () => {
  assert.equal(formatBytes(null), 'N/A');
  assert.equal(formatDuration(undefined), 'N/A');
  assert.equal(formatMetric(null, '%'), 'N/A');
  assert.equal(formatDuration(125), '2m 5s');
  assert.equal(csvEscape('a,"b"'), '"a,""b"""');
});
