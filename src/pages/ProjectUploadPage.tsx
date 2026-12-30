import React, { useCallback, useEffect, useRef, useState } from 'react';
import { FileBox, FolderUp, UploadCloud } from 'lucide-react';
import { projectApi } from '../services/api';
import { ApiError } from '../services/apiClient';
import type { AppRoute, ProjectResponse, ProjectUploadResponse } from '../types/api';
import { formatBytes, formatTimestamp, validateProjectUpload, type FieldErrors } from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  EmptyState,
  Field,
  PageHeader,
  ProgressBar,
  RefreshButton,
  TableSkeleton,
  inputClass,
} from '../components/ui';

interface ProjectUploadPageProps {
  onNavigate: (route: AppRoute) => void;
  onSelectProject: (projectId: number) => void;
}

export const ProjectUploadPage: React.FC<ProjectUploadPageProps> = ({
  onNavigate,
  onSelectProject,
}) => {
  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [blendFile, setBlendFile] = useState<File | null>(null);
  const [assetsZip, setAssetsZip] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState<number>(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadResult, setUploadResult] = useState<ProjectUploadResponse | null>(null);

  const blendInputRef = useRef<HTMLInputElement | null>(null);
  const zipInputRef = useRef<HTMLInputElement | null>(null);

  const loadProjects = useCallback(async () => {
    setLoadingList(true);
    setListError(null);
    try {
      const list = await projectApi.list();
      setProjects(list);
    } catch (err) {
      setListError(err instanceof ApiError ? err.message : 'Unable to load projects.');
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    const files = Array.from(e.dataTransfer.files);
    for (const file of files) {
      if (file.name.toLowerCase().endsWith('.blend')) {
        setBlendFile(file);
        if (!name.trim()) {
          setName(file.name.replace(/\.blend$/i, ''));
        }
      } else if (file.name.toLowerCase().endsWith('.zip')) {
        setAssetsZip(file);
      }
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    setUploadError(null);
    setUploadResult(null);

    const nextErrors = validateProjectUpload({ name, blendFile, assetsZip });
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0 || !blendFile) return;

    setUploading(true);
    setProgress(0);
    try {
      const res = await projectApi.upload(
        { name: name.trim(), blendFile, assetsZip },
        (pct) => setProgress(pct),
      );
      setUploadResult(res);
      setName('');
      setBlendFile(null);
      setAssetsZip(null);
      setProgress(100);
      await loadProjects();
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Project Upload"
        description="Upload Blender (.blend) scene files and optional external texture archives (.zip) directly to the master server."
        actions={<RefreshButton onClick={loadProjects} loading={loadingList} />}
      />

      <Card className="p-6">
        <form onSubmit={handleUpload} noValidate className="space-y-5">
          {uploadError && <Banner tone="error">{uploadError}</Banner>}
          {uploadResult && (
            <Banner
              tone="success"
              title="Project uploaded successfully"
              action={
                <Button
                  variant="mint"
                  size="sm"
                  onClick={() => {
                    onSelectProject(uploadResult.project.project_id);
                    onNavigate('configure');
                  }}
                >
                  Configure job
                </Button>
              }
            >
              Saved <strong>{uploadResult.project.name}</strong> (Project #{uploadResult.project.project_id},{' '}
              {formatBytes(uploadResult.project.file_size)}).
              {uploadResult.assets_file_size
                ? ` Assets ZIP attached (${formatBytes(uploadResult.assets_file_size)}).`
                : ' No external assets ZIP attached.'}
            </Banner>
          )}

          <div className="grid md:grid-cols-2 gap-5">
            <Field
              label="Project name"
              htmlFor="proj-name"
              error={errors.name}
              hint="2 to 200 characters identifying this scene."
            >
              <input
                id="proj-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Architectural Atrium Shot 01"
                className={inputClass}
              />
            </Field>

            <Field
              label="Optional assets archive (.zip)"
              htmlFor="proj-zip"
              error={errors.assetsZip}
              hint="Pack external textures, HDRIs, or caches if not packed inside the .blend."
            >
              <div className="flex items-center gap-2">
                <input
                  ref={zipInputRef}
                  id="proj-zip"
                  type="file"
                  accept=".zip"
                  onChange={(e) => setAssetsZip(e.target.files?.[0] ?? null)}
                  className="hidden"
                />
                <Button
                  type="button"
                  variant="secondary"
                  size="md"
                  onClick={() => zipInputRef.current?.click()}
                  className="flex-1 justify-start truncate font-normal text-[#4A455A]"
                >
                  <FileBox className="w-4 h-4 text-[#6941C6] shrink-0" aria-hidden="true" />
                  <span className="truncate">
                    {assetsZip ? `${assetsZip.name} (${formatBytes(assetsZip.size)})` : 'Select assets .zip (optional)'}
                  </span>
                </Button>
                {assetsZip && (
                  <Button type="button" variant="ghost" size="sm" onClick={() => setAssetsZip(null)}>
                    Clear
                  </Button>
                )}
              </div>
            </Field>
          </div>

          {/* Drag-and-drop .blend area */}
          <Field label="Blender scene file (.blend)" htmlFor="proj-blend" error={errors.blendFile}>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              onClick={() => blendInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  blendInputRef.current?.click();
                }
              }}
              className={`border-2 border-dashed rounded-xl px-6 py-10 text-center cursor-pointer transition-colors ${
                dragActive
                  ? 'border-[#6941C6] bg-[#F3EEFD]'
                  : 'border-[#D3CDE4] bg-[#F8F7FC]/60 hover:border-[#6941C6]/70'
              }`}
            >
              <input
                ref={blendInputRef}
                id="proj-blend"
                type="file"
                accept=".blend"
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  setBlendFile(file);
                  if (file && !name.trim()) {
                    setName(file.name.replace(/\.blend$/i, ''));
                  }
                }}
                className="hidden"
              />
              <div className="w-11 h-11 rounded-xl bg-[#F3EEFD] text-[#6941C6] mx-auto flex items-center justify-center mb-3">
                <UploadCloud className="w-5 h-5" aria-hidden="true" />
              </div>
              {blendFile ? (
                <div className="space-y-1">
                  <div className="text-sm font-semibold text-[#181426]">{blendFile.name}</div>
                  <div className="text-xs text-[#059669] font-medium tabular-nums">
                    {formatBytes(blendFile.size)} · Ready to upload
                  </div>
                </div>
              ) : (
                <div className="space-y-1">
                  <div className="text-sm font-semibold text-[#181426]">
                    Drop your .blend file here, or click to browse
                  </div>
                  <div className="text-xs text-[#6E6882]">
                    Validated for .blend extension and server MAX_UPLOAD_MB limit
                  </div>
                </div>
              )}
            </div>
          </Field>

          {uploading && <ProgressBar percent={progress} tone="mint" label="Uploading to master server" />}

          <div className="flex items-center justify-between gap-4 pt-1">
            <span className="text-xs text-[#6E6882]">
              Scene feature extraction runs after creating a job via <code className="font-mono">POST /jobs/{'{id}'}/analyze</code>.
            </span>
            <Button type="submit" variant="primary" loading={uploading}>
              <FolderUp className="w-4 h-4" aria-hidden="true" />
              Upload project
            </Button>
          </div>
        </form>
      </Card>

      {/* Existing Projects */}
      <Card>
        <div className="px-5 py-4 border-b border-[#E6E2F0]">
          <h2 className="text-sm font-semibold text-[#181426]">Uploaded Projects</h2>
          <p className="text-xs text-[#6E6882]">Accessible scenes from GET /projects</p>
        </div>

        {listError && (
          <div className="p-4">
            <Banner tone="error">{listError}</Banner>
          </div>
        )}

        {loadingList ? (
          <TableSkeleton rows={4} />
        ) : projects.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<FileBox className="w-5 h-5" aria-hidden="true" />}
              title="No projects uploaded"
              description="Uploaded .blend files owned by your account (or all projects for admins) will appear here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto rg-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#E6E2F0] text-left text-xs font-semibold text-[#6E6882] uppercase tracking-wider">
                  <th className="py-3 px-5">ID</th>
                  <th className="py-3 px-4">Project Name</th>
                  <th className="py-3 px-4">Size</th>
                  <th className="py-3 px-4">Uploaded</th>
                  <th className="py-3 px-5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E2F0]">
                {projects.map((p) => (
                  <tr key={p.project_id} className="hover:bg-[#F8F7FC]">
                    <td className="py-3 px-5 font-mono text-xs text-[#6941C6] font-semibold">
                      #{p.project_id}
                    </td>
                    <td className="py-3 px-4 font-medium text-[#181426]">{p.name}</td>
                    <td className="py-3 px-4 font-mono text-xs tabular-nums text-[#4A455A]">
                      {formatBytes(p.file_size)}
                    </td>
                    <td className="py-3 px-4 text-xs text-[#6E6882] tabular-nums whitespace-nowrap">
                      {formatTimestamp(p.created_at)}
                    </td>
                    <td className="py-3 px-5 text-right">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          onSelectProject(p.project_id);
                          onNavigate('configure');
                        }}
                      >
                        Configure job
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
