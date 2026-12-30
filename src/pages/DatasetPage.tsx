import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Database, Download, Search, Upload } from 'lucide-react';
import { researchApi } from '../services/api';
import type { DatasetSummaryResponse, ExperimentsListResponse } from '../types/api';
import { csvEscape, formatBytes } from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  MetricCard,
  PageHeader,
  RefreshButton,
  inputClass,
} from '../components/ui';

type CsvRow = Record<string, string>;

function parseSimpleCsv(text: string): { headers: string[]; rows: CsvRow[] } {
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length === 0) return { headers: [], rows: [] };
  const splitLine = (line: string): string[] => {
    const out: string[] = [];
    let cur = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (inQuotes && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else {
          inQuotes = !inQuotes;
        }
      } else if (ch === ',' && !inQuotes) {
        out.push(cur);
        cur = '';
      } else {
        cur += ch;
      }
    }
    out.push(cur);
    return out;
  };
  const headers = splitLine(lines[0]).map((h) => h.trim());
  const rows = lines.slice(1).map((line) => {
    const vals = splitLine(line);
    const obj: CsvRow = {};
    headers.forEach((h, idx) => {
      obj[h] = (vals[idx] ?? '').trim();
    });
    return obj;
  });
  return { headers, rows };
}

export const DatasetPage: React.FC = () => {
  const [serverSummary, setServerSummary] = useState<DatasetSummaryResponse | null>(null);
  const [experiments, setExperiments] = useState<ExperimentsListResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const [headers, setHeaders] = useState<string[]>([]);
  const [rows, setRows] = useState<CsvRow[]>([]);
  const [sourceName, setSourceName] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [error, setError] = useState<string | null>(null);

  const loadServerResearch = useCallback(async () => {
    setLoading(true);
    const [ds, ex] = await Promise.allSettled([
      researchApi.dataset(100),
      researchApi.experiments(),
    ]);
    if (ds.status === 'fulfilled') {
      setServerSummary(ds.value);
      if (ds.value.available && ds.value.sample_rows.length > 0) {
        setHeaders(ds.value.columns);
        setRows(ds.value.sample_rows);
        setSourceName(`${ds.value.filename} (server)`);
      }
    }
    if (ex.status === 'fulfilled') {
      setExperiments(ex.value);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadServerResearch();
  }, [loadServerResearch]);

  const handleLocalFile = async (file: File | null) => {
    if (!file) return;
    setError(null);
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setError('Select a valid .csv dataset file.');
      return;
    }
    const parsed = parseSimpleCsv(await file.text());
    if (parsed.headers.length === 0) {
      setError('The selected CSV file is empty.');
      return;
    }
    setHeaders(parsed.headers);
    setRows(parsed.rows);
    setSourceName(`${file.name} (local)`);
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r) => Object.values(r).some((v) => v.toLowerCase().includes(q)));
  }, [rows, search]);

  const handleExport = () => {
    if (!headers.length || !filtered.length) return;
    const csvLines = [
      headers.map(csvEscape).join(','),
      ...filtered.map((r) => headers.map((h) => csvEscape(r[h])).join(',')),
    ];
    const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `filtered_render_performance.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dataset & Experiment Artifacts"
        description="Reads real render_performance.csv summaries from GET /research/dataset and lists measured experiment CSV files from GET /research/experiments."
        actions={
          <>
            <RefreshButton onClick={loadServerResearch} loading={loading} />
            <label className="inline-flex items-center gap-2 px-3.5 py-1.5 text-xs font-semibold text-white bg-[#6941C6] hover:bg-[#5331A3] rounded-lg cursor-pointer whitespace-nowrap">
              <Upload className="w-3.5 h-3.5" aria-hidden="true" />
              Load local CSV
              <input
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => handleLocalFile(e.target.files?.[0] ?? null)}
              />
            </label>
            {filtered.length > 0 && (
              <Button variant="secondary" size="sm" onClick={handleExport}>
                <Download className="w-3.5 h-3.5" aria-hidden="true" />
                Export filtered
              </Button>
            )}
          </>
        }
      />

      {serverSummary && !serverSummary.available && (
        <Banner tone="info" title="No server dataset found yet">
          {serverSummary.reason}
        </Banner>
      )}
      {error && <Banner tone="error">{error}</Banner>}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <MetricCard
          label="Rows Loaded"
          value={String(serverSummary?.available ? serverSummary.row_count : rows.length)}
          detail={sourceName ?? 'No CSV loaded'}
          accent="violet"
        />
        <MetricCard
          label="Duplicate Rows"
          value={serverSummary?.available ? String(serverSummary.duplicate_rows) : 'N/A'}
          accent="mint"
        />
        <MetricCard
          label="Available Experiments"
          value={experiments ? `${experiments.available_count} / ${experiments.items.length}` : 'N/A'}
          detail="Standard Phase 10 result files"
        />
      </div>

      {/* Standard Experiment Files Status */}
      {experiments && (
        <Card>
          <div className="px-5 py-4 border-b border-[#E6E2F0]">
            <h2 className="text-sm font-semibold text-[#181426]">Measured Experiment Files</h2>
            <p className="text-xs text-[#6E6882]">Tracked from GET /research/experiments</p>
          </div>
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-2.5 px-5">Filename</th>
                  <th className="py-2.5 px-4">Status</th>
                  <th className="py-2.5 px-4 text-right">Rows</th>
                  <th className="py-2.5 px-5 text-right">Size</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {experiments.items.map((f) => (
                  <tr key={f.filename} className="hover:bg-[#F8F7FC]">
                    <td className="py-2 px-5 font-mono text-[#181426]">{f.filename}</td>
                    <td className={`py-2 px-4 font-semibold ${f.available ? 'text-[#059669]' : 'text-[#6E6882]'}`}>
                      {f.available ? 'Available' : 'Not yet measured'}
                    </td>
                    <td className="py-2 px-4 text-right font-mono tabular-nums">{f.row_count ?? 'N/A'}</td>
                    <td className="py-2 px-5 text-right font-mono tabular-nums">{formatBytes(f.size_bytes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {rows.length === 0 ? (
        <EmptyState
          icon={<Database className="w-5 h-5" aria-hidden="true" />}
          title="No dataset rows available"
          description="Run machine_learning/collect_data.py locally or load a measured CSV file to search, filter, and inspect records."
        />
      ) : (
        <Card>
          <div className="p-4 border-b border-[#E6E2F0] flex items-center justify-between gap-3">
            <div className="relative flex-1 max-w-sm">
              <Search className="w-4 h-4 text-[#6E6882] absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search any column value..."
                className={`${inputClass} pl-9`}
              />
            </div>
            <span className="text-xs text-[#6E6882] tabular-nums">
              Showing {Math.min(filtered.length, 100)} of {filtered.length} rows
            </span>
          </div>
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left font-semibold text-[#6E6882] uppercase tracking-wider">
                  {headers.map((h) => (
                    <th key={h} className="py-2.5 px-4 whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {filtered.slice(0, 100).map((row, idx) => (
                  <tr key={idx} className="hover:bg-[#F8F7FC]">
                    {headers.map((h) => (
                      <td key={h} className="py-2 px-4 font-mono whitespace-nowrap text-[#181426]">
                        {row[h] || '—'}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
};
