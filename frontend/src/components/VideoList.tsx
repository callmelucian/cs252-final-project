import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, RotateCw } from 'lucide-react';
import type { CorpusFolder, StageProgress, VideoItem } from '../types';
import { isSearchable, isServerVideo } from '../types';
import type { BackendSystemInfo } from '../services/api';
import uploadBtnSvg from '../assets/figma/upload-btn.svg';
import collapseSidebarSvg from '../assets/figma/collapse-sidebar.svg';
import filterSearchSvg from '../assets/figma/filter-search.svg';
import checkboxCheckSvg from '../assets/figma/checkbox-check.svg';
import chevronOpenSvg from '../assets/figma/chevron-open.svg';
import chevronClosedSvg from '../assets/figma/chevron-closed.svg';
import videoActiveSvg from '../assets/figma/video-active.svg';
import videoInactiveSvg from '../assets/figma/video-inactive.svg';
import itemCheckSvg from '../assets/figma/item-check.svg';
import itemTrashSvg from '../assets/figma/item-trash.svg';

export interface VideoListProps {
  videos: VideoItem[];
  folders: CorpusFolder[];
  activeVideoId?: string | null;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  onOpenUploadModal: () => void;
  onSelectVideo: (video: VideoItem) => void;
  onToggleCheck: (video: VideoItem) => void;
  onToggleFolderCheck: (folderId: string | null) => void;
  /** Drag-and-drop: move a lecture to another folder (null = Uncategorized). */
  onMoveVideo?: (video: VideoItem, folderId: string | null) => void;
  onDeleteVideo: (video: VideoItem) => void;
  /** Open the re-index dialog (reprocess / rebuild index) for a lecture. */
  onReprocessVideo?: (video: VideoItem) => void;
  onToggleSelectAll: () => void;
  /** Real storage numbers from the server (null when unknown). */
  storage?: BackendSystemInfo['storage'] | null;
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
const LEFT_EDGE_TRIGGER_PX = 64;

function stageAmount(st: StageProgress): string {
  if (st.status !== 'running') return '';
  if (st.unit === 'slides' && st.total) return ` ${Math.floor(st.done)}/${Math.floor(st.total)}`;
  return st.total ? ` ${st.percent}%` : '';
}

/** A video that can be checked for search: searchable on the server (not a local preview). */
function canSearch(video: VideoItem): boolean {
  return !video.isLocalOnly && isSearchable(video);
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

function formatBytes(totalBytes: number): string {
  if (totalBytes <= 0) return '0 MB';
  const gb = totalBytes / (1024 * 1024 * 1024);
  if (gb >= 1) return `${gb.toFixed(1)} GB`;
  const mb = totalBytes / (1024 * 1024);
  return `${Math.max(1, Math.round(mb))} MB`;
}

export const VideoList: React.FC<VideoListProps> = ({
  videos,
  folders,
  activeVideoId,
  isCollapsed = false,
  onToggleCollapse,
  onOpenUploadModal,
  onSelectVideo,
  onToggleCheck,
  onToggleFolderCheck,
  onMoveVideo,
  onDeleteVideo,
  onReprocessVideo,
  onToggleSelectAll,
  storage,
}) => {
  const [filterText, setFilterText] = useState('');
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});
  // Drag-and-drop between folders: the lecture being dragged and the folder under the pointer.
  const [draggedVideoId, setDraggedVideoId] = useState<string | null>(null);
  const [dropTargetKey, setDropTargetKey] = useState<string | null>(null);
  const [isNearLeftEdge, setIsNearLeftEdge] = useState(false);
  const draggedVideo = draggedVideoId ? videos.find((v) => v.id === draggedVideoId) ?? null : null;

  useEffect(() => {
    if (!isCollapsed || !onToggleCollapse) {
      setIsNearLeftEdge(false);
      return;
    }

    const handleMouseMove = (e: MouseEvent) => {
      setIsNearLeftEdge(e.clientX <= LEFT_EDGE_TRIGGER_PX);
    };

    const handleMouseLeave = () => {
      setIsNearLeftEdge(false);
    };

    window.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseleave', handleMouseLeave);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseleave', handleMouseLeave);
    };
  }, [isCollapsed, onToggleCollapse]);

  const readyVideos = useMemo(() => videos.filter(canSearch), [videos]);
  const allSelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);

  const normalizedFilter = filterText.trim().toLowerCase();

  const folderGroups = useMemo(() => {
    const folderIds = new Set(folders.map((f) => f.id));
    const groups: {
      id: string | null;
      key: string;
      name: string;
      canEdit?: boolean;
      items: VideoItem[];
    }[] = folders.map((f) => ({
      id: f.id,
      key: f.id,
      name: f.name,
      canEdit: f.canEdit,
      items: videos.filter((v) => v.corpusId === f.id),
    }));

    const uncategorizedItems = videos.filter((v) => !v.corpusId || !folderIds.has(v.corpusId));
    // While dragging, show Uncategorized even when empty so a lecture can be dropped there.
    if (uncategorizedItems.length > 0 || groups.length === 0 || draggedVideoId !== null) {
      groups.push({
        id: null,
        key: '__uncategorized__',
        name: 'Uncategorized',
        canEdit: true,
        items: uncategorizedItems,
      });
    }

    if (!normalizedFilter) return groups;

    return groups
      .map((g) => {
        const folderMatches = g.name.toLowerCase().includes(normalizedFilter);
        const matchingItems = folderMatches
          ? g.items
          : g.items.filter((v) => v.title.toLowerCase().includes(normalizedFilter));
        return { ...g, items: matchingItems };
      })
      .filter((g) => g.items.length > 0 || g.name.toLowerCase().includes(normalizedFilter));
  }, [folders, videos, normalizedFilter, draggedVideoId]);

  const endDrag = () => {
    setDraggedVideoId(null);
    setDropTargetKey(null);
  };

  const toggleFolderOpen = (key: string) => {
    setCollapsedFolders((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  // Lecture storage used against the server's configured soft app quota.
  const quotaBytes = storage?.quota_bytes ?? 0;
  const usedBytes = storage?.used_bytes ?? 0;
  const quotaFree = quotaBytes > 0 ? Math.max(0, quotaBytes - usedBytes) : 0;
  const capacityPct = quotaBytes > 0 ? Math.min(100, Math.round((usedBytes / quotaBytes) * 100)) : 0;
  const lectureCount = videos.filter((v) => !v.isLocalOnly).length;

  return (
    <>
      {isCollapsed && onToggleCollapse && (
        <button
          type="button"
          className={`sidebar-expand-fab ${isNearLeftEdge ? 'is-visible' : ''}`}
          title="Expand sidebar"
          aria-label="Expand sidebar"
          onClick={onToggleCollapse}
        >
          <img
            src={collapseSidebarSvg}
            width={14}
            height={14}
            style={{ transform: 'rotate(180deg)' }}
            alt=""
          />
        </button>
      )}

      <aside
        className={`left-sidebar ${isCollapsed ? 'is-collapsed' : ''}`}
        data-node-id="176:666"
        data-name="Aside - LeftSidebar"
      >
        {/* Top Action Bar */}
        <div className="sidebar-top-bar" data-node-id="176:667">
          <button
            type="button"
            className="sidebar-upload-btn"
            data-node-id="176:668"
            onClick={onOpenUploadModal}
          >
            <img src={uploadBtnSvg} width={14} height={14} alt="" />
            <span>Upload Video</span>
          </button>

          {onToggleCollapse && (
            <button
              type="button"
              className="sidebar-collapse-btn"
              data-node-id="176:675"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
              onClick={onToggleCollapse}
            >
              <img src={collapseSidebarSvg} width={14} height={14} alt="" />
            </button>
          )}
        </div>

        {/* Corpus Filter Search & Bulk Select */}
        <div className="sidebar-filter-section" data-node-id="176:678">
          <div className="sidebar-filter-input-wrap" data-node-id="176:679">
            <img
              src={filterSearchSvg}
              width={14}
              height={14}
              className="sidebar-filter-icon"
              alt=""
            />
            <input
              type="text"
              className="sidebar-filter-input"
              placeholder="Filter lectures..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              aria-label="Filter lectures"
            />
          </div>

          <div className="sidebar-select-all-row" data-node-id="176:686">
            <button
              type="button"
              className="sidebar-select-all-btn"
              onClick={onToggleSelectAll}
            >
              <span>Select all</span>
              <span className={`figma-checkbox ${allSelected ? 'is-checked' : ''}`}>
                {allSelected && <img src={checkboxCheckSvg} width={14} height={14} alt="" />}
              </span>
            </button>
          </div>
        </div>

        {/* Folder & Lecture Hierarchy */}
        <div className="sidebar-folder-list" data-node-id="176:696">
          {videos.length === 0 && folders.length === 0 ? (
            <div className="sidebar-empty-state">
              No lectures uploaded yet. Click <strong>Upload Video</strong> to begin.
            </div>
          ) : (
            folderGroups.map((group) => {
              const isOpen = normalizedFilter ? true : !collapsedFolders[group.key];
              const readyInGroup = group.items.filter(canSearch);
              const folderChecked =
                readyInGroup.length > 0 && readyInGroup.every((v) => v.selected);
              // A folder accepts the dragged lecture if it is editable and doesn't already hold it.
              const canDrop =
                !!draggedVideo &&
                group.canEdit !== false &&
                !group.items.some((v) => v.id === draggedVideo.id);
              const isDropTarget = canDrop && dropTargetKey === group.key;

              return (
                <div
                  key={group.key}
                  className={`corpus-folder-card ${isOpen ? 'is-open' : ''} ${
                    isDropTarget ? 'is-drop-target' : ''
                  }`}
                  data-node-id={`folder-${group.key}`}
                  onDragOver={(e) => {
                    if (!canDrop) return;
                    e.preventDefault();
                    e.dataTransfer.dropEffect = 'move';
                    if (dropTargetKey !== group.key) setDropTargetKey(group.key);
                  }}
                  onDragLeave={(e) => {
                    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                      setDropTargetKey((k) => (k === group.key ? null : k));
                    }
                  }}
                  onDrop={(e) => {
                    e.preventDefault();
                    const video = draggedVideo;
                    endDrag();
                    if (video && canDrop) onMoveVideo?.(video, group.id);
                  }}
                >
                  <div
                    className="corpus-folder-header"
                    onClick={() => toggleFolderOpen(group.key)}
                  >
                    <div className="corpus-folder-header-left">
                      <span className={`folder-chevron ${isOpen ? 'is-open' : ''}`}>
                        <img
                          src={isOpen ? chevronOpenSvg : chevronClosedSvg}
                          width={12}
                          height={12}
                          alt=""
                        />
                      </span>
                      <span className="corpus-folder-name">{group.name}</span>
                      <span className="corpus-folder-count">{group.items.length}</span>
                    </div>

                    <button
                      type="button"
                      className={`figma-checkbox ${folderChecked ? 'is-checked' : ''}`}
                      title={`Toggle selection for ${group.name}`}
                      aria-label={`Select all videos in ${group.name}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleFolderCheck(group.id);
                      }}
                    >
                      {folderChecked && <img src={checkboxCheckSvg} width={14} height={14} alt="" />}
                    </button>
                  </div>

                  {isOpen && (
                    <div className="corpus-folder-items">
                      {group.items.length === 0 ? (
                        <div className="corpus-folder-empty">No lectures in this folder</div>
                      ) : (
                        group.items.map((video) => {
                          const isProcessing = video.status === 'processing';
                          const isFailed = video.status === 'failed';
                          const isLocalOnly = !!video.isLocalOnly;
                          const isActive = activeVideoId === video.id;
                          const canEditVideo = video.canEdit !== false;
                          const searchable = canSearch(video);
                          const missingModalities =
                            video.status === 'ready' && !isLocalOnly && video.indexedModalities
                              ? ['visual', 'asr', 'ocr'].filter(
                                  (m) => !video.indexedModalities?.includes(m as 'visual')
                                )
                              : [];
                          const percent = video.progress?.percent ?? video.progressPercent;

                          return (
                            <div
                              key={video.id}
                              className={`sidebar-lecture-item ${video.selected ? 'is-selected' : ''} ${
                                isActive ? 'is-active' : ''
                              } ${isProcessing ? 'is-processing' : ''} ${isFailed ? 'is-failed' : ''} ${
                                draggedVideoId === video.id ? 'is-dragging' : ''
                              }`}
                              onClick={() => onSelectVideo(video)}
                              draggable={!!onMoveVideo && canEditVideo}
                              title={
                                onMoveVideo && canEditVideo
                                  ? 'Drag to another folder to move it'
                                  : undefined
                              }
                              onDragStart={(e) => {
                                if (!canEditVideo) return;
                                e.dataTransfer.effectAllowed = 'move';
                                e.dataTransfer.setData('text/plain', video.title);
                                setDraggedVideoId(video.id);
                              }}
                              onDragEnd={endDrag}
                            >
                              <div className="lecture-item-left">
                                <div className="lecture-item-icon-box">
                                  <img
                                    src={video.selected ? videoActiveSvg : videoInactiveSvg}
                                    width={14}
                                    height={14}
                                    alt=""
                                  />
                                </div>
                                <div className="lecture-item-meta">
                                  <span className="lecture-item-title" title={video.title}>
                                    {video.title}
                                  </span>
                                  <span className="lecture-item-duration">
                                    {isProcessing ? (
                                      <>
                                        <span className="lecture-item-status-processing">
                                          {typeof percent === 'number' ? `Indexing ${percent}%` : 'Indexing…'}
                                        </span>
                                        {searchable && (
                                          <span
                                            className="status-badge partial"
                                            title={`Searchable now with: ${(video.indexedModalities ?? [])
                                              .map((m) => MODALITY_NAMES[m])
                                              .join(', ')}. Results are partial until indexing finishes.`}
                                          >
                                            Searchable · partial
                                          </span>
                                        )}
                                      </>
                                    ) : isFailed ? (
                                      <span className="lecture-item-status-failed">
                                        <AlertTriangle size={11} />
                                        Failed
                                      </span>
                                    ) : isLocalOnly ? (
                                      `${video.duration} · Preview only`
                                    ) : (
                                      <>
                                        {video.duration}
                                        {missingModalities.length > 0 && (
                                          <span
                                            className="lecture-item-status-warning"
                                            title={`Indexed without ${missingModalities
                                              .map((m) => MODALITY_NAMES[m])
                                              .join(', ')} (a processing stage failed). Reprocess to retry.`}
                                          >
                                            <AlertTriangle size={11} />
                                            Partial
                                          </span>
                                        )}
                                      </>
                                    )}
                                  </span>
                                  {isProcessing && <IndexingProgressView video={video} />}
                                </div>
                              </div>

                              <div className="lecture-item-actions">
                                <button
                                  type="button"
                                  className={`lecture-action-btn check-btn ${
                                    video.selected ? 'is-checked' : ''
                                  }`}
                                  title={
                                    isLocalOnly
                                      ? 'Preview only — backend offline (search disabled)'
                                      : isFailed
                                      ? 'Indexing failed'
                                      : !searchable
                                      ? 'Not searchable yet'
                                      : video.selected
                                      ? 'Exclude from search scope'
                                      : 'Include in search scope'
                                  }
                                  disabled={!searchable}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    onToggleCheck(video);
                                  }}
                                >
                                  {video.selected && (
                                    <img src={itemCheckSvg} width={12} height={12} alt="" />
                                  )}
                                </button>

                                {canEditVideo && onReprocessVideo && (
                                  <button
                                    type="button"
                                    className="lecture-action-btn reprocess-btn"
                                    title={
                                      isLocalOnly
                                        ? 'Preview only — backend offline'
                                        : !isServerVideo(video)
                                        ? 'Upload failed — remove it and upload again'
                                        : isProcessing
                                        ? 'Indexing in progress'
                                        : isFailed || missingModalities.length > 0
                                        ? 'Retry indexing (reprocess)'
                                        : 'Reprocess or rebuild index'
                                    }
                                    aria-label={`Re-index ${video.title}`}
                                    disabled={isProcessing || !isServerVideo(video)}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      onReprocessVideo(video);
                                    }}
                                  >
                                    <RotateCw size={12} />
                                  </button>
                                )}

                                {canEditVideo && (
                                  <button
                                    type="button"
                                    className="lecture-action-btn delete-btn"
                                    title="Delete lecture"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      onDeleteVideo(video);
                                    }}
                                  >
                                    <img src={itemTrashSvg} width={12} height={12} alt="" />
                                  </button>
                                )}
                              </div>
                            </div>
                          );
                        })
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* Bottom Sidebar Storage */}
        <div className="sidebar-capacity-footer" data-node-id="176:808">
          <div className="capacity-header">
            <span className="capacity-label">Storage</span>
            <span
              className="capacity-value"
              title={quotaBytes > 0 ? `${formatBytes(quotaFree)} free of ${formatBytes(quotaBytes)} app quota` : undefined}
            >
              {lectureCount} {lectureCount === 1 ? 'lecture' : 'lectures'}
              {storage
                ? quotaBytes > 0
                  ? ` · ${formatBytes(usedBytes)} / ${formatBytes(quotaBytes)}`
                  : ` · ${formatBytes(usedBytes)}`
                : ''}
            </span>
          </div>
          <div className="capacity-track" title={quotaBytes > 0 ? `App quota ${capacityPct}% used` : undefined}>
            <div className="capacity-fill" style={{ width: `${capacityPct}%` }} />
          </div>
        </div>
      </aside>
    </>
  );
};
