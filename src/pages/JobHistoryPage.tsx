import React, { useCallback, useEffect, useState } from 'react';
import { History, Search } from 'lucide-react';
import { jobApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type { AppRoute, JobResponse, JobStatus } from '../types/api';
import {
  computeJobProgressPercent,
  formatTimestamp,
  schedulerLabel,
} from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  PageHeader,
  ProgressBar,
  RefreshButton,
  StatusText,
  TableSkeleton,
  inputClass,
} from '../components/ui';

interface JobHistoryPageProps {
  onSelectJob: (jobId: number) => void;
  onNavigate: (route: AppRoute) => void;
}

const STATUS_FILTERS: ('all' | JobStatus)[] = [
  'all',
  'queued',
  'running',
  'render_complete',
  'completed',
  'failed',
  'cancelled',
];

export const JobHistoryPage: React.FC<JobHistoryPageProps> = ({ onSelectJob, onNavigate }) => {
  const [jobs, setJobs] = useState<JobResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | JobStatus>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async (targetPage: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await jobApi.list(targetPage, pageSize);
      setJobs(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to fetch job history.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadJobs(page);
  }, [page, loadJobs]);

  const filtered = jobs.filter((job) => {
    if (statusFilter !== 'all' && job.status !== statusFilter) return false;
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      String(job.job_id).includes(q) ||
      String(job.project_id).includes(q) ||
      (job.scheduler_mode ?? '').toLowerCase().includes(q) ||
      job.engine.toLowerCase().includes(q)
    );
  });

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job History"
        description="Search, filter, and inspect paginated render jobs returned by GET /jobs."
        actions={<RefreshButton onClick={() => loadJobs(page)} loading={loading} />}
      />

      {error && <Banner tone="error">{error}</Banner>}

      <Card className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="w-4 h-4 text-[#6E6882] absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search job ID, project ID, engine, scheduler..."
            className={`${inputClass} pl-9`}
          />
        </div>
        <select
          aria-label="Filter by job status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as 'all' | JobStatus)}
          className={`${inputClass} sm:w-48`}
        >
          {STATUS_FILTERS.map((s) => (
            <option key={s} value={s}>
              {s === 'all' ? 'All statuses' : s.replace(/_/g, ' ')}
            </option>
          ))}
        </select>
      </Card>

      <Card>
        {loading ? (
          <TableSkeleton rows={6} />
        ) : filtered.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<History className="w-5 h-5" aria-hidden="true" />}
              title={jobs.length === 0 ? 'No jobs recorded yet' : 'No matching jobs on this page'}
              description={
                jobs.length === 0
                  ? 'Submit your first render job to populate job history.'
                  : 'Try clearing your search query or changing the status filter.'
              }
              action={
                jobs.length === 0 ? (
                  <Button variant="primary" size="sm" onClick={() => onNavigate('configure')}>
                    Create job
                  </Button>
                ) : undefined
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">Job / Project</th>
                  <th className="py-3 px-4">Engine / Resolution</th>
                  <th className="py-3 px-4">Scheduler</th>
                  <th className="py-3 px-4 min-w-[150px]">Progress</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Created</th>
                  <th className="py-3 px-5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {filtered.map((job) => {
                  const pct = computeJobProgressPercent(job);
                  return (
                    <tr key={job.job_id} className="hover:bg-[#F8F7FC]">
                      <td className="py-3 px-5">
                        <div className="font-mono text-xs font-semibold text-[#6941C6]">
                          Job #{job.job_id}
                        </div>
                        <div className="text-xs text-[#6E6882]">Project #{job.project_id}</div>
                      </td>
                      <td className="py-3 px-4 text-xs text-[#4A455A] tabular-nums">
                        <div>
                          {job.engine} · {job.device}
                        </div>
                        <div className="text-[#6E6882]">
                          {job.resolution_x}×{job.resolution_y} · {job.samples} spp
                        </div>
                      </td>
                      <td className="py-3 px-4 text-xs text-[#4A455A]">
                        {schedulerLabel(job.scheduler_mode)}
                      </td>
                      <td className="py-3 px-4">
                        <ProgressBar percent={pct} tone={job.status === 'completed' ? 'mint' : 'violet'} />
                      </td>
                      <td className="py-3 px-4">
                        <StatusText status={job.status} />
                      </td>
                      <td className="py-3 px-4 text-xs text-[#6E6882] tabular-nums whitespace-nowrap">
                        {formatTimestamp(job.created_at)}
                      </td>
                      <td className="py-3 px-5 text-right whitespace-nowrap space-x-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            onSelectJob(job.job_id);
                            onNavigate('live');
                          }}
                        >
                          Inspect
                        </Button>
                        {job.status === 'completed' && (
                          <Button
                            variant="mint"
                            size="sm"
                            onClick={() => {
                              onSelectJob(job.job_id);
                              onNavigate('results');
                            }}
                          >
                            Video
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {total > pageSize && (
          <div className="px-5 py-3.5 border-t border-[#E6E2F0] flex items-center justify-between text-xs text-[#4A455A]">
            <span className="tabular-nums">
              Page {page} of {totalPages} ({total} total jobs)
            </span>
            <div className="flex items-center gap-2">
              <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
};
