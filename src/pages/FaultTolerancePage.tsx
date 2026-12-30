import React, { useCallback, useEffect, useState } from 'react';
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import { jobApi, workerApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type { JobResponse, TaskResponse, WorkerResponse } from '../types/api';
import { formatTimestamp } from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  MetricCard,
  PageHeader,
  RefreshButton,
  StatusText,
  TableSkeleton,
} from '../components/ui';

export const FaultTolerancePage: React.FC = () => {
  const [workers, setWorkers] = useState<WorkerResponse[]>([]);
  const [jobs, setJobs] = useState<JobResponse[]>([]);
  const [retriedTasks, setRetriedTasks] = useState<(TaskResponse & { jobId: number })[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [wRes, jRes] = await Promise.allSettled([workerApi.list(), jobApi.list(1, 25)]);
    if (wRes.status === 'fulfilled') {
      setWorkers(wRes.value);
    } else {
      setError(wRes.reason instanceof ApiError ? wRes.reason.message : 'Unable to fetch workers.');
    }

    if (jRes.status === 'fulfilled') {
      const list = jRes.value.items;
      setJobs(list);
      const taskResults = await Promise.allSettled(
        list.slice(0, 10).map(async (j) => {
          const ts = await jobApi.tasks(j.job_id);
          return ts.map((t) => ({ ...t, jobId: j.job_id }));
        }),
      );
      const collected: (TaskResponse & { jobId: number })[] = [];
      for (const r of taskResults) {
        if (r.status === 'fulfilled') {
          for (const t of r.value) {
            if (t.retry_count > 0 || t.status === 'failed' || t.error_message) {
              collected.push(t);
            }
          }
        }
      }
      setRetriedTasks(collected);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const offlineWorkers = workers.filter((w) => w.status === 'offline');
  const failedTasks = retriedTasks.filter((t) => t.status === 'failed');
  const warnedJobs = jobs.filter((j) => Boolean(j.warning_message));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Fault Tolerance & Recovery"
        description="Monitors offline workers, retried tasks, permanent failures, and job warnings from the live FastAPI master."
        actions={<RefreshButton onClick={loadData} loading={loading} />}
      />

      {error && <Banner tone="error">{error}</Banner>}

      <Banner tone="warning" title="Single-master architecture limitation">
        Master high availability / active-active failover is <strong>not</strong> solved. On master
        restart, <code>rebuild_queue_on_startup()</code> reconciles SQLite tasks back into Redis
        and flags stale workers for re-registration, but one FastAPI master remains a single point
        of coordination.
      </Banner>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Offline Workers"
          value={loading ? '—' : String(offlineWorkers.length)}
          detail={`of ${workers.length} registered`}
          accent="violet"
        />
        <MetricCard
          label="Tasks With Retries / Errors"
          value={loading ? '—' : String(retriedTasks.length)}
          detail="From recent 10 jobs"
        />
        <MetricCard
          label="Permanent Failures"
          value={loading ? '—' : String(failedTasks.length)}
          detail="After 1 initial + MAX_RETRIES (3) = 4 attempts"
        />
        <MetricCard
          label="Recovery / Detection Latency"
          value="N/A"
          detail="Not exposed in TaskResponse schema yet"
        />
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-[#181426] mb-2">Retry Policy Definition</h2>
        <p className="text-sm text-[#4A455A] leading-relaxed">
          <code>MAX_RETRIES=3</code> defines <strong>three retries after the initial attempt</strong>{' '}
          (up to <strong>4 total attempts</strong>). When <code>retry_count &gt; max_retries</code>,
          the task transitions to <code>FAILED</code> permanently and appends a warning message to
          the parent job without corrupting completed frames.
        </p>
      </Card>

      {/* Offline Workers */}
      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0]">
          <h2 className="text-sm font-semibold text-[#181426]">Offline / Disconnected Workers</h2>
        </div>
        {loading ? (
          <TableSkeleton rows={3} />
        ) : offlineWorkers.length === 0 ? (
          <div className="p-6 text-sm text-[#059669] flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 shrink-0" aria-hidden="true" />
            No registered workers are currently marked offline.
          </div>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">Worker</th>
                  <th className="py-3 px-4">IP Address</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-5 text-right">Last Seen</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {offlineWorkers.map((w) => (
                  <tr key={w.worker_id} className="hover:bg-[#F8F7FC]">
                    <td className="py-3 px-5 font-semibold text-[#181426]">
                      {w.hostname} <span className="font-mono text-xs text-[#6E6882]">#{w.worker_id}</span>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#4A455A]">{w.ip_address}</td>
                    <td className="py-3 px-4">
                      <StatusText status={w.status} />
                    </td>
                    <td className="py-3 px-5 text-right text-xs text-[#6E6882] tabular-nums">
                      {formatTimestamp(w.last_seen)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Retried & Failed Tasks */}
      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0]">
          <h2 className="text-sm font-semibold text-[#181426]">Retried & Failed Tasks</h2>
          <p className="text-xs text-[#6E6882]">Tasks across recent jobs with retry_count &gt; 0, failed status, or error messages</p>
        </div>
        {loading ? (
          <TableSkeleton rows={4} />
        ) : retriedTasks.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<ShieldAlert className="w-5 h-5" aria-hidden="true" />}
              title="No recovery events recorded"
              description="Worker timeouts, task failures, duplicate frame detections, and retry counts will appear here once tasks run."
            />
          </div>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">Job / Frame</th>
                  <th className="py-3 px-4">Task ID</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Attempts</th>
                  <th className="py-3 px-5">Last Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {retriedTasks.map((t) => (
                  <tr key={t.task_id} className="hover:bg-[#F8F7FC]">
                    <td className="py-2.5 px-5 font-mono text-xs text-[#181426]">
                      Job #{t.jobId} · F{String(t.frame_number).padStart(4, '0')}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-xs text-[#6941C6]">#{t.task_id}</td>
                    <td className="py-2.5 px-4">
                      <StatusText status={t.status} />
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-xs tabular-nums">
                      {t.retry_count}
                    </td>
                    <td className="py-2.5 px-5 text-xs text-[#B91C1C]">
                      {t.error_message ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {warnedJobs.length > 0 && (
        <Card className="p-5 space-y-2">
          <h2 className="text-sm font-semibold text-[#181426]">Jobs With Warnings</h2>
          <ul className="divide-y divide-[#E6E2F0] text-xs">
            {warnedJobs.map((j) => (
              <li key={j.job_id} className="py-2.5">
                <span className="font-mono font-semibold text-[#6941C6]">Job #{j.job_id}:</span>{' '}
                <span className="text-[#92400E]">{j.warning_message}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
};
