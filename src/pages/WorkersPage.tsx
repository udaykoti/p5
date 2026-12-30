import React, { useCallback, useEffect, useState } from 'react';
import { Server } from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { workerApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type { WorkerMetricsHistoryResponse, WorkerResponse } from '../types/api';
import { formatMetric, formatTimestamp } from '../utils/validation';
import {
  Banner,
  Card,
  EmptyState,
  MetricCard,
  PageHeader,
  RefreshButton,
  StatusText,
  TableSkeleton,
} from '../components/ui';

export const WorkersPage: React.FC = () => {
  const [workers, setWorkers] = useState<WorkerResponse[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [history, setHistory] = useState<WorkerMetricsHistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [histLoading, setHistLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await workerApi.list();
      setWorkers(list);
      if (list.length > 0) {
        setSelectedId((prev) =>
          prev && list.some((w) => w.worker_id === prev) ? prev : list[0].worker_id,
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to fetch registered workers.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkers();
  }, [loadWorkers]);

  useEffect(() => {
    if (!selectedId) {
      setHistory(null);
      return;
    }
    let cancelled = false;
    const loadHist = async () => {
      setHistLoading(true);
      try {
        const res = await workerApi.metricsHistory(selectedId, 60);
        if (!cancelled) setHistory(res);
      } catch {
        if (!cancelled) setHistory(null);
      } finally {
        if (!cancelled) setHistLoading(false);
      }
    };
    loadHist();
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const online = workers.filter((w) => w.status !== 'offline').length;
  const busy = workers.filter((w) => w.status === 'busy').length;
  const offline = workers.filter((w) => w.status === 'offline').length;

  const chartSeries = (history?.history ?? []).map((m) => ({
    time: new Date(m.timestamp).toLocaleTimeString(undefined, {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    }),
    cpu: m.cpu,
    ram: m.ram,
    gpu: m.gpu,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Worker Monitoring"
        description="Registered LAN worker nodes, hardware capabilities, Blender versions, and live heartbeat metrics. Unavailable sensors show N/A."
        actions={<RefreshButton onClick={loadWorkers} loading={loading} />}
      />

      {error && <Banner tone="error">{error}</Banner>}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <MetricCard label="Total Registered" value={loading ? '—' : String(workers.length)} accent="violet" />
        <MetricCard label="Online / Busy" value={loading ? '—' : `${online} / ${busy}`} accent="mint" />
        <MetricCard label="Offline Nodes" value={loading ? '—' : String(offline)} />
      </div>

      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0]">
          <h2 className="text-sm font-semibold text-[#181426]">Worker Inventory</h2>
          <p className="text-xs text-[#6E6882]">Select a worker row to inspect historical telemetry from GET /workers/{'{id}'}/metrics</p>
        </div>
        {loading ? (
          <TableSkeleton rows={4} />
        ) : workers.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<Server className="w-5 h-5" aria-hidden="true" />}
              title="No workers connected"
              description="Run worker/worker_agent.py on LAN machines with matching Blender versions and MASTER_URL configured."
            />
          </div>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">Worker</th>
                  <th className="py-3 px-4">IP / OS</th>
                  <th className="py-3 px-4">Hardware</th>
                  <th className="py-3 px-4">Blender</th>
                  <th className="py-3 px-4 text-right">CPU</th>
                  <th className="py-3 px-4 text-right">RAM</th>
                  <th className="py-3 px-4 text-right">GPU / VRAM</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-5 text-right">Last Heartbeat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {workers.map((w) => {
                  const m = w.latest_metric;
                  const hw = w.hardware || {};
                  const vramText =
                    m?.gpu_vram_used_mb != null && m?.gpu_vram_total_mb != null
                      ? `${Math.round(m.gpu_vram_used_mb)}/${Math.round(m.gpu_vram_total_mb)} MB`
                      : hw.gpu_vram_mb != null
                        ? `${hw.gpu_vram_mb} MB`
                        : 'N/A';
                  const active = selectedId === w.worker_id;
                  return (
                    <tr
                      key={w.worker_id}
                      onClick={() => setSelectedId(w.worker_id)}
                      className={`cursor-pointer transition-colors ${
                        active ? 'bg-[#F3EEFD]/60' : 'hover:bg-[#F8F7FC]'
                      }`}
                    >
                      <td className="py-3 px-5">
                        <div className="font-semibold text-[#181426]">{w.hostname}</div>
                        <div className="text-xs font-mono text-[#6E6882]">#{w.worker_id}</div>
                      </td>
                      <td className="py-3 px-4 text-xs text-[#4A455A]">
                        <div className="font-mono">{w.ip_address}</div>
                        <div className="text-[#6E6882]">{String(hw.os ?? 'N/A')}</div>
                      </td>
                      <td className="py-3 px-4 text-xs text-[#4A455A] max-w-[210px]">
                        <div className="truncate">{String(hw.cpu_model ?? 'N/A')}</div>
                        <div className="text-[#6E6882] tabular-nums">
                          {hw.cpu_cores ?? 'N/A'} cores · {hw.total_ram_gb ?? 'N/A'} GB RAM
                        </div>
                      </td>
                      <td className="py-3 px-4 font-mono text-xs text-[#4A455A]">
                        {String(hw.blender_version ?? 'N/A')}
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-xs tabular-nums text-[#181426]">
                        {formatMetric(m?.cpu, '%', 1)}
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-xs tabular-nums text-[#181426]">
                        {formatMetric(m?.ram, '%', 1)}
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-xs tabular-nums text-[#4A455A]">
                        <div>{formatMetric(m?.gpu, '%', 1)}</div>
                        <div className="text-[11px] text-[#6E6882]">{vramText}</div>
                      </td>
                      <td className="py-3 px-4">
                        <StatusText status={w.status} />
                      </td>
                      <td className="py-3 px-5 text-right text-xs text-[#6E6882] tabular-nums whitespace-nowrap">
                        {formatTimestamp(w.last_seen)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selectedId && (
        <Card>
          <div className="px-5 py-4 border-b border-[#E6E2F0] flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#181426]">
                Utilization History — {history?.hostname ?? `Worker #${selectedId}`}
              </h2>
              <p className="text-xs text-[#6E6882]">
                Retention window: {history ? `${history.retention_hours}h` : 'N/A'} · Recent CPU / RAM / GPU samples
              </p>
            </div>
          </div>
          <div className="p-5 min-h-[260px]">
            {histLoading ? (
              <TableSkeleton rows={4} />
            ) : chartSeries.length === 0 ? (
              <div className="py-12 text-center text-sm text-[#6E6882]">
                No historical metric samples recorded for this worker yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={chartSeries} margin={{ top: 8, right: 16, left: -12, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E6E2F0" vertical={false} />
                  <XAxis dataKey="time" tick={{ fill: '#6E6882', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis domain={[0, 100]} unit="%" tick={{ fill: '#6E6882', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E6E2F0',
                      borderRadius: '10px',
                      fontSize: '12px',
                    }}
                  />
                  <Line type="monotone" dataKey="cpu" name="CPU %" stroke="#6941C6" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="ram" name="RAM %" stroke="#10B981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="gpu" name="GPU %" stroke="#8E67E6" strokeWidth={1.5} strokeDasharray="4 4" dot={false} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>
      )}
    </div>
  );
};
