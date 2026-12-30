import { RotateCcw } from 'lucide-react';
import { PHASE1_CHECKLIST } from '../data/checklist';
import { computeChecklistProgress } from '../utils/setupGenerator';

interface ChecklistViewProps {
  checkedIds: Record<string, boolean>;
  onToggleItem: (id: string) => void;
  onReset: () => void;
}

const GROUPS = [
  'Target Confirmation',
  'Repository & Config',
  'Master Node',
  'Worker Nodes',
  'Blender & LAN',
  'Phase 2 Backend & DB',
  'Phase 3 Render Engine',
  'Phase 4 Distributed',
  'Phase 5 Scheduling',
  'Phase 6 Dataset',
] as const;

export function ChecklistView({ checkedIds, onToggleItem, onReset }: ChecklistViewProps) {
  const { completed, total, percent } = computeChecklistProgress(PHASE1_CHECKLIST, checkedIds);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-slate-500">
            Definition of done · Saved automatically in this browser
          </p>
          <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Verification Checklist
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Track completion across Phases 1–4 before moving on to resource-aware scheduling and ML prediction.
          </p>
        </div>

        <div className="flex items-center gap-4 shrink-0">
          <div className="sm:text-right">
            <div className="text-lg font-bold text-slate-900 tabular-nums">
              {completed} / {total}
            </div>
            <div className="text-xs text-slate-500 tabular-nums">{percent}% complete</div>
          </div>
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#EA580C]"
          >
            <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
            Reset
          </button>
        </div>
      </div>

      {/* Progress bar */}
      <div className="w-full h-2 bg-slate-200 rounded-full overflow-hidden" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label="Phase 1 checklist progress">
        <div
          className="h-full bg-[#EA580C] transition-all duration-200"
          style={{ width: `${percent}%` }}
        />
      </div>

      <div className="space-y-6">
        {GROUPS.map((group) => {
          const items = PHASE1_CHECKLIST.filter((item) => item.group === group);
          const groupDone = items.filter((item) => checkedIds[item.id]).length;

          return (
            <section key={group} className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="flex items-center justify-between px-5 py-3 bg-slate-50 border-b border-slate-200">
                <h2 className="text-sm font-semibold text-slate-900">{group}</h2>
                <span className="text-xs text-slate-500 tabular-nums">
                  {groupDone} / {items.length}
                </span>
              </div>
              <ul className="divide-y divide-slate-200">
                {items.map((item) => {
                  const checked = Boolean(checkedIds[item.id]);
                  const roleLabel =
                    item.role === 'both' ? 'Master & workers' : item.role === 'master' ? 'Master' : 'Workers';

                  return (
                    <li key={item.id}>
                      <label className="flex items-start gap-3.5 px-5 py-3.5 hover:bg-slate-50/80 transition-colors cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => onToggleItem(item.id)}
                          className="mt-1 h-4 w-4 accent-[#EA580C] rounded border-slate-300 cursor-pointer shrink-0"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-baseline justify-between gap-2">
                            <span
                              className={`text-sm font-medium ${
                                checked ? 'line-through text-slate-400' : 'text-slate-900'
                              }`}
                            >
                              {item.label}
                            </span>
                            <span className="text-xs text-slate-500 whitespace-nowrap shrink-0">
                              {roleLabel}
                            </span>
                          </div>
                          <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{item.detail}</p>
                        </div>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}
