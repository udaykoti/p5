import React, { useCallback, useEffect, useState } from 'react';
import { Scale } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { jobApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type { JobExperimentMetricsResponse, JobResponse } from '../types/api';
import { formatDuration, schedulerLabel } from '../utils/validation';
import {
  Banner,
  Card,
  EmptyState,
  PageHeader,
  RefreshButton,
  TableSkeleton,
} from '../components/ui';

interface SchedulerAggRow {
  mode: string;
  label: string;
  runs: number;
  meanMakespan: number | null;
  stdMakespan: number | null;
  meanUtil: number | null;
}

export const PerformanceComparisonPage: React.FC = () => {
  const [metricsList, setMetricsList] = useState<JobExperimentMetricsResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadComparison = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await jobApi.list(1, 30);
      const candidates: JobResponse[] = list.items.filter((j) =>
        ['completed', 'render_complete'].includes(j.status),
      );
      const results = await Promise.allSettled(
        candidates.slice(0, 15).map((j) => jobApi.metrics(j.job_id)),
      );
      const ok: JobExperimentMetricsResponse[] = [];
      for (const r of results) {
        if (r.status === 'fulfilled') ok.push(r.value);
      }
      setMetricsList(ok);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to fetch job metrics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadComparison();
  }, [loadComparison]);

  const modes = ['static', 'round_robin', 'resource_aware', 'ml_ect'];
  const rows: SchedulerAggRow[] = modes.map((mode) => {
    const group = metricsList.filter((m) => m.scheduler_mode === mode);
    const spans = group
      .map((m) => m.makespan_seconds)
      .filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
    const utils = group.flatMap((m) => m.workers.map((w) => w.utilization * 100));

    const mean = spans.length ? spans.reduce((a, b) => a + b, 0) / spans.length : null;
    const std =
      spans.length > 1 && mean !== null
        ? Math.sqrt(spans.reduce((a, b) => a + (b - mean) ** 2, 0) / (spans.length - 1))
        : null;
    const meanUtil = utils.length ? utils.reduce((a, b) => a + b, 0) / utils.length : null;

    return {
      mode,
      label: schedulerLabel(mode),
      runs: group.length,
      meanMakespan: mean,
      stdMakespan: std,
      meanUtil,
    };
  });

  const chartData = rows
    .filter((r) => r.meanMakespan !== null)
    .map((r) => ({
      scheduler: r.label,
      makespan: Number((r.meanMakespan ?? 0).toFixed(2)),
    }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Scheduler Performance Comparison"
        description="Aggregates real makespan and worker utilization across completed jobs returned by GET /jobs/{id}/metrics."
        actions={<RefreshButton onClick={loadComparison} loading={loading} />}
      />

      {error && <Banner tone="error">{error}</Banner>}

      <Banner tone="info" title="Experimental scope note">
        Formal benchmark scripts (<code>experiments/run_experiment.py</code>) compute speedup,
        parallel efficiency, paired t-tests, and recovery latency locally into CSV reports, but no
        backend REST endpoint serves those CSVs yet. Energy and cost metrics are not metered and
        remain marked <strong>N/A</strong>.
      </Banner>

      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0]">
          <h2 className="text-sm font-semibold text-[#181426]">Mean Makespan by Scheduler</h2>
          <p className="text-xs text-[#6E6882]">Derived strictly from completed jobs currently accessible to your account</p>
        </div>
        <div className="p-5 min-h-[260px]">
          {loading ? (
            <TableSkeleton rows={4} />
          ) : chartData.length === 0 ? (
            <EmptyState
              icon={<Scale className="w-5 h-5" aria-hidden="true" />}
              title="No completed scheduler runs yet"
              description="Run jobs using static, round_robin, resource_aware, and ml_ect schedulers to compare real measured makespan and utilization."
            />
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={chartData} margin={{ top: 8, right: 16, left: -8, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E6E2F0" vertical={false} />
                <XAxis dataKey="scheduler" tick={{ fill: '#4A455A', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis unit="s" tick={{ fill: '#6E6882', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E6E2F0',
                    borderRadius: '10px',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="makespan" name="Mean Makespan (s)" fill="#6941C6" radius={[6, 6, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>

      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0]">
          <h2 className="text-sm font-semibold text-[#181426]">Scheduler Comparison Matrix</h2>
        </div>
        <div className="overflow-x-auto rg-scroll">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                <th className="py-3 px-5">Scheduler</th>
                <th className="py-3 px-4 text-right">Runs</th>
                <th className="py-3 px-4 text-right">Mean Makespan</th>
                <th className="py-3 px-4 text-right">Std Dev</th>
                <th className="py-3 px-4 text-right">Mean Util.</th>
                <th className="py-3 px-4 text-right">Speedup</th>
                <th className="py-3 px-5 text-right">Energy / Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E6E2F0]">
              {rows.map((r) => (
                <tr key={r.mode} className="hover:bg-[#F8F7FC]">
                  <td className="py-3 px-5 font-semibold text-[#181426]">{r.label}</td>
                  <td className="py-3 px-4 text-right font-mono text-xs tabular-nums">{r.runs}</td>
                  <td className="py-3 px-4 text-right font-mono text-xs tabular-nums">
                    {formatDuration(r.meanMakespan)}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-xs tabular-nums text-[#6E6882]">
                    {r.stdMakespan !== null ? `±${r.stdMakespan.toFixed(2)}s` : 'N/A'}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-xs tabular-nums">
                    {r.meanUtil !== null ? `${r.meanUtil.toFixed(1)}%` : 'N/A'}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-xs text-[#6E6882]">N/A</td>
                  <td className="py-3 px-5 text-right font-mono text-xs text-[#6E6882]">N/A</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
