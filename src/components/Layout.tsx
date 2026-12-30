import React, { useState } from 'react';
import {
  Activity,
  BarChart3,
  Cpu,
  Database,
  Film,
  FolderUp,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Scale,
  Server,
  Settings,
  ShieldCheck,
  Sliders,
  Sparkles,
  WifiOff,
  X,
} from 'lucide-react';
import type { AppRoute, HealthResponse, UserResponse } from '../types/api';
import { BrandLogo } from './BrandLogo';

interface NavGroup {
  heading: string;
  items: { id: AppRoute; label: string; icon: typeof LayoutDashboard; adminOnly?: boolean }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    heading: 'Workspace',
    items: [
      { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { id: 'upload', label: 'Project Upload', icon: FolderUp },
      { id: 'configure', label: 'Configure Render', icon: Sliders },
      { id: 'live', label: 'Live Rendering', icon: Activity },
      { id: 'history', label: 'Job History', icon: History },
      { id: 'results', label: 'Video Results', icon: Film },
    ],
  },
  {
    heading: 'Cluster & ML',
    items: [
      { id: 'workers', label: 'Workers', icon: Server },
      { id: 'ml-analytics', label: 'ML Analytics', icon: Sparkles },
      { id: 'scheduler-ect', label: 'Scheduler ECT', icon: Cpu },
      { id: 'comparison', label: 'Comparison', icon: Scale },
      { id: 'dataset', label: 'Dataset', icon: Database },
      { id: 'fault-tolerance', label: 'Fault Recovery', icon: BarChart3 },
    ],
  },
  {
    heading: 'System',
    items: [
      { id: 'admin', label: 'Admin Console', icon: ShieldCheck, adminOnly: true },
      { id: 'settings', label: 'Settings', icon: Settings },
    ],
  },
];

const ROUTE_TITLES: Record<AppRoute, string> = {
  landing: 'Overview',
  login: 'Sign In',
  register: 'Create Account',
  dashboard: 'Dashboard',
  upload: 'Project Upload',
  configure: 'Configure Render',
  live: 'Live Rendering',
  workers: 'Worker Monitoring',
  history: 'Job History',
  'ml-analytics': 'ML Analytics',
  'scheduler-ect': 'Scheduler ECT',
  comparison: 'Performance Comparison',
  dataset: 'Dataset Management',
  'fault-tolerance': 'Fault Tolerance & Recovery',
  results: 'Video Results & Download',
  admin: 'Administrator Console',
  settings: 'Profile & Settings',
};

interface LayoutProps {
  route: AppRoute;
  user: UserResponse;
  apiHealth: HealthResponse | null;
  apiError: string | null;
  apiBaseUrl: string;
  onNavigate: (route: AppRoute) => void;
  onLogout: () => void;
  onRetryHealth: () => void;
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({
  route,
  user,
  apiHealth,
  apiError,
  apiBaseUrl,
  onNavigate,
  onLogout,
  onRetryHealth,
  children,
}) => {
  const [drawerOpen, setDrawerOpen] = useState(false);

  const handleNav = (id: AppRoute) => {
    onNavigate(id);
    setDrawerOpen(false);
  };

  const sidebar = (
    <div className="flex flex-col h-full bg-white">
      <div className="h-14 px-5 flex items-center justify-between border-b border-[#E6E2F0] shrink-0">
        <button
          type="button"
          onClick={() => handleNav('dashboard')}
          className="cursor-pointer rounded-md"
          aria-label="Go to Dashboard"
        >
          <BrandLogo />
        </button>
        <button
          type="button"
          onClick={() => setDrawerOpen(false)}
          className="lg:hidden p-1.5 text-[#6E6882] hover:text-[#181426] rounded-md cursor-pointer"
          aria-label="Close navigation"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto rg-scroll px-3 py-4 space-y-5" aria-label="Main navigation">
        {NAV_GROUPS.map((group) => {
          const visibleItems = group.items.filter((item) => !item.adminOnly || user.role === 'admin');
          if (!visibleItems.length) return null;
          return (
            <div key={group.heading}>
              <div className="px-3 mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6E6882]">
                {group.heading}
              </div>
              <ul className="space-y-0.5">
                {visibleItems.map((item) => {
                  const Icon = item.icon;
                  const active = route === item.id;
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        onClick={() => handleNav(item.id)}
                        aria-current={active ? 'page' : undefined}
                        className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                          active
                            ? 'bg-[#F3EEFD] text-[#6941C6]'
                            : 'text-[#4A455A] hover:bg-[#F8F7FC] hover:text-[#181426]'
                        }`}
                      >
                        <Icon
                          className={`w-4 h-4 shrink-0 ${active ? 'text-[#6941C6]' : 'text-[#6E6882]'}`}
                          aria-hidden="true"
                        />
                        <span className="truncate">{item.label}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </nav>

      <div className="p-3.5 border-t border-[#E6E2F0] space-y-2.5 shrink-0">
        <div className="px-2">
          <div className="text-xs font-semibold text-[#181426] truncate">{user.name}</div>
          <div className="text-[11px] text-[#6E6882] truncate">
            {user.email} · {user.role}
          </div>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-[#4A455A] hover:bg-[#FEF2F2] hover:text-[#B91C1C] transition-colors cursor-pointer whitespace-nowrap"
        >
          <LogOut className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F8F7FC] text-[#181426]">
      <aside className="hidden lg:block w-[248px] shrink-0 border-r border-[#E6E2F0] sticky top-0 h-screen">
        {sidebar}
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-[#181426]/40"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-[264px] max-w-[85vw] h-full border-r border-[#E6E2F0]">
            {sidebar}
          </aside>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-14 bg-white border-b border-[#E6E2F0] px-4 sm:px-7 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 -ml-2 text-[#4A455A] hover:text-[#181426] rounded-md cursor-pointer"
            >
              <Menu className="w-5 h-5" aria-hidden="true" />
            </button>
            <div className="flex items-center gap-2 text-sm min-w-0 truncate">
              <span className="text-[#6E6882] hidden sm:inline whitespace-nowrap">RenderGrid AI</span>
              <span className="text-[#D3CDE4] hidden sm:inline" aria-hidden="true">/</span>
              <span className="font-semibold text-[#181426] truncate">{ROUTE_TITLES[route]}</span>
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <button
              type="button"
              onClick={() => handleNav('settings')}
              title={`Master API: ${apiBaseUrl}`}
              className={`hidden sm:inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap cursor-pointer ${
                apiHealth ? 'text-[#059669]' : 'text-[#B91C1C]'
              }`}
            >
              {apiHealth ? (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-[#10B981]" aria-hidden="true" />
                  Master Online
                </>
              ) : (
                <>
                  <WifiOff className="w-3.5 h-3.5" aria-hidden="true" />
                  Master Offline
                </>
              )}
            </button>
            <button
              type="button"
              onClick={() => handleNav('upload')}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white bg-[#6941C6] hover:bg-[#5331A3] rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              New Upload
            </button>
          </div>
        </header>

        {apiError && (
          <div className="bg-[#FFFBEB] border-b border-[#FDE68A] px-4 sm:px-7 py-2 flex items-center justify-between gap-3 text-xs text-[#92400E]">
            <span className="truncate">
              Backend connection unavailable ({apiBaseUrl}): {apiError}
            </span>
            <button
              type="button"
              onClick={onRetryHealth}
              className="font-semibold underline hover:text-[#78350F] whitespace-nowrap shrink-0 cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        <main className="flex-1 w-full max-w-[1220px] mx-auto px-4 sm:px-7 py-7 min-w-0">
          {children}
        </main>
      </div>
    </div>
  );
};
