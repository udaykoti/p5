import React, { useCallback, useEffect, useState } from 'react';
import { Download, Film, Image as ImageIcon, ShieldCheck } from 'lucide-react';
import { jobApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type {
  FrameValidationResponse,
  JobFrameItem,
  JobResponse,
  VideoAssemblyResponse,
} from '../types/api';
import { formatBytes, formatDuration } from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  PageHeader,
  RefreshButton,
  StatusText,
  inputClass,
} from '../components/ui';

interface VideoResultsPageProps {
  selectedJobId: number | null;
  onSelectJob: (jobId: number) => void;
}

export const VideoResultsPage: React.FC<VideoResultsPageProps> = ({
  selectedJobId,
  onSelectJob,
}) => {
  const [jobs, setJobs] = useState<JobResponse[]>([]);
  const [frames, setFrames] = useState<JobFrameItem[]>([]);
  const [previewFrameUrl, setPreviewFrameUrl] = useState<string | null>(null);
  const [previewFrameNum, setPreviewFrameNum] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);

  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [videoSize, setVideoSize] = useState<number | null>(null);
  const [checksum, setChecksum] = useState<string | null>(null);
  const [filename, setFilename] = useState<string | null>(null);
  const [assembly, setAssembly] = useState<VideoAssemblyResponse | null>(null);
  const [validation, setValidation] = useState<FrameValidationResponse | null>(null);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await jobApi.list(1, 50);
      setJobs(res.items);
      if (!selectedJobId && res.items.length > 0) {
        const preferred =
          res.items.find((j) => j.status === 'completed' || j.status === 'render_complete') ??
          res.items[0];
        onSelectJob(preferred.job_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load jobs.');
    } finally {
      setLoading(false);
    }
  }, [selectedJobId, onSelectJob]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  useEffect(() => {
    if (!selectedJobId) {
      setFrames([]);
      return;
    }
    let cancelled = false;
    jobApi
      .frames(selectedJobId)
      .then((list) => {
        if (!cancelled) setFrames(list);
      })
      .catch(() => {
        if (!cancelled) setFrames([]);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedJobId]);

  useEffect(() => {
    return () => {
      if (videoUrl) URL.revokeObjectURL(videoUrl);
      if (previewFrameUrl) URL.revokeObjectURL(previewFrameUrl);
    };
  }, [videoUrl, previewFrameUrl]);

  const activeJob = jobs.find((j) => j.job_id === selectedJobId) ?? null;

  const handleLoadVideo = async () => {
    if (!activeJob) return;
    setActionBusy(true);
    setError(null);
    try {
      const res = await jobApi.downloadVideo(activeJob.job_id);
      if (videoUrl) URL.revokeObjectURL(videoUrl);
      setVideoUrl(URL.createObjectURL(res.blob));
      setVideoSize(res.blob.size);
      setChecksum(res.checksum);
      setFilename(res.filename ?? `rendergrid_job_${activeJob.job_id}.mp4`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not fetch video output.');
    } finally {
      setActionBusy(false);
    }
  };

  const handlePreviewFrame = async (frameNum: number) => {
    if (!activeJob) return;
    setError(null);
    try {
      const res = await jobApi.fetchFrameBlob(activeJob.job_id, frameNum);
      if (previewFrameUrl) URL.revokeObjectURL(previewFrameUrl);
      setPreviewFrameUrl(URL.createObjectURL(res.blob));
      setPreviewFrameNum(frameNum);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load frame preview.');
    }
  };

  const handleValidate = async () => {
    if (!activeJob) return;
    setActionBusy(true);
    setError(null);
    try {
      setValidation(await jobApi.validateFrames(activeJob.job_id, false));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Validation failed.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleAssemble = async () => {
    if (!activeJob) return;
    setActionBusy(true);
    setError(null);
    try {
      const res = await jobApi.assembleVideo(activeJob.job_id);
      setAssembly(res);
      setChecksum(res.checksum);
      await loadJobs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Video assembly failed.');
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Video Results & Download"
        description="Preview verified MP4 outputs, inspect authorized PNG frames from GET /jobs/{id}/frames, and download renders with SHA-256 verification."
        actions={<RefreshButton onClick={loadJobs} loading={loading} />}
      />

      {error && <Banner tone="error">{error}</Banner>}

      {!loading && jobs.length === 0 ? (
        <EmptyState
          icon={<Film className="w-5 h-5" aria-hidden="true" />}
          title="No rendered jobs available"
          description="Once a job finishes rendering and passes Pillow validation, assemble and download its MP4 video here."
        />
      ) : (
        <>
          <Card className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <select
              aria-label="Select job"
              value={activeJob?.job_id ?? ''}
              onChange={(e) => {
                onSelectJob(Number(e.target.value));
                if (videoUrl) URL.revokeObjectURL(videoUrl);
                if (previewFrameUrl) URL.revokeObjectURL(previewFrameUrl);
                setVideoUrl(null);
                setPreviewFrameUrl(null);
                setPreviewFrameNum(null);
                setValidation(null);
                setAssembly(null);
              }}
              className={`${inputClass} max-w-sm`}
            >
              {jobs.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  #{j.job_id} · {j.status} · {j.resolution_x}×{j.resolution_y} ({j.frame_count}f)
                </option>
              ))}
            </select>
            <div className="flex items-center gap-2 flex-wrap shrink-0">
              <Button variant="secondary" size="sm" onClick={handleValidate} loading={actionBusy} disabled={!activeJob}>
                <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
                Validate frames
              </Button>
              {activeJob?.status === 'render_complete' && (
                <Button variant="primary" size="sm" onClick={handleAssemble} loading={actionBusy}>
                  <Film className="w-3.5 h-3.5" aria-hidden="true" />
                  Assemble MP4
                </Button>
              )}
              {activeJob?.status === 'completed' && (
                <Button variant="mint" size="sm" onClick={handleLoadVideo} loading={actionBusy}>
                  <Download className="w-3.5 h-3.5" aria-hidden="true" />
                  Load MP4
                </Button>
              )}
            </div>
          </Card>

          {validation && (
            <Banner tone={validation.valid ? 'success' : 'warning'} title="Pillow Frame Validation">
              {validation.valid
                ? `All ${validation.total_checked} frames passed validation.`
                : `Missing: ${validation.missing_frames.length} · Corrupt: ${validation.corrupt_frames.length} · Zero-byte: ${validation.zero_byte_frames.length} · Duplicate: ${validation.duplicate_frames.length}.`}
            </Banner>
          )}

          <div className="grid lg:grid-cols-12 gap-6">
            <Card className="lg:col-span-8 p-5">
              {videoUrl ? (
                <div className="space-y-4">
                  <video src={videoUrl} controls className="w-full rounded-xl border border-[#E6E2F0] bg-[#181426] max-h-[420px]" />
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-xs font-mono text-[#6E6882] truncate">{filename}</span>
                    <a
                      href={videoUrl}
                      download={filename ?? 'output.mp4'}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-[#10B981] hover:bg-[#059669] rounded-lg"
                    >
                      <Download className="w-3.5 h-3.5" aria-hidden="true" />
                      Save MP4
                    </a>
                  </div>
                </div>
              ) : (
                <EmptyState
                  icon={<Film className="w-5 h-5" aria-hidden="true" />}
                  title="MP4 preview not loaded"
                  description={
                    activeJob?.status === 'completed'
                      ? 'Click Load MP4 to stream the owner-verified video using your JWT bearer token.'
                      : 'Complete rendering and run Assemble MP4 before previewing.'
                  }
                />
              )}
            </Card>

            <Card className="lg:col-span-4 p-5 space-y-4 h-fit">
              <h2 className="text-sm font-semibold text-[#181426]">Output Metadata</h2>
              {activeJob && (
                <dl className="divide-y divide-[#E6E2F0] text-xs">
                  <div className="py-2 flex justify-between gap-2">
                    <dt className="text-[#6E6882]">Status</dt>
                    <dd><StatusText status={activeJob.status} /></dd>
                  </div>
                  <div className="py-2 flex justify-between gap-2">
                    <dt className="text-[#6E6882]">Resolution</dt>
                    <dd className="font-mono tabular-nums">
                      {assembly ? `${assembly.resolution_x}×${assembly.resolution_y}` : `${activeJob.resolution_x}×${activeJob.resolution_y}`}
                    </dd>
                  </div>
                  <div className="py-2 flex justify-between gap-2">
                    <dt className="text-[#6E6882]">Duration</dt>
                    <dd className="font-mono tabular-nums">{assembly ? formatDuration(assembly.duration_seconds) : 'N/A'}</dd>
                  </div>
                  <div className="py-2 flex justify-between gap-2">
                    <dt className="text-[#6E6882]">Codec / Size</dt>
                    <dd className="font-mono tabular-nums">{assembly?.codec || 'N/A'} · {formatBytes(videoSize)}</dd>
                  </div>
                  <div className="py-2 space-y-1">
                    <dt className="text-[#6E6882]">SHA-256</dt>
                    <dd className="font-mono text-[11px] break-all">{checksum ?? 'Load MP4 to inspect'}</dd>
                  </div>
                </dl>
              )}
            </Card>
          </div>

          {frames.length > 0 && (
            <Card className="p-5 space-y-4">
              <div className="flex items-center gap-2">
                <ImageIcon className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-[#181426]">Authorized Frame Previews</h2>
              </div>
              <div className="flex flex-wrap gap-2">
                {frames.slice(0, 60).map((f) => (
                  <button
                    key={f.task_id}
                    type="button"
                    disabled={!f.available}
                    onClick={() => handlePreviewFrame(f.frame_number)}
                    className={`px-2.5 py-1.5 rounded-lg border text-xs font-mono cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                      previewFrameNum === f.frame_number
                        ? 'border-[#6941C6] bg-[#F3EEFD] text-[#6941C6]'
                        : 'border-[#E6E2F0] bg-white text-[#181426] hover:border-[#6941C6]'
                    }`}
                  >
                    F{String(f.frame_number).padStart(4, '0')}
                  </button>
                ))}
              </div>
              {previewFrameUrl && (
                <div className="pt-3 border-t border-[#E6E2F0] space-y-2">
                  <div className="text-xs font-mono text-[#4A455A]">
                    Frame {previewFrameNum !== null ? String(previewFrameNum).padStart(4, '0') : ''}
                  </div>
                  <img
                    src={previewFrameUrl}
                    alt={`Rendered frame ${previewFrameNum}`}
                    className="max-h-80 rounded-xl border border-[#E6E2F0]"
                  />
                </div>
              )}
            </Card>
          )}
        </>
      )}
    </div>
  );
};
