import React, { useRef } from 'react';
import { AlertTriangle } from 'lucide-react';
import type { StageProgress, VideoItem } from '../types';
import type { BackendHardwareInfo, EffortLevel } from '../services/api';
import { isSearchable } from '../types';
import videoIconSvg from '../assets/video-icon.svg';
import checkIconSvg from '../assets/check.svg';
import trashIconSvg from '../assets/trash.svg';
import hidePanelSvg from '../assets/hide-panel.svg';
import showPanelSvg from '../assets/show-panel.svg';

export interface VideoListProps {
  videos: VideoItem[];
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  onSelectVideo: (video: VideoItem) => void;
  onToggleCheck: (video: VideoItem) => void;
  onDeleteVideo: (video: VideoItem) => void;
  onToggleSelectAll: () => void;
  onUploadVideo: (file: File) => void;
  /** Hardware effort levels offered by the server (null while loading / unavailable). */
  hardware?: BackendHardwareInfo | null;
  effort?: EffortLevel | null;
  onEffortChange?: (level: EffortLevel) => void;
}

const STAGE_LABELS: Record<string, string> = {
  segmenting: 'Slides',
  visual_indexing: 'Visual',
  transcribing: 'Speech',
  ocr: 'Slide text',
  finalizing: 'Final',
};

const STAGE_ICONS: Record<StageProgress['status'], string> = {
  pending: '·',
  running: '◌',
  done: '✓',
  failed: '✕',
  skipped: '–',
};

const MODALITY_NAMES: Record<string, string> = { visual: 'slide images', asr: 'speech', ocr: 'slide text' };

function stageAmount(st: StageProgress): string {
  if (st.status !== 'running') return '';
  if (st.unit === 'slides' && st.total) return ` ${Math.floor(st.done)}/${Math.floor(st.total)}`;
  return st.total ? ` ${st.percent}%` : '';
}

/** Live per-stage progress of a video being indexed. */
const IndexingProgressView: React.FC<{ video: VideoItem }> = ({ video }) => {
  const progress = video.progress;
  if (!progress) return null;
  return (
    <div className="indexing-progress" aria-label={`Indexing ${progress.percent}%`}>
      <div className="indexing-progress-bar">
        <div className="indexing-progress-fill" style={{ width: `${progress.percent}%` }} />
      </div>
      {progress.effort && (
        <span className="indexing-effort">
          {progress.effort.charAt(0).toUpperCase() + progress.effort.slice(1)} effort
          {progress.cpuThreads ? ` · up to ${progress.cpuThreads} CPU threads` : ''}
        </span>
      )}
      <ul className="stage-chips">
        {progress.stages.map((st) => (
          <li
            key={st.stage}
            className={`stage-chip ${st.status}`}
            title={st.error ? `${st.message ?? ''} — failed: ${st.error}` : st.message}
          >
            <span aria-hidden="true">{STAGE_ICONS[st.status]}</span> {STAGE_LABELS[st.stage] ?? st.stage}
            {stageAmount(st)}
          </li>
        ))}
      </ul>
    </div>
  );
};

export const VideoList: React.FC<VideoListProps> = ({
  videos,
  isCollapsed = false,
  onToggleCollapse,
  onSelectVideo,
  onToggleCheck,
  onDeleteVideo,
  onToggleSelectAll,
  onUploadVideo,
  hardware,
  effort,
  onEffortChange,
}) => {
  const selectedEffort = hardware?.effort_levels.find((l) => l.level === effort);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const readyVideos = videos.filter(isSearchable);
  const allSelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUploadVideo(e.target.files[0]);
      e.target.value = '';
    }
  };

  return (
    <>
      {/* Floating Expand Tab Handle (Visible when collapsed) */}
      {isCollapsed && onToggleCollapse && (
        <button
          type="button"
          className="expand-panel-tab"
          data-node-id="86:73"
          data-name="Show panel"
          title="Show lecture panel"
          onClick={onToggleCollapse}
        >
          <img src={showPanelSvg} alt="Expand" />
        </button>
      )}

      {/* Main Panel */}
      <div
        className={`data-input-panel ${isCollapsed ? 'is-collapsed' : ''}`}
        data-node-id="6:7"
        data-name="Data Input Layout"
      >
        {/* Hidden File Input */}
        <input
          ref={fileInputRef}
          type="file"
          accept="video/*"
          style={{ display: 'none' }}
          onChange={handleFileChange}
        />

        {/* Panel Header (Node 86:146) */}
        <div className="panel-header" data-node-id="86:146">
          <button
            type="button"
            className="upload-button"
            data-node-id="27:3"
            data-name="Upload Button"
            onClick={() => fileInputRef.current?.click()}
          >
            <span className="upload-button-text" data-node-id="27:5">
              UPLOAD VIDEO
            </span>
          </button>

          {onToggleCollapse && (
            <button
              type="button"
              className="collapse-panel-btn"
              data-node-id="86:2"
              data-name="Hide panel"
              title="Hide lecture list"
              onClick={onToggleCollapse}
            >
              <img src={hidePanelSvg} alt="Collapse" />
            </button>
          )}
        </div>

        {/* Hardware effort for new uploads */}
        {hardware && hardware.effort_levels.length > 0 && onEffortChange && (
          <div className="effort-row">
            <label htmlFor="effort-select" className="effort-label">
              Hardware effort
            </label>
            <select
              id="effort-select"
              className="effort-select"
              value={effort ?? hardware.default_effort}
              onChange={(e) => onEffortChange(e.target.value as EffortLevel)}
            >
              {hardware.effort_levels.map((lv) => (
                <option key={lv.level} value={lv.level}>
                  {lv.label} — {lv.cpu_threads.total} of {hardware.cpu_count} CPU threads
                </option>
              ))}
            </select>
            {selectedEffort && (
              <p
                className="effort-hint"
                title={`OCR ${selectedEffort.cpu_threads.ocr} · speech ${selectedEffort.cpu_threads.asr} · embedding ${selectedEffort.cpu_threads.embed} · video ${selectedEffort.cpu_threads.video} threads`}
              >
                {selectedEffort.description}
              </p>
            )}
          </div>
        )}

        {/* Divider */}
        <div className="panel-divider" data-node-id="27:6" />

        {/* Select All Row (Node 63:4) */}
        <div
          className="select-all-row"
          data-node-id="63:4"
          data-name="Select All Row"
          onClick={onToggleSelectAll}
        >
          <span className="select-all-text" data-node-id="63:5">
            Select all
          </span>
          <div
            className={`select-all-checkbox ${allSelected ? 'checked' : ''}`}
            data-node-id="63:6"
            data-name="Select All Checkbox"
          >
            {allSelected && (
              <img
                src={checkIconSvg}
                className="control-icon"
                style={{ filter: 'brightness(0)' }}
                alt="All Checked"
              />
            )}
          </div>
        </div>

        {/* Video List */}
        <div className="video-list">
          {videos.length === 0 ? (
            <div className="empty-list-state">
              No lectures uploaded yet
            </div>
          ) : (
            videos.map((video) => {
              const isProcessing = video.status === 'processing';
              const isFailed = video.status === 'failed';
              const searchable = isSearchable(video);
              const missingModalities =
                video.status === 'ready' && video.indexedModalities
                  ? ['visual', 'asr', 'ocr'].filter((m) => !video.indexedModalities?.includes(m as 'visual'))
                  : [];
              return (
                <div
                  key={video.id}
                  className={`video-item ${video.selected ? 'selected' : ''} ${isProcessing ? 'is-processing' : ''} ${isFailed ? 'is-failed' : ''}`}
                  data-node-id={`video-${video.id}`}
                  data-name={video.title}
                  onClick={() => onSelectVideo(video)}
                >
                  {/* Icon Box */}
                  <div className="video-icon-wrapper">
                    <img src={videoIconSvg} className="video-icon" alt="video icon" />
                  </div>

                  {/* Title & Duration */}
                  <div className="video-info">
                    <div className="video-title">{video.title}</div>
                    <div className="video-duration">
                      <span>
                        {isProcessing
                          ? video.progress
                            ? `Indexing ${video.progress.percent}%`
                            : 'Processing indexing...'
                          : video.duration}
                      </span>
                      {isProcessing && searchable && (
                        <span
                          className="status-badge partial"
                          title={`Searchable now with: ${(video.indexedModalities ?? []).map((m) => MODALITY_NAMES[m]).join(', ')}. Results are partial until indexing finishes.`}
                        >
                          Searchable · partial
                        </span>
                      )}
                      {missingModalities.length > 0 && (
                        <div
                          className="indexing-failed-badge"
                          aria-label="Indexed with errors"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <AlertTriangle className="warning-icon" size={13} />
                          <span className="warning-tooltip">
                            Indexed without {missingModalities.map((m) => MODALITY_NAMES[m]).join(', ')}
                          </span>
                        </div>
                      )}
                      {isFailed && (
                        <div
                          className="indexing-failed-badge"
                          aria-label="Indexing process failed"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <AlertTriangle className="warning-icon" size={13} />
                          <span className="warning-tooltip">Indexing process failed</span>
                        </div>
                      )}
                    </div>
                    {isProcessing && <IndexingProgressView video={video} />}
                  </div>

                  {/* Action Controls (Node 63:7) */}
                  <div
                    className="video-controls"
                    data-node-id="63:7"
                    data-name="Video Controls"
                  >
                    {/* Select / Check Button */}
                    <button
                      type="button"
                      className={`control-btn select-btn ${video.selected ? 'active' : ''} ${!searchable ? 'disabled' : ''}`}
                      data-node-id="63:8"
                      data-name="Select Input"
                      title={
                        isFailed
                          ? 'Indexing failed'
                          : !searchable
                          ? 'Not searchable yet'
                          : video.selected
                          ? 'Deselect video'
                          : 'Select video'
                      }
                      disabled={!searchable}
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleCheck(video);
                      }}
                    >
                      {video.selected && (
                        <img
                          src={checkIconSvg}
                          className="control-icon"
                          style={{ filter: 'brightness(0)' }}
                          alt="check"
                        />
                      )}
                    </button>

                    {/* Remove / Delete Button */}
                    <button
                      type="button"
                      className="control-btn remove-btn"
                      data-node-id="63:10"
                      data-name="Remove Video"
                      title="Remove video"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteVideo(video);
                      }}
                    >
                      <img src={trashIconSvg} className="control-icon" alt="remove" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </>
  );
};
