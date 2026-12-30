import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Film, Play, ShieldCheck, Square } from 'lucide-react';
import { jobApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  AppRoute,
  FrameValidationResponse,
  JobResponse,
  TaskResponse,
} from '../types/api';
import {
  computeElapsedSeconds,
  computeJobProgressPercent,
  formatDuration,
  formatTimestamp,
  schedulerLabel,
} from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  MetricCard,
  PageHeader,
  ProgressBar,
  RefreshButton,
  StatusText,
  TableSkeleton,
  inputClass,
} from '../components/ui';

interface LiveRenderPageProps {
  selectedJobId: number | null;
  onSelectJob: (jobId: number) => void;
  onNavigate: (route: AppRoute) => void;
}

export const LiveRenderPage: React.FC<LiveRenderPageProps> = ({
  selectedJobId,
  onSelectJob,
  onNavigate,
}) => {
  const [jobs, setJobs] = useState<JobResponse[]>([]);
  const [job, setJob] = useState<JobResponse | null>(null);
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [validation, setValidation] = useState<FrameValidationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [busyAction, setBusyAction] = useState(false);
  const [polling, setPolling] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const fetchSnapshot = useCallback(async (targetId: number | null) => {
    setError(null);
    try {
      const list = await jobApi.list(1, 50);
      setJobs(list.items);
      const idToFetch = targetId ?? list.items[0]?.job_id ?? null;
      if (!idToFetch) {
        setJob(null);
        setTasks([]);
        setLoading(false);
        return;
      }
      if (idToFetch !== targetId) {
        onSelectJob(idToFetch);
      }
      const [jobRes, taskRes] = await Promise.all([
        jobApi.get(idToFetch),
        jobApi.tasks(idToFetch),
      ]);
      setJob(jobRes);
      setTasks(taskRes);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to fetch live job status.');
    } finally {
      setLoading(false);
    }
  }, [onSelectJob]);

  useEffect(() => {
    fetchSnapshot(selectedJobId);
  }, [selectedJobId, fetchSnapshot]);

  useEffect(() => {
    if (!polling || !job) return;
    const isActive = ['queued', 'running', 'render_complete', 'assembling'].includes(job.status);
    if (!isActive) return;

    const timer = window.setInterval(() => {
      fetchSnapshot(job.job_id);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [polling, job, fetchSnapshot]);

  const handleStartJob = async () => {
    if (!job) return;
    setBusyAction(true);
    setActionMsg(null);
    try {
      await jobApi.start(job.job_id);
      setActionMsg(`Job #${job.job_id} enqueued and marked running.`);
      await fetchSnapshot(job.job_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not start job.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleCancelJob = async () => {
    if (!job) return;
    setBusyAction(true);
    setActionMsg(null);
    try {
      await jobApi.cancel(job.job_id);
      setConfirmCancel(false);
      setActionMsg(`Job #${job.job_id} cancelled. Completed frames are preserved.`);
      await fetchSnapshot(job.job_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not cancel job.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleValidateFrames = async () => {
    if (!job) return;
    setBusyAction(true);
    setActionMsg(null);
    try {
      const report = await jobApi.validateFrames(job.job_id, true);
      setValidation(report);
      if (report.requeued_frames.length > 0) {
        setActionMsg(
          `Validation re-queued ${report.requeued_frames.length} bad/missing frame(s); job transitioned back to running if previously render_complete.`,
        );
      } else if (report.valid) {
        setActionMsg('All frames passed Pillow validation.');
      }
      await fetchSnapshot(job.job_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Frame validation failed.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleAssembleVideo = async () => {
    if (!job) return;
    setBusyAction(true);
    setActionMsg(null);
    try {
      const res = await jobApi.assembleVideo(job.job_id);
      setActionMsg(`Verified MP4 assembled (${res.frame_count} frames, ${res.codec}).`);
      await fetchSnapshot(job.job_id);
      onNavigate('results');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Video assembly failed.');
    } finally {
      setBusyAction(false);
    }
  };

  const counts = job?.task_counts;
  const pct = job ? computeJobProgressPercent(job) : null;
  const elapsed = job ? computeElapsedSeconds(job.started_at, job.finished_at) : null;
  const completedDurations = tasks
    .filter((t) => t.status === 'completed' && typeof t.duration_seconds === 'number')
    .map((t) => t.duration_seconds as number);
  const avgFrameSec =
    completedDurations.length > 0
      ? completedDurations.reduce((a, b) => a + b, 0) / completedDurations.length
      : null;
  const remainingFrames = (counts?.pending ?? 0) + (counts?.running ?? 0);
  const activeWorkersCount = new Set(
    tasks.filter((t) => t.status === 'running' && t.worker_id !== null).map((t) => t.worker_id),
  ).size;
  const etaSeconds =
    avgFrameSec !== null && remainingFrames > 0
      ? (avgFrameSec * remainingFrames) / Math.max(1, activeWorkersCount)
      : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Live Rendering"
        description="Real-time frame task tracking via periodic non-blocking polling. Handles render_complete to running transitions when validation re-queues frames."
        actions={
          <>
            <label className="inline-flex items-center gap-2 text-xs text-[#4A455A] mr-2 cursor-pointer">
              <input
                type="checkbox"
                checked={polling}
                onChange={(e) => setPolling(e.target.checked)}
                className="accent-[#6941C6]"
              />
              Auto-poll (5s)
            </label>
            <RefreshButton onClick={() => fetchSnapshot(selectedJobId)} loading={loading} />
          </>
        }
      />

      {error && <Banner tone="error">{error}</Banner>}
      {actionMsg && <Banner tone="success">{actionMsg}</Banner>}

      {!loading && jobs.length === 0 ? (
        <EmptyState
          icon={<Activity className="w-5 h-5" aria-hidden="true" />}
          title="No jobs to monitor"
          description="Create a render job to track frame-by-frame execution, assigned workers, and recovery events."
          action={
            <Button variant="primary" size="sm" onClick={() => onNavigate('configure')}>
              Configure render job
            </Button>
          }
        />
      ) : (
        <>
          <Card className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0 flex-1">
              <label htmlFor="live-job-select" className="text-xs font-semibold text-[#181426] shrink-0">
                Active Job
              </label>
              <select
                id="live-job-select"
                value={job?.job_id ?? ''}
                onChange={(e) => onSelectJob(Number(e.target.value))}
                className={`${inputClass} max-w-sm`}
              >
                {jobs.map((j) => (
                  <option key={j.job_id} value={j.job_id}>
                    #{j.job_id} · {j.engine} · {j.status} ({j.frame_count} frames)
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center gap-2 shrink-0 flex-wrap">
              {job?.status === 'queued' && (
                <Button variant="primary" size="sm" onClick={handleStartJob} loading={busyAction}>
                  <Play className="w-3.5 h-3.5" aria-hidden="true" />
                  Start
                </Button>
              )}
              {job && ['render_complete', 'running', 'completed'].includes(job.status) && (
                <Button variant="secondary" size="sm" onClick={handleValidateFrames} loading={busyAction}>
                  <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
                  Validate frames
                </Button>
              )}
              {job && job.status === 'render_complete' && (
                <Button variant="mint" size="sm" onClick={handleAssembleVideo} loading={busyAction}>
                  <Film className="w-3.5 h-3.5" aria-hidden="true" />
                  Assemble MP4
                </Button>
              )}
              {job && ['queued', 'running', 'render_complete'].includes(job.status) && (
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => setConfirmCancel(true)}
                  disabled={busyAction}
                >
                  <Square className="w-3.5 h-3.5" aria-hidden="true" />
                  Cancel job
                </Button>
              )}
            </div>
          </Card>

          {job?.warning_message && (
            <Banner tone="warning" title="Job warning">
              {job.warning_message}
            </Banner>
          )}

          {validation && (
            <Banner tone={validation.valid ? 'success' : 'warning'} title="Frame validation report">
              Checked {validation.total_checked} frame(s). Missing: {validation.missing_frames.length} ·
              Corrupt: {validation.corrupt_frames.length} · Zero-byte: {validation.zero_byte_frames.length} ·
              Duplicate: {validation.duplicate_frames.length} · Re-queued: {validation.requeued_frames.length}.
            </Banner>
          )}

          {job && (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <MetricCard
                  label="Status"
                  value={job.status.replace(/_/g, ' ')}
                  detail={`Scheduler: ${schedulerLabel(job.scheduler_mode)}`}
                  accent={job.status === 'completed' ? 'mint' : 'violet'}
                />
                <MetricCard
                  label="Completed Frames"
                  value={counts ? `${counts.completed} / ${job.frame_count}` : 'N/A'}
                  detail={
                    counts
                      ? `${counts.running} running · ${counts.pending} pending · ${counts.failed} failed`
                      : 'Counts unavailable'
                  }
                  accent="mint"
                />
                <MetricCard
                  label="Elapsed Time"
                  value={formatDuration(elapsed)}
                  detail={job.started_at ? `Started ${formatTimestamp(job.started_at)}` : 'Not started'}
                />
                <MetricCard
                  label="Estimated ETA"
                  value={formatDuration(etaSeconds)}
                  detail={
                    avgFrameSec !== null
                      ? `Avg ${avgFrameSec.toFixed(2)}s/frame`
                      : 'Waiting for completed frame'
                  }
                />
              </div>

              <Card className="p-5 space-y-2">
                <ProgressBar
                  percent={pct}
                  tone={job.status === 'completed' ? 'mint' : 'violet'}
                  label={`Job #${job.job_id} progress`}
                />
                <div className="text-xs text-[#6E6882] flex flex-wrap items-center justify-between gap-2">
                  <span>
                    {job.resolution_x}×{job.resolution_y} · {job.fps} fps · {job.samples} samples ·{' '}
                    {job.engine} ({job.device})
                  </span>
                  <span>{lastUpdated ? `Updated ${formatTimestamp(lastUpdated)}` : ''}</span>
                </div>
              </Card>
            </>
          )}

          <Card>
            <div className="px-5 py-4 border-b border-[#E6E2F0]">
              <h2 className="text-sm font-semibold text-[#181426]">Frame Tasks</h2>
              <p className="text-xs text-[#6E6882]">Per-frame assignments, retries, and durations from GET /jobs/{'{id}'}/tasks</p>
            </div>
            {loading ? (
              <TableSkeleton rows={6} />
            ) : tasks.length === 0 ? (
              <div className="p-6 text-sm text-[#6E6882] text-center">
                No frame tasks have been generated yet. Start the job to create and enqueue tasks.
              </div>
            ) : (
              <div className="overflow-x-auto rg-scroll">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                      <th className="py-3 px-5">Frame</th>
                      <th className="py-3 px-4">Task ID</th>
                      <th className="py-3 px-4">Worker</th>
                      <th className="py-3 px-4">Status</th>
                      <th className="py-3 px-4">Device</th>
                      <th className="py-3 px-4 text-right">Retries</th>
                      <th className="py-3 px-4 text-right">Duration</th>
                      <th className="py-3 px-5">Error</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E6E2F0]">
                    {tasks.map((t) => (
                      <tr key={t.task_id} className="hover:bg-[#F8F7FC]">
                        <td className="py-2.5 px-5 font-mono text-xs font-semibold tabular-nums text-[#181426]">
                          {String(t.frame_number).padStart(4, '0')}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-xs text-[#6E6882]">#{t.task_id}</td>
                        <td className="py-2.5 px-4 font-mono text-xs text-[#4A455A]">
                          {t.worker_id !== null ? `Worker #${t.worker_id}` : '—'}
                        </td>
                        <td className="py-2.5 px-4">
                          <StatusText status={t.status} />
                        </td>
                        <td className="py-2.5 px-4 text-xs text-[#4A455A]">{t.device_used ?? 'N/A'}</td>
                        <td className="py-2.5 px-4 text-right font-mono text-xs tabular-nums text-[#4A455A]">
                          {t.retry_count}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono text-xs tabular-nums text-[#181426]">
                          {formatDuration(t.duration_seconds)}
                        </td>
                        <td className="py-2.5 px-5 text-xs text-[#B91C1C] max-w-[240px] truncate" title={t.error_message ?? ''}>
                          {t.error_message ?? '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}

      <ConfirmDialog
        open={confirmCancel}
        title={`Cancel render job #${job?.job_id ?? ''}?`}
        description="Pending tasks will be removed from the Redis queue and active workers will receive cancel signals on their next heartbeat. Already completed frames are preserved."
        confirmLabel="Yes, cancel job"
        tone="danger"
        loading={busyAction}
        onConfirm={handleCancelJob}
        onCancel={() => setConfirmCancel(false)}
      />
    </div>
  );
};
