import React, { useState, useEffect, useRef, useMemo } from 'react';
import type {
  VideoItem,
  ActiveScreen,
  TimestampEntry,
  SearchHitItem,
  CorpusFolder,
  UploadQueueItem,
  UserProfile,
  PipelinePreferences,
} from './types';
import { INITIAL_VIDEOS, INITIAL_SEARCH_HITS } from './data';
import { MainHeader } from './components/MainHeader';
import { VideoList } from './components/VideoList';
import { VideoSearchLayout, type ScopeChip } from './components/VideoSearchLayout';
import { VideoPreview } from './components/VideoPreview';
import { UploadVideoModal } from './components/UploadVideoModal';
import { ManageCorpusDrawer } from './components/ManageCorpusDrawer';
import { LoginPage } from './components/LoginPage';
import { AuthGateModal } from './components/AuthGateModal';
import { SettingsModal } from './components/SettingsModal';
import { mockAuthService } from './services/auth';
import {
  videoApi,
  type BackendJobStatusResponse,
  type BackendSegmentSummary,
} from './services/api';

const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1';

function describeApiError(err: unknown): string {
  const anyErr = err as {
    response?: { status?: number; data?: { detail?: unknown } };
    message?: string;
  };
  const detail = anyErr?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (detail && typeof detail === 'object' && 'message' in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (anyErr?.response?.status) return `Server error (HTTP ${anyErr.response.status})`;
  return anyErr?.message || 'Backend unreachable';
}

function formatSecondsToTimeString(totalSecs: number): string {
  if (isNaN(totalSecs) || totalSecs < 0) return '00:00';
  const mins = Math.floor(totalSecs / 60);
  const secs = Math.floor(totalSecs % 60);
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

function mapBackendSegmentsToEntries(segments: BackendSegmentSummary[]): TimestampEntry[] {
  return segments.map((seg) => ({
    id: seg.segment_id,
    timestamp: formatSecondsToTimeString(seg.start_time),
    seconds: seg.start_time,
    endSeconds: seg.end_time,
    endTimestamp: formatSecondsToTimeString(seg.end_time),
    confidence: -1,
    text: seg.ocr_text_preview || 'Slide segment',
    thumbnailUrl: seg.keyframe_thumbnail_url,
    hasFigures: seg.has_figures,
  }));
}

function formatJobStage(status: BackendJobStatusResponse['status'], pct: number): string {
  const p = Math.round(pct);
  switch (status) {
    case 'queued':
      return 'Queued for processing';
    case 'segmenting':
      return `${p}% Segmenting slides`;
    case 'transcribing':
      return `${p}% Audio transcription`;
    case 'ocr':
      return `${p}% OCR indexing`;
    case 'figure_detection':
      return `${p}% Detecting figures`;
    case 'indexing':
      return `${p}% Building search index`;
    case 'completed':
      return '100% Indexed & ready';
    case 'failed':
      return 'Indexing failed';
    default:
      return `${p}% Processing`;
  }
}

export const App: React.FC = () => {
  const [routePath, setRoutePath] = useState<string>(() => window.location.pathname || '/');
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(() =>
    mockAuthService.getCurrentUser()
  );
  const [isAuthGateOpen, setIsAuthGateOpen] = useState<boolean>(
    () => !mockAuthService.getCurrentUser()
  );
  const [isSettingsModalOpen, setIsSettingsModalOpen] = useState<boolean>(false);
  const [pipelinePreferences, setPipelinePreferences] = useState<PipelinePreferences>(() =>
    mockAuthService.getPreferences()
  );

  const navigate = (path: string) => {
    if (window.location.pathname !== path) {
      window.history.pushState({}, '', path);
    }
    setRoutePath(path);
  };

  useEffect(() => {
    const onPopState = () => setRoutePath(window.location.pathname || '/');
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const [activeScreen, setActiveScreen] = useState<ActiveScreen>('input');
  const [folders, setFolders] = useState<CorpusFolder[]>([]);
  const [videos, setVideos] = useState<VideoItem[]>(USE_MOCK ? INITIAL_VIDEOS : []);
  const [selectedVideo, setSelectedVideo] = useState<VideoItem | null>(
    videos.length > 0 ? videos[0] : null
  );
  const [initialSeekSeconds, setInitialSeekSeconds] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  // Sidebar & Search States
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);
  const [searchResults, setSearchResults] = useState<SearchHitItem[]>(
    USE_MOCK ? INITIAL_SEARCH_HITS : []
  );
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [searchError, setSearchError] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState<boolean>(false);
  const latestSearchId = useRef(0);

  // Upload Modal & Queue States
  const [isUploadModalOpen, setIsUploadModalOpen] = useState<boolean>(false);
  const [uploadTargetFolderId, setUploadTargetFolderId] = useState<string>('');
  const [uploadQueue, setUploadQueue] = useState<UploadQueueItem[]>([]);
  const pollIntervalsRef = useRef<Map<string, number>>(new Map());

  const JOB_POLL_INTERVAL_MS = 10000;

  const stopJobPolling = (jobId: string) => {
    const id = pollIntervalsRef.current.get(jobId);
    if (id !== undefined) {
      window.clearInterval(id);
      pollIntervalsRef.current.delete(jobId);
    }
  };

  useEffect(() => {
    return () => {
      pollIntervalsRef.current.forEach((id) => window.clearInterval(id));
      pollIntervalsRef.current.clear();
    };
  }, []);

  // Manage Corpus Drawer State
  const [isCorpusDrawerOpen, setIsCorpusDrawerOpen] = useState<boolean>(false);

  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage((current) => (current === msg ? null : current));
    }, 3200);
  };

  // Initial Load: Fetch corpora and videos from backend
  useEffect(() => {
    let isMounted = true;
    async function loadInitialData() {
      const [corporaRes, videosRes] = await Promise.allSettled([
        videoApi.listCorpora(),
        videoApi.listVideos(),
      ]);

      if (!isMounted) return;

      if (corporaRes.status === 'fulfilled' && corporaRes.value.items) {
        const loadedFolders: CorpusFolder[] = corporaRes.value.items.map((c) => ({
          id: c.corpus_id,
          name: c.name,
          description: c.description,
          createdAt: c.created_at,
        }));
        setFolders(loadedFolders);
        if (loadedFolders.length > 0) {
          setUploadTargetFolderId((prev) => prev || loadedFolders[0].id);
        }
      }

      if (videosRes.status === 'fulfilled' && videosRes.value.items) {
        const loadedVideos: VideoItem[] = videosRes.value.items.map((item) => ({
          id: item.video_id,
          title: item.title,
          duration: formatSecondsToTimeString(item.duration),
          durationSecs: item.duration,
          status: item.status,
          corpusId: item.corpus_id,
          slideCount: item.slide_count,
          selected: item.status === 'ready',
          entries: [],
        }));

        const firstReady = loadedVideos.find((v) => v.status !== 'processing');
        if (firstReady) {
          setSelectedVideo(firstReady);
        } else if (loadedVideos.length > 0) {
          setSelectedVideo(loadedVideos[0]);
        }
        setVideos(loadedVideos);
      } else if (videosRes.status === 'rejected') {
        console.warn('Backend not currently reachable. Operating in local mode:', videosRes.reason);
      }
    }

    loadInitialData();
    return () => {
      isMounted = false;
    };
  }, []);

  // Compute Scope Chips from selected ready videos
  const scopeChips = useMemo<ScopeChip[]>(() => {
    const selectedReady = videos.filter(
      (v) => v.selected && !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'
    );
    if (selectedReady.length === 0) return [];

    const folderMap = new Map(folders.map((f) => [f.id, f.name]));
    const counts = new Map<string, { label: string; count: number }>();

    for (const v of selectedReady) {
      const hasKnownFolder = v.corpusId && folderMap.has(v.corpusId);
      const key = hasKnownFolder ? v.corpusId! : '__uncategorized__';
      const fullName = hasKnownFolder ? folderMap.get(v.corpusId!)! : 'Uncategorized';
      const shortLabel = fullName.split(' - ')[0] || fullName;
      const existing = counts.get(key);
      if (existing) {
        existing.count += 1;
      } else {
        counts.set(key, { label: shortLabel, count: 1 });
      }
    }

    return Array.from(counts.entries()).map(([key, val]) => ({
      key,
      label: val.label,
      count: val.count,
    }));
  }, [videos, folders]);

  // Video List Callbacks
  const handleSelectVideo = async (video: VideoItem) => {
    if (video.status === 'processing') {
      showToast(`"${video.title}" is still being indexed. Preview will be available once indexing finishes.`);
      return;
    }
    if (video.status === 'failed') {
      showToast(`Indexing failed for "${video.title}". Please try re-uploading.`);
      return;
    }

    let targetVideo: VideoItem = {
      ...video,
      entries: [],
    };

    if (!video.durationSecs && !video.isLocalOnly) {
      try {
        const details = await videoApi.getVideoDetails(video.id);
        targetVideo = {
          ...targetVideo,
          duration: formatSecondsToTimeString(details.duration),
          durationSecs: details.duration,
          slideCount: details.slide_count,
        };
        setVideos((prev) => prev.map((v) => (v.id === video.id ? targetVideo : v)));
      } catch (err) {
        console.warn('Could not fetch video details from backend:', err);
      }
    }

    setSelectedVideo(targetVideo);
    setInitialSeekSeconds(0);
    setActiveScreen('preview');
    showToast(`Opening preview: ${targetVideo.title}`);
  };

  const handleToggleCheck = (video: VideoItem) => {
    if (video.isLocalOnly) {
      showToast(`"${video.title}" is preview-only (backend offline) and cannot be searched.`);
      return;
    }
    if (video.status === 'processing' || video.status === 'failed') {
      showToast(`Cannot select "${video.title}" for search right now.`);
      return;
    }
    const willBeSelected = !video.selected;
    setVideos((prev) =>
      prev.map((v) => (v.id === video.id ? { ...v, selected: willBeSelected } : v))
    );
  };

  const handleToggleFolderCheck = (folderId: string | null) => {
    const folderIdSet = new Set(folders.map((f) => f.id));
    const matchesFolder = (v: VideoItem) =>
      folderId === null
        ? !v.corpusId || !folderIdSet.has(v.corpusId)
        : v.corpusId === folderId;

    const readyInFolder = videos.filter(
      (v) => matchesFolder(v) && !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'
    );
    if (readyInFolder.length === 0) return;

    const allChecked = readyInFolder.every((v) => v.selected);
    const nextState = !allChecked;

    setVideos((prev) =>
      prev.map((v) =>
        matchesFolder(v) && !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'
          ? { ...v, selected: nextState }
          : v
      )
    );
  };

  const handleDeleteVideo = async (video: VideoItem) => {
    const confirmed = window.confirm(
      `Are you sure you want to delete "${video.title}"? This action cannot be undone.`
    );
    if (!confirmed) return;

    if (!video.isLocalOnly) {
      try {
        await videoApi.deleteVideo(video.id);
      } catch (err) {
        console.error('Delete request failed:', err);
        showToast(`Could not delete "${video.title}": ${describeApiError(err)}`);
        return;
      }
    }
    if (video.jobId) {
      stopJobPolling(video.jobId);
    }
    setUploadQueue((prev) =>
      prev.filter((q) => q.videoId !== video.id && (!video.jobId || q.jobId !== video.jobId))
    );
    setVideos((prev) => prev.filter((v) => v.id !== video.id));
    if (selectedVideo?.id === video.id) {
      setSelectedVideo(null);
    }
    showToast(`Removed: ${video.title}`);
  };

  const handleToggleSelectAll = () => {
    const readyVideos = videos.filter(
      (v) => !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'
    );
    const allReadySelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);
    const nextState = !allReadySelected;
    setVideos((prev) =>
      prev.map((v) =>
        v.isLocalOnly || v.status === 'processing' || v.status === 'failed'
          ? { ...v, selected: false }
          : { ...v, selected: nextState }
      )
    );
    showToast(nextState ? 'Selected all ready lectures for search' : 'Deselected all lectures');
  };

  // Upload Queue Handlers
  const handleAddFilesToQueue = (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    const newItems: UploadQueueItem[] = files.map((file, idx) => ({
      id: `q-${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 6)}`,
      file,
      title: file.name.replace(/\.[^/.]+$/, ''),
      sizeBytes: file.size,
      corpusId: uploadTargetFolderId || undefined,
      status: 'pending',
      progressPercent: 0,
      stageLabel: 'Queued for audio extraction',
      detailMessage: 'Waiting',
    }));
    setUploadQueue((prev) => [...newItems, ...prev]);
  };

  const handleRemoveQueueItem = (itemId: string) => {
    setUploadQueue((prev) => prev.filter((q) => q.id !== itemId));
  };

  const handleChangeUploadFolder = (folderId: string) => {
    setUploadTargetFolderId(folderId);
    setUploadQueue((prev) =>
      prev.map((q) => (q.status === 'pending' ? { ...q, corpusId: folderId || undefined } : q))
    );
  };

  const uploadSingleQueueItem = async (item: UploadQueueItem) => {
    const localId = `upload-${item.id}`;
    const targetCorpusId = item.corpusId || uploadTargetFolderId || undefined;

    // Extract local duration metadata asynchronously
    let initialDurationStr = '00:00';
    let initialSecs = 0;
    const tempVideo = document.createElement('video');
    tempVideo.preload = 'metadata';
    const blobUrl = URL.createObjectURL(item.file);
    tempVideo.src = blobUrl;
    tempVideo.onloadedmetadata = () => {
      URL.revokeObjectURL(blobUrl);
      const totalSecs = Math.floor(tempVideo.duration);
      initialDurationStr = formatSecondsToTimeString(totalSecs);
      initialSecs = totalSecs;
      setVideos((prev) =>
        prev.map((v) =>
          v.id === localId || (item.videoId && v.id === item.videoId)
            ? { ...v, duration: initialDurationStr, durationSecs: initialSecs }
            : v
        )
      );
    };

    const newVideo: VideoItem = {
      id: localId,
      title: item.title,
      duration: 'Indexing…',
      file: item.file,
      sizeBytes: item.sizeBytes,
      corpusId: targetCorpusId,
      selected: false,
      status: 'processing',
      progressPercent: 5,
      entries: [],
    };

    setVideos((prev) => [newVideo, ...prev]);
    setUploadQueue((prev) =>
      prev.map((q) =>
        q.id === item.id
          ? {
              ...q,
              status: 'uploading',
              progressPercent: 8,
              stageLabel: 'Uploading video…',
              detailMessage: 'Sending to server',
            }
          : q
      )
    );

    try {
      const uploadRes = await videoApi.uploadVideo(item.file, item.title, targetCorpusId);
      const assignedId = uploadRes.video_id || localId;
      const jobId = uploadRes.job_id;

      setVideos((prev) =>
        prev.map((v) =>
          v.id === localId
            ? { ...v, id: assignedId, jobId, status: 'processing', progressPercent: 12 }
            : v
        )
      );

      setUploadQueue((prev) =>
        prev.map((q) =>
          q.id === item.id
            ? {
                ...q,
                videoId: assignedId,
                jobId,
                status: 'processing',
                progressPercent: 12,
                stageLabel: '12% Indexing started',
                detailMessage: 'Audio + OCR pipeline',
              }
            : q
        )
      );

      if (jobId) {
        stopJobPolling(jobId);
        const intervalId = window.setInterval(async () => {
          try {
            const statusRes = await videoApi.getJobStatus(jobId);
            const pct = Math.max(12, Math.min(100, statusRes.progress_percent ?? 0));
            const stageLabel = formatJobStage(statusRes.status, pct);
            const detailMsg = statusRes.detail_message || 'Processing…';

            if (statusRes.status === 'completed') {
              stopJobPolling(jobId);

              let fetchedEntries: TimestampEntry[] = [];
              let durationSecs = initialSecs;
              let durationStr = initialDurationStr;
              let slideCount: number | undefined;

              try {
                const details = await videoApi.getVideoDetails(assignedId);
                fetchedEntries = mapBackendSegmentsToEntries(details.segments || []);
                slideCount = details.slide_count;
                if (details.duration) {
                  durationSecs = Math.floor(details.duration);
                  durationStr = formatSecondsToTimeString(durationSecs);
                }
              } catch (e) {
                console.warn('Could not fetch segments immediately upon job completion:', e);
              }

              setVideos((prev) =>
                prev.map((v) =>
                  v.id === assignedId
                    ? {
                        ...v,
                        status: 'ready',
                        selected: true,
                        progressPercent: 100,
                        entries: fetchedEntries,
                        duration: durationStr,
                        durationSecs,
                        slideCount,
                      }
                    : v
                )
              );

              setUploadQueue((prev) =>
                prev.map((q) =>
                  q.id === item.id
                    ? {
                        ...q,
                        status: 'completed',
                        progressPercent: 100,
                        stageLabel: '100% Indexed & ready',
                        detailMessage: 'Completed',
                      }
                    : q
                )
              );

              showToast(`Lecture indexing ready: ${item.title}`);
            } else if (statusRes.status === 'failed') {
              stopJobPolling(jobId);
              setVideos((prev) =>
                prev.map((v) => (v.id === assignedId ? { ...v, status: 'failed' } : v))
              );
              setUploadQueue((prev) =>
                prev.map((q) =>
                  q.id === item.id
                    ? {
                        ...q,
                        status: 'failed',
                        stageLabel: 'Indexing failed',
                        error: statusRes.error || 'Pipeline error',
                      }
                    : q
                )
              );
              showToast(`Indexing failed for: ${item.title}`);
            } else {
              setVideos((prev) =>
                prev.map((v) =>
                  v.id === assignedId ? { ...v, progressPercent: pct, statusDetail: detailMsg } : v
                )
              );
              setUploadQueue((prev) =>
                prev.map((q) =>
                  q.id === item.id
                    ? {
                        ...q,
                        progressPercent: pct,
                        stageLabel,
                        detailMessage: detailMsg,
                      }
                    : q
                )
              );
            }
          } catch (pollErr) {
            const status = (pollErr as { response?: { status?: number } })?.response?.status;
            if (status === 404) {
              // Job no longer exists on the server (e.g. video deleted or DB reset):
              // stop polling and remove it from the active job queue.
              stopJobPolling(jobId);
              setUploadQueue((prev) => prev.filter((q) => q.id !== item.id && q.jobId !== jobId));
              setVideos((prev) =>
                prev.filter((v) => !(v.id === assignedId && v.status === 'processing'))
              );
            }
            // Otherwise keep polling on transient network blip
          }
        }, JOB_POLL_INTERVAL_MS);
        pollIntervalsRef.current.set(jobId, intervalId);
      }
    } catch (err) {
      const httpStatus = (err as { response?: { status?: number } })?.response?.status;
      const isBackendOffline = !httpStatus || httpStatus >= 500;

      if (isBackendOffline) {
        console.warn('Backend unreachable — keeping local file for preview-only mode:', err);
        setVideos((prev) =>
          prev.map((v) =>
            v.id === localId
              ? {
                  ...v,
                  status: 'ready',
                  isLocalOnly: true,
                  selected: false,
                  progressPercent: undefined,
                  duration: v.durationSecs ? v.duration : initialDurationStr,
                }
              : v
          )
        );
        setUploadQueue((prev) =>
          prev.map((q) =>
            q.id === item.id
              ? {
                  ...q,
                  videoId: localId,
                  status: 'completed',
                  progressPercent: 100,
                  stageLabel: 'Local preview ready',
                  detailMessage: 'Backend offline (preview only)',
                }
              : q
          )
        );
        showToast(`Backend offline — "${item.title}" added for preview only (search disabled).`);
        return;
      }

      const errMsg = describeApiError(err);
      console.warn('Upload failed:', err);
      setVideos((prev) =>
        prev.map((v) => (v.id === localId ? { ...v, status: 'failed' } : v))
      );
      setUploadQueue((prev) =>
        prev.map((q) =>
          q.id === item.id
            ? {
                ...q,
                status: 'failed',
                stageLabel: 'Upload failed',
                error: errMsg,
              }
            : q
        )
      );
      showToast(`Upload failed for "${item.title}": ${errMsg}`);
    }
  };

  const handleStartIndexing = () => {
    const pendingItems = uploadQueue.filter((q) => q.status === 'pending');
    if (pendingItems.length === 0) return;
    showToast(`Starting indexing for ${pendingItems.length} ${pendingItems.length === 1 ? 'lecture' : 'lectures'}…`);
    pendingItems.forEach((item) => {
      void uploadSingleQueueItem(item);
    });
  };

  // Manage Corpus Drawer Handlers
  const handleCreateFolder = async (name: string) => {
    try {
      const created = await videoApi.createCorpus(name);
      const newFolder: CorpusFolder = {
        id: created.corpus_id,
        name: created.name,
        description: created.description,
        createdAt: created.created_at,
      };
      setFolders((prev) => [...prev, newFolder]);
      setUploadTargetFolderId((prev) => prev || newFolder.id);
      showToast(`Created corpus folder: ${newFolder.name}`);
    } catch (err) {
      console.error('Failed to create corpus folder:', err);
      showToast(`Could not create folder: ${describeApiError(err)}`);
    }
  };

  const handleRenameFolder = (folderId: string, newName: string) => {
    setFolders((prev) => prev.map((f) => (f.id === folderId ? { ...f, name: newName } : f)));
    showToast(`Renamed folder to "${newName}"`);
  };

  const handleDeleteFolder = (folderId: string) => {
    const folder = folders.find((f) => f.id === folderId);
    const confirmed = window.confirm(
      `Remove folder "${folder?.name || folderId}"? Videos inside will move to Uncategorized.`
    );
    if (!confirmed) return;

    setFolders((prev) => prev.filter((f) => f.id !== folderId));
    setVideos((prev) =>
      prev.map((v) => (v.corpusId === folderId ? { ...v, corpusId: undefined } : v))
    );
    if (uploadTargetFolderId === folderId) {
      setUploadTargetFolderId('');
    }
    showToast(`Removed folder "${folder?.name || ''}"`);
  };

  const handleMergeFolder = (sourceFolderId: string, targetFolderId: string) => {
    const source = folders.find((f) => f.id === sourceFolderId);
    const target = folders.find((f) => f.id === targetFolderId);
    setVideos((prev) =>
      prev.map((v) => (v.corpusId === sourceFolderId ? { ...v, corpusId: targetFolderId } : v))
    );
    setFolders((prev) => prev.filter((f) => f.id !== sourceFolderId));
    showToast(`Merged "${source?.name}" into "${target?.name}"`);
  };

  const handleBulkMoveVideos = (sourceFolderId: string | null, targetFolderId: string | null) => {
    const folderIdSet = new Set(folders.map((f) => f.id));
    setVideos((prev) =>
      prev.map((v) => {
        const inSource =
          sourceFolderId === null
            ? !v.corpusId || !folderIdSet.has(v.corpusId)
            : v.corpusId === sourceFolderId;
        return inSource ? { ...v, corpusId: targetFolderId || undefined } : v;
      })
    );
    showToast('Moved lectures to target folder');
  };

  const handleExportFolder = (folderId: string | null, folderName: string) => {
    const folderIdSet = new Set(folders.map((f) => f.id));
    const items = videos.filter((v) =>
      folderId === null
        ? !v.corpusId || !folderIdSet.has(v.corpusId)
        : v.corpusId === folderId
    );
    const payload = {
      folder: folderName,
      exported_at: new Date().toISOString(),
      video_count: items.length,
      videos: items.map((v) => ({
        video_id: v.id,
        title: v.title,
        duration: v.duration,
        status: v.status,
      })),
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${folderName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-corpus.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast(`Exported ${folderName} metadata`);
  };

  // Search Engine Callbacks
  const handleSearch = async (queryText: string) => {
    setSearchQuery(queryText);
    setSearchError(null);

    const readyVideos = videos.filter(
      (v) => !v.isLocalOnly && v.status !== 'processing' && v.status !== 'failed'
    );
    if (readyVideos.length === 0) {
      showToast('No indexed lectures available yet. Preview-only videos cannot be searched.');
      setSearchResults([]);
      return;
    }

    const checkedReadyVideos = readyVideos.filter((v) => v.selected);
    if (checkedReadyVideos.length === 0) {
      showToast('Select at least one lecture in the sidebar to define your search scope.');
      setSearchResults([]);
      return;
    }

    const target =
      checkedReadyVideos.length === 1
        ? ({ type: 'video', id: checkedReadyVideos[0].id } as const)
        : ({ type: 'videos', ids: checkedReadyVideos.map((v) => v.id) } as const);

    const searchId = ++latestSearchId.current;
    setIsSearching(true);

    try {
      const searchRes = await videoApi.search(queryText, target, 10, 0.4);
      if (searchId !== latestSearchId.current) return;

      const mappedHits: SearchHitItem[] = searchRes.hits.map((h) => ({
        hitRank: h.hit_rank,
        videoId: h.video_id,
        videoTitle: h.video_title,
        segmentId: h.segment_id,
        timestamp: h.timestamp,
        endTimestamp: h.end_timestamp,
        confidence: h.confidence,
        reason: h.reason,
        matchedModalities: h.matched_modalities,
        keyframeThumbnailUrl: h.keyframe_thumbnail_url,
        evidence: {
          slideSnippet: h.slide_snippet,
          speechSnippet: h.speech_snippet,
        },
      }));

      setSearchResults(mappedHits);
      showToast(
        mappedHits.length > 0
          ? `Found ${mappedHits.length} matching ${mappedHits.length === 1 ? 'moment' : 'moments'}.`
          : 'No matching moments found.'
      );
    } catch (err) {
      if (searchId !== latestSearchId.current) return;
      if (USE_MOCK) {
        const lower = queryText.toLowerCase();
        const filtered = INITIAL_SEARCH_HITS.filter(
          (hit) =>
            hit.videoTitle.toLowerCase().includes(lower) ||
            hit.reason.toLowerCase().includes(lower)
        );
        setSearchResults(filtered);
        return;
      }
      const message = describeApiError(err);
      console.error('Search request failed:', err);
      setSearchResults([]);
      setSearchError(message);
      showToast(`Search failed: ${message}`);
    } finally {
      if (searchId === latestSearchId.current) setIsSearching(false);
    }
  };

  const handleSelectSearchResult = async (hit: SearchHitItem) => {
    const target = videos.find((v) => v.id === hit.videoId || v.title === hit.videoTitle);

    const matchingHitsForThisVideo = searchResults
      .filter((h) => h.videoId === hit.videoId || h.videoTitle === hit.videoTitle)
      .sort((a, b) => a.timestamp - b.timestamp);

    const entries: TimestampEntry[] = matchingHitsForThisVideo.map((h) => {
      const confPct = Math.round(h.confidence > 1 ? h.confidence : h.confidence * 100);
      return {
        id: h.segmentId,
        timestamp: formatSecondsToTimeString(h.timestamp),
        seconds: h.timestamp,
        endSeconds: h.endTimestamp,
        endTimestamp: h.endTimestamp ? formatSecondsToTimeString(h.endTimestamp) : undefined,
        confidence: confPct,
        text:
          h.reason ||
          h.evidence?.speechSnippet ||
          h.evidence?.slideSnippet ||
          'Matched query moment',
        thumbnailUrl: h.keyframeThumbnailUrl,
        evidence: h.evidence,
      };
    });

    let durationSecs = target?.durationSecs;
    let durationStr = target?.duration;
    if (!durationSecs && target) {
      try {
        const details = await videoApi.getVideoDetails(target.id);
        if (details.duration) {
          durationSecs = Math.floor(details.duration);
          durationStr = formatSecondsToTimeString(durationSecs);
        }
      } catch (err) {
        console.warn('Could not fetch video details from backend:', err);
      }
    }

    const fallbackDur = hit.endTimestamp || hit.timestamp + 60;
    const finalDurationSecs = durationSecs || fallbackDur;
    const finalDurationStr = durationStr || formatSecondsToTimeString(finalDurationSecs);

    const updatedTarget: VideoItem = target
      ? { ...target, duration: finalDurationStr, durationSecs: finalDurationSecs, entries }
      : {
          id: hit.videoId,
          title: hit.videoTitle,
          duration: finalDurationStr,
          durationSecs: finalDurationSecs,
          selected: true,
          entries,
        };

    setVideos((prev) => {
      const exists = prev.some((v) => v.id === updatedTarget.id);
      return exists
        ? prev.map((v) => (v.id === updatedTarget.id ? updatedTarget : v))
        : [updatedTarget, ...prev];
    });

    setSelectedVideo(updatedTarget);
    setInitialSeekSeconds(hit.timestamp);
    setActiveScreen('preview');
    showToast(`Jumped to [${formatSecondsToTimeString(hit.timestamp)}]: ${hit.videoTitle}`);
  };

  const requireAuth = (actionLabel: string): boolean => {
    if (currentUser) return true;
    setIsAuthGateOpen(true);
    showToast(`Sign in required to ${actionLabel}.`);
    return false;
  };

  const handleLoginSuccess = (user: UserProfile) => {
    setCurrentUser(user);
    setIsAuthGateOpen(false);
    navigate('/');
    showToast(`Signed in as ${user.name}`);
  };

  const handleLogout = () => {
    mockAuthService.logout();
    setCurrentUser(null);
    setIsSettingsModalOpen(false);
    setIsCorpusDrawerOpen(false);
    setIsUploadModalOpen(false);
    setIsAuthGateOpen(true);
    showToast('Signed out of workspace');
  };

  const handleSavePreferences = (prefs: PipelinePreferences) => {
    const saved = mockAuthService.savePreferences(prefs);
    setPipelinePreferences(saved);
    showToast('Saved pipeline & indexing preferences');
  };

  if (routePath === '/login') {
    return (
      <>
        {toastMessage && <div className="toast-notice">{toastMessage}</div>}
        <LoginPage
          onLoginSuccess={handleLoginSuccess}
          onExplorePreview={() => {
            setIsAuthGateOpen(false);
            navigate('/');
          }}
        />
      </>
    );
  }

  return (
    <>
      {toastMessage && <div className="toast-notice">{toastMessage}</div>}

      {activeScreen === 'input' || !selectedVideo ? (
        <div
          className="app-workspace-shell"
          data-node-id="176:630"
          data-name="Html → Body"
        >
          <MainHeader
            isAuthenticated={Boolean(currentUser)}
            onOpenManageCorpus={() => {
              if (requireAuth('manage corpus folders')) {
                setIsCorpusDrawerOpen(true);
              }
            }}
            onOpenSettings={() => setIsSettingsModalOpen(true)}
            onGoToLogin={() => navigate('/login')}
          />

          <div className="workspace-main-body" data-node-id="176:665">
            <VideoList
              videos={videos}
              folders={folders}
              activeVideoId={selectedVideo?.id}
              isCollapsed={isSidebarCollapsed}
              onToggleCollapse={() => setIsSidebarCollapsed((prev) => !prev)}
              onOpenUploadModal={() => {
                if (requireAuth('upload lecture videos')) {
                  setIsUploadModalOpen(true);
                }
              }}
              onSelectVideo={handleSelectVideo}
              onToggleCheck={handleToggleCheck}
              onToggleFolderCheck={handleToggleFolderCheck}
              onDeleteVideo={(video) => {
                if (requireAuth('delete lecture videos')) {
                  void handleDeleteVideo(video);
                }
              }}
              onToggleSelectAll={handleToggleSelectAll}
            />

            <VideoSearchLayout
              results={searchResults}
              videos={videos}
              folders={folders}
              scopeChips={scopeChips}
              query={searchQuery}
              errorMessage={searchError}
              isSearching={isSearching}
              onSearch={handleSearch}
              onSelectResult={handleSelectSearchResult}
            />
          </div>

          <UploadVideoModal
            isOpen={isUploadModalOpen}
            folders={folders}
            selectedFolderId={uploadTargetFolderId}
            queue={uploadQueue}
            onChangeFolderId={handleChangeUploadFolder}
            onAddFiles={handleAddFilesToQueue}
            onRemoveQueueItem={handleRemoveQueueItem}
            onStartIndexing={handleStartIndexing}
            onClose={() => setIsUploadModalOpen(false)}
          />

          <ManageCorpusDrawer
            isOpen={isCorpusDrawerOpen}
            folders={folders}
            videos={videos}
            onCreateFolder={handleCreateFolder}
            onRenameFolder={handleRenameFolder}
            onDeleteFolder={handleDeleteFolder}
            onMergeFolder={handleMergeFolder}
            onBulkMoveVideos={handleBulkMoveVideos}
            onExportFolder={handleExportFolder}
            onClose={() => setIsCorpusDrawerOpen(false)}
          />

          <SettingsModal
            isOpen={isSettingsModalOpen}
            user={currentUser}
            videos={videos}
            preferences={pipelinePreferences}
            onSavePreferences={handleSavePreferences}
            onLogout={handleLogout}
            onGoToLogin={() => {
              setIsSettingsModalOpen(false);
              navigate('/login');
            }}
            onClose={() => setIsSettingsModalOpen(false)}
          />

          <AuthGateModal
            isOpen={!currentUser && isAuthGateOpen}
            onGoToLogin={() => navigate('/login')}
            onExplorePreview={() => {
              setIsAuthGateOpen(false);
              showToast('Exploring in read-only preview mode');
            }}
          />
        </div>
      ) : (
        <VideoPreview
          video={selectedVideo}
          initialSeekSeconds={initialSeekSeconds}
          onBack={() => setActiveScreen('input')}
          onToast={showToast}
        />
      )}
    </>
  );
};

export default App;
