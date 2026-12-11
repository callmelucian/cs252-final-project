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
  IndexingProgress,
  NotebookDetail,
  NotebookMoment,
  NotebookSummary,
  StudyNote,
} from './types';
import { isSearchable, isServerVideo, LOCAL_UPLOAD_ID_PREFIX, momentKey } from './types';
import { INITIAL_VIDEOS, INITIAL_SEARCH_HITS } from './data';
import { MainHeader } from './components/MainHeader';
import { VideoList } from './components/VideoList';
import { VideoSearchLayout, type ScopeChip } from './components/VideoSearchLayout';
import { VideoPreview } from './components/VideoPreview';
import { UploadVideoModal } from './components/UploadVideoModal';
import { ManageCorpusDrawer } from './components/ManageCorpusDrawer';
import { LoginPage } from './components/LoginPage';
import { SettingsModal } from './components/SettingsModal';
import { ReprocessModal } from './components/ReprocessModal';
import { NotebooksDrawer } from './components/NotebooksDrawer';
import { StudyNoteModal } from './components/StudyNoteModal';
import { authService } from './services/auth';
import { AddToNotebookMenu } from './components/AddToNotebookMenu';
import { LectureOutline, OutlineToggle } from './components/lecture-outline/LectureOutline';
import {
  notebookApi,
  registerUnauthorizedHandler,
  videoApi,
  watchJob,
  TERMINAL_JOB_STATUSES,
  type BackendAuthConfig,
  type BackendHardwareInfo,
  type BackendIndexState,
  type BackendJobStatusResponse,
  type BackendNotebook,
  type BackendNotebookItem,
  type BackendOutlineMoment,
  type BackendStudyNote,
  type BackendSegmentSummary,
  type BackendSystemInfo,
  type EffortLevel,
} from './services/api';

const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1';
type MomentToSave = Pick<SearchHitItem,
  'videoId' | 'videoTitle' | 'segmentId' | 'timestamp' | 'endTimestamp' | 'reason' | 'evidence'>;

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
    case 'visual_indexing':
      return `${p}% Indexing slide images`;
    case 'transcribing':
      return `${p}% Audio transcription`;
    case 'ocr':
      return `${p}% OCR indexing`;
    case 'figure_detection':
      return `${p}% Detecting figures`;
    case 'indexing':
    case 'finalizing':
      return `${p}% Building search index`;
    case 'completed':
      return '100% Indexed & ready';
    case 'completed_with_errors':
      return '100% Indexed with errors';
    case 'failed':
      return 'Indexing failed';
    default:
      return `${p}% Processing`;
  }
}

function indexStateFromBackend(state: BackendIndexState): Partial<VideoItem> {
  return {
    searchable: state.searchable,
    indexedModalities: state.indexed_modalities,
    ocrSlidesIndexed: state.ocr_slides_indexed,
  };
}

function progressFromJob(job: BackendJobStatusResponse): IndexingProgress {
  return {
    jobStatus: job.status,
    percent: job.progress_percent,
    detail: job.detail_message,
    stages: (job.stages || []).map((st) => ({
      stage: st.stage,
      status: st.status,
      percent: st.progress_percent,
      done: st.done,
      total: st.total ?? undefined,
      unit: st.unit ?? undefined,
      message: st.message ?? undefined,
      error: st.error ?? undefined,
    })),
    effort: job.effort ?? undefined,
    cpuThreads: job.cpu_threads?.total,
  };
}

function notebookFromBackend(nb: BackendNotebook): NotebookSummary {
  return {
    id: nb.notebook_id,
    name: nb.name,
    description: nb.description ?? undefined,
    itemCount: nb.item_count,
    updatedAt: nb.updated_at,
    studyNote: nb.study_note
      ? {
          engine: nb.study_note.engine,
          aiGenerated: nb.study_note.ai_generated,
          generatedAt: nb.study_note.generated_at,
          itemCount: nb.study_note.item_count,
        }
      : undefined,
  };
}

function momentFromBackend(it: BackendNotebookItem): NotebookMoment {
  return {
    id: it.item_id,
    notebookId: it.notebook_id,
    videoId: it.video_id,
    videoTitle: it.video_title,
    segmentId: it.segment_id ?? undefined,
    timestamp: it.timestamp,
    endTimestamp: it.end_timestamp,
    thumbnailUrl: it.keyframe_thumbnail_url ?? undefined,
    query: it.query ?? undefined,
    reason: it.reason ?? undefined,
    slideSnippet: it.slide_snippet ?? undefined,
    speechSnippet: it.speech_snippet ?? undefined,
    addedAt: it.added_at,
  };
}

function studyNoteFromBackend(n: BackendStudyNote): StudyNote {
  return {
    notebookId: n.notebook_id,
    notebookName: n.notebook_name,
    markdown: n.markdown,
    engine: n.engine,
    aiGenerated: n.ai_generated,
    generatedAt: n.generated_at,
    itemCount: n.item_count,
    warning: n.warning ?? undefined,
  };
}

function apiErrorCode(err: unknown): string | undefined {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (detail && typeof detail === 'object' && 'code' in detail) return String((detail as { code: unknown }).code);
  return undefined;
}

/** A video that can be checked for search: searchable on the server (not a local preview). */
function canSearch(video: VideoItem): boolean {
  return !video.isLocalOnly && isSearchable(video);
}

const EFFORT_STORAGE_KEY = 'lectureNav.hardwareEffort';
const MAX_PARALLEL_UPLOADS = 2;

function loadStoredEffort(): EffortLevel | null {
  try {
    return (window.localStorage.getItem(EFFORT_STORAGE_KEY) as EffortLevel | null) || null;
  } catch {
    return null;
  }
}

export const App: React.FC = () => {
  const [routePath, setRoutePath] = useState<string>(() => window.location.pathname || '/');
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [authConfig, setAuthConfig] = useState<BackendAuthConfig>({
    allow_registration: true,
    allow_user_uploads: true,
  });
  const [isSettingsModalOpen, setIsSettingsModalOpen] = useState<boolean>(false);
  const [pipelinePreferences, setPipelinePreferences] = useState<PipelinePreferences>(() =>
    authService.getPreferences()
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
  const [outlineOpen, setOutlineOpen] = useState(false);
  const [outlineTarget, setOutlineTarget] = useState<{ videoId: string; focusTime?: number }>({ videoId: '' });
  const [folders, setFolders] = useState<CorpusFolder[]>([]);
  const [videos, setVideos] = useState<VideoItem[]>(USE_MOCK ? INITIAL_VIDEOS : []);
  const [selectedVideo, setSelectedVideo] = useState<VideoItem | null>(
    videos.length > 0 ? videos[0] : null
  );
  const [initialSeekSeconds, setInitialSeekSeconds] = useState<number>(0);
  // Search hits of the open video (shown as "matched moments"); null when opened from the sidebar.
  const [matchedEntries, setMatchedEntries] = useState<TimestampEntry[] | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  // Sidebar & Search States
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);
  const [searchResults, setSearchResults] = useState<SearchHitItem[]>(
    USE_MOCK ? INITIAL_SEARCH_HITS : []
  );
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [searchError, setSearchError] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState<boolean>(false);
  const [searchWarnings, setSearchWarnings] = useState<string[]>([]);
  const latestSearchId = useRef(0);

  // Hardware effort levels offered by the server, and the one used for new uploads.
  const [hardware, setHardware] = useState<BackendHardwareInfo | null>(null);
  const [effort, setEffort] = useState<EffortLevel | null>(null);
  const isAdmin = currentUser?.role === 'admin';
  // Server pipeline engines, upload limits and storage (Settings, upload modal, sidebar).
  const [systemInfo, setSystemInfo] = useState<BackendSystemInfo | null>(null);

  const refreshSystemInfo = () => {
    videoApi
      .getSystemInfo()
      .then(setSystemInfo)
      .catch((err) => console.warn('Server info unavailable:', err));
  };

  // Upload Modal & Queue States
  const [isUploadModalOpen, setIsUploadModalOpen] = useState<boolean>(false);
  const [uploadTargetFolderId, setUploadTargetFolderId] = useState<string>('');
  const [uploadQueue, setUploadQueue] = useState<UploadQueueItem[]>([]);
  // Incremented on sign-out / account switch so in-flight uploads cannot mutate the next session.
  const authEpochRef = useRef<number>(0);
  // One live progress subscription per video being indexed (video id -> stop function).
  const jobWatchers = useRef(new Map<string, () => void>());

  const stopWatchingVideo = (videoId: string) => {
    jobWatchers.current.get(videoId)?.();
    jobWatchers.current.delete(videoId);
  };

  useEffect(() => {
    const watchers = jobWatchers.current;
    return () => {
      watchers.forEach((stop) => stop());
      watchers.clear();
    };
  }, []);

  // Re-index dialog target (reprocess / rebuild index)
  const [reprocessTarget, setReprocessTarget] = useState<VideoItem | null>(null);

  // Manage Corpus Drawer State
  const [isCorpusDrawerOpen, setIsCorpusDrawerOpen] = useState<boolean>(false);

  // Notebooks of saved moments and their study notes
  const [notebooks, setNotebooks] = useState<NotebookSummary[]>([]);
  // momentKey(video, segment) -> notebooks holding it (drives "Add to notebook" checkmarks)
  const [savedMoments, setSavedMoments] = useState<Map<string, Set<string>>>(() => new Map());
  const [isNotebooksOpen, setIsNotebooksOpen] = useState<boolean>(false);
  const [openNotebookId, setOpenNotebookId] = useState<string | null>(null);
  const [notebookRefreshToken, setNotebookRefreshToken] = useState<number>(0);
  const [generatingNoteIds, setGeneratingNoteIds] = useState<Set<string>>(() => new Set());
  const [studyNote, setStudyNote] = useState<StudyNote | null>(null);

  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage((current) => (current === msg ? null : current));
    }, 3200);
  };

  /** Apply a change to a video both in the list and in the open preview. */
  const patchVideo = (videoId: string, patch: Partial<VideoItem>) => {
    setVideos((prev) => prev.map((v) => (v.id === videoId ? { ...v, ...patch } : v)));
    setSelectedVideo((prev) => (prev && prev.id === videoId ? { ...prev, ...patch } : prev));
  };

  const patchQueueItem = (queueItemId: string | undefined, patch: Partial<UploadQueueItem>) => {
    if (!queueItemId) return;
    setUploadQueue((prev) => prev.map((q) => (q.id === queueItemId ? { ...q, ...patch } : q)));
  };

  /**
   * Follow a job's per-stage progress live (Server-Sent Events, polling fallback). The video
   * becomes searchable as soon as its first index is published; the upload queue row (if any)
   * mirrors the job.
   */
  const startWatchingJob = (videoId: string, jobId: string, title: string, queueItemId?: string) => {
    stopWatchingVideo(videoId);
    let announcedSearchable = false;

    const stop = watchJob(
      jobId,
      async (job) => {
        const pct = Math.max(0, Math.min(100, job.progress_percent ?? 0));
        const patch: Partial<VideoItem> = {
          ...indexStateFromBackend(job),
          slideCount: job.slide_count,
          progress: progressFromJob(job),
          progressPercent: pct,
          statusDetail: job.detail_message,
          jobId,
        };
        const finished = TERMINAL_JOB_STATUSES.includes(job.status);

        if (!finished) {
          if (job.searchable && !announcedSearchable) {
            announcedSearchable = true;
            showToast(`"${title}" can be searched now — results are partial until indexing finishes.`);
          }
          patchVideo(videoId, { ...patch, status: 'processing' });
          patchQueueItem(queueItemId, {
            status: 'processing',
            progressPercent: pct,
            stageLabel: formatJobStage(job.status, pct),
            detailMessage: job.detail_message || 'Processing…',
          });
          return;
        }

        jobWatchers.current.delete(videoId);
        refreshSystemInfo();
        if (job.status === 'failed') {
          patchVideo(videoId, { ...patch, status: 'failed', selected: false });
          patchQueueItem(queueItemId, {
            status: 'failed',
            stageLabel: 'Indexing failed',
            error: job.error || 'Pipeline error',
          });
          showToast(`Indexing failed for: ${title}`);
          return;
        }

        const extra: Partial<VideoItem> = {};
        try {
          const details = await videoApi.getVideoDetails(videoId);
          extra.entries = mapBackendSegmentsToEntries(details.segments || []);
          extra.slideCount = details.slide_count;
          if (details.duration) {
            extra.durationSecs = Math.floor(details.duration);
            extra.duration = formatSecondsToTimeString(extra.durationSecs);
          }
        } catch (e) {
          console.warn('Could not fetch segments upon job completion:', e);
        }
        patchVideo(videoId, {
          ...patch,
          ...extra,
          status: 'ready',
          selected: true,
          progress: undefined,
          progressPercent: 100,
        });
        patchQueueItem(queueItemId, {
          status: 'completed',
          progressPercent: 100,
          stageLabel: formatJobStage(job.status, 100),
          detailMessage: job.status === 'completed' ? 'Completed' : job.error || 'A stage failed',
        });
        showToast(
          job.status === 'completed'
            ? `Lecture indexing ready: ${title}`
            : `"${title}" was indexed with errors (${job.error || 'a stage failed'}); results may be incomplete.`
        );
      },
      () => {
        // The job no longer exists on the server (video deleted or DB reset).
        jobWatchers.current.delete(videoId);
        setUploadQueue((prev) => prev.filter((q) => q.id !== queueItemId && q.jobId !== jobId));
        setVideos((prev) => prev.filter((v) => !(v.id === videoId && v.status === 'processing')));
      }
    );
    jobWatchers.current.set(videoId, stop);
  };

  useEffect(() => {
    if (!authChecked || !currentUser || currentUser.role !== 'admin') {
      setHardware(null);
      setEffort(null);
      return;
    }
    const stored = loadStoredEffort();
    videoApi
      .getHardware()
      .then((info) => {
        setHardware(info);
        // Keep a remembered choice only if the server still offers it.
        setEffort((current) => {
          const candidate = current ?? stored;
          return candidate && info.effort_levels.some((l) => l.level === candidate)
            ? candidate
            : info.default_effort;
        });
      })
      .catch((err) => console.warn('Hardware effort levels unavailable:', err));
  }, [authChecked, currentUser?.id, currentUser?.role]);

  const refreshNotebooks = async () => {
    try {
      const res = await notebookApi.list();
      setNotebooks(res.items.map(notebookFromBackend));
    } catch (err) {
      console.warn('Notebooks unavailable:', err);
    }
  };

  const markSaved = (key: string, notebookId: string, saved: boolean) => {
    setSavedMoments((prev) => {
      const next = new Map(prev);
      const set = new Set(next.get(key) ?? []);
      if (saved) set.add(notebookId);
      else set.delete(notebookId);
      if (set.size > 0) next.set(key, set);
      else next.delete(key);
      return next;
    });
  };

  const bumpNotebookView = () => setNotebookRefreshToken((t) => t + 1);

  useEffect(() => {
    let active = true;
    (async () => {
      const [cfg, user] = await Promise.all([
        authService.fetchConfig(),
        authService.fetchCurrentUser(),
      ]);
      if (!active) return;
      setAuthConfig(cfg);
      setCurrentUser(user);
      setAuthChecked(true);
    })();

    registerUnauthorizedHandler(() => {
      authEpochRef.current += 1;
      setCurrentUser((prev) => {
        if (!prev) return null;
        showToast('Session expired. Please sign in again.');
        return null;
      });
      setNotebooks([]);
      setSavedMoments(new Map());
      setUploadQueue([]);
      setUploadTargetFolderId('');
      setReprocessTarget(null);
      setStudyNote(null);
      setIsNotebooksOpen(false);
      setIsCorpusDrawerOpen(false);
      setIsUploadModalOpen(false);
      setIsSettingsModalOpen(false);
    });

    return () => {
      active = false;
      registerUnauthorizedHandler(null);
    };
  }, []);

  useEffect(() => {
    if (!authChecked) return;
    if (!currentUser) {
      setNotebooks([]);
      setSavedMoments(new Map());
      return;
    }
    // Notebooks and which moments they hold (for the checkmarks on search results).
    let cancelled = false;
    (async () => {
      try {
        const res = await notebookApi.list();
        if (cancelled) return;
        setNotebooks(res.items.map(notebookFromBackend));
        const details = await Promise.allSettled(res.items.map((nb) => notebookApi.get(nb.notebook_id)));
        if (cancelled) return;
        const map = new Map<string, Set<string>>();
        details.forEach((d) => {
          if (d.status !== 'fulfilled') return;
          d.value.items.forEach((it) => {
            const key = momentKey(it.video_id, it.segment_id, it.timestamp);
            const set = map.get(key) ?? new Set<string>();
            set.add(it.notebook_id);
            map.set(key, set);
          });
        });
        setSavedMoments(map);
      } catch (err) {
        console.warn('Notebooks unavailable:', err);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [authChecked, currentUser?.id]);

  const handleEffortChange = (level: EffortLevel) => {
    setEffort(level);
    try {
      window.localStorage.setItem(EFFORT_STORAGE_KEY, level);
    } catch {
      /* private mode: the choice just isn't remembered */
    }
  };

  // Load (or reload) corpora and videos once signed in, or clear state on sign-out.
  useEffect(() => {
    if (!authChecked) return;
    authEpochRef.current += 1;
    jobWatchers.current.forEach((stop) => stop());
    jobWatchers.current.clear();
    setUploadQueue([]);
    setUploadTargetFolderId('');
    setReprocessTarget(null);
    setStudyNote(null);
    setSelectedVideo(null);
    setMatchedEntries(null);
    setSearchResults([]);
    setSearchQuery('');
    setSearchError(null);
    setSearchWarnings([]);
    setActiveScreen('input');

    if (!currentUser) {
      setVideos([]);
      setFolders([]);
      setSystemInfo(null);
      return;
    }

    let isMounted = true;
    refreshSystemInfo();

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
          ownerId: c.owner_id ?? undefined,
          canEdit: c.can_edit ?? true,
          createdAt: c.created_at,
        }));
        setFolders(loadedFolders);
        setUploadTargetFolderId((prev) =>
          loadedFolders.some((f) => f.id === prev && f.canEdit !== false)
            ? prev
            : loadedFolders.find((f) => f.canEdit !== false)?.id ?? ''
        );
      }

      if (videosRes.status === 'fulfilled' && videosRes.value.items) {
        const loadedVideos: VideoItem[] = videosRes.value.items.map((item) => ({
          id: item.video_id,
          title: item.title,
          duration: formatSecondsToTimeString(item.duration),
          durationSecs: item.duration,
          status: item.status,
          corpusId: item.corpus_id,
          ownerId: item.owner_id ?? undefined,
          canEdit: item.can_edit ?? true,
          slideCount: item.slide_count,
          selected: item.status === 'ready',
          entries: [],
          jobId: item.active_job_id ?? undefined,
          ...indexStateFromBackend(item),
        }));

        const firstReady = loadedVideos.find((v) => v.status !== 'processing');
        if (firstReady) {
          setSelectedVideo(firstReady);
        } else if (loadedVideos.length > 0) {
          setSelectedVideo(loadedVideos[0]);
        }
        setVideos(loadedVideos);
        // Re-attach to jobs still running (e.g. after a page reload).
        videosRes.value.items
          .filter((item) => item.active_job_id)
          .forEach((item) => startWatchingJob(item.video_id, item.active_job_id as string, item.title));
      } else if (videosRes.status === 'rejected') {
        console.warn('Backend not currently reachable. Operating in local mode:', videosRes.reason);
      }
    }

    loadInitialData();
    return () => {
      isMounted = false;
    };
  }, [authChecked, currentUser?.id]);

  // Compute Scope Chips from selected ready videos
  const scopeChips = useMemo<ScopeChip[]>(() => {
    const selectedReady = videos.filter((v) => v.selected && canSearch(v));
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
  const handleSelectVideo = async (video: VideoItem, startAt = 0) => {
    if (video.status === 'processing' && !video.searchable) {
      showToast(`"${video.title}" is still being indexed. Preview will be available once its first index is ready.`);
      return;
    }
    if (video.status === 'failed') {
      showToast(
        isServerVideo(video)
          ? `Indexing failed for "${video.title}". Use the re-index button to reprocess it.`
          : `The upload of "${video.title}" failed. Remove it and upload the file again.`
      );
      return;
    }

    let targetVideo: VideoItem = video;

    if (!video.isLocalOnly) {
      // Always load the slide segments: the list only holds summaries without them.
      try {
        const details = await videoApi.getVideoDetails(video.id);
        targetVideo = {
          ...video,
          entries: mapBackendSegmentsToEntries(details.segments || []),
          duration: formatSecondsToTimeString(details.duration),
          durationSecs: details.duration,
          slideCount: details.slide_count,
        };
        const loaded = targetVideo;
        setVideos((prev) => prev.map((v) => (v.id === video.id ? { ...v, ...loaded, selected: v.selected } : v)));
      } catch (err) {
        console.warn('Could not fetch video details from backend:', err);
        showToast(`Could not load the slides of "${video.title}": ${describeApiError(err)}`);
      }
    }

    setSelectedVideo(targetVideo);
    setMatchedEntries(null);
    setInitialSeekSeconds(startAt);
    setActiveScreen('preview');
    showToast(`Opening preview: ${targetVideo.title}`);
  };

  const handleToggleCheck = (video: VideoItem) => {
    if (video.isLocalOnly) {
      showToast(`"${video.title}" is preview-only (backend offline) and cannot be searched.`);
      return;
    }
    if (!isSearchable(video)) {
      showToast(
        video.status === 'failed'
          ? `Cannot select "${video.title}": indexing failed.`
          : `Cannot select "${video.title}" yet: nothing is indexed so far.`
      );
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

    const readyInFolder = videos.filter((v) => matchesFolder(v) && canSearch(v));
    if (readyInFolder.length === 0) return;

    const allChecked = readyInFolder.every((v) => v.selected);
    const nextState = !allChecked;

    setVideos((prev) =>
      prev.map((v) =>
        matchesFolder(v) && canSearch(v) ? { ...v, selected: nextState } : v
      )
    );
  };

  const handleDeleteVideo = async (video: VideoItem) => {
    const confirmed = window.confirm(
      `Are you sure you want to delete "${video.title}"? This action cannot be undone.`
    );
    if (!confirmed) return;

    // A failed upload never reached the server: there is nothing to delete there.
    if (isServerVideo(video)) {
      try {
        await videoApi.deleteVideo(video.id);
      } catch (err) {
        console.error('Delete request failed:', err);
        showToast(`Could not delete "${video.title}": ${describeApiError(err)}`);
        return;
      }
    }
    stopWatchingVideo(video.id);
    setUploadQueue((prev) =>
      prev.filter((q) => q.videoId !== video.id && (!video.jobId || q.jobId !== video.jobId))
    );
    setVideos((prev) => prev.filter((v) => v.id !== video.id));
    if (selectedVideo?.id === video.id) {
      setSelectedVideo(null);
    }
    showToast(`Removed: ${video.title}`);
  };

  const handleReprocessVideo = async (video: VideoItem, level: EffortLevel | undefined) => {
    try {
      const requestedEffort = isAdmin ? level : undefined;
      const res = await videoApi.reprocessVideo(video.id, requestedEffort);
      patchVideo(video.id, {
        status: 'processing',
        jobId: res.job_id,
        progressPercent: 0,
        progress: undefined,
      });
      startWatchingJob(video.id, res.job_id, video.title);
      showToast(`Reprocessing "${video.title}"${isAdmin && res.effort ? ` at ${res.effort} effort` : ''}…`);
    } catch (err) {
      console.error('Reprocess request failed:', err);
      showToast(`Could not reprocess "${video.title}": ${describeApiError(err)}`);
    }
  };

  const handleReindexVideo = async (video: VideoItem) => {
    try {
      const res = await videoApi.reindexVideo(video.id);
      showToast(
        `Rebuilt the search index of "${video.title}" (${res.segments_indexed} ${
          res.segments_indexed === 1 ? 'slide' : 'slides'
        }, ${res.embedding_dim}-d).`
      );
    } catch (err) {
      console.error('Reindex request failed:', err);
      showToast(`Could not rebuild the index of "${video.title}": ${describeApiError(err)}`);
    }
  };

  const handleToggleSelectAll = () => {
    const readyVideos = videos.filter(canSearch);
    const allReadySelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);
    const nextState = !allReadySelected;
    setVideos((prev) =>
      prev.map((v) => (!canSearch(v) ? { ...v, selected: false } : { ...v, selected: nextState }))
    );
    showToast(nextState ? 'Selected all searchable lectures for search' : 'Deselected all lectures');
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

  const uploadSingleQueueItem = async (item: UploadQueueItem, epoch: number) => {
    if (authEpochRef.current !== epoch) return;
    const localId = `${LOCAL_UPLOAD_ID_PREFIX}${item.id}`;
    const targetCorpusId = item.corpusId || uploadTargetFolderId || undefined;

    // Extract local duration metadata asynchronously
    let initialDurationStr = '00:00';
    let initialSecs = 0;
    const tempVideo = document.createElement('video');
    tempVideo.preload = 'metadata';
    const blobUrl = URL.createObjectURL(item.file);
    // The browser cannot read every container (e.g. many .mkv files): release the file
    // either way, or the blob URL keeps it in memory for the page's lifetime.
    tempVideo.onerror = () => {
      URL.revokeObjectURL(blobUrl);
      tempVideo.removeAttribute('src');
    };
    tempVideo.src = blobUrl;
    tempVideo.onloadedmetadata = () => {
      URL.revokeObjectURL(blobUrl);
      if (authEpochRef.current !== epoch) return;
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
      const uploadRes = await videoApi.uploadVideo(
        item.file,
        item.title,
        targetCorpusId,
        isAdmin ? (effort ?? undefined) : undefined
      );
      if (authEpochRef.current !== epoch) return;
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
        startWatchingJob(assignedId, jobId, item.title, item.id);
      }
    } catch (err) {
      if (authEpochRef.current !== epoch) return;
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
    // Upload a few files at a time: parallel uploads of large files share the same bandwidth
    // and browser connections, and the server indexes them one after another anyway.
    const waiting = new Set(pendingItems.map((q) => q.id));
    setUploadQueue((prev) =>
      prev.map((q) =>
        waiting.has(q.id)
          ? { ...q, status: 'uploading', progressPercent: 0, stageLabel: 'Waiting to upload…', detailMessage: 'In line' }
          : q
      )
    );
    const epoch = authEpochRef.current;
    const next = [...pendingItems];
    const uploadNext = async (): Promise<void> => {
      if (authEpochRef.current !== epoch) return;
      const item = next.shift();
      if (!item) return;
      await uploadSingleQueueItem(item, epoch);
      return uploadNext();
    };
    for (let i = 0; i < Math.min(MAX_PARALLEL_UPLOADS, next.length); i++) {
      void uploadNext();
    }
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

  const handleRenameFolder = async (folderId: string, newName: string) => {
    try {
      const updated = await videoApi.updateCorpus(folderId, { name: newName });
      setFolders((prev) => prev.map((f) => (f.id === folderId ? { ...f, name: updated.name } : f)));
      showToast(`Renamed folder to "${updated.name}"`);
    } catch (err) {
      console.error('Failed to rename corpus folder:', err);
      showToast(`Could not rename folder: ${describeApiError(err)}`);
    }
  };

  const handleDeleteFolder = async (folderId: string) => {
    const folder = folders.find((f) => f.id === folderId);
    const confirmed = window.confirm(
      `Remove folder "${folder?.name || folderId}"? Videos inside will move to Uncategorized.`
    );
    if (!confirmed) return;

    try {
      await videoApi.deleteCorpus(folderId);
    } catch (err) {
      console.error('Failed to delete corpus folder:', err);
      showToast(`Could not remove folder: ${describeApiError(err)}`);
      return;
    }
    setFolders((prev) => prev.filter((f) => f.id !== folderId));
    setVideos((prev) =>
      prev.map((v) => (v.corpusId === folderId ? { ...v, corpusId: undefined } : v))
    );
    if (uploadTargetFolderId === folderId) {
      setUploadTargetFolderId('');
    }
    showToast(`Removed folder "${folder?.name || ''}"`);
  };

  const handleMergeFolder = async (sourceFolderId: string, targetFolderId: string) => {
    const source = folders.find((f) => f.id === sourceFolderId);
    const target = folders.find((f) => f.id === targetFolderId);
    try {
      await videoApi.mergeCorpus(sourceFolderId, targetFolderId);
    } catch (err) {
      console.error('Failed to merge corpus folders:', err);
      showToast(`Could not merge folders: ${describeApiError(err)}`);
      return;
    }
    setVideos((prev) =>
      prev.map((v) => (v.corpusId === sourceFolderId ? { ...v, corpusId: targetFolderId } : v))
    );
    setFolders((prev) => prev.filter((f) => f.id !== sourceFolderId));
    if (uploadTargetFolderId === sourceFolderId) {
      setUploadTargetFolderId(targetFolderId);
    }
    showToast(`Merged "${source?.name}" into "${target?.name}"`);
  };

  const handleBulkMoveVideos = async (sourceFolderId: string | null, targetFolderId: string | null) => {
    const folderIdSet = new Set(folders.map((f) => f.id));
    const inSource = (v: VideoItem) =>
      sourceFolderId === null ? !v.corpusId || !folderIdSet.has(v.corpusId) : v.corpusId === sourceFolderId;
    const toMove = videos.filter((v) => inSource(v) && isServerVideo(v));
    const localOnly = videos.filter((v) => inSource(v) && v.isLocalOnly);
    if (toMove.length === 0 && localOnly.length === 0) {
      showToast('No lectures to move in this folder');
      return;
    }

    let movedIds = new Set<string>();
    if (toMove.length > 0) {
      try {
        const res = await videoApi.moveVideos(
          toMove.map((v) => v.id),
          targetFolderId
        );
        const missing = new Set(res.not_found);
        movedIds = new Set(toMove.map((v) => v.id).filter((id) => !missing.has(id)));
      } catch (err) {
        console.error('Failed to move lectures:', err);
        showToast(`Could not move lectures: ${describeApiError(err)}`);
        return;
      }
    }
    // Preview-only videos (backend offline) only live in this browser: move them locally.
    localOnly.forEach((v) => movedIds.add(v.id));
    setVideos((prev) =>
      prev.map((v) => (movedIds.has(v.id) ? { ...v, corpusId: targetFolderId || undefined } : v))
    );
    showToast(`Moved ${movedIds.size} ${movedIds.size === 1 ? 'lecture' : 'lectures'} to target folder`);
  };

  // Drag-and-drop in the sidebar: move one lecture to another folder (null = Uncategorized).
  const handleMoveVideoToFolder = async (video: VideoItem, targetFolderId: string | null) => {
    const folderIdSet = new Set(folders.map((f) => f.id));
    const currentFolderId = video.corpusId && folderIdSet.has(video.corpusId) ? video.corpusId : null;
    if (currentFolderId === targetFolderId) return;
    const targetName =
      targetFolderId === null ? 'Uncategorized' : folders.find((f) => f.id === targetFolderId)?.name ?? 'folder';

    if (isServerVideo(video)) {
      try {
        await videoApi.updateVideo(video.id, { corpus_id: targetFolderId });
      } catch (err) {
        console.error('Failed to move lecture:', err);
        showToast(`Could not move "${video.title}": ${describeApiError(err)}`);
        return;
      }
    }
    setVideos((prev) =>
      prev.map((v) => (v.id === video.id ? { ...v, corpusId: targetFolderId || undefined } : v))
    );
    showToast(`Moved "${video.title}" to ${targetName}`);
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

    const readyVideos = videos.filter(canSearch);
    if (readyVideos.length === 0) {
      showToast('No indexed lectures available yet. Preview-only videos cannot be searched.');
      setSearchResults([]);
      setSearchWarnings([]);
      return;
    }

    const checkedReadyVideos = readyVideos.filter((v) => v.selected);
    if (checkedReadyVideos.length === 0) {
      showToast('Select at least one lecture in the sidebar to define your search scope.');
      setSearchResults([]);
      setSearchWarnings([]);
      return;
    }

    const target =
      checkedReadyVideos.length === 1
        ? ({ type: 'video', id: checkedReadyVideos[0].id } as const)
        : ({ type: 'videos', ids: checkedReadyVideos.map((v) => v.id) } as const);

    const searchId = ++latestSearchId.current;
    setIsSearching(true);

    try {
      const searchRes = await videoApi.search(
        queryText,
        target,
        pipelinePreferences.maxResults,
        0.4,
        pipelinePreferences.enableVerification,
        pipelinePreferences.aiProvider
      );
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
        partialIndex: h.partial_index,
        indexedModalities: h.indexed_modalities,
      }));

      setSearchResults(mappedHits);
      setSearchWarnings(searchRes.warnings || []);
      const partialNote = mappedHits.some((h) => h.partialIndex) ? ' (partial index — still indexing)' : '';
      showToast(
        mappedHits.length > 0
          ? `Found ${mappedHits.length} matching ${mappedHits.length === 1 ? 'moment' : 'moments'}${partialNote}.`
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
      setSearchWarnings([]);
      setSearchError(message);
      showToast(`Search failed: ${message}`);
    } finally {
      if (searchId === latestSearchId.current) setIsSearching(false);
    }
  };

  const handleSelectSearchResult = async (hit: SearchHitItem, pool: SearchHitItem[] = searchResults) => {
    // Match by id only: two lectures can share a title.
    const target = videos.find((v) => v.id === hit.videoId);

    const matchingHitsForThisVideo = pool
      .filter((h) => h.videoId === hit.videoId)
      .sort((a, b) => a.timestamp - b.timestamp);

    const entries: TimestampEntry[] = matchingHitsForThisVideo.map((h) => {
      // Notebook moments carry no confidence (-1): the preview then shows none.
      const confPct = h.confidence < 0 ? -1 : Math.round(h.confidence > 1 ? h.confidence : h.confidence * 100);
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
    // All slide segments of the video, for "View all segments" (the hits are passed separately).
    let allSegments: TimestampEntry[] = target?.entries || [];
    if (!target?.isLocalOnly && (!durationSecs || allSegments.length === 0)) {
      try {
        const details = await videoApi.getVideoDetails(hit.videoId);
        allSegments = mapBackendSegmentsToEntries(details.segments || []);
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
      ? { ...target, duration: finalDurationStr, durationSecs: finalDurationSecs, entries: allSegments }
      : {
          id: hit.videoId,
          title: hit.videoTitle,
          duration: finalDurationStr,
          durationSecs: finalDurationSecs,
          selected: true,
          entries: allSegments,
        };

    setVideos((prev) => {
      const exists = prev.some((v) => v.id === updatedTarget.id);
      return exists
        ? prev.map((v) => (v.id === updatedTarget.id ? updatedTarget : v))
        : [updatedTarget, ...prev];
    });

    setSelectedVideo(updatedTarget);
    setMatchedEntries(entries);
    setInitialSeekSeconds(hit.timestamp);
    setActiveScreen('preview');
    showToast(`Jumped to [${formatSecondsToTimeString(hit.timestamp)}]: ${hit.videoTitle}`);
  };

  // Notebook Callbacks
  const addMomentToNotebook = async (
    hit: MomentToSave, notebook: { id: string; name: string }, sourceQuery: string | null,
  ) => {
    const key = momentKey(hit.videoId, hit.segmentId, hit.timestamp);
    try {
      await notebookApi.addItem(notebook.id, {
        video_id: hit.videoId,
        segment_id: hit.segmentId || undefined,
        timestamp: hit.timestamp,
        end_timestamp: Math.max(hit.endTimestamp || hit.timestamp, hit.timestamp),
        query: sourceQuery || undefined,
        reason: hit.reason || undefined,
        slide_snippet: hit.evidence?.slideSnippet || undefined,
        speech_snippet: hit.evidence?.speechSnippet || undefined,
      });
      markSaved(key, notebook.id, true);
      setNotebooks((prev) => prev.map((n) => (n.id === notebook.id ? { ...n, itemCount: n.itemCount + 1 } : n)));
      if (openNotebookId === notebook.id) bumpNotebookView();
      showToast(`Saved ${formatSecondsToTimeString(hit.timestamp)} of "${hit.videoTitle}" to "${notebook.name}"`);
    } catch (err) {
      if (apiErrorCode(err) === 'NOTEBOOK_ITEM_EXISTS') {
        markSaved(key, notebook.id, true);
        showToast(`Already in "${notebook.name}"`);
        return;
      }
      console.error('Could not add moment to notebook:', err);
      showToast(`Could not add to notebook: ${describeApiError(err)}`);
    }
  };

  const handleAddToNotebook = async (hit: MomentToSave, notebookId: string, sourceQuery: string | null = searchQuery) => {
    if (!requireAuth('save moments to notebooks')) return;
    const nb = notebooks.find((n) => n.id === notebookId);
    if (nb) await addMomentToNotebook(hit, nb, sourceQuery);
  };

  const handleCreateNotebook = async (name: string): Promise<NotebookSummary | null> => {
    try {
      const created = notebookFromBackend(await notebookApi.create(name));
      setNotebooks((prev) => [...prev, created]);
      return created;
    } catch (err) {
      console.error('Could not create notebook:', err);
      showToast(`Could not create notebook: ${describeApiError(err)}`);
      return null;
    }
  };

  const handleCreateNotebookAndAdd = async (hit: MomentToSave, name: string, sourceQuery: string | null = searchQuery) => {
    if (!requireAuth('save moments to notebooks')) return;
    const created = await handleCreateNotebook(name);
    if (created) await addMomentToNotebook(hit, created, sourceQuery);
  };

  const renderOutlineNotebookMenu = (video: VideoItem) => (moment: BackendOutlineMoment, chapterTitle: string) => {
    if (!currentUser) return null;
    const hit: MomentToSave = {
      videoId: video.id,
      videoTitle: video.title,
      segmentId: moment.segment_id ?? '',
      timestamp: moment.time,
      endTimestamp: moment.end_time ?? moment.time,
      reason: chapterTitle,
      evidence: moment.source === 'slide' ? { slideSnippet: moment.text } : { speechSnippet: moment.text },
    };
    return (
      <AddToNotebookMenu
        notebooks={notebooks}
        savedIn={savedMoments.get(momentKey(hit.videoId, hit.segmentId, hit.timestamp)) ?? new Set<string>()}
        onAdd={(notebookId) => handleAddToNotebook(hit, notebookId, null)}
        onCreateAndAdd={(name) => handleCreateNotebookAndAdd(hit, name, null)}
      />
    );
  };

  const handleRenameNotebook = async (notebookId: string, name: string) => {
    try {
      const updated = notebookFromBackend(await notebookApi.update(notebookId, { name }));
      setNotebooks((prev) => prev.map((n) => (n.id === notebookId ? updated : n)));
      showToast(`Renamed notebook to "${updated.name}"`);
    } catch (err) {
      showToast(`Could not rename notebook: ${describeApiError(err)}`);
    }
  };

  const handleDeleteNotebook = async (notebookId: string) => {
    const nb = notebooks.find((n) => n.id === notebookId);
    const confirmed = window.confirm(
      `Delete notebook "${nb?.name || notebookId}" with its saved moments and study note? Videos are not affected.`
    );
    if (!confirmed) return;
    try {
      await notebookApi.remove(notebookId);
    } catch (err) {
      showToast(`Could not delete notebook: ${describeApiError(err)}`);
      return;
    }
    setNotebooks((prev) => prev.filter((n) => n.id !== notebookId));
    setSavedMoments((prev) => {
      const next = new Map<string, Set<string>>();
      prev.forEach((set, key) => {
        const rest = new Set([...set].filter((id) => id !== notebookId));
        if (rest.size > 0) next.set(key, rest);
      });
      return next;
    });
    if (openNotebookId === notebookId) setOpenNotebookId(null);
    if (studyNote?.notebookId === notebookId) setStudyNote(null);
    showToast(`Deleted notebook "${nb?.name || ''}"`);
  };

  const loadNotebook = async (notebookId: string): Promise<NotebookDetail> => {
    const d = await notebookApi.get(notebookId);
    const detail: NotebookDetail = { ...notebookFromBackend(d), items: d.items.map(momentFromBackend) };
    // Keep the list's count and note summary in step with what the server returned.
    setNotebooks((prev) => prev.map((n) => (n.id === notebookId ? notebookFromBackend(d) : n)));
    return detail;
  };

  const handleRemoveMoment = async (moment: NotebookMoment) => {
    try {
      await notebookApi.removeItem(moment.notebookId, moment.id);
    } catch (err) {
      showToast(`Could not remove moment: ${describeApiError(err)}`);
      return;
    }
    markSaved(momentKey(moment.videoId, moment.segmentId, moment.timestamp), moment.notebookId, false);
    bumpNotebookView();
    showToast(`Removed ${formatSecondsToTimeString(moment.timestamp)} of "${moment.videoTitle}"`);
  };

  const momentToHit = (m: NotebookMoment, rank: number): SearchHitItem => ({
    hitRank: rank,
    videoId: m.videoId,
    videoTitle: m.videoTitle,
    segmentId: m.segmentId || `${m.videoId}@${m.timestamp}`,
    timestamp: m.timestamp,
    endTimestamp: m.endTimestamp,
    confidence: -1,
    reason: m.reason || m.query || '',
    matchedModalities: [],
    keyframeThumbnailUrl: m.thumbnailUrl,
    evidence: { slideSnippet: m.slideSnippet, speechSnippet: m.speechSnippet },
  });

  const handleOpenMoment = (moment: NotebookMoment, all: NotebookMoment[]) => {
    const pool = all.map((m, i) => momentToHit(m, i + 1));
    void handleSelectSearchResult(momentToHit(moment, 0), pool);
  };

  const handleCreateStudyNote = async (notebook: { id: string; name: string; hasNote: boolean }) => {
    if (generatingNoteIds.has(notebook.id)) return;
    if (
      notebook.hasNote &&
      !window.confirm(
        `Replace the study note of "${notebook.name}"?` +
          (pipelinePreferences.aiProvider === 'none' || pipelinePreferences.aiProvider === 'hf_local'
            ? ''
            : ' This sends one request to the AI model.')
      )
    ) {
      return;
    }
    setGeneratingNoteIds((prev) => new Set(prev).add(notebook.id));
    showToast(`Writing a study note for "${notebook.name}"… this can take up to a minute.`);
    try {
      const note = studyNoteFromBackend(await notebookApi.createStudyNote(notebook.id, pipelinePreferences.aiProvider));
      setStudyNote(note);
      showToast(
        note.aiGenerated
          ? `Study note ready for "${notebook.name}"`
          : `AI note unavailable — saved an outline of "${notebook.name}" instead`
      );
      void refreshNotebooks();
      bumpNotebookView();
    } catch (err) {
      console.error('Study note request failed:', err);
      showToast(`Could not create the study note: ${describeApiError(err)}`);
    } finally {
      setGeneratingNoteIds((prev) => {
        const next = new Set(prev);
        next.delete(notebook.id);
        return next;
      });
    }
  };

  const handleViewStudyNote = async (notebook: NotebookSummary) => {
    try {
      setStudyNote(studyNoteFromBackend(await notebookApi.getStudyNote(notebook.id)));
    } catch (err) {
      showToast(`Could not load the study note: ${describeApiError(err)}`);
    }
  };

  const requireAuth = (actionLabel: string): boolean => {
    if (currentUser) return true;
    navigate('/login');
    showToast(`Sign in required to ${actionLabel}.`);
    return false;
  };

  const handleLoginSuccess = (user: UserProfile) => {
    setCurrentUser(user);
    setAuthChecked(true);
    navigate('/');
    showToast(`Signed in as ${user.name}`);
  };

  const clearSessionState = () => {
    authEpochRef.current += 1;
    setCurrentUser(null);
    setHardware(null);
    setEffort(null);
    setNotebooks([]);
    setSavedMoments(new Map());
    setUploadQueue([]);
    setUploadTargetFolderId('');
    setReprocessTarget(null);
    setIsSettingsModalOpen(false);
    setIsCorpusDrawerOpen(false);
    setIsNotebooksOpen(false);
    setStudyNote(null);
    setIsUploadModalOpen(false);
    navigate('/login');
  };

  const handleLogout = async () => {
    await authService.logout();
    clearSessionState();
    showToast('Signed out of workspace');
  };

  const handleAccountDeleted = () => {
    clearSessionState();
    showToast('Account permanently removed');
  };

  const handleSavePreferences = (prefs: PipelinePreferences, nextEffort: EffortLevel | null) => {
    const saved = authService.savePreferences(prefs);
    setPipelinePreferences(saved);
    if (isAdmin && nextEffort && nextEffort !== effort) handleEffortChange(nextEffort);
    showToast(isAdmin ? 'Saved search & indexing preferences' : 'Saved search preferences');
  };

  if (!authChecked) {
    return <div className="login-page-shell" />;
  }

  if (!currentUser || routePath === '/login') {
    return (
      <>
        {toastMessage && <div className="toast-notice">{toastMessage}</div>}
        <LoginPage
          allowRegistration={authConfig.allow_registration}
          onLoginSuccess={handleLoginSuccess}
        />
      </>
    );
  }

  const outlineVideos = USE_MOCK ? [] : videos.filter(isServerVideo);
  const outlineVideo = outlineVideos.find((video) => video.id === outlineTarget.videoId);
  const openOutline = (hit?: SearchHitItem) => {
    if (hit) {
      setOutlineTarget({ videoId: hit.videoId, focusTime: hit.timestamp });
    } else {
      const selected = outlineVideos.filter((video) => video.selected);
      const current = outlineVideos.find((video) => video.id === selectedVideo?.id);
      const target = outlineVideo ?? current ?? (selected.length === 1 ? selected[0] : undefined)
        ?? (outlineVideos.length === 1 ? outlineVideos[0] : undefined);
      setOutlineTarget({ videoId: target?.id ?? '' });
    }
    setOutlineOpen(true);
  };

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
            user={currentUser}
            onOpenManageCorpus={() => {
              if (requireAuth('manage corpus folders')) {
                setIsCorpusDrawerOpen(true);
              }
            }}
            onOpenNotebooks={() => {
              if (requireAuth('use notebooks')) {
                void refreshNotebooks();
                setIsNotebooksOpen(true);
              }
            }}
            onOpenSettings={() => {
              refreshSystemInfo();
              setIsSettingsModalOpen(true);
            }}
          />

          <div className="workspace-main-body" data-node-id="176:665">
            <VideoList
              videos={videos}
              folders={folders}
              activeVideoId={selectedVideo?.id}
              isCollapsed={isSidebarCollapsed}
              onToggleCollapse={() => setIsSidebarCollapsed((prev) => !prev)}
              onOpenUploadModal={() => {
                if (!requireAuth('upload lecture videos')) return;
                if (currentUser?.role !== 'admin' && !authConfig.allow_user_uploads) {
                  showToast('Uploading videos is currently restricted to administrators.');
                  return;
                }
                setIsUploadModalOpen(true);
              }}
              onSelectVideo={handleSelectVideo}
              onToggleCheck={handleToggleCheck}
              onToggleFolderCheck={handleToggleFolderCheck}
              onMoveVideo={(video, folderId) => {
                if (requireAuth('move lecture videos')) {
                  void handleMoveVideoToFolder(video, folderId);
                }
              }}
              onDeleteVideo={(video) => {
                if (requireAuth('delete lecture videos')) {
                  void handleDeleteVideo(video);
                }
              }}
              onReprocessVideo={(video) => {
                if (requireAuth('re-index lecture videos')) {
                  setReprocessTarget(video);
                }
              }}
              onToggleSelectAll={handleToggleSelectAll}
              storage={systemInfo?.storage ?? null}
            />

            <VideoSearchLayout
              results={searchResults}
              videos={videos}
              folders={folders}
              scopeChips={scopeChips}
              query={searchQuery}
              errorMessage={searchError}
              warnings={searchWarnings}
              isSearching={isSearching}
              onSearch={handleSearch}
              onSelectResult={(hit) => void handleSelectSearchResult(hit)}
              notebooks={notebooks}
              savedMoments={savedMoments}
              onAddToNotebook={handleAddToNotebook}
              onCreateNotebookAndAdd={handleCreateNotebookAndAdd}
              outlineButton={outlineVideos.length > 0 && (
                <OutlineToggle open={outlineOpen} onClick={() => outlineOpen ? setOutlineOpen(false) : openOutline()} />
              )}
              onReviewChapter={outlineVideos.length > 0 ? openOutline : undefined}
            />
            {outlineOpen && (
              <LectureOutline
                videos={outlineVideos}
                videoId={outlineVideo?.id ?? ''}
                focusTime={outlineTarget.focusTime}
                canEdit={Boolean(currentUser)}
                onSelectVideo={(videoId) => setOutlineTarget({ videoId })}
                onClose={() => setOutlineOpen(false)}
                onToast={showToast}
                onJump={(seconds) => {
                  if (!outlineVideo) return;
                  setOutlineOpen(false);
                  void handleSelectVideo(outlineVideo, seconds);
                }}
                renderSaveMoment={outlineVideo ? renderOutlineNotebookMenu(outlineVideo) : undefined}
              />
            )}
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
            hardware={isAdmin ? hardware : null}
            effort={isAdmin ? effort : null}
            onEffortChange={isAdmin ? handleEffortChange : undefined}
            maxUploadBytes={systemInfo?.max_upload_bytes}
          />

          <ReprocessModal
            video={reprocessTarget}
            hardware={isAdmin ? hardware : null}
            defaultEffort={isAdmin ? effort : null}
            onReprocess={handleReprocessVideo}
            onReindex={handleReindexVideo}
            onClose={() => setReprocessTarget(null)}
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

          <NotebooksDrawer
            isOpen={isNotebooksOpen}
            notebooks={notebooks}
            openNotebookId={openNotebookId}
            onOpenNotebook={setOpenNotebookId}
            loadNotebook={loadNotebook}
            refreshToken={notebookRefreshToken}
            generatingIds={generatingNoteIds}
            onCreateNotebook={async (name) => {
              const created = await handleCreateNotebook(name);
              if (created) showToast(`Created notebook: ${created.name}`);
            }}
            onRenameNotebook={handleRenameNotebook}
            onDeleteNotebook={handleDeleteNotebook}
            onRemoveMoment={handleRemoveMoment}
            onOpenMoment={handleOpenMoment}
            onCreateStudyNote={(nb) =>
              void handleCreateStudyNote({ id: nb.id, name: nb.name, hasNote: Boolean(nb.studyNote) })
            }
            onViewStudyNote={(nb) => void handleViewStudyNote(nb)}
            onClose={() => setIsNotebooksOpen(false)}
          />

          <StudyNoteModal
            note={studyNote}
            isGenerating={studyNote ? generatingNoteIds.has(studyNote.notebookId) : false}
            onRegenerate={(note) =>
              void handleCreateStudyNote({ id: note.notebookId, name: note.notebookName, hasNote: true })
            }
            onClose={() => setStudyNote(null)}
          />

          <SettingsModal
            isOpen={isSettingsModalOpen}
            user={currentUser}
            videos={videos}
            preferences={pipelinePreferences}
            hardware={isAdmin ? hardware : null}
            effort={isAdmin ? effort : null}
            systemInfo={systemInfo}
            onSavePreferences={handleSavePreferences}
            onLogout={handleLogout}
            onAccountDeleted={handleAccountDeleted}
            onGoToLogin={() => {
              setIsSettingsModalOpen(false);
              navigate('/login');
            }}
            onClose={() => setIsSettingsModalOpen(false)}
          />
        </div>
      ) : (
        <VideoPreview
          video={selectedVideo}
          matchedEntries={matchedEntries}
          initialSeekSeconds={initialSeekSeconds}
          canOpenOutline={!USE_MOCK && isServerVideo(selectedVideo)}
          canEditOutline={Boolean(currentUser)}
          renderOutlineNotebookMenu={renderOutlineNotebookMenu(selectedVideo)}
          onBack={() => setActiveScreen('input')}
          onToast={showToast}
        />
      )}
    </>
  );
};

export default App;
