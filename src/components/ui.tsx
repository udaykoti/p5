import React from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Info, Loader2, RefreshCw } from 'lucide-react';
import type { JobStatus, TaskStatus, WorkerStatus } from '../types/api';

/* ---------- Buttons ---------- */
interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'mint';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled,
  className = '',
  children,
  ...rest
}) => {
  const base =
    'inline-flex items-center justify-center gap-2 font-medium rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed';
  const sizes = {
    sm: 'text-xs px-3 py-1.5',
    md: 'text-sm px-4 py-2',
    lg: 'text-sm px-5 py-2.5',
  };
  const variants = {
    primary: 'bg-[#6941C6] hover:bg-[#5331A3] text-white',
    secondary: 'bg-white hover:bg-[#F3EEFD] text-[#181426] border border-[#D3CDE4]',
    ghost: 'bg-transparent hover:bg-[#F3EEFD] text-[#4A455A] hover:text-[#6941C6]',
    danger: 'bg-[#DC2626] hover:bg-[#B91C1C] text-white',
    mint: 'bg-[#10B981] hover:bg-[#059669] text-white',
  };

  return (
    <button
      disabled={disabled || loading}
      className={`${base} ${sizes[size]} ${variants[variant]} ${className}`}
      {...rest}
    >
      {loading && <Loader2 className="w-4 h-4 animate-spin shrink-0" aria-hidden="true" />}
      {children}
    </button>
  );
};

/* ---------- Card Surface ---------- */
export const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = '' }) => (
  <div className={`bg-white border border-[#E6E2F0] rounded-xl ${className}`}>{children}</div>
);

/* ---------- Page Heading ---------- */
export const PageHeader: React.FC<{
  title: string;
  description: string;
  actions?: React.ReactNode;
}> = ({ title, description, actions }) => (
  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-[#E6E2F0]">
    <div className="min-w-0">
      <h1 className="text-2xl font-bold tracking-tight text-[#181426]">{title}</h1>
      <p className="mt-1 text-sm text-[#4A455A] max-w-2xl">{description}</p>
    </div>
    {actions && <div className="flex items-center gap-2.5 shrink-0 flex-wrap">{actions}</div>}
  </div>
);

/* ---------- Metric Card ---------- */
export const MetricCard: React.FC<{
  label: string;
  value: string;
  detail?: string;
  accent?: 'violet' | 'mint' | 'neutral';
}> = ({ label, value, detail, accent = 'neutral' }) => {
  const accentColor =
    accent === 'violet'
      ? 'text-[#6941C6]'
      : accent === 'mint'
        ? 'text-[#059669]'
        : 'text-[#181426]';
  return (
    <div className="bg-white border border-[#E6E2F0] rounded-xl p-5 flex flex-col justify-between min-w-0">
      <span className="text-xs font-medium text-[#6E6882] tracking-wide uppercase">{label}</span>
      <span className={`mt-2 text-2xl font-bold tracking-tight tabular-nums ${accentColor}`}>
        {value}
      </span>
      {detail && <span className="mt-1.5 text-xs text-[#6E6882] tabular-nums">{detail}</span>}
    </div>
  );
};

/* ---------- Status Text Indicator (No heavy pills!) ---------- */
export const StatusText: React.FC<{
  status: JobStatus | TaskStatus | WorkerStatus | string;
}> = ({ status }) => {
  const norm = status.toLowerCase();
  let color = 'text-[#4A455A]';
  let dot = 'bg-[#6E6882]';
  if (['completed', 'idle', 'ok', 'online', 'verified'].includes(norm)) {
    color = 'text-[#059669]';
    dot = 'bg-[#10B981]';
  } else if (['running', 'busy', 'assembling', 'render_complete'].includes(norm)) {
    color = 'text-[#6941C6]';
    dot = 'bg-[#6941C6]';
  } else if (['queued', 'pending', 'warning'].includes(norm)) {
    color = 'text-[#B45309]';
    dot = 'bg-[#D97706]';
  } else if (['failed', 'offline', 'error'].includes(norm)) {
    color = 'text-[#B91C1C]';
    dot = 'bg-[#DC2626]';
  }
  const label = norm.replace(/_/g, ' ');
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-semibold capitalize whitespace-nowrap ${color}`}>
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dot}`} aria-hidden="true" />
      {label}
    </span>
  );
};

/* ---------- Callout / Banner ---------- */
export const Banner: React.FC<{
  tone: 'info' | 'warning' | 'error' | 'success';
  title?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}> = ({ tone, title, children, action, className = '' }) => {
  const styles = {
    info: 'bg-[#F3EEFD] border-[#D9CDF6] text-[#3B2378]',
    warning: 'bg-[#FFFBEB] border-[#FDE68A] text-[#92400E]',
    error: 'bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]',
    success: 'bg-[#ECFDF5] border-[#A7F3D0] text-[#065F46]',
  };
  const Icon =
    tone === 'error'
      ? AlertCircle
      : tone === 'warning'
        ? AlertTriangle
        : tone === 'success'
          ? CheckCircle2
          : Info;

  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`border rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${styles[tone]} ${className}`}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <Icon className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        <div className="text-sm leading-relaxed min-w-0">
          {title && <div className="font-semibold mb-0.5">{title}</div>}
          <div>{children}</div>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
};

/* ---------- Empty State ---------- */
export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="bg-white border border-dashed border-[#D3CDE4] rounded-xl px-6 py-12 text-center flex flex-col items-center">
    <div className="w-11 h-11 rounded-xl bg-[#F3EEFD] text-[#6941C6] flex items-center justify-center mb-4">
      {icon}
    </div>
    <h3 className="text-sm font-semibold text-[#181426]">{title}</h3>
    <p className="mt-1.5 text-sm text-[#6E6882] max-w-md leading-relaxed">{description}</p>
    {action && <div className="mt-5">{action}</div>}
  </div>
);

/* ---------- Skeleton Loader ---------- */
export const TableSkeleton: React.FC<{ rows?: number }> = ({ rows = 5 }) => (
  <div className="space-y-3 p-5" aria-busy="true" aria-label="Loading data">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-9 bg-[#F3EEFD]/70 rounded-lg animate-pulse" />
    ))}
  </div>
);

/* ---------- Confirm Dialog ---------- */
export const ConfirmDialog: React.FC<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  tone?: 'danger' | 'primary';
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}> = ({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  tone = 'danger',
  loading = false,
  onConfirm,
  onCancel,
}) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div className="fixed inset-0 bg-[#181426]/40 backdrop-blur-[1px]" onClick={onCancel} aria-hidden="true" />
      <div className="relative z-10 w-full max-w-md bg-white border border-[#E6E2F0] rounded-xl p-6 shadow-lg">
        <h2 className="text-base font-bold text-[#181426]">{title}</h2>
        <p className="mt-2 text-sm text-[#4A455A] leading-relaxed">{description}</p>
        <div className="mt-6 flex items-center justify-end gap-2.5">
          <Button variant="secondary" onClick={onCancel} disabled={loading}>
            Cancel
          </Button>
          <Button variant={tone === 'danger' ? 'danger' : 'primary'} onClick={onConfirm} loading={loading}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
};

/* ---------- Refresh Button ---------- */
export const RefreshButton: React.FC<{
  onClick: () => void;
  loading?: boolean;
  label?: string;
}> = ({ onClick, loading = false, label = 'Refresh' }) => (
  <Button variant="secondary" size="sm" onClick={onClick} disabled={loading}>
    <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
    {label}
  </Button>
);

/* ---------- Progress Bar ---------- */
export const ProgressBar: React.FC<{
  percent: number | null;
  tone?: 'mint' | 'violet';
  label?: string;
}> = ({ percent, tone = 'mint', label }) => {
  const safe = percent === null ? 0 : Math.max(0, Math.min(100, percent));
  return (
    <div className="w-full">
      {label && (
        <div className="flex items-center justify-between text-xs mb-1.5">
          <span className="text-[#4A455A]">{label}</span>
          <span className="font-semibold text-[#181426] tabular-nums">
            {percent === null ? 'N/A' : `${safe.toFixed(1)}%`}
          </span>
        </div>
      )}
      <div className="h-2 w-full bg-[#ECE7F6] rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            tone === 'mint' ? 'bg-[#10B981]' : 'bg-[#6941C6]'
          }`}
          style={{ width: `${safe}%` }}
        />
      </div>
    </div>
  );
};

/* ---------- Input Field ---------- */
export const Field: React.FC<{
  label: string;
  htmlFor: string;
  error?: string;
  hint?: string;
  children: React.ReactNode;
}> = ({ label, htmlFor, error, hint, children }) => (
  <div className="space-y-1.5">
    <label htmlFor={htmlFor} className="block text-xs font-semibold text-[#181426]">
      {label}
    </label>
    {children}
    {error ? (
      <p className="text-xs text-[#B91C1C]" role="alert">
        {error}
      </p>
    ) : hint ? (
      <p className="text-xs text-[#6E6882]">{hint}</p>
    ) : null}
  </div>
);

export const inputClass =
  'w-full px-3 py-2 text-sm bg-white border border-[#D3CDE4] rounded-lg text-[#181426] placeholder:text-[#8E87A3] hover:border-[#6941C6]/50 focus:border-[#6941C6] transition-colors disabled:bg-[#F8F7FC] disabled:text-[#6E6882]';
