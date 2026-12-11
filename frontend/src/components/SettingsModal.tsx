import React, { useEffect, useState } from 'react';
import type { PipelinePreferences, UserProfile, VideoItem } from '../types';
import {
  usersApi,
  type BackendAdminUser,
  type BackendHardwareInfo,
  type BackendSystemInfo,
  type EffortLevel,
} from '../services/api';
import { authService } from '../services/auth';
import settingsSvg from '../assets/figma/settings.svg';
import logoutIconSvg from '../assets/figma/logout-icon.svg';
import settingsChevronSvg from '../assets/figma/settings-chevron.svg';
import settingsCheckSvg from '../assets/figma/settings-check.svg';
import selectChevronSvg from '../assets/figma/select-chevron.svg';

export interface SettingsModalProps {
  isOpen: boolean;
  user: UserProfile | null;
  videos: VideoItem[];
  preferences: PipelinePreferences;
  /** Hardware effort levels offered by the server (null while loading / unavailable). */
  hardware?: BackendHardwareInfo | null;
  /** Effort level used for new uploads. */
  effort?: EffortLevel | null;
  /** Server pipeline engines, limits and storage (null while loading / unavailable). */
  systemInfo?: BackendSystemInfo | null;
  onSavePreferences: (prefs: PipelinePreferences, effort: EffortLevel | null) => void;
  onLogout: () => void;
  onAccountDeleted: () => void;
  onGoToLogin: () => void;
  onClose: () => void;
}

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 MB';
  const gb = bytes / (1024 * 1024 * 1024);
  if (gb >= 1) return `${gb.toFixed(gb >= 10 ? 0 : 1)} GB`;
  const mb = bytes / (1024 * 1024);
  return `${Math.max(1, Math.round(mb))} MB`;
}

const MAX_RESULTS_OPTIONS: PipelinePreferences['maxResults'][] = [5, 10, 20];

export const SettingsModal: React.FC<SettingsModalProps> = ({
  isOpen,
  user,
  videos,
  preferences,
  hardware,
  effort,
  systemInfo,
  onSavePreferences,
  onLogout,
  onAccountDeleted,
  onGoToLogin,
  onClose,
}) => {
  const [draft, setDraft] = useState<PipelinePreferences>(preferences);
  const [draftEffort, setDraftEffort] = useState<EffortLevel | null>(effort ?? null);
  const [isPipelineOpen, setIsPipelineOpen] = useState(false);

  // Password update state (signed-in users)
  const [isPasswordOpen, setIsPasswordOpen] = useState(false);
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [pwSaving, setPwSaving] = useState(false);
  const [pwMessage, setPwMessage] = useState<{ kind: 'error' | 'ok'; text: string } | null>(null);

  // Self-service account removal state
  const [isRemoveAccountOpen, setIsRemoveAccountOpen] = useState(false);
  const [deletePw, setDeletePw] = useState('');
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  // Admin user management state
  const [isUsersOpen, setIsUsersOpen] = useState(false);
  const [adminUsers, setAdminUsers] = useState<BackendAdminUser[]>([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [usersError, setUsersError] = useState<string | null>(null);
  const [showAddUser, setShowAddUser] = useState(false);
  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserDisplayName, setNewUserDisplayName] = useState('');
  const [newUserPassword, setNewUserPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState<'user' | 'admin'>('user');
  const [resetUserId, setResetUserId] = useState<string | null>(null);
  const [resetPasswordValue, setResetPasswordValue] = useState('');

  const loadAdminUsers = async () => {
    if (user?.role !== 'admin') return;
    setUsersLoading(true);
    setUsersError(null);
    try {
      const res = await usersApi.list();
      setAdminUsers(res.items);
    } catch (err) {
      setUsersError(err instanceof Error ? err.message : 'Failed to load users.');
    } finally {
      setUsersLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      setDraft(preferences);
      setDraftEffort(effort ?? null);
      setPwMessage(null);
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      setIsRemoveAccountOpen(false);
      setDeletePw('');
      setDeleteError(null);
      setUsersError(null);
      setResetUserId(null);
      setResetPasswordValue('');
    }
  }, [isOpen, preferences, effort]);

  useEffect(() => {
    if (isOpen && isUsersOpen && user?.role === 'admin') {
      void loadAdminUsers();
    }
  }, [isOpen, isUsersOpen, user?.role]);

  if (!isOpen) return null;

  const storage = systemInfo?.storage;
  const quotaBytes = storage?.quota_bytes ?? 0;
  const usedBytes = storage?.used_bytes ?? 0;
  const quotaFree = quotaBytes > 0 ? Math.max(0, quotaBytes - usedBytes) : 0;
  const quotaUsedPct = quotaBytes > 0 ? Math.min(100, Math.round((usedBytes / quotaBytes) * 100)) : 0;
  const lectureCount = storage?.videos ?? videos.filter((v) => !v.isLocalOnly).length;

  const currentEffort = draftEffort ?? hardware?.default_effort ?? null;
  const selectedEffort = hardware?.effort_levels.find((l) => l.level === currentEffort);

  // Until the server answers, offer every choice.
  const aiProviders = systemInfo?.ai_providers ?? [
    { id: 'gemini' as const, label: 'Gemini', available: true },
    { id: 'claude' as const, label: 'Claude Haiku', available: true },
    { id: 'hf_local' as const, label: 'Local (Hugging Face)', available: true },
    { id: 'none' as const, label: 'None', available: true },
  ];
  const selectedProvider = systemInfo?.ai_providers?.find((p) => p.id === draft.aiProvider);

  const handleSave = () => {
    onSavePreferences(draft, user?.role === 'admin' ? draftEffort : null);
    onClose();
  };

  const toggleVerification = () =>
    setDraft((prev) => ({ ...prev, enableVerification: !prev.enableVerification }));

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMessage(null);
    if (newPw.length < 8) {
      setPwMessage({ kind: 'error', text: 'New password must be at least 8 characters.' });
      return;
    }
    if (newPw !== confirmPw) {
      setPwMessage({ kind: 'error', text: 'New passwords do not match.' });
      return;
    }
    setPwSaving(true);
    try {
      await authService.changePassword(currentPw, newPw);
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      setPwMessage({ kind: 'ok', text: 'Password updated. Other sessions have been signed out.' });
    } catch (err) {
      setPwMessage({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Could not update password.',
      });
    } finally {
      setPwSaving(false);
    }
  };

  const handleRemoveAccountSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setDeleteError(null);
    if (!deletePw) {
      setDeleteError('Please enter your password to confirm.');
      return;
    }
    setDeletingAccount(true);
    try {
      await authService.deleteAccount(deletePw);
      setDeletePw('');
      setIsRemoveAccountOpen(false);
      onAccountDeleted();
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : 'Could not remove account.');
    } finally {
      setDeletingAccount(false);
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setUsersError(null);
    try {
      await usersApi.create({
        username: newUserEmail.trim(),
        display_name: newUserDisplayName.trim() || undefined,
        password: newUserPassword,
        role: newUserRole,
      });
      setNewUserEmail('');
      setNewUserDisplayName('');
      setNewUserPassword('');
      setNewUserRole('user');
      setShowAddUser(false);
      await loadAdminUsers();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { message?: string } } } })?.response?.data?.detail;
      setUsersError(detail?.message || (err instanceof Error ? err.message : 'Could not create user.'));
    }
  };

  const handlePatchUser = async (
    targetId: string,
    patch: { role?: 'user' | 'admin'; is_active?: boolean; new_password?: string }
  ) => {
    setUsersError(null);
    try {
      await usersApi.update(targetId, patch);
      setResetUserId(null);
      setResetPasswordValue('');
      await loadAdminUsers();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { message?: string } } } })?.response?.data?.detail;
      setUsersError(detail?.message || (err instanceof Error ? err.message : 'Could not update user.'));
    }
  };

  const handleDeleteUser = async (target: BackendAdminUser) => {
    setUsersError(null);
    try {
      await usersApi.remove(target.user_id);
      await loadAdminUsers();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { message?: string } } } })?.response?.data?.detail;
      setUsersError(detail?.message || (err instanceof Error ? err.message : 'Could not delete user.'));
    }
  };

  return (
    <div
      className="modal-backdrop settings-modal-backdrop"
      data-node-id="205:1035"
      data-name="Dialog - SettingsModal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-modal-title"
      onClick={onClose}
    >
      <div
        className="settings-modal-card"
        data-node-id="205:1036"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="upload-modal-header" data-node-id="205:1037">
          <div className="upload-modal-header-left">
            <div className="settings-modal-icon-box" data-node-id="205:1039">
              <img src={settingsSvg} width={16} height={16} alt="" />
            </div>
            <h3 id="settings-modal-title" className="upload-modal-title" data-node-id="205:1044">
              Settings &amp; Preferences
            </h3>
          </div>

          <button
            type="button"
            className="modal-close-btn"
            data-node-id="205:1045"
            aria-label="Close settings modal"
            onClick={onClose}
          >
            ×
          </button>
        </div>

        {/* Body */}
        <div className="settings-modal-body" data-node-id="205:1047">
          {/* User Profile Card */}
          <div className="settings-profile-card" data-node-id="205:1048">
            <div className="settings-profile-left">
              <div className="settings-avatar-circle" data-node-id="205:1050">
                <span>{user ? user.initials : 'US'}</span>
              </div>
              <div className="settings-profile-info">
                <span className="settings-profile-name" data-node-id="205:1055">
                  {user ? user.name : 'Signed Out'}
                  {user && (
                    <span className={`role-pill ${user.role === 'admin' ? 'is-admin' : 'is-user'}`}>
                      {user.role === 'admin' ? 'Admin' : 'User'}
                    </span>
                  )}
                </span>
                <span className="settings-profile-email" data-node-id="205:1057">
                  {user ? user.username : 'Not signed in'}
                </span>
              </div>
            </div>

            {user ? (
              <button
                type="button"
                className="settings-logout-btn"
                data-node-id="205:1058"
                onClick={onLogout}
              >
                <img src={logoutIconSvg} width={14} height={14} alt="" />
                <span>Log Out</span>
              </button>
            ) : (
              <button
                type="button"
                className="settings-logout-btn"
                onClick={onGoToLogin}
              >
                <span>Sign In</span>
              </button>
            )}
          </div>

          {/* Server Storage */}
          <div className="settings-section" data-node-id="205:1064">
            <span className="settings-section-label">SERVER STORAGE</span>
            <div className="settings-quota-card" data-node-id="205:1067">
              <div className="settings-quota-top">
                <span className="settings-quota-title">
                  {lectureCount} {lectureCount === 1 ? 'lecture' : 'lectures'}
                  {storage ? ` · ${formatBytes(storage.used_bytes)} of video, keyframes & indices` : ''}
                </span>
                <span className="settings-quota-value">
                  {storage
                    ? quotaBytes > 0
                      ? `${formatBytes(quotaFree)} free of ${formatBytes(quotaBytes)}`
                      : 'Quota not configured'
                    : 'Server unreachable'}
                </span>
              </div>
              <div
                className="settings-quota-track"
                role="progressbar"
                aria-label="App storage quota used"
                aria-valuenow={quotaUsedPct}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div className="settings-quota-fill" style={{ width: `${quotaUsedPct}%` }} />
              </div>
            </div>
          </div>

          {/* Search */}
          <div className="settings-section">
            <span className="settings-section-label">SEARCH</span>
            <div className="settings-options-list">
              <div className="settings-option-card settings-option-clickable" onClick={toggleVerification}>
                <div className="settings-option-text">
                  <span className="settings-option-title">AI Verification of Results</span>
                  <span className="settings-option-desc">
                    Re-check ranked moments with the verifier before showing them. Slower, but drops
                    unrelated slides.
                  </span>
                </div>
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={draft.enableVerification}
                  aria-label="AI verification of results"
                  className={`settings-checkbox-btn ${draft.enableVerification ? 'is-checked' : ''}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    toggleVerification();
                  }}
                >
                  {draft.enableVerification && (
                    <img src={settingsCheckSvg} width={16} height={16} alt="" />
                  )}
                </button>
              </div>

              <div className="settings-option-card">
                <div className="settings-option-text">
                  <span className="settings-option-title">AI Model</span>
                  <span className="settings-option-desc">
                    {draft.aiProvider === 'none'
                      ? 'No cloud model: text check for search, plain outline for study notes'
                      : draft.aiProvider === 'hf_local' && !selectedProvider?.unavailable_reason
                      ? `Free model on this server (${selectedProvider?.model ?? 'Hugging Face cross-encoder'}): reads each result's slide text and speech, nothing leaves the server; plain outline for study notes`
                      : selectedProvider?.unavailable_reason
                      ? `${selectedProvider.unavailable_reason}: this model cannot be used yet`
                      : selectedProvider?.model
                      ? `Slide images and text are sent to ${selectedProvider.model}`
                      : 'Which model checks search results and writes study notes'}
                  </span>
                </div>
                <div className="settings-select-wrap">
                  <select
                    className="settings-model-select"
                    aria-label="AI model"
                    value={draft.aiProvider}
                    onChange={(e) =>
                      setDraft((prev) => ({
                        ...prev,
                        aiProvider: e.target.value as PipelinePreferences['aiProvider'],
                      }))
                    }
                  >
                    {aiProviders.map((p) => (
                      <option key={p.id} value={p.id} disabled={!p.available}>
                        {p.label}
                        {p.available ? '' : ' (unavailable)'}
                      </option>
                    ))}
                  </select>
                  <img
                    src={selectChevronSvg}
                    width={16}
                    height={16}
                    className="settings-select-chevron"
                    alt=""
                  />
                </div>
              </div>

              <div className="settings-option-card">
                <div className="settings-option-text">
                  <span className="settings-option-title">Results per Search</span>
                  <span className="settings-option-desc">Maximum matching moments returned</span>
                </div>
                <div className="settings-select-wrap">
                  <select
                    className="settings-model-select"
                    aria-label="Results per search"
                    value={draft.maxResults}
                    onChange={(e) =>
                      setDraft((prev) => ({
                        ...prev,
                        maxResults: Number(e.target.value) as PipelinePreferences['maxResults'],
                      }))
                    }
                  >
                    {MAX_RESULTS_OPTIONS.map((n) => (
                      <option key={n} value={n}>
                        {n} moments
                      </option>
                    ))}
                  </select>
                  <img
                    src={selectChevronSvg}
                    width={16}
                    height={16}
                    className="settings-select-chevron"
                    alt=""
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Indexing (administrators only) */}
          {user?.role === 'admin' && (
            <div className="settings-section">
              <span className="settings-section-label">INDEXING</span>
              <div className="settings-options-list">
                <div className="settings-option-card">
                  <div className="settings-option-text">
                    <span className="settings-option-title">Default Hardware Effort</span>
                    <span className="settings-option-desc">
                      {selectedEffort
                        ? selectedEffort.description
                        : hardware
                        ? 'CPU share an indexing job may use'
                        : 'Unavailable: the server is unreachable'}
                    </span>
                  </div>
                  {hardware && hardware.effort_levels.length > 0 && (
                    <div className="settings-select-wrap">
                      <select
                        className="settings-model-select"
                        aria-label="Default hardware effort"
                        value={currentEffort ?? undefined}
                        onChange={(e) => setDraftEffort(e.target.value as EffortLevel)}
                      >
                        {hardware.effort_levels.map((lv) => (
                          <option key={lv.level} value={lv.level}>
                            {lv.label} ({lv.cpu_threads.total}/{hardware.cpu_count} threads)
                          </option>
                        ))}
                      </select>
                      <img
                        src={selectChevronSvg}
                        width={16}
                        height={16}
                        className="settings-select-chevron"
                        alt=""
                      />
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Server Pipeline (read-only) */}
          <div className="settings-section" data-node-id="205:1075">
            <button
              type="button"
              className="settings-accordion-trigger"
              data-node-id="205:1076"
              onClick={() => setIsPipelineOpen((prev) => !prev)}
              aria-expanded={isPipelineOpen}
            >
              <span className="settings-section-label">
                SERVER PIPELINE
              </span>
              <img
                src={settingsChevronSvg}
                width={16}
                height={16}
                className={`settings-accordion-chevron ${isPipelineOpen ? 'is-open' : ''}`}
                alt=""
              />
            </button>

            {isPipelineOpen && (
              <div className="settings-options-list" data-node-id="205:1081">
                {!systemInfo ? (
                  <div className="settings-option-card">
                    <span className="settings-option-desc">Server unreachable.</span>
                  </div>
                ) : (
                  <>
                    {systemInfo.pipeline.map((st) => (
                      <div key={st.stage} className="settings-option-card">
                        <div className="settings-option-text">
                          <span className="settings-option-title">{st.label}</span>
                          <span className="settings-option-desc">
                            {st.engine}
                            {st.detail ? ` · ${st.detail}` : ''}
                          </span>
                        </div>
                        <span className={`settings-engine-badge ${st.real ? 'is-real' : 'is-mock'}`}>
                          {st.real ? 'Real' : 'Mock'}
                        </span>
                      </div>
                    ))}
                    <p className="settings-pipeline-note">
                      Engines, models and devices are server settings (USE_REAL_*, ASR_MODEL, OCR_DEVICE, …
                      in backend/.env). Uploads up to {formatBytes(systemInfo.max_upload_bytes)} (
                      {systemInfo.allowed_extensions.join(', ')}).
                    </p>
                  </>
                )}
              </div>
            )}
          </div>

          {user && (
            <div className="settings-section">
              <button
                type="button"
                className="settings-accordion-trigger"
                onClick={() => setIsPasswordOpen((prev) => !prev)}
                aria-expanded={isPasswordOpen}
              >
                <span className="settings-section-label">SECURITY · CHANGE PASSWORD</span>
                <img
                  src={settingsChevronSvg}
                  width={16}
                  height={16}
                  className={`settings-accordion-chevron ${isPasswordOpen ? 'is-open' : ''}`}
                  alt=""
                />
              </button>

              {isPasswordOpen && (
                <form className="settings-subform" onSubmit={handlePasswordSubmit}>
                  <input
                    type="password"
                    className="settings-text-input"
                    placeholder="Current password"
                    value={currentPw}
                    onChange={(e) => setCurrentPw(e.target.value)}
                    autoComplete="current-password"
                    required
                  />
                  <div className="settings-subform-row">
                    <input
                      type="password"
                      className="settings-text-input"
                      placeholder="New password (min 8 chars)"
                      value={newPw}
                      onChange={(e) => setNewPw(e.target.value)}
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />
                    <input
                      type="password"
                      className="settings-text-input"
                      placeholder="Confirm new password"
                      value={confirmPw}
                      onChange={(e) => setConfirmPw(e.target.value)}
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />
                  </div>
                  {pwMessage && (
                    <p className={`settings-inline-notice ${pwMessage.kind === 'error' ? 'is-error' : 'is-ok'}`}>
                      {pwMessage.text}
                    </p>
                  )}
                  <div className="settings-subform-actions">
                    <button type="submit" className="drawer-inline-save-btn" disabled={pwSaving}>
                      {pwSaving ? 'Updating…' : 'Update Password'}
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}

          {user && (
            <div className="settings-section">
              <div className="settings-option-row">
                <div className="settings-option-text">
                  <span className="settings-option-title">Remove Account</span>
                  <span className="settings-option-desc">
                    Permanently delete your account, active sessions, and saved notebooks.
                  </span>
                </div>
                <button
                  type="button"
                  className="drawer-action-btn drawer-delete-btn"
                  onClick={() => {
                    setIsRemoveAccountOpen((prev) => !prev);
                    setDeletePw('');
                    setDeleteError(null);
                  }}
                >
                  {isRemoveAccountOpen ? 'Cancel' : 'Remove Account'}
                </button>
              </div>

              {isRemoveAccountOpen && (
                <form className="settings-subform" onSubmit={handleRemoveAccountSubmit}>
                  <p className="settings-inline-notice is-error">
                    This action is permanent and cannot be undone. Enter your password to confirm.
                  </p>
                  <input
                    type="password"
                    className="settings-text-input"
                    placeholder="Current password"
                    value={deletePw}
                    onChange={(e) => setDeletePw(e.target.value)}
                    autoComplete="current-password"
                    required
                  />
                  {deleteError && <p className="settings-inline-notice is-error">{deleteError}</p>}
                  <div className="settings-subform-actions">
                    <button
                      type="submit"
                      className="drawer-action-btn drawer-delete-btn"
                      disabled={deletingAccount || !deletePw}
                    >
                      {deletingAccount ? 'Removing…' : 'Confirm Remove Account'}
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}

          {user?.role === 'admin' && (
            <div className="settings-section">
              <button
                type="button"
                className="settings-accordion-trigger"
                onClick={() => setIsUsersOpen((prev) => !prev)}
                aria-expanded={isUsersOpen}
              >
                <span className="settings-section-label">
                  USER MANAGEMENT (ADMIN){adminUsers.length > 0 ? ` · ${adminUsers.length}` : ''}
                </span>
                <img
                  src={settingsChevronSvg}
                  width={16}
                  height={16}
                  className={`settings-accordion-chevron ${isUsersOpen ? 'is-open' : ''}`}
                  alt=""
                />
              </button>

              {isUsersOpen && (
                <div className="settings-users-panel">
                  <div className="settings-users-toolbar">
                    <button
                      type="button"
                      className="drawer-action-btn"
                      onClick={() => setShowAddUser((prev) => !prev)}
                    >
                      {showAddUser ? 'Cancel' : '+ Add User'}
                    </button>
                    <button
                      type="button"
                      className="drawer-action-btn"
                      onClick={() => void loadAdminUsers()}
                      disabled={usersLoading}
                    >
                      Refresh
                    </button>
                  </div>

                  {showAddUser && (
                    <form className="settings-subform" onSubmit={handleCreateUser}>
                      <div className="settings-subform-row">
                        <input
                          type="text"
                          className="settings-text-input"
                          placeholder="Username / email"
                          value={newUserEmail}
                          onChange={(e) => setNewUserEmail(e.target.value)}
                          required
                        />
                        <input
                          type="text"
                          className="settings-text-input"
                          placeholder="Display name (optional)"
                          value={newUserDisplayName}
                          onChange={(e) => setNewUserDisplayName(e.target.value)}
                        />
                      </div>
                      <div className="settings-subform-row">
                        <input
                          type="password"
                          className="settings-text-input"
                          placeholder="Password (min 8 chars)"
                          value={newUserPassword}
                          onChange={(e) => setNewUserPassword(e.target.value)}
                          minLength={8}
                          required
                        />
                        <select
                          className="settings-model-select"
                          aria-label="New user role"
                          value={newUserRole}
                          onChange={(e) => setNewUserRole(e.target.value as 'user' | 'admin')}
                        >
                          <option value="user">User</option>
                          <option value="admin">Admin</option>
                        </select>
                      </div>
                      <div className="settings-subform-actions">
                        <button type="submit" className="drawer-inline-save-btn">
                          Create User
                        </button>
                      </div>
                    </form>
                  )}

                  {usersError && <p className="settings-inline-notice is-error">{usersError}</p>}

                  {usersLoading && adminUsers.length === 0 ? (
                    <p className="settings-pipeline-note">Loading users…</p>
                  ) : (
                    <div className="settings-users-list">
                      {adminUsers.map((u) => {
                        const isSelf = u.user_id === user.id;
                        return (
                          <div key={u.user_id} className="settings-user-row">
                            <div className="settings-user-meta">
                              <span className="settings-option-title">
                                {u.display_name}{' '}
                                <span className={`role-pill ${u.role === 'admin' ? 'is-admin' : 'is-user'}`}>
                                  {u.role}
                                </span>
                                {!u.is_active && <span className="role-pill is-disabled">disabled</span>}
                              </span>
                              <span className="settings-option-desc">
                                {u.username} · {u.video_count} {u.video_count === 1 ? 'lecture' : 'lectures'}
                              </span>
                            </div>

                            <div className="settings-user-actions">
                              <button
                                type="button"
                                className="drawer-action-btn"
                                disabled={isSelf}
                                title={isSelf ? 'Cannot demote your own role' : 'Toggle admin/user role'}
                                onClick={() =>
                                  void handlePatchUser(u.user_id, {
                                    role: u.role === 'admin' ? 'user' : 'admin',
                                  })
                                }
                              >
                                {u.role === 'admin' ? 'Make User' : 'Make Admin'}
                              </button>
                              <button
                                type="button"
                                className="drawer-action-btn"
                                disabled={isSelf}
                                title={isSelf ? 'Cannot disable your own account' : 'Enable or disable account'}
                                onClick={() =>
                                  void handlePatchUser(u.user_id, { is_active: !u.is_active })
                                }
                              >
                                {u.is_active ? 'Disable' : 'Enable'}
                              </button>
                              <button
                                type="button"
                                className="drawer-action-btn"
                                onClick={() => {
                                  setResetUserId((prev) => (prev === u.user_id ? null : u.user_id));
                                  setResetPasswordValue('');
                                }}
                              >
                                Reset PW
                              </button>
                              <button
                                type="button"
                                className="drawer-action-btn drawer-delete-btn"
                                disabled={isSelf}
                                title={isSelf ? 'Cannot delete your own account' : 'Delete user'}
                                onClick={() => void handleDeleteUser(u)}
                              >
                                Delete
                              </button>
                            </div>

                            {resetUserId === u.user_id && (
                              <div className="settings-user-reset-row">
                                <input
                                  type="password"
                                  className="settings-text-input"
                                  placeholder="New password (min 8 chars)"
                                  value={resetPasswordValue}
                                  onChange={(e) => setResetPasswordValue(e.target.value)}
                                  minLength={8}
                                />
                                <button
                                  type="button"
                                  className="drawer-inline-save-btn"
                                  disabled={resetPasswordValue.length < 8}
                                  onClick={() =>
                                    void handlePatchUser(u.user_id, { new_password: resetPasswordValue })
                                  }
                                >
                                  Set
                                </button>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="upload-modal-footer" data-node-id="205:1111">
          <button type="button" className="modal-cancel-btn" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="modal-primary-btn" onClick={handleSave}>
            Save Changes
          </button>
        </div>
      </div>
    </div>
  );
};
