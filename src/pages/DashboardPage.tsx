import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  FolderUp,
  Server,
  Sliders,
  Sparkles,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { jobApi, mlApi, workerApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  AppRoute,
  JobResponse,
  MLAccuracyResponse,
  WorkerResponse,
} from '../types/api';
import {
  computeJobProgressPercent,
  formatMetric,
  formatTimestamp,
  schedulerLabel,
} from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  MetricCard,
  PageHeader,
  ProgressBar,
  RefreshButton,
  StatusText,
  TableSkeleton,
} from '../components/ui';

interface DashboardPageProps {
  onNavigate: (route: AppRoute) => void;
  onSelectJob: (jobId: number) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigate, onSelectJob }) => {
  const [jobs, setJobs] = useState<JobResponse[]>([]);
  const [totalJobs, setTotalJobs] = useState<number>(0);
  const [workers, setWorkers] = useState<WorkerResponse[]>([]);
  const [mlAcc, setMlAcc] = useState<MLAccuracyResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const errors: string[] = [];

    const [jobsRes, workersRes, mlRes] = await Promise.allSettled([
      jobApi.list(1, 20),
      workerApi.list(),
      mlApi.accuracy(),
    ]);

    if (jobsRes.status === 'fulfilled') {
      setJobs(jobsRes.value.items);
      setTotalJobs(jobsRes.value.total);
    } else {
      errors.push(jobsRes.reason instanceof ApiError ? jobsRes.reason.message : 'Jobs unavailable.');
    }

    if (workersRes.status === 'fulfilled') {
      setWorkers(workersRes.value);
    } else {
      errors.push(
        workersRes.reason instanceof ApiError ? workersRes.reason.message : 'Workers unavailable.',
      );
    }

    if (mlRes.status === 'fulfilled') {
      setMlAcc(mlRes.value);
    }

    if (errors.length > 0) {
      setError(errors[0]);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const activeJobs = jobs.filter((j) => ['running', 'assembling', 'queued'].includes(j.status));
  const completedJobs = jobs.filter((j) => j.status === 'completed').length;
  const onlineWorkers = workers.filter((w) => w.status !== 'offline').length;
  const busyWorkers = workers.filter((w) => w.status === 'busy').length;

  const workerChartData = workers.map((w) => ({
    name: w.hostname,
    cpu: w.latest_metric?.cpu ?? 0,
    ram: w.latest_metric?.ram ?? 0,
    gpu: w.latest_metric?.gpu ?? 0,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Live summary of your render jobs, connected LAN workers, and ML prediction accuracy from the FastAPI master."
        actions={
          <>
            <RefreshButton onClick={loadData} loading={loading} />
            <Button variant="primary" size="sm" onClick={() => onNavigate('configure')}>
              <Sliders className="w-3.5 h-3.5" aria-hidden="true" />
              New render job
            </Button>
          </>
        }
      />

      {error && (
        <Banner tone="error" title="Could not load live cluster data">
          {error}
        </Banner>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Total Jobs"
          value={loading ? '—' : String(totalJobs)}
          detail={loading ? '' : `${completedJobs} completed in current page`}
          accent="violet"
        />
        <MetricCard
          label="Active Jobs"
          value={loading ? '—' : String(activeJobs.length)}
          detail={loading ? '' : `${jobs.filter((j) => j.status === 'failed').length} failed`}
        />
        <MetricCard
          label="Workers Online"
          value={loading ? '—' : `${onlineWorkers} / ${workers.length}`}
          detail={loading ? '' : `${busyWorkers} currently rendering`}
          accent="mint"
        />
        <MetricCard
          label="Live ML MAE"
          value={
            loading
              ? '—'
              : mlAcc && mlAcc.completed_predictions > 0
                ? formatMetric(mlAcc.mae_seconds, 's', 3)
                : 'N/A'
          }
          detail={
            mlAcc
              ? `${mlAcc.completed_predictions} verified prediction(s)`
              : 'Prediction endpoint unavailable'
          }
          accent="violet"
        />
      </div>

      {/* Main Split Grid */}
      <div className="grid lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-7 flex flex-col">
          <div className="px-5 py-4 border-b border-[#E6E2F0] flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#181426]">Worker Resource Utilization</h2>
              <p className="text-xs text-[#6E6882]">Latest heartbeat CPU and RAM percentages</p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => onNavigate('workers')}>
              View all
            </Button>
          </div>
          <div className="p-5 flex-1 min-h-[260px]">
            {loading ? (
              <TableSkeleton rows={4} />
            ) : workerChartData.length === 0 ? (
              <EmptyState
                icon={<Server className="w-5 h-5" aria-hidden="true" />}
                title="No workers registered yet"
                description="Start a worker agent on your LAN pointing to the FastAPI master to monitor live CPU, RAM, and GPU metrics."
                action={
                  <Button variant="secondary" size="sm" onClick={() => onNavigate('workers')}>
                    Open worker monitor
                  </Button>
                }
              />
            ) : (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={workerChartData} margin={{ top: 8, right: 12, left: -16, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E6E2F0" vertical={false} />
                  <XAxis dataKey="name" tick={{ fill: '#4A455A', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <YAxis domain={[0, 100]} tick={{ fill: '#6E6882', fontSize: 11 }} axisLine={false} tickLine={false} unit="%" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E6E2F0',
                      borderRadius: '10px',
                      fontSize: '12px',
                    }}
                  />
                  <Bar dataKey="cpu" name="CPU %" fill="#6941C6" radius={[5, 5, 0, 0]} maxBarSize={36} />
                  <Bar dataKey="ram" name="RAM %" fill="#10B981" radius={[5, 5, 0, 0]} maxBarSize={36} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card className="lg:col-span-5 flex flex-col">
          <div className="px-5 py-4 border-b border-[#E6E2F0]">
            <h2 className="text-sm font-semibold text-[#181426]">Quick Actions</h2>
            <p className="text-xs text-[#6E6882]">Common distributed rendering workflows</p>
          </div>
          <div className="p-4 divide-y divide-[#E6E2F0] flex-1">
            {[
              {
                title: 'Upload .blend project',
                desc: 'Add a scene file and optional textures ZIP',
                route: 'upload' as AppRoute,
                icon: FolderUp,
              },
              {
                title: 'Configure & launch job',
                desc: 'Choose engine, frame range, and scheduler',
                route: 'configure' as AppRoute,
                icon: Sliders,
              },
              {
                title: 'Monitor active renders',
                desc: 'Track live frames, ETAs, and recovery events',
                route: 'live' as AppRoute,
                icon: Activity,
              },
              {
                title: 'Inspect ML accuracy',
                desc: 'Check live MAE, MAPE, and prediction logs',
                route: 'ml-analytics' as AppRoute,
                icon: Sparkles,
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.route}
                  type="button"
                  onClick={() => onNavigate(item.route)}
                  className="w-full py-3.5 px-2 flex items-center gap-3 text-left hover:bg-[#F8F7FC] rounded-lg transition-colors cursor-pointer"
                >
                  <div className="w-9 h-9 rounded-lg bg-[#F3EEFD] text-[#6941C6] flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4" aria-hidden="true" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-[#181426]">{item.title}</div>
                    <div className="text-xs text-[#6E6882] truncate">{item.desc}</div>
                  </div>
                </button>
              );
            })}
          </div>
        </Card>
      </div>

      {/* Recent Jobs Table */}
      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0] flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#181426]">Recent Render Jobs</h2>
            <p className="text-xs text-[#6E6882]">Latest jobs returned by GET /jobs</p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => onNavigate('history')}>
            Full history
          </Button>
        </div>

        {loading ? (
          <TableSkeleton rows={5} />
        ) : jobs.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<Activity className="w-5 h-5" aria-hidden="true" />}
              title="No render jobs yet"
              description="Upload a Blender scene and configure your first distributed render job to see progress here."
              action={
                <Button variant="primary" size="sm" onClick={() => onNavigate('upload')}>
                  Upload first project
                </Button>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">Job</th>
                  <th className="py-3 px-4">Engine / Scheduler</th>
                  <th className="py-3 px-4">Frames</th>
                  <th className="py-3 px-4 min-w-[160px]">Progress</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-5 text-right">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {jobs.slice(0, 8).map((job) => {
                  const pct = computeJobProgressPercent(job);
                  return (
                    <tr
                      key={job.job_id}
                      className="hover:bg-[#F8F7FC] transition-colors cursor-pointer"
                      onClick={() => {
                        onSelectJob(job.job_id);
                        onNavigate('live');
                      }}
                    >
                      <td className="py-3 px-5 font-mono text-xs font-semibold text-[#6941C6]">
                        #{job.job_id}
                      </td>
                      <td className="py-3 px-4 text-xs text-[#4A455A]">
                        {job.engine} · {schedulerLabel(job.scheduler_mode)}
                      </td>
                      <td className="py-3 px-4 font-mono text-xs tabular-nums text-[#181426]">
                        {job.frame_start}–{job.frame_end} ({job.frame_count})
                      </td>
                      <td className="py-3 px-4">
                        <ProgressBar percent={pct} tone={job.status === 'completed' ? 'mint' : 'violet'} />
                      </td>
                      <td className="py-3 px-4">
                        <StatusText status={job.status} />
                      </td>
                      <td className="py-3 px-5 text-right text-xs text-[#6E6882] tabular-nums whitespace-nowrap">
                        {formatTimestamp(job.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
