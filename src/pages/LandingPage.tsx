import React from 'react';
import {
  ArrowRight,
  Cpu,
  Film,
  Layers,
  Network,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import heroRenderImg from '../assets/images/hero_distributed_render_1798642376066.jpg';
import mlSchedulerImg from '../assets/images/ml_scheduler_visual_1798642378723.jpg';
import type { AppRoute, HealthResponse } from '../types/api';
import { BrandLogo } from '../components/BrandLogo';
import { Button } from '../components/ui';

interface LandingPageProps {
  onNavigate: (route: AppRoute) => void;
  apiHealth: HealthResponse | null;
  apiBaseUrl: string;
}

const CAPABILITIES = [
  {
    index: '01',
    title: 'LAN Master–Worker Coordination',
    detail:
      'One FastAPI master manages Redis task queues, atomic frame claiming, SHA-256 project transfer, and SQLite metadata. Workers communicate exclusively over HTTP REST.',
    icon: Network,
  },
  {
    index: '02',
    title: 'ML-Assisted ECT Scheduling',
    detail:
      'Predicts per-frame render time from scene features and hardware specs to minimize Expected Completion Time (ECT = Q + T̂ + D) alongside static, round-robin, and resource-aware baselines.',
    icon: Sparkles,
  },
  {
    index: '03',
    title: 'Fault Tolerance & Recovery',
    detail:
      'Heartbeat timeout detection marks offline workers, closes stale attempts, requeues unfinished frames without duplicating Redis entries, and tracks recovery latency.',
    icon: ShieldAlert,
  },
  {
    index: '04',
    title: 'Frame Validation & MP4 Assembly',
    detail:
      'Pillow checks every rendered PNG for missing, corrupt, zero-byte, and duplicate frames before FFmpeg encodes H.264 MP4 output verified with ffprobe and owner-only downloads.',
    icon: Film,
  },
];

const WORKFLOW_STEPS = [
  { step: '1', label: 'Upload Scene', text: 'Submit a .blend file and optional assets ZIP with size and extension checks.' },
  { step: '2', label: 'Analyze & Configure', text: 'Extract Blender scene metadata, set frame range, engine, samples, and scheduler.' },
  { step: '3', label: 'Distribute Frames', text: 'Idle LAN workers claim frames atomically and report telemetry via heartbeats.' },
  { step: '4', label: 'Validate & Download', text: 'Audit every frame, re-queue bad outputs, assemble verified MP4, and download securely.' },
];

const TECH_STACK = [
  { group: 'Control Plane', items: 'FastAPI · SQLAlchemy 2.x · SQLite · Alembic · Redis' },
  { group: 'Rendering & Media', items: 'Blender CLI (headless) · Pillow · FFmpeg · ffprobe' },
  { group: 'Machine Learning', items: 'Scikit-learn · Pandas · NumPy · joblib · Matplotlib' },
  { group: 'Worker & Telemetry', items: 'Python 3.11 · HTTP REST · psutil · optional NVML' },
  { group: 'Web Interface', items: 'React 19 · TypeScript · Vite · Tailwind CSS · Recharts' },
];

export const LandingPage: React.FC<LandingPageProps> = ({ onNavigate, apiHealth, apiBaseUrl }) => {
  return (
    <div className="min-h-screen bg-[#F8F7FC] text-[#181426] flex flex-col">
      {/* Top Navigation */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur-sm border-b border-[#E6E2F0]">
        <div className="max-w-[1200px] mx-auto px-5 sm:px-8 h-16 flex items-center justify-between gap-4">
          <BrandLogo />
          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-[#4A455A]">
            <a href="#architecture" className="hover:text-[#6941C6] transition-colors whitespace-nowrap">
              Architecture
            </a>
            <a href="#how-it-works" className="hover:text-[#6941C6] transition-colors whitespace-nowrap">
              How it works
            </a>
            <a href="#stack" className="hover:text-[#6941C6] transition-colors whitespace-nowrap">
              Tech stack
            </a>
            <a href="#about" className="hover:text-[#6941C6] transition-colors whitespace-nowrap">
              Project
            </a>
          </nav>
          <div className="flex items-center gap-2.5 shrink-0">
            <Button variant="ghost" size="sm" onClick={() => onNavigate('login')}>
              Sign in
            </Button>
            <Button variant="primary" size="sm" onClick={() => onNavigate('register')}>
              Get started
            </Button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero Section */}
        <section className="max-w-[1200px] mx-auto px-5 sm:px-8 pt-14 pb-16 lg:pt-20 lg:pb-24">
          <div className="grid lg:grid-cols-12 gap-10 lg:gap-12 items-center">
            <div className="lg:col-span-6 space-y-6">
              <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#6941C6] tracking-wide uppercase">
                <span className="w-2 h-2 rounded-full bg-[#10B981]" aria-hidden="true" />
                Distributed Blender Rendering System
              </div>
              <h1 className="text-[clamp(2.25rem,4vw,3.5rem)] leading-[1.08] font-bold tracking-tight text-[#181426]">
                Turn idle LAN computers into an ML-scheduled render cluster.
              </h1>
              <p className="text-base sm:text-lg text-[#4A455A] leading-relaxed max-w-xl">
                RenderGrid AI distributes headless Blender frames across local machines with atomic
                task claiming, fault-tolerant recovery, and Random Forest render-time prediction
                grounded in real measured telemetry.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Button variant="primary" size="lg" onClick={() => onNavigate('register')}>
                  Create account
                  <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </Button>
                <Button variant="secondary" size="lg" onClick={() => onNavigate('login')}>
                  Sign in to workspace
                </Button>
              </div>
              <div className="pt-2 text-xs text-[#6E6882] flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>
                  Master API:{' '}
                  <span className={apiHealth ? 'font-semibold text-[#059669]' : 'font-semibold text-[#6E6882]'}>
                    {apiHealth ? `Online (Phase ${apiHealth.phase})` : 'Not connected'}
                  </span>
                </span>
                <span aria-hidden="true">·</span>
                <span className="font-mono">{apiBaseUrl}</span>
              </div>
            </div>

            <div className="lg:col-span-6">
              <div className="bg-white border border-[#E6E2F0] rounded-2xl overflow-hidden shadow-sm">
                <img
                  src={heroRenderImg}
                  alt="Isometric illustration of RenderGrid AI distributed rendering nodes connected to a central master cube"
                  className="w-full h-auto object-cover aspect-[16/9] block"
                />
              </div>
            </div>
          </div>
        </section>

        {/* Capabilities / Architecture */}
        <section id="architecture" className="bg-white border-y border-[#E6E2F0] py-16 lg:py-20">
          <div className="max-w-[1200px] mx-auto px-5 sm:px-8">
            <div className="max-w-2xl mb-12">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#6941C6]">
                System Architecture
              </p>
              <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#181426]">
                Built for transparent, reproducible rendering experiments.
              </h2>
              <p className="mt-3 text-sm sm:text-base text-[#4A455A] leading-relaxed">
                Every scheduling decision, worker heartbeat, and frame validation check is backed
                by the FastAPI control plane and SQLite source of truth—no simulated metrics or
                hidden worker access.
              </p>
            </div>

            <div className="grid md:grid-cols-2 gap-6">
              {CAPABILITIES.map((cap) => {
                const Icon = cap.icon;
                return (
                  <div
                    key={cap.index}
                    className="p-6 rounded-xl border border-[#E6E2F0] bg-[#F8F7FC]/60 flex flex-col gap-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-mono font-semibold text-[#6941C6]">{cap.index}</span>
                      <Icon className="w-5 h-5 text-[#6941C6]" aria-hidden="true" />
                    </div>
                    <h3 className="text-lg font-semibold text-[#181426]">{cap.title}</h3>
                    <p className="text-sm text-[#4A455A] leading-relaxed">{cap.detail}</p>
                  </div>
                );
              })}
            </div>

            {/* ML Scheduling Showcase */}
            <div className="mt-12 grid lg:grid-cols-12 gap-8 items-center rounded-2xl border border-[#E6E2F0] bg-white p-6 lg:p-8">
              <div className="lg:col-span-6 space-y-4">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#059669] uppercase tracking-wider">
                  <Cpu className="w-3.5 h-3.5" aria-hidden="true" />
                  Scheduling Objective
                </span>
                <h3 className="text-2xl font-bold tracking-tight text-[#181426]">
                  Compare four schedulers on identical hardware.
                </h3>
                <p className="text-sm text-[#4A455A] leading-relaxed">
                  RenderGrid AI implements a single scheduler interface supporting{' '}
                  <strong className="text-[#181426]">Static</strong>,{' '}
                  <strong className="text-[#181426]">Round Robin</strong>,{' '}
                  <strong className="text-[#181426]">Resource-Aware</strong>, and{' '}
                  <strong className="text-[#181426]">ML-Assisted ECT</strong>. Benchmark claims are
                  only displayed from measured backend runs and uploaded artifacts.
                </p>
                <div className="p-4 rounded-xl bg-[#F8F7FC] border border-[#E6E2F0] font-mono text-sm text-[#181426]">
                  ECT(i, j) = Q<sub>j</sub> + T̂(i, j) + D<sub>i,j</sub>
                </div>
                <p className="text-xs text-[#6E6882]">
                  Q<sub>j</sub>: queue backlog · T̂(i, j): predicted frame render time · D
                  <sub>i,j</sub>: running-average transfer overhead.
                </p>
              </div>
              <div className="lg:col-span-6">
                <div className="rounded-xl overflow-hidden border border-[#E6E2F0]">
                  <img
                    src={mlSchedulerImg}
                    alt="Abstract visualization of ML scheduling planes in Deep Violet and Mint Green"
                    className="w-full h-auto object-cover aspect-[16/9] block"
                  />
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="max-w-[1200px] mx-auto px-5 sm:px-8 py-16 lg:py-20">
          <div className="max-w-xl mb-10">
            <p className="text-xs font-semibold uppercase tracking-wider text-[#6941C6]">Workflow</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#181426]">
              From .blend file to verified MP4.
            </h2>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {WORKFLOW_STEPS.map((item) => (
              <div key={item.step} className="bg-white border border-[#E6E2F0] rounded-xl p-5">
                <span className="w-8 h-8 rounded-lg bg-[#F3EEFD] text-[#6941C6] font-mono text-sm font-bold flex items-center justify-center">
                  {item.step}
                </span>
                <h3 className="mt-4 text-sm font-semibold text-[#181426]">{item.label}</h3>
                <p className="mt-1.5 text-sm text-[#4A455A] leading-relaxed">{item.text}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Technology Stack & Project Info */}
        <section id="stack" className="bg-white border-t border-[#E6E2F0] py-16 lg:py-20">
          <div className="max-w-[1200px] mx-auto px-5 sm:px-8 grid lg:grid-cols-12 gap-10">
            <div className="lg:col-span-7">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#6941C6]">
                Technology Stack
              </p>
              <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#181426] mb-6">
                Open-source, LAN-first tooling.
              </h2>
              <div className="divide-y divide-[#E6E2F0] border-y border-[#E6E2F0]">
                {TECH_STACK.map((row) => (
                  <div
                    key={row.group}
                    className="py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-sm"
                  >
                    <span className="font-semibold text-[#181426]">{row.group}</span>
                    <span className="text-[#4A455A] font-mono text-xs sm:text-right">{row.items}</span>
                  </div>
                ))}
              </div>
            </div>

            <div id="about" className="lg:col-span-5 flex flex-col justify-between bg-[#F8F7FC] border border-[#E6E2F0] rounded-2xl p-6">
              <div className="space-y-3">
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#6941C6]">
                  <Layers className="w-4 h-4" aria-hidden="true" />
                  B.Tech Final-Year Capstone
                </div>
                <h3 className="text-xl font-bold text-[#181426]">Honest scope & architecture</h3>
                <p className="text-sm text-[#4A455A] leading-relaxed">
                  RenderGrid AI uses a single FastAPI master with SQLite and Redis. On master
                  restart, Redis queues are rebuilt from SQLite, though active-active master high
                  availability is intentionally outside project scope.
                </p>
                <p className="text-sm text-[#4A455A] leading-relaxed">
                  Zero performance gains, speedups, or ML accuracy figures are pre-filled—connect
                  your running master API to inspect real measurements.
                </p>
              </div>
              <div className="mt-6 pt-5 border-t border-[#E6E2F0] flex items-center justify-between gap-3">
                <span className="text-xs text-[#6E6882]">Phases 1–9 · Distributed Blender</span>
                <Button variant="primary" size="sm" onClick={() => onNavigate('login')}>
                  Open console
                </Button>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="bg-white border-t border-[#E6E2F0]">
        <div className="max-w-[1200px] mx-auto px-5 sm:px-8 py-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-[#6E6882]">
          <BrandLogo />
          <div className="flex items-center gap-5">
            <a href="#architecture" className="hover:text-[#6941C6]">Architecture</a>
            <a href="#how-it-works" className="hover:text-[#6941C6]">Workflow</a>
            <button type="button" onClick={() => onNavigate('login')} className="hover:text-[#6941C6] cursor-pointer">
              Sign in
            </button>
            <button type="button" onClick={() => onNavigate('register')} className="hover:text-[#6941C6] cursor-pointer">
              Register
            </button>
          </div>
          <span>RenderGrid AI · Single-master LAN architecture</span>
        </div>
      </footer>
    </div>
  );
};
