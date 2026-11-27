import React, { useEffect, useState } from 'react';
import type { PipelinePreferences, UserProfile, VideoItem } from '../types';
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
  onSavePreferences: (prefs: PipelinePreferences) => void;
  onLogout: () => void;
  onGoToLogin: () => void;
  onClose: () => void;
}

const MAX_VIDEOS_QUOTA = 20;
const MAX_STORAGE_GB = 10;

function estimateUsedGb(videos: VideoItem[]): number {
  const totalBytes = videos.reduce((sum, v) => {
    if (v.sizeBytes && v.sizeBytes > 0) return sum + v.sizeBytes;
    const mins = (v.durationSecs || 0) / 60;
    return sum + mins * 18 * 1024 * 1024;
  }, 0);
  return totalBytes / (1024 * 1024 * 1024);
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  isOpen,
  user,
  videos,
  preferences,
  onSavePreferences,
  onLogout,
  onGoToLogin,
  onClose,
}) => {
  const [draft, setDraft] = useState<PipelinePreferences>(preferences);
  const [isPipelineOpen, setIsPipelineOpen] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setDraft(preferences);
    }
  }, [isOpen, preferences]);

  if (!isOpen) return null;

  const usedGb = estimateUsedGb(videos);
  const quotaPct = Math.min(100, Math.max(0, Math.round((usedGb / MAX_STORAGE_GB) * 100)));

  const handleSave = () => {
    onSavePreferences(draft);
    onClose();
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

          {/* Corpus Storage Quota */}
          <div className="settings-section" data-node-id="205:1064">
            <span className="settings-section-label">CORPUS STORAGE QUOTA</span>
            <div className="settings-quota-card" data-node-id="205:1067">
              <div className="settings-quota-top">
                <span className="settings-quota-title">
                  High-Precision Video &amp; Vector Embeddings
                </span>
                <span className="settings-quota-value">
                  {videos.length} / {MAX_VIDEOS_QUOTA} videos ({usedGb.toFixed(1)} / {MAX_STORAGE_GB} GB)
                </span>
              </div>
              <div className="settings-quota-track">
                <div className="settings-quota-fill" style={{ width: `${quotaPct}%` }} />
              </div>
            </div>
          </div>

          {/* Pipeline & Indexing Defaults */}
          <div className="settings-section" data-node-id="205:1075">
            <button
              type="button"
              className="settings-accordion-trigger"
              data-node-id="205:1076"
              onClick={() => setIsPipelineOpen((prev) => !prev)}
            >
              <span className="settings-section-label">PIPELINE &amp; INDEXING DEFAULTS</span>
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
                {/* Chalkboard & Slide OCR */}
                <div
                  className="settings-option-card settings-option-clickable"
                  data-node-id="205:1082"
                  onClick={() =>
                    setDraft((prev) => ({ ...prev, enableOcrVlm: !prev.enableOcrVlm }))
                  }
                >
                  <div className="settings-option-text">
                    <span className="settings-option-title">
                      Chalkboard &amp; Slide OCR (Vision-Language)
                    </span>
                    <span className="settings-option-desc">
                      Extract handwritten proof steps and slide formulas automatically
                    </span>
                  </div>
                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={draft.enableOcrVlm}
                    className={`settings-checkbox-btn ${draft.enableOcrVlm ? 'is-checked' : ''}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      setDraft((prev) => ({ ...prev, enableOcrVlm: !prev.enableOcrVlm }));
                    }}
                  >
                    {draft.enableOcrVlm && (
                      <img src={settingsCheckSvg} width={16} height={16} alt="" />
                    )}
                  </button>
                </div>

                {/* Audio Transcription Model */}
                <div className="settings-option-card" data-node-id="205:1091">
                  <div className="settings-option-text">
                    <span className="settings-option-title">Audio Transcription Model</span>
                    <span className="settings-option-desc">
                      Primary speech-to-text pipeline for lecture recordings
                    </span>
                  </div>
                  <div className="settings-select-wrap" data-node-id="205:1097">
                    <select
                      className="settings-model-select"
                      aria-label="Audio Transcription Model"
                      value={draft.transcriptionModel}
                      onChange={(e) =>
                        setDraft((prev) => ({
                          ...prev,
                          transcriptionModel: e.target
                            .value as PipelinePreferences['transcriptionModel'],
                        }))
                      }
                    >
                      <option value="whisper-large-v3">Whisper Large v3 (Timestamped)</option>
                      <option value="whisper-medium">Whisper Medium (Balanced)</option>
                      <option value="whisper-small">Whisper Small (Fast CPU)</option>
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

                {/* Automatic Semantic Segmentation */}
                <div
                  className="settings-option-card settings-option-clickable"
                  data-node-id="205:1102"
                  onClick={() =>
                    setDraft((prev) => ({
                      ...prev,
                      enableSemanticSegmentation: !prev.enableSemanticSegmentation,
                    }))
                  }
                >
                  <div className="settings-option-text">
                    <span className="settings-option-title">Automatic Semantic Segmentation</span>
                    <span className="settings-option-desc">
                      Split continuous recordings into concept milestones
                    </span>
                  </div>
                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={draft.enableSemanticSegmentation}
                    className={`settings-checkbox-btn ${
                      draft.enableSemanticSegmentation ? 'is-checked' : ''
                    }`}
                    onClick={(e) => {
                      e.stopPropagation();
                      setDraft((prev) => ({
                        ...prev,
                        enableSemanticSegmentation: !prev.enableSemanticSegmentation,
                      }));
                    }}
                  >
                    {draft.enableSemanticSegmentation && (
                      <img src={settingsCheckSvg} width={16} height={16} alt="" />
                    )}
                  </button>
                </div>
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
