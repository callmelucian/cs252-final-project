import React, { useRef, useState } from 'react';
import type { CorpusFolder, UploadQueueItem } from '../types';
import type { BackendHardwareInfo, EffortLevel } from '../services/api';
import modalUploadHeaderSvg from '../assets/figma/modal-upload-header.svg';
import dropzoneCloudSvg from '../assets/figma/dropzone-cloud.svg';
import selectChevronSvg from '../assets/figma/select-chevron.svg';

export interface UploadVideoModalProps {
  isOpen: boolean;
  folders: CorpusFolder[];
  selectedFolderId: string;
  queue: UploadQueueItem[];
  onChangeFolderId: (folderId: string) => void;
  onAddFiles: (files: FileList | File[]) => void;
  onRemoveQueueItem: (itemId: string) => void;
  onStartIndexing: () => void;
  onClose: () => void;
  /** Hardware effort levels offered by the server (null while loading / unavailable). */
  hardware?: BackendHardwareInfo | null;
  effort?: EffortLevel | null;
  onEffortChange?: (level: EffortLevel) => void;
  /** Server upload limit in bytes, when known. */
  maxUploadBytes?: number | null;
}

function formatFileSize(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 MB';
  const gb = bytes / (1024 * 1024 * 1024);
  if (gb >= 1) return `${gb.toFixed(2)} GB`;
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${Math.round(mb)} MB`;
  const kb = bytes / 1024;
  return `${Math.max(1, Math.round(kb))} KB`;
}

export const UploadVideoModal: React.FC<UploadVideoModalProps> = ({
  isOpen,
  folders,
  selectedFolderId,
  queue,
  onChangeFolderId,
  onAddFiles,
  onRemoveQueueItem,
  onStartIndexing,
  onClose,
  hardware,
  effort,
  onEffortChange,
  maxUploadBytes,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  if (!isOpen) return null;

  const currentEffort = effort ?? hardware?.default_effort;
  const selectedEffort = hardware?.effort_levels.find((l) => l.level === currentEffort);

  const pendingCount = queue.filter((q) => q.status === 'pending').length;
  const activeCount = queue.filter(
    (q) => q.status === 'uploading' || q.status === 'processing'
  ).length;

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onAddFiles(e.target.files);
      e.target.value = '';
    }
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isDragOver) setIsDragOver(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onAddFiles(e.dataTransfer.files);
    }
  };

  return (
    <div
      className="modal-backdrop"
      data-node-id="178:1311"
      data-name="Dialog - UploadVideoModal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
      onClick={onClose}
    >
      <div
        className="upload-modal-card"
        data-node-id="178:1312"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="upload-modal-header" data-node-id="178:1313">
          <div className="upload-modal-header-left">
            <div className="upload-modal-icon-box" data-node-id="178:1315">
              <img src={modalUploadHeaderSvg} width={16} height={16} alt="" />
            </div>
            <h3 id="upload-modal-title" className="upload-modal-title" data-node-id="178:1319">
              Upload Lecture Videos
            </h3>
          </div>

          <button
            type="button"
            className="modal-close-btn"
            data-node-id="178:1320"
            aria-label="Close upload modal"
            onClick={onClose}
          >
            ×
          </button>
        </div>

        {/* Modal Body */}
        <div className="upload-modal-body" data-node-id="178:1322">
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,.mp4,.mov,.mkv,.webm"
            multiple
            style={{ display: 'none' }}
            onChange={handleFileChange}
          />

          {/* Drag & Drop Zone */}
          <div
            className={`upload-dropzone ${isDragOver ? 'is-dragover' : ''}`}
            data-node-id="178:1323"
            onClick={() => fileInputRef.current?.click()}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            <div className="dropzone-icon-circle" data-node-id="178:1325">
              <img src={dropzoneCloudSvg} width={20} height={20} alt="" />
            </div>

            <p className="dropzone-primary-text" data-node-id="178:1329">
              Drag &amp; drop lecture videos here, or{' '}
              <span className="dropzone-browse-link">browse files</span>
            </p>
            <p className="dropzone-secondary-text" data-node-id="178:1332">
              Supports .mp4, .mov, .mkv, .webm
              {maxUploadBytes ? ` (max ${formatFileSize(maxUploadBytes)} per file)` : ''}
            </p>
          </div>

          {/* Assign to Corpus Folder */}
          <div className="upload-folder-field" data-node-id="178:1333">
            <label htmlFor="upload-corpus-select" className="upload-field-label">
              Assign to Corpus Folder
            </label>
            <div className="upload-select-wrap" data-node-id="178:1336">
              <select
                id="upload-corpus-select"
                className="upload-corpus-select"
                value={selectedFolderId}
                onChange={(e) => onChangeFolderId(e.target.value)}
              >
                <option value="">Uncategorized</option>
                {folders.map((folder) => (
                  <option key={folder.id} value={folder.id}>
                    {folder.name}
                  </option>
                ))}
              </select>
              <img
                src={selectChevronSvg}
                width={18}
                height={18}
                className="upload-select-chevron"
                alt=""
              />
            </div>
          </div>

          {/* Hardware effort for the queued uploads */}
          {hardware && hardware.effort_levels.length > 0 && onEffortChange && (
            <div className="upload-folder-field">
              <label htmlFor="upload-effort-select" className="upload-field-label">
                Hardware Effort
              </label>
              <div className="upload-select-wrap">
                <select
                  id="upload-effort-select"
                  className="upload-corpus-select"
                  value={currentEffort}
                  onChange={(e) => onEffortChange(e.target.value as EffortLevel)}
                >
                  {hardware.effort_levels.map((lv) => (
                    <option key={lv.level} value={lv.level}>
                      {lv.label} — {lv.cpu_threads.total} of {hardware.cpu_count} CPU threads
                    </option>
                  ))}
                </select>
                <img
                  src={selectChevronSvg}
                  width={18}
                  height={18}
                  className="upload-select-chevron"
                  alt=""
                />
              </div>
              {selectedEffort && (
                <p
                  className="upload-field-hint"
                  title={`OCR ${selectedEffort.cpu_threads.ocr} · speech ${selectedEffort.cpu_threads.asr} · embedding ${selectedEffort.cpu_threads.embed} · video ${selectedEffort.cpu_threads.video} threads`}
                >
                  {selectedEffort.description}
                </p>
              )}
            </div>
          )}

          {/* Bulk Upload Queue */}
          <div className="upload-queue-section" data-node-id="178:1341">
            <div className="upload-queue-header">
              <span className="upload-field-label">
                Bulk Upload Queue ({queue.length} {queue.length === 1 ? 'file' : 'files'})
              </span>
              <span className="upload-pipeline-label">Audio + OCR Pipeline</span>
            </div>

            {queue.length === 0 ? (
              <div className="upload-queue-empty">
                No files queued yet. Drop or browse video files above to add them to the queue.
              </div>
            ) : (
              <div className="upload-queue-list">
                {queue.map((item) => {
                  const isActive = item.status === 'uploading' || item.status === 'processing';
                  const isCompleted = item.status === 'completed';
                  const isFailed = item.status === 'failed';
                  const isPending = item.status === 'pending';

                  return (
                    <div
                      key={item.id}
                      className={`upload-queue-item ${isFailed ? 'is-failed' : ''}`}
                    >
                      <div className="queue-item-top">
                        <div className="queue-item-name-group">
                          <span
                            className={`queue-status-dot ${
                              isActive || isCompleted
                                ? 'is-active'
                                : isFailed
                                ? 'is-failed'
                                : 'is-pending'
                            }`}
                          />
                          <span className="queue-item-filename" title={item.file.name}>
                            {item.file.name}
                          </span>
                        </div>
                        <div className="queue-item-right">
                          <span className="queue-item-size">
                            {formatFileSize(item.sizeBytes)}
                          </span>
                          {isPending && (
                            <button
                              type="button"
                              className="queue-remove-btn"
                              title="Remove from queue"
                              aria-label={`Remove ${item.file.name}`}
                              onClick={() => onRemoveQueueItem(item.id)}
                            >
                              ×
                            </button>
                          )}
                        </div>
                      </div>

                      <div className="queue-progress-track">
                        <div
                          className={`queue-progress-fill ${isFailed ? 'is-failed' : ''}`}
                          style={{
                            width: `${Math.min(100, Math.max(0, item.progressPercent))}%`,
                          }}
                        />
                      </div>

                      <div className="queue-item-bottom">
                        <span className={`queue-stage-label ${isPending ? 'is-muted' : ''}`}>
                          {item.stageLabel}
                        </span>
                        <span className={`queue-detail-label ${isPending ? 'is-dim' : ''}`}>
                          {item.error ? item.error : item.detailMessage}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Modal Footer */}
        <div className="upload-modal-footer" data-node-id="178:1378">
          <button type="button" className="modal-cancel-btn" onClick={onClose}>
            {activeCount > 0 ? 'Close' : 'Cancel'}
          </button>
          <button
            type="button"
            className="modal-primary-btn"
            disabled={pendingCount === 0}
            onClick={onStartIndexing}
          >
            {activeCount > 0 && pendingCount === 0
              ? 'Indexing…'
              : `Start Indexing${pendingCount > 0 ? ` (${pendingCount})` : ''}`}
          </button>
        </div>
      </div>
    </div>
  );
};
