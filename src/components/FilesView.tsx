import { useMemo, useState } from 'react';
import { PROJECT_FILES } from '../data/rendergridFiles';
import type { FileCategory } from '../types/setup';
import { CodeBlock } from './CodeBlock';

type CategoryFilter = 'all' | FileCategory;

const FILTER_OPTIONS: { value: CategoryFilter; label: string }[] = [
  { value: 'all', label: 'All files' },
  { value: 'code', label: 'Python code' },
  { value: 'config', label: 'Config & docs' },
  { value: 'placeholder', label: 'Placeholders' },
];

export function FilesView() {
  const [filter, setFilter] = useState<CategoryFilter>('all');
  const [selectedPath, setSelectedPath] = useState<string>(PROJECT_FILES[0].path);

  const visibleFiles = useMemo(() => {
    if (filter === 'all') {
      return PROJECT_FILES;
    }
    return PROJECT_FILES.filter((file) => file.category === filter);
  }, [filter]);

  const activeFile =
    visibleFiles.find((file) => file.path === selectedPath) ?? visibleFiles[0] ?? PROJECT_FILES[0];

  const baseName = activeFile.path.split('/').pop() ?? 'file.txt';

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-6 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-slate-500">
            Source browser · {PROJECT_FILES.length} tracked files in setup order
          </p>
          <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Files & Source Code
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Rendered directly from the <span className="font-mono text-slate-800">RenderGrid-AI/</span> folder in this workspace.
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg self-start sm:self-auto" role="tablist" aria-label="Filter files by category">
          {FILTER_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              role="tab"
              aria-selected={filter === opt.value}
              onClick={() => {
                setFilter(opt.value);
                const nextList =
                  opt.value === 'all'
                    ? PROJECT_FILES
                    : PROJECT_FILES.filter((f) => f.category === opt.value);
                if (nextList.length > 0 && !nextList.some((f) => f.path === selectedPath)) {
                  setSelectedPath(nextList[0].path);
                }
              }}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#EA580C] ${
                filter === opt.value
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600">
            Files ({visibleFiles.length})
          </div>
          <ul className="divide-y divide-slate-200 max-h-[580px] overflow-auto code-scroll">
            {visibleFiles.map((file) => {
              const isSelected = file.path === activeFile.path;
              return (
                <li key={file.path}>
                  <button
                    type="button"
                    onClick={() => setSelectedPath(file.path)}
                    className={`w-full text-left px-4 py-3 transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-[#EA580C] ${
                      isSelected ? 'bg-orange-50/70' : 'hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`text-xs font-mono truncate ${
                          isSelected ? 'font-semibold text-[#C2410C]' : 'font-medium text-slate-800'
                        }`}
                      >
                        {file.path.replace(/^RenderGrid-AI\//, '')}
                      </span>
                      <span className="text-[11px] text-slate-500 tabular-nums shrink-0">
                        {String(file.order).padStart(2, '0')}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500 line-clamp-2">{file.summary}</p>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="lg:col-span-8 space-y-3">
          <div className="px-1">
            <p className="text-xs text-slate-500 capitalize">
              {activeFile.category} · {activeFile.language} · File {String(activeFile.order).padStart(2, '0')} of {PROJECT_FILES.length}
            </p>
            <p className="mt-1 text-sm text-slate-700">{activeFile.summary}</p>
          </div>
          <CodeBlock
            title={activeFile.path}
            filename={baseName}
            content={activeFile.content}
            maxHeightClass="max-h-[560px]"
          />
        </div>
      </div>
    </div>
  );
}
