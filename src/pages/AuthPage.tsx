import React, { useState } from 'react';
import { ArrowLeft, Eye, EyeOff, Server } from 'lucide-react';
import { authApi } from '../services/api';
import { ApiError, getApiBaseUrl, setApiBaseUrl } from '../services/apiClient';
import type { AppRoute, HealthResponse, UserResponse } from '../types/api';
import {
  validateApiBaseUrl,
  validateLoginForm,
  validateRegistrationForm,
  type FieldErrors,
} from '../utils/validation';
import { BrandLogo } from '../components/BrandLogo';
import { Banner, Button, Field, inputClass } from '../components/ui';

interface AuthPageProps {
  mode: 'login' | 'register';
  apiHealth: HealthResponse | null;
  onModeChange: (mode: 'login' | 'register') => void;
  onAuthSuccess: (user: UserResponse) => void;
  onNavigate: (route: AppRoute) => void;
  onApiUrlChanged: (url: string) => void;
  sessionNotice?: string | null;
}

export const AuthPage: React.FC<AuthPageProps> = ({
  mode,
  apiHealth,
  onModeChange,
  onAuthSuccess,
  onNavigate,
  onApiUrlChanged,
  sessionNotice,
}) => {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [showApiConfig, setShowApiConfig] = useState(false);
  const [apiInput, setApiInput] = useState(getApiBaseUrl());
  const [apiInputErr, setApiInputErr] = useState<string | null>(null);

  const handleSaveApiUrl = () => {
    const err = validateApiBaseUrl(apiInput);
    setApiInputErr(err);
    if (err) return;
    setApiBaseUrl(apiInput);
    onApiUrlChanged(apiInput.trim().replace(/\/+$/, ''));
    setShowApiConfig(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    setSuccessMsg(null);

    if (mode === 'login') {
      const nextErrors = validateLoginForm({ email, password });
      setErrors(nextErrors);
      if (Object.keys(nextErrors).length > 0) return;

      setLoading(true);
      try {
        const res = await authApi.login({ email: email.trim().toLowerCase(), password });
        onAuthSuccess(res.user);
      } catch (err) {
        setSubmitError(err instanceof ApiError ? err.message : 'Unable to sign in.');
      } finally {
        setLoading(false);
      }
    } else {
      const nextErrors = validateRegistrationForm({ name, email, password, confirmPassword });
      setErrors(nextErrors);
      if (Object.keys(nextErrors).length > 0) return;

      setLoading(true);
      try {
        await authApi.register({
          name: name.trim(),
          email: email.trim().toLowerCase(),
          password,
        });
        setSuccessMsg('Account created successfully. Signing you in...');
        const loginRes = await authApi.login({ email: email.trim().toLowerCase(), password });
        onAuthSuccess(loginRes.user);
      } catch (err) {
        if (err instanceof ApiError) {
          setSubmitError(err.message);
        } else {
          setSubmitError('Unable to create account.');
        }
      } finally {
        setLoading(false);
      }
    }
  };

  return (
    <div className="min-h-screen bg-[#F8F7FC] flex flex-col">
      <header className="h-16 px-5 sm:px-8 flex items-center justify-between border-b border-[#E6E2F0] bg-white">
        <button
          type="button"
          onClick={() => onNavigate('landing')}
          className="cursor-pointer"
          aria-label="Back to landing page"
        >
          <BrandLogo />
        </button>
        <button
          type="button"
          onClick={() => onNavigate('landing')}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#4A455A] hover:text-[#6941C6] cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
          Back to overview
        </button>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-[440px] space-y-5">
          <div className="bg-white border border-[#E6E2F0] rounded-2xl p-7 shadow-xs">
            <div className="mb-6">
              <h1 className="text-xl font-bold tracking-tight text-[#181426]">
                {mode === 'login' ? 'Sign in to RenderGrid AI' : 'Create your account'}
              </h1>
              <p className="mt-1 text-sm text-[#6E6882]">
                {mode === 'login'
                  ? 'Authenticate against your FastAPI master server using JWT.'
                  : 'Register a new user account on the configured master server.'}
              </p>
            </div>

            {sessionNotice && (
              <Banner tone="warning" className="mb-4">
                {sessionNotice}
              </Banner>
            )}
            {submitError && (
              <Banner tone="error" className="mb-4">
                {submitError}
              </Banner>
            )}
            {successMsg && (
              <Banner tone="success" className="mb-4">
                {successMsg}
              </Banner>
            )}

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              {mode === 'register' && (
                <Field label="Full name" htmlFor="auth-name" error={errors.name}>
                  <input
                    id="auth-name"
                    type="text"
                    autoComplete="name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Alex Rivera"
                    className={inputClass}
                    required
                  />
                </Field>
              )}

              <Field label="Email address" htmlFor="auth-email" error={errors.email}>
                <input
                  id="auth-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@university.edu"
                  className={inputClass}
                  required
                />
              </Field>

              <Field
                label="Password"
                htmlFor="auth-password"
                error={errors.password}
                hint={
                  mode === 'register'
                    ? 'At least 8 characters with uppercase, lowercase, and a number.'
                    : undefined
                }
              >
                <div className="relative">
                  <input
                    id="auth-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    className={`${inputClass} pr-10`}
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[#6E6882] hover:text-[#181426] cursor-pointer"
                  >
                    {showPassword ? (
                      <EyeOff className="w-4 h-4" aria-hidden="true" />
                    ) : (
                      <Eye className="w-4 h-4" aria-hidden="true" />
                    )}
                  </button>
                </div>
              </Field>

              {mode === 'register' && (
                <Field label="Confirm password" htmlFor="auth-confirm" error={errors.confirmPassword}>
                  <input
                    id="auth-confirm"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your password"
                    className={inputClass}
                    required
                  />
                </Field>
              )}

              <Button type="submit" variant="primary" size="lg" loading={loading} className="w-full mt-2">
                {mode === 'login' ? 'Sign in' : 'Create account'}
              </Button>
            </form>

            <div className="mt-6 pt-5 border-t border-[#E6E2F0] text-center text-sm text-[#4A455A]">
              {mode === 'login' ? (
                <>
                  Need an account?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setErrors({});
                      setSubmitError(null);
                      onModeChange('register');
                    }}
                    className="font-semibold text-[#6941C6] hover:text-[#5331A3] cursor-pointer"
                  >
                    Register
                  </button>
                </>
              ) : (
                <>
                  Already have an account?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setErrors({});
                      setSubmitError(null);
                      onModeChange('login');
                    }}
                    className="font-semibold text-[#6941C6] hover:text-[#5331A3] cursor-pointer"
                  >
                    Sign in
                  </button>
                </>
              )}
            </div>
          </div>

          {/* Master Server Endpoint Config */}
          <div className="bg-white border border-[#E6E2F0] rounded-xl p-4 text-xs">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <Server className="w-3.5 h-3.5 text-[#6941C6] shrink-0" aria-hidden="true" />
                <span className="font-mono text-[#4A455A] truncate">{getApiBaseUrl()}</span>
              </div>
              <div className="flex items-center gap-3 shrink-0">
                <span className={apiHealth ? 'font-semibold text-[#059669]' : 'font-semibold text-[#B91C1C]'}>
                  {apiHealth ? 'Online' : 'Offline'}
                </span>
                <button
                  type="button"
                  onClick={() => setShowApiConfig((v) => !v)}
                  className="font-semibold text-[#6941C6] hover:underline cursor-pointer"
                >
                  {showApiConfig ? 'Close' : 'Change'}
                </button>
              </div>
            </div>

            {showApiConfig && (
              <div className="mt-3 pt-3 border-t border-[#E6E2F0] space-y-2">
                <Field label="FastAPI master URL" htmlFor="login-api-url" error={apiInputErr ?? undefined}>
                  <input
                    id="login-api-url"
                    type="url"
                    value={apiInput}
                    onChange={(e) => setApiInput(e.target.value)}
                    placeholder="http://127.0.0.1:8000"
                    className={inputClass}
                  />
                </Field>
                <div className="flex justify-end gap-2">
                  <Button variant="secondary" size="sm" onClick={() => setShowApiConfig(false)}>
                    Cancel
                  </Button>
                  <Button variant="primary" size="sm" onClick={handleSaveApiUrl}>
                    Save URL
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};
