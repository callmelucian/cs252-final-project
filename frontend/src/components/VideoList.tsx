import React, { useRef } from 'react';
import type { VideoItem } from '../types';
import videoIconSvg from '../assets/video-icon.svg';
import checkIconSvg from '../assets/check.svg';
import trashIconSvg from '../assets/trash.svg';

export interface VideoListProps {
  videos: VideoItem[];
  onSelectVideo: (video: VideoItem) => void;
  onToggleCheck: (video: VideoItem) => void;
  onDeleteVideo: (video: VideoItem) => void;
  onToggleSelectAll: () => void;
  onUploadVideo: (file: File) => void;
}

export const VideoList: React.FC<VideoListProps> = ({
  videos,
  onSelectVideo,
  onToggleCheck,
  onDeleteVideo,
  onToggleSelectAll,
  onUploadVideo,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const readyVideos = videos.filter((v) => v.status !== 'processing' && v.status !== 'failed');
  const allSelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUploadVideo(e.target.files[0]);
      e.target.value = '';
    }
  };

  return (
    <div className="data-input-panel" data-node-id="6:7" data-name="Data Input Layout">
      {/* Hidden File Input */}
      <input
        ref={fileInputRef}
        type="file"
        accept="video/*"
        style={{ display: 'none' }}
        onChange={handleFileChange}
      />

      {/* Upload Button */}
      <div className="upload-btn-container">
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
            No lectures uploaded yet. Click "UPLOAD VIDEO" to get started.
          </div>
        ) : (
          videos.map((video) => {
            const isProcessing = video.status === 'processing';
            return (
              <div
                key={video.id}
                className={`video-item ${video.selected ? 'selected' : ''} ${isProcessing ? 'is-processing' : ''}`}
                data-node-id={`video-${video.id}`}
                data-name={video.title}
                title={
                  isProcessing
                    ? `"${video.title}" is still being indexed. Preview will be available once ready.`
                    : `Click to open preview: ${video.title}`
                }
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
                    <span>{video.duration}</span>
                    {isProcessing && (
                      <span className="status-badge processing" title="Indexing multimodal features in background">
                        <span className="status-dot" />
                        Indexing
                      </span>
                    )}
                    {video.status === 'failed' && (
                      <span className="status-badge failed" title="Indexing failed">
                        Failed
                      </span>
                    )}
                  </div>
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
                    className={`control-btn select-btn ${video.selected ? 'active' : ''} ${isProcessing ? 'disabled' : ''}`}
                    data-node-id="63:8"
                    data-name="Select Input"
                    disabled={isProcessing}
                    title={
                      isProcessing
                        ? 'Indexing in progress (cannot select for search yet)'
                        : video.selected
                        ? 'Deselect from search scope'
                        : 'Select for search scope'
                    }
                    onClick={(e) => {
                      e.stopPropagation();
                      if (!isProcessing) {
                        onToggleCheck(video);
                      }
                    }}
                  >
                    <img src={checkIconSvg} className="control-icon" alt="check" />
                  </button>

                  {/* Remove / Delete Button */}
                  <button
                    type="button"
                    className="control-btn remove-btn"
                    data-node-id="63:10"
                    data-name="Remove Video"
                    title={isProcessing ? 'Cancel indexing and remove' : 'Remove video'}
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
  );
};
