import React, { useCallback, useEffect, useState } from 'react';
import { HardDrive, ScrollText, ShieldCheck, Trash2, Users } from 'lucide-react';
import { adminApi, jobApi, workerApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  AdminConfigResponse,
  AdminLogsResponse,
  AdminStorageResponse,
  AdminSystemHealthResponse,
  UserResponse,
  WorkerResponse,
} from '../types/api';
import { formatBytes, formatTimestamp } from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  MetricCard,
  PageHeader,
  RefreshButton,
  StatusText,
  TableSkeleton,
} from '../components/ui';

interface AdminDashboardPageProps {
  user: UserResponse;
}

export const AdminDashboardPage: React.FC<AdminDashboardPageProps> = ({ user }) => {
  const [sysHealth, setSysHealth] = useState<AdminSystemHealthResponse | null>(null);
  const [users, setUsers] = useState<UserResponse[]>([]);
  const [workers, setWorkers] = useState<WorkerResponse[]>([]);
  const [totalJobs, setTotalJobs] = useState<number>(0);
  const [logs, setLogs] = useState<AdminLogsResponse | null>(null);
  const [config, setConfig] = useState<AdminConfigResponse | null>(null);
  const [storage, setStorage] = useState<AdminStorageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErr(null);
    const [h, u, w, j, l, c, s] = await Promise.allSettled([
      adminApi.systemHealth(),
      adminApi.users(1, 50),
      workerApi.list(),
      jobApi.list(1, 20),
      adminApi.logs(80),
      adminApi.config(),
      adminApi.storage(),
    ]);
    if (h.status === 'fulfilled') setSysHealth(h.value);
    if (u.status === 'fulfilled') setUsers(u.value.items);
    if (w.status === 'fulfilled') setWorkers(w.value);
    if (j.status === 'fulfilled') setTotalJobs(j.value.total);
    if (l.status === 'fulfilled') setLogs(l.value);
    if (c.status === 'fulfilled') setConfig(c.value);
    if (s.status === 'fulfilled') setStorage(s.value);
    if (h.status === 'rejected' && u.status === 'rejected') {
      setErr(h.reason instanceof ApiError ? h.reason.message : 'Unable to reach admin endpoints.');
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    if (user.role === 'admin') {
      loadAll();
    }
  }, [user.role, loadAll]);

  const handleToggleRole = async (target: UserResponse) => {
    const nextRole = target.role === 'admin' ? 'user' : 'admin';
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      await adminApi.updateRole(target.user_id, nextRole);
      setMsg(`Updated ${target.email} role to ${nextRole}.`);
      await loadAll();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to update user role.');
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveWorker = async (workerId: number) => {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      await adminApi.removeWorker(workerId);
      setMsg(`Removed worker #${workerId}.`);
      await loadAll();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to remove worker.');
    } finally {
      setBusy(false);
    }
  };

  const handleMetricsCleanup = async () => {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      const res = await workerApi.cleanupMetrics();
      setMsg(`Deleted ${res.deleted_rows} metric row(s) older than ${res.retention_hours}h.`);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Metrics cleanup failed.');
    } finally {
      setBusy(false);
    }
  };

  if (user.role !== 'admin') {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Administrator Console"
          description="Role-restricted system administration, dependency health, logs, and storage monitoring."
        />
        <Banner tone="error" title="Admin access required">
          Your account role is <strong>{user.role}</strong>. All <code>/admin/*</code> routes are
          strictly enforced by the FastAPI backend via <code>require_admin</code>.
        </Banner>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Administrator Console"
        description="Live dependency health, user roles, worker management, sanitized logs, safe configuration, and storage usage."
        actions={
          <>
            <RefreshButton onClick={loadAll} loading={loading} />
            <Button variant="secondary" size="sm" onClick={handleMetricsCleanup} loading={busy}>
              <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
              Cleanup old metrics
            </Button>
          </>
        }
      />

      {err && <Banner tone="error">{err}</Banner>}
      {msg && <Banner tone="success">{msg}</Banner>}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="System Health"
          value={sysHealth ? sysHealth.overall.toUpperCase() : 'N/A'}
          detail={sysHealth ? `${sysHealth.probes.filter((p) => p.available).length}/${sysHealth.probes.length} checks ok` : 'Offline'}
          accent={sysHealth?.overall === 'ok' ? 'mint' : 'neutral'}
        />
        <MetricCard label="Users" value={loading ? '—' : String(users.length)} accent="violet" />
        <MetricCard
          label="Jobs / Workers"
          value={loading ? '—' : `${totalJobs} / ${workers.length}`}
          detail="Live SQLite records"
        />
        <MetricCard
          label="Managed Storage"
          value={storage ? formatBytes(storage.total_bytes) : 'N/A'}
          detail="Uploads + frames + videos"
        />
      </div>

      {/* Live Dependency Health Probes */}
      <Card className="p-5">
        <div className="flex items-center gap-2 mb-3">
          <ShieldCheck className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-[#181426]">Dependency Health Probes</h2>
        </div>
        {loading ? (
          <TableSkeleton rows={2} />
        ) : !sysHealth ? (
          <p className="text-xs text-[#6E6882]">Connect to the FastAPI master to probe SQLite, Redis, Blender, FFmpeg, ffprobe, and ML artifacts.</p>
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            {sysHealth.probes.map((p) => (
              <div key={p.name} className="p-3.5 rounded-lg bg-[#F8F7FC] border border-[#E6E2F0]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#181426]">{p.name}</span>
                  <StatusText status={p.available ? 'ok' : p.status} />
                </div>
                <p className="mt-1.5 text-[#4A455A] leading-relaxed">{p.detail}</p>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* User Management */}
      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0] flex items-center gap-2">
          <Users className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-[#181426]">Users & Role Access</h2>
        </div>
        {loading ? (
          <TableSkeleton rows={3} />
        ) : users.length === 0 ? (
          <p className="p-5 text-xs text-[#6E6882]">No user records loaded.</p>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">User</th>
                  <th className="py-3 px-4">Email</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Created</th>
                  <th className="py-3 px-5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {users.map((u) => (
                  <tr key={u.user_id} className="hover:bg-[#F8F7FC]">
                    <td className="py-2.5 px-5 font-semibold text-[#181426]">
                      {u.name} <span className="font-mono text-[#6E6882]">#{u.user_id}</span>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[#4A455A]">{u.email}</td>
                    <td className="py-2.5 px-4 font-semibold capitalize text-[#6941C6]">{u.role}</td>
                    <td className="py-2.5 px-4 text-[#6E6882] tabular-nums">{formatTimestamp(u.created_at)}</td>
                    <td className="py-2.5 px-5 text-right">
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={busy || u.user_id === user.user_id}
                        onClick={() => handleToggleRole(u)}
                      >
                        Set {u.role === 'admin' ? 'user' : 'admin'}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Worker Management */}
      {workers.length > 0 && (
        <Card>
          <div className="px-5 py-4 border-b border-[#E6E2F0]">
            <h2 className="text-sm font-semibold text-[#181426]">Worker Administration</h2>
          </div>
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">Worker</th>
                  <th className="py-3 px-4">IP</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {workers.map((w) => (
                  <tr key={w.worker_id} className="hover:bg-[#F8F7FC]">
                    <td className="py-2.5 px-5 font-semibold text-[#181426]">
                      {w.hostname} <span className="font-mono text-[#6E6882]">#{w.worker_id}</span>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[#4A455A]">{w.ip_address}</td>
                    <td className="py-2.5 px-4"><StatusText status={w.status} /></td>
                    <td className="py-2.5 px-5 text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={busy || w.status === 'busy'}
                        onClick={() => handleRemoveWorker(w.worker_id)}
                      >
                        Remove
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Storage & Safe Config */}
      <div className="grid lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-5 p-5 space-y-3">
          <div className="flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[#181426]">Managed Storage</h2>
          </div>
          {!storage ? (
            <p className="text-xs text-[#6E6882]">Unavailable while master is offline.</p>
          ) : (
            <dl className="divide-y divide-[#E6E2F0] text-xs">
              {storage.buckets.map((b) => (
                <div key={b.name} className="py-2.5 flex justify-between gap-2">
                  <dt className="font-semibold capitalize text-[#181426]">
                    {b.name} <span className="font-normal text-[#6E6882]">({b.file_count} files)</span>
                  </dt>
                  <dd className="font-mono tabular-nums text-[#4A455A]">
                    {b.available ? formatBytes(b.total_bytes) : 'N/A'}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </Card>

        <Card className="lg:col-span-7 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#181426]">Safe Runtime Configuration</h2>
          {!config ? (
            <p className="text-xs text-[#6E6882]">Unavailable while master is offline. Secrets are never exposed.</p>
          ) : (
            <div className="grid sm:grid-cols-2 gap-x-6 gap-y-2 text-xs">
              <div className="flex justify-between py-1 border-b border-[#E6E2F0]">
                <span className="text-[#6E6882]">WORKER_TIMEOUT</span>
                <span className="font-mono">{config.worker_timeout}s</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#E6E2F0]">
                <span className="text-[#6E6882]">MAX_RETRIES</span>
                <span className="font-mono">{config.max_retries} (4 total attempts)</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#E6E2F0]">
                <span className="text-[#6E6882]">HEARTBEAT_CHECK</span>
                <span className="font-mono">{config.heartbeat_check_interval}s</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#E6E2F0]">
                <span className="text-[#6E6882]">TASK_TIMEOUT</span>
                <span className="font-mono">{config.task_timeout_min_seconds}s × {config.task_timeout_multiplier}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#E6E2F0]">
                <span className="text-[#6E6882]">FFMPEG_TIMEOUT</span>
                <span className="font-mono">{config.ffmpeg_timeout_seconds}s</span>
              </div>
              <div className="flex justify-between py-1 border-b border-[#E6E2F0]">
                <span className="text-[#6E6882]">VIDEO_CODEC / FMT</span>
                <span className="font-mono">{config.video_codec} / {config.video_pix_fmt}</span>
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Sanitized Logs */}
      <Card className="p-5 space-y-3">
        <div className="flex items-center gap-2">
          <ScrollText className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-[#181426]">Sanitized System Logs</h2>
        </div>
        {!logs || !logs.available ? (
          <p className="text-xs text-[#6E6882]">
            {logs?.reason ?? 'Connect to the FastAPI master to view redacted log entries.'}
          </p>
        ) : (
          <pre className="p-4 rounded-xl bg-[#F8F7FC] border border-[#E6E2F0] text-[11px] leading-relaxed overflow-x-auto max-h-72 rg-scroll text-[#181426]">
            {logs.lines.join('\n') || '(Log file is empty)'}
          </pre>
        )}
      </Card>
    </div>
  );
};
