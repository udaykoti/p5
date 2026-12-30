import React, { useCallback, useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import { mlApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  MLAccuracyResponse,
  MLEvaluationResponse,
  MLFeatureImportanceResponse,
} from '../types/api';
import { formatMetric } from '../utils/validation';
import {
  Banner,
  Card,
  EmptyState,
  MetricCard,
  PageHeader,
  RefreshButton,
  TableSkeleton,
} from '../components/ui';

export const MLAnalyticsPage: React.FC = () => {
  const [data, setData] = useState<MLAccuracyResponse | null>(null);
  const [evaluation, setEvaluation] = useState<MLEvaluationResponse | null>(null);
  const [featImp, setFeatImp] = useState<MLFeatureImportanceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [a, ev, fi] = await Promise.allSettled([
      mlApi.accuracy(),
      mlApi.evaluation(),
      mlApi.featureImportance(),
    ]);
    if (a.status === 'fulfilled') setData(a.value);
    else setError(a.reason instanceof ApiError ? a.reason.message : 'Unable to fetch ML accuracy.');
    if (ev.status === 'fulfilled') setEvaluation(ev.value);
    if (fi.status === 'fulfilled') setFeatImp(fi.value);
    setLoading(false);
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const scatterPoints = (data?.recent_samples ?? []).map((s) => ({
    predicted: Number(s.predicted_time.toFixed(3)),
    actual: Number(s.actual_time.toFixed(3)),
    taskId: s.task_id,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="ML Analytics"
        description="Live prediction accuracy from GET /ml/accuracy plus offline evaluation artifacts and feature importances when generated."
        actions={<RefreshButton onClick={loadAll} loading={loading} />}
      />

      {error && <Banner tone="error">{error}</Banner>}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Completed Predictions"
          value={loading ? '—' : data ? String(data.completed_predictions) : 'N/A'}
          detail="Rows with actual_time"
          accent="violet"
        />
        <MetricCard
          label="Live MAE"
          value={loading ? '—' : data?.mae_seconds != null ? formatMetric(data.mae_seconds, 's', 4) : 'N/A'}
          detail="Mean Absolute Error"
          accent="mint"
        />
        <MetricCard
          label="Live Safe MAPE"
          value={loading ? '—' : data?.mape_percent != null ? formatMetric(data.mape_percent, '%', 2) : 'N/A'}
          detail={data ? `Epsilon floor: ${data.mape_epsilon}s` : 'N/A'}
        />
        <MetricCard
          label="Offline Evaluation"
          value={evaluation?.available ? 'Available' : 'N/A'}
          detail={evaluation?.available ? `${evaluation.artifacts.length} artifact(s) in docs/ml/` : 'Not generated yet'}
        />
      </div>

      {evaluation && !evaluation.available && (
        <Banner tone="info" title="Offline evaluation artifacts not yet generated">
          {evaluation.reason}
        </Banner>
      )}

      <div className="grid lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-7">
          <div className="px-5 py-4 border-b border-[#E6E2F0]">
            <h2 className="text-sm font-semibold text-[#181426]">Predicted vs Actual Render Time (Live)</h2>
            <p className="text-xs text-[#6E6882]">Recent completed predictions from GET /ml/accuracy</p>
          </div>
          <div className="p-5 min-h-[280px]">
            {loading ? (
              <TableSkeleton rows={4} />
            ) : scatterPoints.length === 0 ? (
              <EmptyState
                icon={<Sparkles className="w-5 h-5" aria-hidden="true" />}
                title="No completed live predictions yet"
                description="Place a trained best_model.joblib in machine_learning/saved_models/ and run jobs with ml_ect scheduling."
              />
            ) : (
              <ResponsiveContainer width="100%" height={260}>
                <ScatterChart margin={{ top: 12, right: 20, bottom: 12, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E6E2F0" />
                  <XAxis type="number" dataKey="actual" name="Actual" unit="s" tick={{ fill: '#4A455A', fontSize: 11 }} />
                  <YAxis type="number" dataKey="predicted" name="Predicted" unit="s" tick={{ fill: '#4A455A', fontSize: 11 }} />
                  <ZAxis range={[64, 64]} />
                  <Tooltip
                    cursor={{ strokeDasharray: '3 3' }}
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E6E2F0',
                      borderRadius: '10px',
                      fontSize: '12px',
                    }}
                  />
                  <Scatter name="Tasks" data={scatterPoints} fill="#6941C6" />
                </ScatterChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card className="lg:col-span-5">
          <div className="px-5 py-4 border-b border-[#E6E2F0]">
            <h2 className="text-sm font-semibold text-[#181426]">Feature Importance</h2>
            <p className="text-xs text-[#6E6882]">From GET /ml/feature-importance when model exposes importances</p>
          </div>
          <div className="p-5 min-h-[280px]">
            {loading ? (
              <TableSkeleton rows={4} />
            ) : featImp?.available && featImp.features.length > 0 ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart
                  data={featImp.features.slice(0, 10)}
                  layout="vertical"
                  margin={{ top: 4, right: 16, left: 20, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E6E2F0" horizontal={false} />
                  <XAxis type="number" tick={{ fill: '#6E6882', fontSize: 11 }} />
                  <YAxis type="category" dataKey="feature" width={110} tick={{ fill: '#4A455A', fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="importance" fill="#10B981" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p className="text-xs text-[#6E6882] py-10 text-center">
                {featImp?.reason ?? 'Connect to the FastAPI master with a trained model loaded to inspect feature importances.'}
              </p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
};
