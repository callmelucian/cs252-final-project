import React, { useEffect, useState } from 'react';
import type { VideoItem } from '../types';
import type { BackendHardwareInfo, EffortLevel } from '../services/api';
import modalUploadHeaderSvg from '../assets/figma/modal-upload-header.svg';
import selectChevronSvg from '../assets/figma/select-chevron.svg';

export interface ReprocessModalProps {
  video: VideoItem | null;
  hardware?: BackendHardwareInfo | null;
  /** Effort level preselected (the user's default for uploads). */
  defaultEffort?: EffortLevel | null;
  onReprocess: (video: VideoItem, effort: EffortLevel | undefined) => Promise<void>;
  onReindex: (video: VideoItem) => Promise<void>;
  onClose: () => void;
}

const MODALITY_NAMES: Record<string, string> = { visual: 'slide images', asr: 'speech', ocr: 'slide text' };

/** Re-index one lecture: re-run the whole pipeline, or only rebuild its search index. */
export const ReprocessModal: React.FC<ReprocessModalProps> = ({
  video,
  hardware,
  defaultEffort,
  onReprocess,
  onReindex,
  onClose,
}) => {
  const [effort, setEffort] = useState<EffortLevel | undefined>(defaultEffort ?? undefined);
  const [busy, setBusy] = useState<'reprocess' | 'reindex' | null>(null);

  useEffect(() => {
    if (video) {
      setEffort(defaultEffort ?? hardware?.default_effort ?? undefined);
      setBusy(null);
    }
  }, [video, defaultEffort, hardware]);

  if (!video) return null;

  const isFailed = video.status === 'failed';
  const missing =
    video.status === 'ready' && video.indexedModalities
      ? ['visual', 'asr', 'ocr'].filter((m) => !video.indexedModalities?.includes(m as 'visual'))
      : [];
  const selectedEffort = hardware?.effort_levels.find((l) => l.level === effort);
  // Reindex needs stored segments: a failed video has none to re-embed.
  const canReindex = !isFailed && (video.slideCount ?? 1) > 0;

  const run = async (kind: 'reprocess' | 'reindex') => {
    setBusy(kind);
    try {
      if (kind === 'reprocess') await onReprocess(video, hardware ? effort : undefined);
      else await onReindex(video);
      onClose();
    } finally {
      setBusy(null);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="reprocess-modal-title"
      onClick={busy ? undefined : onClose}
    >
      <div className="upload-modal-card reprocess-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="upload-modal-header">
          <div className="upload-modal-header-left">
            <div className="upload-modal-icon-box">
              <img src={modalUploadHeaderSvg} width={16} height={16} alt="" />
            </div>
            <h3 id="reprocess-modal-title" className="upload-modal-title">
              Re-index Lecture
            </h3>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            aria-label="Close re-index dialog"
            onClick={onClose}
            disabled={!!busy}
          >
            ×
          </button>
        </div>

        <div className="upload-modal-body">
          <p className="reprocess-video-title" title={video.title}>
            {video.title}
          </p>
          {isFailed ? (
            <p className="reprocess-status is-failed">Indexing failed. Reprocess to try again.</p>
          ) : missing.length > 0 ? (
            <p className="reprocess-status is-warning">
              Indexed without {missing.map((m) => MODALITY_NAMES[m]).join(', ')}. Reprocess to retry the failed
              stage.
            </p>
          ) : null}

          <div className="reprocess-option">
            <div className="reprocess-option-text">
              <span className="settings-option-title">Reprocess (full pipeline)</span>
              <span className="settings-option-desc">
                Runs segmentation, speech, OCR, figures and embeddings again on the stored file. The lecture stays
                searchable until its new slides are found, then fills in again stage by stage.
              </span>
            </div>
            {hardware && hardware.effort_levels.length > 0 && (
              <div className="upload-folder-field">
                <label htmlFor="reprocess-effort-select" className="upload-field-label">
                  Hardware Effort
                </label>
                <div className="upload-select-wrap">
                  <select
                    id="reprocess-effort-select"
                    className="upload-corpus-select"
                    value={effort}
                    onChange={(e) => setEffort(e.target.value as EffortLevel)}
                    disabled={!!busy}
                  >
                    {hardware.effort_levels.map((lv) => (
                      <option key={lv.level} value={lv.level}>
                        {lv.label} — {lv.cpu_threads.total} of {hardware.cpu_count} CPU threads
                      </option>
                    ))}
                  </select>
                  <img src={selectChevronSvg} width={18} height={18} className="upload-select-chevron" alt="" />
                </div>
                {selectedEffort && <p className="upload-field-hint">{selectedEffort.description}</p>}
              </div>
            )}
          </div>

          <div className="reprocess-option">
            <div className="reprocess-option-text">
              <span className="settings-option-title">Rebuild search index only</span>
              <span className="settings-option-desc">
                Fast: re-embeds the stored slide text and keyframes with the current embedder. Use it after an
                embedder change; it does not re-run OCR or speech recognition.
              </span>
            </div>
          </div>
        </div>

        <div className="upload-modal-footer">
          <button type="button" className="modal-cancel-btn" onClick={onClose} disabled={!!busy}>
            Cancel
          </button>
          <button
            type="button"
            className="modal-cancel-btn"
            onClick={() => void run('reindex')}
            disabled={!!busy || !canReindex}
            title={canReindex ? undefined : 'Nothing indexed to rebuild: reprocess instead'}
          >
            {busy === 'reindex' ? 'Rebuilding…' : 'Rebuild Index'}
          </button>
          <button
            type="button"
            className="modal-primary-btn"
            onClick={() => void run('reprocess')}
            disabled={!!busy}
          >
            {busy === 'reprocess' ? 'Starting…' : 'Reprocess'}
          </button>
        </div>
      </div>
    </div>
  );
};
