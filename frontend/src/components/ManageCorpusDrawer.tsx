import React, { useMemo, useState } from 'react';
import type { CorpusFolder, VideoItem } from '../types';

export interface ManageCorpusDrawerProps {
  isOpen: boolean;
  folders: CorpusFolder[];
  videos: VideoItem[];
  onCreateFolder: (name: string) => Promise<void>;
  onRenameFolder: (folderId: string, newName: string) => void | Promise<void>;
  onDeleteFolder: (folderId: string) => void | Promise<void>;
  onMergeFolder: (sourceFolderId: string, targetFolderId: string) => void | Promise<void>;
  onBulkMoveVideos: (sourceFolderId: string | null, targetFolderId: string | null) => void | Promise<void>;
  onExportFolder: (folderId: string | null, folderName: string) => void;
  onClose: () => void;
}

function formatHoursMinutes(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  return `${hrs.toString().padStart(2, '0')}h ${mins.toString().padStart(2, '0')}m`;
}

export const ManageCorpusDrawer: React.FC<ManageCorpusDrawerProps> = ({
  isOpen,
  folders,
  videos,
  onCreateFolder,
  onRenameFolder,
  onDeleteFolder,
  onMergeFolder,
  onBulkMoveVideos,
  onExportFolder,
  onClose,
}) => {
  const [isCreating, setIsCreating] = useState(false);
  const [newFolderName, setNewFolderName] = useState('');
  const [isSubmittingCreate, setIsSubmittingCreate] = useState(false);

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');

  const [movingKey, setMovingKey] = useState<string | null>(null);
  const [moveTargetId, setMoveTargetId] = useState<string>('');

  const [mergingId, setMergingId] = useState<string | null>(null);
  const [mergeTargetId, setMergeTargetId] = useState<string>('');

  const stats = useMemo(() => {
    const totalSecs = videos.reduce((sum, v) => sum + (v.durationSecs || 0), 0);
    const totalSlides = videos.reduce((sum, v) => sum + (v.slideCount || v.entries?.length || 0), 0);
    const estimatedOcrLines = totalSlides > 0 ? totalSlides * 24 : 0;
    const anyProcessing = videos.some((v) => v.status === 'processing');
    return {
      totalDurationLabel: formatHoursMinutes(totalSecs),
      ocrLinesLabel: estimatedOcrLines.toLocaleString() + ' lines',
      embeddingsStatus: anyProcessing ? 'Indexing' : 'Synced',
    };
  }, [videos]);

  const folderEntries = useMemo(() => {
    const folderIdSet = new Set(folders.map((f) => f.id));
    const list: {
      key: string;
      id: string | null;
      name: string;
      canEdit?: boolean;
      items: VideoItem[];
      totalSecs: number;
      statusLabel: 'Indexed' | 'Partial' | 'Empty';
    }[] = folders.map((f) => {
      const items = videos.filter((v) => v.corpusId === f.id);
      const totalSecs = items.reduce((s, v) => s + (v.durationSecs || 0), 0);
      const readyCount = items.filter((v) => v.status === 'ready').length;
      const statusLabel =
        items.length === 0 ? 'Empty' : readyCount === items.length ? 'Indexed' : 'Partial';
      return {
        key: f.id,
        id: f.id,
        name: f.name,
        canEdit: f.canEdit,
        items,
        totalSecs,
        statusLabel,
      };
    });

    const uncategorized = videos.filter((v) => !v.corpusId || !folderIdSet.has(v.corpusId));
    const uncatSecs = uncategorized.reduce((s, v) => s + (v.durationSecs || 0), 0);
    const uncatReady = uncategorized.filter((v) => v.status === 'ready').length;
    list.push({
      key: '__uncategorized__',
      id: null,
      name: 'Uncategorized Uploads',
      canEdit: true,
      items: uncategorized,
      totalSecs: uncatSecs,
      statusLabel:
        uncategorized.length === 0
          ? 'Empty'
          : uncatReady === uncategorized.length
          ? 'Indexed'
          : 'Partial',
    });

    return list;
  }, [folders, videos]);

  if (!isOpen) return null;

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newFolderName.trim();
    if (!trimmed || isSubmittingCreate) return;
    setIsSubmittingCreate(true);
    try {
      await onCreateFolder(trimmed);
      setNewFolderName('');
      setIsCreating(false);
    } finally {
      setIsSubmittingCreate(false);
    }
  };

  return (
    <div
      className="drawer-backdrop"
      data-node-id="178:2550"
      data-name="Manage Corpus Folders Drawer"
      role="dialog"
      aria-modal="true"
      aria-labelledby="corpus-drawer-title"
      onClick={onClose}
    >
      <div className="corpus-drawer-panel" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="corpus-drawer-header">
          <h3 id="corpus-drawer-title" className="corpus-drawer-title">
            Manage Corpus Folders
          </h3>
          <div className="corpus-drawer-header-actions">
            <button
              type="button"
              className="new-folder-btn"
              onClick={() => setIsCreating((prev) => !prev)}
            >
              + New Folder
            </button>
            <button
              type="button"
              className="modal-close-btn"
              aria-label="Close corpus manager"
              onClick={onClose}
            >
              ×
            </button>
          </div>
        </div>

        {/* Inline New Folder Form */}
        {isCreating && (
          <form className="new-folder-inline-form" onSubmit={handleCreateSubmit}>
            <input
              type="text"
              className="drawer-inline-input"
              placeholder="e.g. CS 101 - Discrete Math"
              value={newFolderName}
              onChange={(e) => setNewFolderName(e.target.value)}
              autoFocus
            />
            <button
              type="submit"
              className="drawer-inline-save-btn"
              disabled={!newFolderName.trim() || isSubmittingCreate}
            >
              {isSubmittingCreate ? 'Creating…' : 'Create'}
            </button>
            <button
              type="button"
              className="drawer-inline-cancel-btn"
              onClick={() => {
                setIsCreating(false);
                setNewFolderName('');
              }}
            >
              Cancel
            </button>
          </form>
        )}

        {/* Stats Row */}
        <div className="corpus-stats-grid">
          <div className="corpus-stat-card">
            <span className="corpus-stat-label">TOTAL DURATION</span>
            <span className="corpus-stat-value">{stats.totalDurationLabel}</span>
          </div>
          <div className="corpus-stat-card">
            <span className="corpus-stat-label">OCR TEXT COUNT</span>
            <span className="corpus-stat-value">{stats.ocrLinesLabel}</span>
          </div>
          <div className="corpus-stat-card">
            <span className="corpus-stat-label">EMBEDDINGS</span>
            <span className="corpus-stat-value corpus-stat-synced">
              <span className="synced-dot" />
              {stats.embeddingsStatus}
            </span>
          </div>
        </div>

        {/* Folder Cards */}
        <div className="corpus-drawer-list">
          {folderEntries.map((entry) => {
            const isUncategorized = entry.id === null;
            const canEditFolder = entry.canEdit !== false;
            const isRenaming = renamingId === entry.key;
            const isMoving = movingKey === entry.key;
            const isMerging = mergingId === entry.key;

            return (
              <div key={entry.key} className="drawer-folder-card">
                <div className="drawer-folder-top">
                  <div className="drawer-folder-info">
                    {isRenaming && entry.id ? (
                      <form
                        className="drawer-rename-form"
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (renameValue.trim()) {
                            onRenameFolder(entry.id!, renameValue.trim());
                          }
                          setRenamingId(null);
                        }}
                      >
                        <input
                          type="text"
                          className="drawer-inline-input"
                          value={renameValue}
                          onChange={(e) => setRenameValue(e.target.value)}
                          autoFocus
                        />
                        <button type="submit" className="drawer-inline-save-btn">
                          Save
                        </button>
                      </form>
                    ) : (
                      <h4 className="drawer-folder-name">{entry.name}</h4>
                    )}
                    <p className="drawer-folder-meta">
                      {entry.items.length} {entry.items.length === 1 ? 'video' : 'videos'} •{' '}
                      {formatHoursMinutes(entry.totalSecs)} total
                    </p>
                  </div>

                  <span
                    className={`drawer-status-pill ${
                      entry.statusLabel === 'Partial' ? 'is-partial' : ''
                    }`}
                  >
                    {entry.statusLabel}
                  </span>
                </div>

                {/* Inline Bulk-Move / Merge Selector */}
                {isMoving && (
                  <div className="drawer-subaction-bar">
                    <span className="drawer-subaction-label">Move all videos to:</span>
                    <select
                      className="drawer-inline-select"
                      value={moveTargetId}
                      onChange={(e) => setMoveTargetId(e.target.value)}
                    >
                      <option value="">Uncategorized Uploads</option>
                      {folders
                        .filter((f) => f.id !== entry.id)
                        .map((f) => (
                          <option key={f.id} value={f.id}>
                            {f.name}
                          </option>
                        ))}
                    </select>
                    <button
                      type="button"
                      className="drawer-inline-save-btn"
                      onClick={() => {
                        onBulkMoveVideos(entry.id, moveTargetId || null);
                        setMovingKey(null);
                      }}
                    >
                      Move
                    </button>
                    <button
                      type="button"
                      className="drawer-inline-cancel-btn"
                      onClick={() => setMovingKey(null)}
                    >
                      Cancel
                    </button>
                  </div>
                )}

                {isMerging && entry.id && (
                  <div className="drawer-subaction-bar">
                    <span className="drawer-subaction-label">Merge into:</span>
                    <select
                      className="drawer-inline-select"
                      value={mergeTargetId}
                      onChange={(e) => setMergeTargetId(e.target.value)}
                    >
                      {folders
                        .filter((f) => f.id !== entry.id)
                        .map((f) => (
                          <option key={f.id} value={f.id}>
                            {f.name}
                          </option>
                        ))}
                    </select>
                    <button
                      type="button"
                      className="drawer-inline-save-btn"
                      disabled={!mergeTargetId}
                      onClick={() => {
                        if (mergeTargetId) {
                          onMergeFolder(entry.id!, mergeTargetId);
                        }
                        setMergingId(null);
                      }}
                    >
                      Merge
                    </button>
                    <button
                      type="button"
                      className="drawer-inline-cancel-btn"
                      onClick={() => setMergingId(null)}
                    >
                      Cancel
                    </button>
                  </div>
                )}

                {/* Action Buttons Row */}
                <div className="drawer-folder-actions">
                  <div className="drawer-folder-actions-left">
                    <button
                      type="button"
                      className="drawer-action-btn"
                      disabled={isUncategorized || !canEditFolder}
                      onClick={() => {
                        setRenamingId(entry.key);
                        setRenameValue(entry.name);
                      }}
                    >
                      Rename
                    </button>
                    <button
                      type="button"
                      className="drawer-action-btn"
                      disabled={isUncategorized || !canEditFolder || folders.filter((f) => f.canEdit !== false).length < 2}
                      onClick={() => {
                        const firstOther = folders.find((f) => f.id !== entry.id && f.canEdit !== false);
                        setMergeTargetId(firstOther?.id || '');
                        setMergingId(isMerging ? null : entry.key);
                        setMovingKey(null);
                      }}
                    >
                      Merge
                    </button>
                    <button
                      type="button"
                      className="drawer-action-btn"
                      disabled={entry.items.filter((v) => v.canEdit !== false).length === 0}
                      onClick={() => {
                        const firstOther = folders.find((f) => f.id !== entry.id && f.canEdit !== false);
                        setMoveTargetId(firstOther?.id || '');
                        setMovingKey(isMoving ? null : entry.key);
                        setMergingId(null);
                      }}
                    >
                      Bulk-Move Videos
                    </button>
                    <button
                      type="button"
                      className="drawer-action-btn"
                      onClick={() => onExportFolder(entry.id, entry.name)}
                    >
                      Export
                    </button>
                  </div>

                  <button
                    type="button"
                    className="drawer-action-btn drawer-delete-btn"
                    disabled={isUncategorized || !canEditFolder}
                    onClick={() => {
                      if (entry.id) onDeleteFolder(entry.id);
                    }}
                  >
                    Delete
                  </button>
                </div>
              </div>
            );
          })}
        </div>

        {/* Footer */}
        <div className="corpus-drawer-footer">
          <button type="button" className="modal-primary-btn" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
