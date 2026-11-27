import React, { useMemo, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import type { CorpusFolder, VideoItem } from '../types';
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
  onDeleteVideo: (video: VideoItem) => void;
  onToggleSelectAll: () => void;
}

const MAX_CAPACITY_VIDEOS = 20;

function formatTotalSize(videos: VideoItem[]): string {
  const totalBytes = videos.reduce((sum, v) => {
    if (v.sizeBytes && v.sizeBytes > 0) return sum + v.sizeBytes;
    // Estimate ~18 MB/min if backend doesn't return file size
    const mins = (v.durationSecs || 0) / 60;
    return sum + mins * 18 * 1024 * 1024;
  }, 0);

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
  onDeleteVideo,
  onToggleSelectAll,
}) => {
  const [filterText, setFilterText] = useState('');
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});

  const readyVideos = useMemo(
    () => videos.filter((v) => !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'),
    [videos]
  );
  const allSelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);

  const normalizedFilter = filterText.trim().toLowerCase();

  const folderGroups = useMemo(() => {
    const folderIds = new Set(folders.map((f) => f.id));
    const groups: { id: string | null; key: string; name: string; items: VideoItem[] }[] = folders.map((f) => ({
      id: f.id,
      key: f.id,
      name: f.name,
      items: videos.filter((v) => v.corpusId === f.id),
    }));

    const uncategorizedItems = videos.filter((v) => !v.corpusId || !folderIds.has(v.corpusId));
    if (uncategorizedItems.length > 0 || groups.length === 0) {
      groups.push({
        id: null,
        key: '__uncategorized__',
        name: 'Uncategorized',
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
  }, [folders, videos, normalizedFilter]);

  const toggleFolderOpen = (key: string) => {
    setCollapsedFolders((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  const capacityPct = Math.min(100, Math.round((videos.length / MAX_CAPACITY_VIDEOS) * 100));
  const capacitySizeStr = formatTotalSize(videos);

  return (
    <>
      {isCollapsed && onToggleCollapse && (
        <button
          type="button"
          className="sidebar-expand-fab"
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
              const readyInGroup = group.items.filter(
                (v) => !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'
              );
              const folderChecked =
                readyInGroup.length > 0 && readyInGroup.every((v) => v.selected);

              return (
                <div
                  key={group.key}
                  className={`corpus-folder-card ${isOpen ? 'is-open' : ''}`}
                  data-node-id={`folder-${group.key}`}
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

                          return (
                            <div
                              key={video.id}
                              className={`sidebar-lecture-item ${video.selected ? 'is-selected' : ''} ${
                                isActive ? 'is-active' : ''
                              } ${isProcessing ? 'is-processing' : ''} ${isFailed ? 'is-failed' : ''}`}
                              onClick={() => onSelectVideo(video)}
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
                                      <span className="lecture-item-status-processing">
                                        {typeof video.progressPercent === 'number'
                                          ? `Indexing ${video.progressPercent}%`
                                          : 'Indexing…'}
                                      </span>
                                    ) : isFailed ? (
                                      <span className="lecture-item-status-failed">
                                        <AlertTriangle size={11} />
                                        Failed
                                      </span>
                                    ) : isLocalOnly ? (
                                      `${video.duration} · Preview only`
                                    ) : (
                                      video.duration
                                    )}
                                  </span>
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
                                      : video.selected
                                      ? 'Exclude from search scope'
                                      : 'Include in search scope'
                                  }
                                  disabled={isProcessing || isFailed || isLocalOnly}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    onToggleCheck(video);
                                  }}
                                >
                                  {video.selected && (
                                    <img src={itemCheckSvg} width={12} height={12} alt="" />
                                  )}
                                </button>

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
            <span className="capacity-label">Corpus Capacity</span>
            <span className="capacity-value">
              {videos.length} / {MAX_CAPACITY_VIDEOS} ({capacitySizeStr})
            </span>
          </div>
          <div className="capacity-track">
            <div className="capacity-fill" style={{ width: `${capacityPct}%` }} />
          </div>
        </div>
      </aside>
    </>
  );
};
