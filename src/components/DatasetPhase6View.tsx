import { useState } from 'react';
import type { EnvironmentProfile } from '../types/setup';
import { isValidIpv4, sanitizePort } from '../utils/setupGenerator';
import { CodeBlock } from './CodeBlock';

interface DatasetPhase6ViewProps {
  profile: EnvironmentProfile;
}

const PIPELINE_STEPS = [
  { label: 'Raw dataset', value: 'render_performance_raw.csv', detail: 'Incremental append, resumable key skip' },
  { label: 'Target term', value: 'actual_render_time', detail: 'Overhead D stored separately' },
  { label: 'Outlier rule', value: 'IQR flag', detail: 'Flagged per scene + worker, never silently dropped' },
  { label: 'Split seed', value: '42', detail: '70/15/15 scene-grouped + unseen worker split' },
];

export function DatasetPhase6View({ profile }: DatasetPhase6ViewProps) {
  const [scenes, setScenes] = useState(15);
  const [workers, setWorkers] = useState(2);
  const [framesPerScene, setFramesPerScene] = useState(4);
  const [configs, setConfigs] = useState(2);
  const [repeats, setRepeats] = useState(3);
  const [warmups, setWarmups] = useState(1);
  const [avgSeconds, setAvgSeconds] = useState(5);
  const [cooldown, setCooldown] = useState(2);

  const totalRenders = scenes * workers * framesPerScene * configs * (repeats + warmups);
  const estMinutes = Math.round(((totalRenders * (avgSeconds + cooldown)) / 60) * 10) / 10;

  const apiPort = sanitizePort(profile.apiPort, 8000);
  const masterIp = isValidIpv4(profile.masterLanIp) ? profile.masterLanIp.trim() : '127.0.0.1';

  const commands = [
    '# 1. Generate 15 synthetic animated scenes',
    'blender -b --factory-startup --python machine_learning/generate_synthetic_scenes.py -- \\',
    '  --output-dir datasets/scenes/synthetic --count 15 --frames 24 --seed 42',
    '',
    '# 2. Add camera orbit animation to a static scene (e.g. BMW27)',
    'blender -b -Y datasets/scenes/bmw27/bmw27.blend \\',
    '  --python machine_learning/add_camera_animation.py -- \\',
    '  --output datasets/scenes/bmw27/bmw27_animated.blend --frames 30 --degrees 60',
    '',
    '# 3. Pilot run (2 scenes, 1 config, 2 frames, 1 repeat)',
    `python machine_learning/collect_data.py --plan datasets/collection_plan.json --master-url http://${masterIp}:${apiPort} --email <EMAIL> --password <PASS> --pilot`,
    '',
    '# 4. Full resumable collection run',
    `python machine_learning/collect_data.py --plan datasets/collection_plan.json --master-url http://${masterIp}:${apiPort} --email <EMAIL> --password <PASS> --repeats ${repeats} --warmup ${warmups} --cooldown-seconds ${cooldown}`,
    '',
    '# 5. Clean, validate schema, create leakage-safe splits & report plots',
    'python machine_learning/preprocessing.py --raw-csv datasets/render_performance_raw.csv --output-csv datasets/render_performance.csv --holdout-worker-id 2 --seed 42',
    'python machine_learning/dataset_report.py --dataset-csv datasets/render_performance.csv --output-dir docs/dataset',
    'pytest -v tests/test_phase6_data_pipeline.py',
  ].join('\n');

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-200 pb-6">
        <p className="text-xs font-medium text-slate-500">
          Phase 6 · Real render measurements · Leakage-safe splits · No model training yet
        </p>
        <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
          Dataset Collection & Preprocessing
        </h1>
        <p className="mt-2 max-w-2xl text-sm sm:text-[15px] leading-relaxed text-slate-600">
          Generate 15–25 independent animated scenes, collect real single-frame timings across physical
          LAN workers with warm-ups and cooldowns, validate the schema, flag IQR outliers, and produce
          reproducible grouped and unseen-hardware splits.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {PIPELINE_STEPS.map((item) => (
          <div key={item.label} className="bg-white border border-slate-200 rounded-lg p-4">
            <div className="text-xs text-slate-500">{item.label}</div>
            <div className="mt-1 text-[14px] font-bold font-mono text-slate-900 truncate">{item.value}</div>
            <div className="mt-0.5 text-xs text-slate-500">{item.detail}</div>
          </div>
        ))}
      </div>

      {/* Interactive collection-time estimator */}
      <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900">01. Collection-time estimator</h2>
          <div className="text-sm font-semibold text-[#C2410C] tabular-nums">
            {totalRenders.toLocaleString()} renders · ~{estMinutes.toLocaleString()} min ({(estMinutes / 60).toFixed(1)} h)
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          {[
            { label: 'Scenes', val: scenes, set: setScenes, min: 1 },
            { label: 'Workers', val: workers, set: setWorkers, min: 1 },
            { label: 'Frames / scene', val: framesPerScene, set: setFramesPerScene, min: 1 },
            { label: 'Configs', val: configs, set: setConfigs, min: 1 },
            { label: 'Repeats (R)', val: repeats, set: setRepeats, min: 1 },
            { label: 'Warm-ups', val: warmups, set: setWarmups, min: 0 },
            { label: 'Avg render (s)', val: avgSeconds, set: setAvgSeconds, min: 1 },
            { label: 'Cooldown (s)', val: cooldown, set: setCooldown, min: 0 },
          ].map((field) => (
            <label key={field.label} className="space-y-1">
              <span className="text-slate-600 font-medium">{field.label}</span>
              <input
                type="number"
                min={field.min}
                value={field.val}
                onChange={(e) => field.set(Math.max(field.min, Number(e.target.value) || field.min))}
                className="w-full px-2.5 py-1.5 font-mono text-slate-900 bg-slate-50 border border-slate-300 rounded-md tabular-nums focus:outline-2 focus:outline-[#EA580C]"
              />
            </label>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">02. Scene generation, collection & preprocessing commands</h2>
        <CodeBlock title="Phase 6 pipeline commands" content={commands} />
      </section>
    </div>
  );
}
