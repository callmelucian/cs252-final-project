import React, { useRef } from 'react';
import { AlertTriangle } from 'lucide-react';
import type { VideoItem, JobStage } from '../types';
import videoIconSvg from '../assets/video-icon.svg';
import checkIconSvg from '../assets/check.svg';
import trashIconSvg from '../assets/trash.svg';
import hidePanelSvg from '../assets/hide-panel.svg';
import showPanelSvg from '../assets/show-panel.svg';

const JOB_STAGE_LABELS: Record<JobStage, string> = {
  queued: 'Queued',
  segmenting: 'Detecting slides',
  transcribing: 'Transcribing audio',
  ocr: 'Reading slides (OCR)',
  figure_detection: 'Detecting figures',
  indexing: 'Building search index',
  completed: 'Completed',
  failed: 'Failed',
};

function processingLabel(video: VideoItem): string {
  const stage = video.jobStage ? JOB_STAGE_LABELS[video.jobStage] : 'Processing';
  const pct = typeof video.progressPercent === 'number' ? ` · ${video.progressPercent}%` : '';
  return `${stage}${pct}`;
}

export interface VideoListProps {
  videos: VideoItem[];
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  onSelectVideo: (video: VideoItem) => void;
  onToggleCheck: (video: VideoItem) => void;
  onDeleteVideo: (video: VideoItem) => void;
  onToggleSelectAll: () => void;
  onUploadVideo: (file: File) => void;
}

export const VideoList: React.FC<VideoListProps> = ({
  videos,
  isCollapsed = false,
  onToggleCollapse,
  onSelectVideo,
  onToggleCheck,
  onDeleteVideo,
  onToggleSelectAll,
  onUploadVideo,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const readyVideos = videos.filter((v) => v.status === 'ready');
  const allSelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUploadVideo(e.target.files[0]);
      e.target.value = '';
    }
  };

  const handleTitleMouseEnter = (e: React.MouseEvent<HTMLDivElement>, fullTitle: string) => {
    const el = e.currentTarget;
    if (el.scrollWidth > el.clientWidth) {
      el.title = fullTitle;
    } else {
      el.removeAttribute('title');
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
          accept=".mp4,.mkv,.mov,.webm,video/mp4,video/x-matroska,video/quicktime,video/webm"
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
                    <div
                      className="video-title"
                      onMouseEnter={(e) => handleTitleMouseEnter(e, video.title)}
                    >
                      {video.title}
                    </div>
                    <div className="video-duration">
                      <span title={isProcessing ? video.jobDetail : undefined}>
                        {isProcessing ? processingLabel(video) : video.duration}
                      </span>
                      {isFailed && (
                        <div
                          className="indexing-failed-badge"
                          aria-label="Indexing process failed"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <AlertTriangle className="warning-icon" size={13} />
                          <span className="warning-tooltip">
                            {video.errorMessage ? `Failed: ${video.errorMessage}` : 'Indexing process failed'}
                          </span>
                        </div>
                      )}
                    </div>
                    {isProcessing && (
                      <div
                        className="video-progress-track"
                        role="progressbar"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={video.progressPercent ?? 0}
                        aria-label={`Indexing progress for ${video.title}`}
                      >
                        <div
                          className="video-progress-fill"
                          style={{ width: `${Math.min(100, Math.max(0, video.progressPercent ?? 0))}%` }}
                        />
                      </div>
                    )}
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
                      className={`control-btn select-btn ${video.selected ? 'active' : ''} ${isProcessing || isFailed ? 'disabled' : ''}`}
                      data-node-id="63:8"
                      data-name="Select Input"
                      title={
                        isFailed
                          ? 'Indexing failed'
                          : video.selected
                          ? 'Deselect video'
                          : 'Select video'
                      }
                      disabled={isProcessing || isFailed}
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
