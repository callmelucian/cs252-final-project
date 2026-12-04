import React, { useEffect, useState } from 'react';
import type { PipelinePreferences, UserProfile, VideoItem } from '../types';
import type { BackendHardwareInfo, BackendSystemInfo, EffortLevel } from '../services/api';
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
  onGoToLogin,
  onClose,
}) => {
  const [draft, setDraft] = useState<PipelinePreferences>(preferences);
  const [draftEffort, setDraftEffort] = useState<EffortLevel | null>(effort ?? null);
  const [isPipelineOpen, setIsPipelineOpen] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setDraft(preferences);
      setDraftEffort(effort ?? null);
    }
  }, [isOpen, preferences, effort]);

  if (!isOpen) return null;

  const storage = systemInfo?.storage;
  const quotaBytes = storage?.quota_bytes ?? 0;
  const usedBytes = storage?.used_bytes ?? 0;
  const quotaFree = quotaBytes > 0 ? Math.max(0, quotaBytes - usedBytes) : 0;
  const quotaUsedPct = quotaBytes > 0 ? Math.min(100, Math.round((usedBytes / quotaBytes) * 100)) : 0;
  const lectureCount = storage?.videos ?? videos.filter((v) => !v.isLocalOnly).length;

  const currentEffort = draftEffort ?? hardware?.default_effort ?? null;
  const selectedEffort = hardware?.effort_levels.find((l) => l.level === currentEffort);
  const mockStages = systemInfo?.pipeline.filter((st) => !st.real) ?? [];

  // Until the server answers, offer every choice.
  const aiProviders = systemInfo?.ai_providers ?? [
    { id: 'gemini' as const, label: 'Gemini', available: true },
    { id: 'claude' as const, label: 'Claude Haiku', available: true },
    { id: 'hf_local' as const, label: 'Local (Hugging Face)', available: true },
    { id: 'none' as const, label: 'None', available: true },
  ];
  const selectedProvider = systemInfo?.ai_providers?.find((p) => p.id === draft.aiProvider);

  const handleSave = () => {
    onSavePreferences(draft, draftEffort);
    onClose();
  };

  const toggleVerification = () =>
    setDraft((prev) => ({ ...prev, enableVerification: !prev.enableVerification }));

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
                <span>{user ? user.initials : 'GU'}</span>
              </div>
              <div className="settings-profile-info">
                <span className="settings-profile-name" data-node-id="205:1055">
                  {user ? user.name : 'Guest Preview'}
                </span>
                <span className="settings-profile-email" data-node-id="205:1057">
                  {user ? user.email : 'Read-only preview session'}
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

          {/* Indexing */}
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
                {mockStages.length > 0 ? ` · ${mockStages.length} MOCK STAGE${mockStages.length === 1 ? '' : 'S'}` : ''}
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
