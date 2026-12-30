import React, { useCallback, useEffect, useState } from 'react';
import { Cpu } from 'lucide-react';
import { jobApi, mlApi, workerApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  ECTDecisionResponse,
  JobAttemptResponse,
  JobResponse,
  MLPredictResponse,
  WorkerResponse,
} from '../types/api';
import {
  Banner,
  Button,
  Card,
  Field,
  PageHeader,
  StatusText,
  inputClass,
} from '../components/ui';

export const SchedulerECTPage: React.FC = () => {
  const [jobs, setJobs] = useState<JobResponse[]>([]);
  const [workers, setWorkers] = useState<WorkerResponse[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<number>(0);
  const [attempts, setAttempts] = useState<JobAttemptResponse[]>([]);
  const [ectDecisions, setEctDecisions] = useState<ECTDecisionResponse[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string>('');
  const [selectedWorkerId, setSelectedWorkerId] = useState<number>(0);
  const [prediction, setPrediction] = useState<MLPredictResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [predicting, setPredicting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRefs = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [jRes, wRes] = await Promise.allSettled([jobApi.list(1, 20), workerApi.list()]);
    if (jRes.status === 'fulfilled') {
      setJobs(jRes.value.items);
      if (jRes.value.items.length > 0) setSelectedJobId(jRes.value.items[0].job_id);
    }
    if (wRes.status === 'fulfilled') {
      setWorkers(wRes.value);
      if (wRes.value.length > 0) setSelectedWorkerId(wRes.value[0].worker_id);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadRefs();
  }, [loadRefs]);

  useEffect(() => {
    if (!selectedJobId) {
      setAttempts([]);
      setEctDecisions([]);
      return;
    }
    let cancelled = false;
    jobApi
      .attempts(selectedJobId)
      .then((rows) => {
        if (!cancelled) setAttempts(rows);
      })
      .catch(() => {
        if (!cancelled) setAttempts([]);
      });
    jobApi
      .ectDecisions(selectedJobId)
      .then((rows) => {
        if (!cancelled) setEctDecisions(rows);
      })
      .catch(() => {
        if (!cancelled) setEctDecisions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedJobId]);

  const handlePredict = async (e: React.FormEvent) => {
    e.preventDefault();
    const tid = Number(selectedTaskId);
    if (!Number.isInteger(tid) || tid < 1 || !selectedWorkerId) {
      setError('Enter a valid numeric task ID and select a registered worker.');
      return;
    }
    setError(null);
    setPredicting(true);
    try {
      const res = await mlApi.predict({ task_id: tid, worker_id: selectedWorkerId });
      setPrediction(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Prediction request failed.');
    } finally {
      setPredicting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Intelligent Scheduler (ECT)"
        description="Inspect the ECT objective, persisted candidate decisions from GET /jobs/{id}/ect-decisions, task attempts, and live POST /ml/predict probes."
      />

      <Card className="p-6 space-y-4">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#6941C6]">
          <Cpu className="w-4 h-4" aria-hidden="true" />
          Scheduling Formula
        </div>
        <div className="p-4 rounded-xl bg-[#F8F7FC] border border-[#E6E2F0] font-mono text-base sm:text-lg text-[#181426]">
          ECT(i, j) = Q<sub>j</sub> + T̂(i, j) + D<sub>i,j</sub>
        </div>
      </Card>

      <Card className="p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-[#181426]">Persisted ECT Candidate Decisions</h2>
            <p className="text-xs text-[#6E6882]">Loaded from GET /jobs/{'{id}'}/ect-decisions (recorded when ml_ect runs with an available model)</p>
          </div>
          {jobs.length > 0 && (
            <select
              aria-label="Select job for ECT decisions"
              value={selectedJobId}
              onChange={(e) => setSelectedJobId(Number(e.target.value))}
              className={`${inputClass} sm:w-64`}
            >
              {jobs.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  Job #{j.job_id} ({j.scheduler_mode ?? 'N/A'})
                </option>
              ))}
            </select>
          )}
        </div>

        {ectDecisions.length === 0 ? (
          <p className="text-xs text-[#6E6882] py-6 text-center">
            No persisted ECT decisions recorded for the selected job yet. Decisions are only recorded when <code>ml_ect</code> runs with a trained ML artifact available.
          </p>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-2.5 px-3">Task / Frame</th>
                  <th className="py-2.5 px-3">Candidate</th>
                  <th className="py-2.5 px-3 text-right">Q<sub>j</sub> (s)</th>
                  <th className="py-2.5 px-3 text-right">T̂ (s)</th>
                  <th className="py-2.5 px-3 text-right">D<sub>i,j</sub> (s)</th>
                  <th className="py-2.5 px-3 text-right">ECT (s)</th>
                  <th className="py-2.5 px-3">Selected</th>
                  <th className="py-2.5 px-3">Model</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {ectDecisions.slice(0, 60).map((d) => (
                  <tr key={d.decision_id} className={d.is_selected ? 'bg-[#ECFDF5]/60' : 'hover:bg-[#F8F7FC]'}>
                    <td className="py-2.5 px-3 font-mono">
                      T#{d.task_id}{d.frame_number !== null ? ` · F${String(d.frame_number).padStart(4, '0')}` : ''}
                    </td>
                    <td className="py-2.5 px-3 font-mono">
                      {d.candidate_worker_id !== null ? `Worker #${d.candidate_worker_id}` : '—'}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">{d.queue_workload_seconds.toFixed(4)}</td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">{d.predicted_render_seconds.toFixed(4)}</td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">{d.transfer_overhead_seconds.toFixed(4)}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold tabular-nums">{d.estimated_completion_time.toFixed(4)}</td>
                    <td className="py-2.5 px-3">
                      <StatusText status={d.is_selected ? 'completed' : 'pending'} label={d.is_selected ? 'Selected' : 'Candidate'} />
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px]">{d.model_version ?? 'N/A'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="p-6 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-[#181426]">Persisted Task Attempt Traces</h2>
          <p className="text-xs text-[#6E6882]">Loaded from GET /jobs/{'{id}'}/attempts</p>
        </div>

        {attempts.length === 0 ? (
          <p className="text-xs text-[#6E6882] py-6 text-center">
            No task attempt traces recorded for the selected job yet.
          </p>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-2.5 px-3">Attempt / Frame</th>
                  <th className="py-2.5 px-3">Worker</th>
                  <th className="py-2.5 px-3">Scheduler</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Queue / ECT State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {attempts.slice(0, 40).map((a) => (
                  <tr key={a.attempt_id} className="hover:bg-[#F8F7FC]">
                    <td className="py-2.5 px-3 font-mono">#{a.attempt_id} · F{String(a.frame_number).padStart(4, '0')}</td>
                    <td className="py-2.5 px-3 font-mono">{a.worker_id !== null ? `Worker #${a.worker_id}` : '—'}</td>
                    <td className="py-2.5 px-3">{a.assigned_scheduler ?? 'N/A'}</td>
                    <td className="py-2.5 px-3"><StatusText status={a.status} /></td>
                    <td className="py-2.5 px-3 font-mono text-[11px] max-w-[360px] truncate" title={JSON.stringify(a.queue_state)}>
                      {a.queue_state ? JSON.stringify(a.queue_state) : 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="p-6">
        <h2 className="text-sm font-semibold text-[#181426] mb-1">Live T̂(i, j) Prediction Probe</h2>
        <p className="text-xs text-[#6E6882] mb-4">Calls <code>POST /ml/predict</code> and logs to <code>ML_PREDICTIONS</code>.</p>
        {error && <Banner tone="error" className="mb-4">{error}</Banner>}
        <form onSubmit={handlePredict} className="grid sm:grid-cols-3 gap-4 items-end">
          <Field label="Task ID" htmlFor="ect-task-id">
            <input
              id="ect-task-id"
              type="number"
              min={1}
              value={selectedTaskId}
              onChange={(e) => setSelectedTaskId(e.target.value)}
              placeholder="e.g. 12"
              className={`${inputClass} tabular-nums`}
            />
          </Field>
          <Field label="Target worker" htmlFor="ect-worker">
            <select
              id="ect-worker"
              value={selectedWorkerId}
              onChange={(e) => setSelectedWorkerId(Number(e.target.value))}
              className={inputClass}
              disabled={loading || workers.length === 0}
            >
              {workers.length === 0 ? (
                <option value={0}>No registered workers</option>
              ) : (
                workers.map((w) => (
                  <option key={w.worker_id} value={w.worker_id}>
                    #{w.worker_id} — {w.hostname} ({w.status})
                  </option>
                ))
              )}
            </select>
          </Field>
          <Button type="submit" variant="primary" loading={predicting} disabled={workers.length === 0}>
            Predict render time
          </Button>
        </form>

        {prediction && (
          <div className="mt-4 p-4 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-xs grid sm:grid-cols-4 gap-3 text-[#065F46]">
            <div>Predicted T̂: <strong className="font-mono">{prediction.predicted_time.toFixed(4)}s</strong></div>
            <div>Prediction ID: <strong className="font-mono">#{prediction.prediction_id}</strong></div>
            <div>Model: <strong className="font-mono">{prediction.model_version}</strong></div>
            <div>Fallback: <strong>{prediction.used_fallback ? 'Yes' : 'No'}</strong></div>
          </div>
        )}
      </Card>
    </div>
  );
};
