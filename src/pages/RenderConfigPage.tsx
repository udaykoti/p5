import React, { useCallback, useEffect, useState } from 'react';
import { Play, Sparkles } from 'lucide-react';
import { jobApi, projectApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  AppRoute,
  ProjectResponse,
  RenderDevice,
  RenderEngine,
  SchedulerMode,
} from '../types/api';
import {
  computeFrameCount,
  validateJobConfig,
  type FieldErrors,
} from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  Field,
  PageHeader,
  inputClass,
} from '../components/ui';

interface RenderConfigPageProps {
  initialProjectId: number | null;
  onNavigate: (route: AppRoute) => void;
  onJobCreated: (jobId: number) => void;
}

const SCHEDULERS: { id: SchedulerMode; label: string; desc: string }[] = [
  { id: 'ml_ect', label: 'ML-Assisted ECT', desc: 'Predicts frame duration via Random Forest to minimize Expected Completion Time.' },
  { id: 'resource_aware', label: 'Resource-Aware', desc: 'Scores workers by benchmark, free CPU, free RAM, GPU availability, and queue depth.' },
  { id: 'round_robin', label: 'Round Robin', desc: 'Cycles eligible workers evenly without render-time prediction.' },
  { id: 'static', label: 'Static Partitioning', desc: 'Splits frame ranges equally across currently eligible workers at start time.' },
];

export const RenderConfigPage: React.FC<RenderConfigPageProps> = ({
  initialProjectId,
  onNavigate,
  onJobCreated,
}) => {
  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState<string | null>(null);

  const [projectId, setProjectId] = useState<number>(initialProjectId ?? 0);
  const [frameStart, setFrameStart] = useState(1);
  const [frameEnd, setFrameEnd] = useState(24);
  const [frameStep, setFrameStep] = useState(1);
  const [fps, setFps] = useState(24);
  const [engine, setEngine] = useState<RenderEngine>('CYCLES');
  const [device, setDevice] = useState<RenderDevice>('CPU');
  const [samples, setSamples] = useState(32);
  const [resX, setResX] = useState(1280);
  const [resY, setResY] = useState(720);
  const [schedulerMode, setSchedulerMode] = useState<SchedulerMode>('ml_ect');
  const [autoStart, setAutoStart] = useState(true);
  const [analyzeFirst, setAnalyzeFirst] = useState(false);

  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitErr, setSubmitErr] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setLoadErr(null);
    try {
      const list = await projectApi.list();
      setProjects(list);
      if (initialProjectId && list.some((p) => p.project_id === initialProjectId)) {
        setProjectId(initialProjectId);
      } else if (list.length > 0) {
        setProjectId((prev) => (prev > 0 ? prev : list[0].project_id));
      }
    } catch (err) {
      setLoadErr(err instanceof ApiError ? err.message : 'Unable to fetch projects.');
    } finally {
      setLoading(false);
    }
  }, [initialProjectId]);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const frameCount = computeFrameCount(frameStart, frameEnd, frameStep);
  const estDurationSec = fps > 0 && frameCount > 0 ? frameCount / fps : 0;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitErr(null);
    setStatusNote(null);

    const payload = {
      project_id: projectId,
      frame_start: Number(frameStart),
      frame_end: Number(frameEnd),
      frame_step: Number(frameStep),
      fps: Number(fps),
      engine,
      device,
      samples: Number(samples),
      resolution_x: Number(resX),
      resolution_y: Number(resY),
      scheduler_mode: schedulerMode,
    };
    const nextErrors = validateJobConfig(payload);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    try {
      setStatusNote('Creating render job...');
      const job = await jobApi.create(payload);

      if (analyzeFirst) {
        setStatusNote('Running headless Blender scene analysis...');
        try {
          await jobApi.analyze(job.job_id);
        } catch (analyzeErr) {
          setStatusNote(
            `Job #${job.job_id} created, but scene analysis returned an error: ${
              analyzeErr instanceof ApiError ? analyzeErr.message : 'analysis failed'
            }`,
          );
        }
      }

      if (autoStart) {
        setStatusNote(`Starting distributed job #${job.job_id} with ${schedulerMode}...`);
        await jobApi.start(job.job_id, schedulerMode);
      }

      onJobCreated(job.job_id);
      onNavigate('live');
    } catch (err) {
      setSubmitErr(err instanceof ApiError ? err.message : 'Failed to create render job.');
      setStatusNote(null);
    } finally {
      setSubmitting(false);
    }
  };

  if (!loading && projects.length === 0 && !loadErr) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Configure Render"
          description="Set frame range, resolution, samples, render engine, and scheduling algorithm for a distributed job."
        />
        <EmptyState
          icon={<Play className="w-5 h-5" aria-hidden="true" />}
          title="Upload a project first"
          description="You need at least one uploaded .blend project before creating a render job."
          action={
            <Button variant="primary" size="sm" onClick={() => onNavigate('upload')}>
              Upload .blend file
            </Button>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Configure Render"
        description="Define rendering parameters and choose one of the four implemented schedulers."
      />

      {loadErr && <Banner tone="error">{loadErr}</Banner>}
      {submitErr && <Banner tone="error">{submitErr}</Banner>}
      {statusNote && submitting && <Banner tone="info">{statusNote}</Banner>}

      <form onSubmit={handleSubmit} noValidate className="grid lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-8 p-6 space-y-6">
          <Field label="Project" htmlFor="cfg-project" error={errors.project_id}>
            <select
              id="cfg-project"
              value={projectId}
              onChange={(e) => setProjectId(Number(e.target.value))}
              className={inputClass}
              disabled={loading}
            >
              {projects.map((p) => (
                <option key={p.project_id} value={p.project_id}>
                  #{p.project_id} — {p.name}
                </option>
              ))}
            </select>
          </Field>

          <div className="grid sm:grid-cols-4 gap-4">
            <Field label="Start frame" htmlFor="cfg-fstart" error={errors.frame_start}>
              <input
                id="cfg-fstart"
                type="number"
                min={1}
                value={frameStart}
                onChange={(e) => setFrameStart(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
            <Field label="End frame" htmlFor="cfg-fend" error={errors.frame_end}>
              <input
                id="cfg-fend"
                type="number"
                min={1}
                value={frameEnd}
                onChange={(e) => setFrameEnd(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
            <Field label="Frame step" htmlFor="cfg-fstep" error={errors.frame_step}>
              <input
                id="cfg-fstep"
                type="number"
                min={1}
                max={1000}
                value={frameStep}
                onChange={(e) => setFrameStep(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
            <Field label="FPS" htmlFor="cfg-fps" error={errors.fps}>
              <input
                id="cfg-fps"
                type="number"
                min={1}
                max={240}
                value={fps}
                onChange={(e) => setFps(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
          </div>

          <div className="grid sm:grid-cols-3 gap-4">
            <Field label="Resolution width (px)" htmlFor="cfg-rx" error={errors.resolution_x}>
              <input
                id="cfg-rx"
                type="number"
                min={64}
                max={15360}
                value={resX}
                onChange={(e) => setResX(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
            <Field label="Resolution height (px)" htmlFor="cfg-ry" error={errors.resolution_y}>
              <input
                id="cfg-ry"
                type="number"
                min={64}
                max={8640}
                value={resY}
                onChange={(e) => setResY(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
            <Field label="Samples" htmlFor="cfg-samples" error={errors.samples}>
              <input
                id="cfg-samples"
                type="number"
                min={1}
                max={16384}
                value={samples}
                onChange={(e) => setSamples(Number(e.target.value))}
                className={`${inputClass} tabular-nums`}
              />
            </Field>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <Field label="Render engine" htmlFor="cfg-engine">
              <select
                id="cfg-engine"
                value={engine}
                onChange={(e) => setEngine(e.target.value as RenderEngine)}
                className={inputClass}
              >
                <option value="CYCLES">Cycles</option>
                <option value="EEVEE">EEVEE</option>
              </select>
            </Field>
            <Field label="Compute device" htmlFor="cfg-device">
              <select
                id="cfg-device"
                value={device}
                onChange={(e) => setDevice(e.target.value as RenderDevice)}
                className={inputClass}
              >
                <option value="CPU">CPU</option>
                <option value="GPU">GPU</option>
                <option value="CUDA">CUDA</option>
                <option value="OPTIX">OptiX</option>
                <option value="AUTO">Auto</option>
              </select>
            </Field>
          </div>

          <div className="space-y-2.5">
            <div className="text-xs font-semibold text-[#181426]">Scheduler algorithm</div>
            <div className="grid sm:grid-cols-2 gap-3">
              {SCHEDULERS.map((s) => {
                const selected = schedulerMode === s.id;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setSchedulerMode(s.id)}
                    className={`p-3.5 rounded-xl border text-left transition-colors cursor-pointer ${
                      selected
                        ? 'border-[#6941C6] bg-[#F3EEFD]/70'
                        : 'border-[#E6E2F0] bg-white hover:border-[#D3CDE4]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`text-sm font-semibold ${selected ? 'text-[#6941C6]' : 'text-[#181426]'}`}>
                        {s.label}
                      </span>
                      {s.id === 'ml_ect' && (
                        <Sparkles className="w-3.5 h-3.5 text-[#6941C6] shrink-0" aria-hidden="true" />
                      )}
                    </div>
                    <p className="mt-1 text-xs text-[#4A455A] leading-relaxed">{s.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-4 p-6 flex flex-col justify-between space-y-6 h-fit">
          <div className="space-y-4">
            <h2 className="text-sm font-semibold text-[#181426]">Job Summary</h2>
            <dl className="divide-y divide-[#E6E2F0] text-sm">
              <div className="py-2.5 flex justify-between gap-2">
                <dt className="text-[#6E6882]">Total frames</dt>
                <dd className="font-mono font-semibold tabular-nums text-[#181426]">{frameCount}</dd>
              </div>
              <div className="py-2.5 flex justify-between gap-2">
                <dt className="text-[#6E6882]">Output duration</dt>
                <dd className="font-mono tabular-nums text-[#181426]">{estDurationSec.toFixed(2)}s</dd>
              </div>
              <div className="py-2.5 flex justify-between gap-2">
                <dt className="text-[#6E6882]">Resolution</dt>
                <dd className="font-mono tabular-nums text-[#181426]">
                  {resX} × {resY}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between gap-2">
                <dt className="text-[#6E6882]">Engine / Device</dt>
                <dd className="font-mono text-[#181426]">
                  {engine} / {device}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between gap-2">
                <dt className="text-[#6E6882]">ML time estimate</dt>
                <dd className="text-xs text-[#6E6882] text-right">Available after task creation</dd>
              </div>
            </dl>

            <div className="space-y-2.5 pt-2 border-t border-[#E6E2F0]">
              <label className="flex items-start gap-2.5 text-xs text-[#4A455A] cursor-pointer">
                <input
                  type="checkbox"
                  checked={analyzeFirst}
                  onChange={(e) => setAnalyzeFirst(e.target.checked)}
                  className="mt-0.5 accent-[#6941C6]"
                />
                <span>Run Blender scene analysis before starting (requires Blender installed on master).</span>
              </label>
              <label className="flex items-start gap-2.5 text-xs text-[#4A455A] cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoStart}
                  onChange={(e) => setAutoStart(e.target.checked)}
                  className="mt-0.5 accent-[#6941C6]"
                />
                <span>Enqueue tasks to Redis and start immediately after creation.</span>
              </label>
            </div>
          </div>

          <Button type="submit" variant="primary" size="lg" loading={submitting} className="w-full">
            <Play className="w-4 h-4" aria-hidden="true" />
            {autoStart ? 'Create & start job' : 'Create queued job'}
          </Button>
        </Card>
      </form>
    </div>
  );
};
