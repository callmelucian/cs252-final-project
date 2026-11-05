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

  const allSelected = videos.length > 0 && videos.every((v) => v.selected);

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
          videos.map((video) => (
            <div
              key={video.id}
              className={`video-item ${video.selected ? 'selected' : ''}`}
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
                <div className="video-duration">{video.duration}</div>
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
                  className={`control-btn select-btn ${video.selected ? 'active' : ''}`}
                  data-node-id="63:8"
                  data-name="Select Input"
                  title={video.selected ? 'Deselect video' : 'Select video'}
                  onClick={(e) => {
                    e.stopPropagation();
                    onToggleCheck(video);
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
          ))
        )}
      </div>
    </div>
  );
};
