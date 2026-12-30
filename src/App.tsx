import { useCallback, useEffect, useState } from 'react';
import { Layout } from './components/Layout';
import { AdminDashboardPage } from './pages/AdminDashboardPage';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { DatasetPage } from './pages/DatasetPage';
import { FaultTolerancePage } from './pages/FaultTolerancePage';
import { JobHistoryPage } from './pages/JobHistoryPage';
import { LandingPage } from './pages/LandingPage';
import { LiveRenderPage } from './pages/LiveRenderPage';
import { MLAnalyticsPage } from './pages/MLAnalyticsPage';
import { PerformanceComparisonPage } from './pages/PerformanceComparisonPage';
import { ProfileSettingsPage } from './pages/ProfileSettingsPage';
import { ProjectUploadPage } from './pages/ProjectUploadPage';
import { RenderConfigPage } from './pages/RenderConfigPage';
import { SchedulerECTPage } from './pages/SchedulerECTPage';
import { VideoResultsPage } from './pages/VideoResultsPage';
import { WorkersPage } from './pages/WorkersPage';
import { authApi, healthApi } from './services/api';
import {
  ApiError,
  getApiBaseUrl,
  getAuthToken,
  setUnauthorizedHandler,
} from './services/apiClient';
import type { AppRoute, HealthResponse, UserResponse } from './types/api';

const PUBLIC_ROUTES: Set<AppRoute> = new Set(['landing', 'login', 'register']);

export default function App() {
  const [route, setRoute] = useState<AppRoute>('landing');
  const [user, setUser] = useState<UserResponse | null>(null);
  const [authChecking, setAuthChecking] = useState<boolean>(Boolean(getAuthToken()));
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  const [apiBaseUrl, setApiBaseUrlState] = useState<string>(getApiBaseUrl());
  const [apiHealth, setApiHealth] = useState<HealthResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);

  const checkHealth = useCallback(async () => {
    try {
      const h = await healthApi.check();
      setApiHealth(h);
      setApiError(null);
    } catch (err) {
      setApiHealth(null);
      setApiError(err instanceof ApiError ? err.message : 'Unable to reach FastAPI master.');
    }
  }, []);

  const handleLogout = useCallback((notice?: string) => {
    authApi.logout();
    setUser(null);
    setSessionNotice(notice ?? null);
    setRoute(notice ? 'login' : 'landing');
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      handleLogout('Your session expired. Please sign in again.');
    });
    return () => setUnauthorizedHandler(null);
  }, [handleLogout]);

  useEffect(() => {
    checkHealth();
  }, [checkHealth, apiBaseUrl]);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    let cancelled = false;
    authApi
      .me()
      .then((me) => {
        if (!cancelled) {
          setUser(me);
          setRoute((prev) => (PUBLIC_ROUTES.has(prev) ? 'dashboard' : prev));
        }
      })
      .catch(() => {
        if (!cancelled) {
          authApi.logout();
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) setAuthChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const navigate = useCallback(
    (next: AppRoute) => {
      if (!PUBLIC_ROUTES.has(next) && !user) {
        setSessionNotice('Sign in to access your RenderGrid AI workspace.');
        setRoute('login');
        return;
      }
      setRoute(next);
      window.scrollTo({ top: 0, behavior: 'auto' });
    },
    [user],
  );

  const handleAuthSuccess = (authedUser: UserResponse) => {
    setUser(authedUser);
    setSessionNotice(null);
    setRoute('dashboard');
    checkHealth();
  };

  if (authChecking) {
    return (
      <div className="min-h-screen bg-[#F8F7FC] flex items-center justify-center">
        <div className="text-sm font-medium text-[#4A455A]">Verifying session...</div>
      </div>
    );
  }

  if (!user) {
    if (route === 'login' || route === 'register') {
      return (
        <AuthPage
          mode={route}
          apiHealth={apiHealth}
          sessionNotice={sessionNotice}
          onModeChange={(m) => setRoute(m)}
          onAuthSuccess={handleAuthSuccess}
          onNavigate={navigate}
          onApiUrlChanged={(url) => {
            setApiBaseUrlState(url);
            checkHealth();
          }}
        />
      );
    }
    return <LandingPage onNavigate={navigate} apiHealth={apiHealth} apiBaseUrl={apiBaseUrl} />;
  }

  return (
    <Layout
      route={route}
      user={user}
      apiHealth={apiHealth}
      apiError={apiError}
      apiBaseUrl={apiBaseUrl}
      onNavigate={navigate}
      onLogout={() => handleLogout()}
      onRetryHealth={checkHealth}
    >
      {route === 'dashboard' && (
        <DashboardPage onNavigate={navigate} onSelectJob={setSelectedJobId} />
      )}
      {route === 'upload' && (
        <ProjectUploadPage onNavigate={navigate} onSelectProject={setSelectedProjectId} />
      )}
      {route === 'configure' && (
        <RenderConfigPage
          initialProjectId={selectedProjectId}
          onNavigate={navigate}
          onJobCreated={setSelectedJobId}
        />
      )}
      {route === 'live' && (
        <LiveRenderPage
          selectedJobId={selectedJobId}
          onSelectJob={setSelectedJobId}
          onNavigate={navigate}
        />
      )}
      {route === 'workers' && <WorkersPage />}
      {route === 'history' && (
        <JobHistoryPage onSelectJob={setSelectedJobId} onNavigate={navigate} />
      )}
      {route === 'ml-analytics' && <MLAnalyticsPage />}
      {route === 'scheduler-ect' && <SchedulerECTPage />}
      {route === 'comparison' && <PerformanceComparisonPage />}
      {route === 'dataset' && <DatasetPage />}
      {route === 'fault-tolerance' && <FaultTolerancePage />}
      {route === 'results' && (
        <VideoResultsPage selectedJobId={selectedJobId} onSelectJob={setSelectedJobId} />
      )}
      {route === 'admin' && <AdminDashboardPage user={user} />}
      {route === 'settings' && (
        <ProfileSettingsPage
          user={user}
          apiHealth={apiHealth}
          onUserUpdated={(updated) => setUser(updated)}
          onApiUrlChanged={(url) => {
            setApiBaseUrlState(url);
            checkHealth();
          }}
          onLogout={() => handleLogout()}
        />
      )}
    </Layout>
  );
}
