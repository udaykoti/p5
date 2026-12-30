import React, { useState } from 'react';
import { KeyRound, LogOut, Server } from 'lucide-react';
import { authApi } from '../services/api';
import { ApiError, getApiBaseUrl, setApiBaseUrl } from '../services/apiClient';
import type { HealthResponse, UserResponse } from '../types/api';
import { formatTimestamp, validateApiBaseUrl, validatePasswordStrength } from '../utils/validation';
import {
  Banner,
  Button,
  Card,
  Field,
  PageHeader,
  inputClass,
} from '../components/ui';

interface ProfileSettingsPageProps {
  user: UserResponse;
  apiHealth: HealthResponse | null;
  onApiUrlChanged: (url: string) => void;
  onUserUpdated: (user: UserResponse) => void;
  onLogout: () => void;
}

export const ProfileSettingsPage: React.FC<ProfileSettingsPageProps> = ({
  user,
  apiHealth,
  onApiUrlChanged,
  onUserUpdated,
  onLogout,
}) => {
  const [urlInput, setUrlInput] = useState(getApiBaseUrl());
  const [urlError, setUrlError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const [displayName, setDisplayName] = useState(user.name);
  const [profileMsg, setProfileMsg] = useState<string | null>(null);
  const [profileErr, setProfileErr] = useState<string | null>(null);
  const [savingName, setSavingName] = useState(false);

  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwErr, setPwErr] = useState<string | null>(null);
  const [savingPw, setSavingPw] = useState(false);

  const handleSaveUrl = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    const err = validateApiBaseUrl(urlInput);
    setUrlError(err);
    if (err) return;
    const cleaned = urlInput.trim().replace(/\/+$/, '');
    setApiBaseUrl(cleaned);
    onApiUrlChanged(cleaned);
    setSavedMsg('Master API URL saved locally and health check refreshed.');
  };

  const handleSaveName = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileMsg(null);
    setProfileErr(null);
    if (displayName.trim().length < 2) {
      setProfileErr('Display name must be at least 2 characters.');
      return;
    }
    setSavingName(true);
    try {
      const updated = await authApi.updateMe(displayName.trim());
      onUserUpdated(updated);
      setProfileMsg('Display name updated.');
    } catch (err) {
      setProfileErr(err instanceof ApiError ? err.message : 'Unable to update display name.');
    } finally {
      setSavingName(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    setPwErr(null);
    const strengthErr = validatePasswordStrength(newPw);
    if (strengthErr) {
      setPwErr(strengthErr);
      return;
    }
    if (newPw !== confirmPw) {
      setPwErr('New passwords do not match.');
      return;
    }
    setSavingPw(true);
    try {
      await authApi.changePassword(currentPw, newPw);
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      setPwMsg('Password updated successfully.');
    } catch (err) {
      setPwErr(err instanceof ApiError ? err.message : 'Unable to update password.');
    } finally {
      setSavingPw(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Profile & Settings"
        description="Manage your account details, password, FastAPI master connection URL, and active session."
      />

      <div className="grid lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-6 p-6 space-y-5">
          <h2 className="text-sm font-semibold text-[#181426]">Authenticated Account</h2>
          <dl className="divide-y divide-[#E6E2F0] text-sm">
            <div className="py-2 flex justify-between gap-3">
              <dt className="text-[#6E6882]">Email</dt>
              <dd className="font-mono text-xs text-[#181426]">{user.email}</dd>
            </div>
            <div className="py-2 flex justify-between gap-3">
              <dt className="text-[#6E6882]">Role</dt>
              <dd className="font-semibold capitalize text-[#6941C6]">{user.role}</dd>
            </div>
            <div className="py-2 flex justify-between gap-3">
              <dt className="text-[#6E6882]">User ID</dt>
              <dd className="font-mono text-xs text-[#181426]">#{user.user_id}</dd>
            </div>
            <div className="py-2 flex justify-between gap-3">
              <dt className="text-[#6E6882]">Created</dt>
              <dd className="text-xs text-[#4A455A] tabular-nums">{formatTimestamp(user.created_at)}</dd>
            </div>
          </dl>

          {profileErr && <Banner tone="error">{profileErr}</Banner>}
          {profileMsg && <Banner tone="success">{profileMsg}</Banner>}

          <form onSubmit={handleSaveName} className="space-y-3 pt-2 border-t border-[#E6E2F0]">
            <Field label="Display name" htmlFor="prof-name">
              <input
                id="prof-name"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className={inputClass}
              />
            </Field>
            <Button type="submit" variant="secondary" size="sm" loading={savingName}>
              Save name
            </Button>
          </form>

          <div className="pt-3 border-t border-[#E6E2F0]">
            <Button variant="danger" size="sm" onClick={onLogout}>
              <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
              Sign out of session
            </Button>
          </div>
        </Card>

        <div className="lg:col-span-6 space-y-6">
          <Card className="p-6 space-y-4">
            <div className="flex items-center gap-2">
              <Server className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-[#181426]">Master API Connection</h2>
            </div>
            {savedMsg && <Banner tone="success">{savedMsg}</Banner>}
            <form onSubmit={handleSaveUrl} noValidate className="space-y-3">
              <Field
                label="FastAPI Base URL"
                htmlFor="settings-api-url"
                error={urlError ?? undefined}
                hint="Stored locally. Must be allowed in the master's CORS_ORIGINS."
              >
                <input
                  id="settings-api-url"
                  type="url"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  className={inputClass}
                />
              </Field>
              <Button type="submit" variant="primary" size="sm">
                Save & test connection
              </Button>
            </form>
            <div className="pt-3 border-t border-[#E6E2F0] space-y-1.5 text-xs text-[#4A455A]">
              <div className="flex justify-between">
                <span className="text-[#6E6882]">Master status</span>
                <span className={apiHealth ? 'font-semibold text-[#059669]' : 'font-semibold text-[#B91C1C]'}>
                  {apiHealth ? `Online (Phase ${apiHealth.phase})` : 'Offline / Unreachable'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6E6882]">Frontend stack</span>
                <span className="font-mono">React 19 · TypeScript · Vite 8</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6E6882]">Architecture</span>
                <span>Single-master LAN (no HA failover)</span>
              </div>
            </div>
          </Card>

          <Card className="p-6 space-y-4">
            <div className="flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-[#6941C6]" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-[#181426]">Change Password</h2>
            </div>
            {pwErr && <Banner tone="error">{pwErr}</Banner>}
            {pwMsg && <Banner tone="success">{pwMsg}</Banner>}
            <form onSubmit={handleChangePassword} className="space-y-3">
              <Field label="Current password" htmlFor="pw-current">
                <input
                  id="pw-current"
                  type="password"
                  value={currentPw}
                  onChange={(e) => setCurrentPw(e.target.value)}
                  className={inputClass}
                  required
                />
              </Field>
              <Field label="New password" htmlFor="pw-new">
                <input
                  id="pw-new"
                  type="password"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  className={inputClass}
                  required
                />
              </Field>
              <Field label="Confirm new password" htmlFor="pw-confirm">
                <input
                  id="pw-confirm"
                  type="password"
                  value={confirmPw}
                  onChange={(e) => setConfirmPw(e.target.value)}
                  className={inputClass}
                  required
                />
              </Field>
              <Button type="submit" variant="primary" size="sm" loading={savingPw}>
                Update password
              </Button>
            </form>
          </Card>
        </div>
      </div>
    </div>
  );
};
