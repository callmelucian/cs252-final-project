import React, { useState, useEffect, useRef } from 'react';
import type { VideoItem, ActiveScreen, TimestampEntry, SearchHitItem, IndexingProgress } from './types';
import { isSearchable } from './types';
import { INITIAL_VIDEOS, INITIAL_SEARCH_HITS } from './data';
import { VideoList } from './components/VideoList';
import { VideoSearchLayout } from './components/VideoSearchLayout';
import { VideoPreview } from './components/VideoPreview';
import {
  videoApi,
  watchJob,
  TERMINAL_JOB_STATUSES,
  type BackendHardwareInfo,
  type BackendIndexState,
  type EffortLevel,
  type BackendJobStatusResponse,
  type BackendSegmentSummary,
} from './services/api';

// Demo/mock data is only used when explicitly enabled (VITE_USE_MOCK=1); otherwise the
// UI always reflects the real backend, including its failures.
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

const EFFORT_STORAGE_KEY = 'lectureNav.hardwareEffort';

function loadStoredEffort(): EffortLevel | null {
  try {
    return (window.localStorage.getItem(EFFORT_STORAGE_KEY) as EffortLevel | null) || null;
  } catch {
    return null;
  }
}

export const App: React.FC = () => {
  const [activeScreen, setActiveScreen] = useState<ActiveScreen>('input');
  const [videos, setVideos] = useState<VideoItem[]>(USE_MOCK ? INITIAL_VIDEOS : []);
  const [selectedVideo, setSelectedVideo] = useState<VideoItem | null>(
    videos.length > 0 ? videos[0] : null
  );
  const [initialSeekSeconds, setInitialSeekSeconds] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  // Collapsible Sidebar & Search Layout States
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);
  const [searchResults, setSearchResults] = useState<SearchHitItem[]>(USE_MOCK ? INITIAL_SEARCH_HITS : []);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [searchError, setSearchError] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState<boolean>(false);
  const [searchWarnings, setSearchWarnings] = useState<string[]>([]);
  // Hardware effort levels offered by the server, and the one used for new uploads.
  const [hardware, setHardware] = useState<BackendHardwareInfo | null>(null);
  const [effort, setEffort] = useState<EffortLevel | null>(loadStoredEffort);
  // Only the latest search may update the results (older, slower responses are ignored).
  const latestSearchId = useRef(0);
  // One live progress subscription per video being indexed (video id -> stop function).
  const jobWatchers = useRef(new Map<string, () => void>());

  useEffect(() => {
    const watchers = jobWatchers.current;
    return () => {
      watchers.forEach((stop) => stop());
      watchers.clear();
    };
  }, []);

  /** Apply a change to a video both in the list and in the open preview. */
  const patchVideo = (videoId: string, patch: Partial<VideoItem>) => {
    setVideos((prev) => prev.map((v) => (v.id === videoId ? { ...v, ...patch } : v)));
    setSelectedVideo((prev) => (prev && prev.id === videoId ? { ...prev, ...patch } : prev));
  };

  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage((current) => (current === msg ? null : current));
    }, 3000);
  };

  /** Follow a job's per-stage progress live; the video becomes searchable as soon as its first index is published. */
  const startWatchingJob = (videoId: string, jobId: string, title: string) => {
    jobWatchers.current.get(videoId)?.();
    let announcedSearchable = false;

    const stop = watchJob(
      jobId,
      async (job) => {
        const patch: Partial<VideoItem> = {
          ...indexStateFromBackend(job),
          slideCount: job.slide_count,
          progress: progressFromJob(job),
          jobId,
        };
        const finished = TERMINAL_JOB_STATUSES.includes(job.status);

        if (!finished) {
          if (job.searchable && !announcedSearchable) {
            announcedSearchable = true;
            showToast(`🔎 "${title}" can be searched now — results are partial until indexing finishes.`);
          }
          patchVideo(videoId, { ...patch, status: 'processing' });
          return;
        }

        jobWatchers.current.delete(videoId);
        if (job.status === 'failed') {
          patchVideo(videoId, { ...patch, status: 'failed' });
          showToast(`Indexing failed for: ${title}`);
          return;
        }

        const extra: Partial<VideoItem> = {};
        try {
          const details = await videoApi.getVideoDetails(videoId);
          extra.entries = mapBackendSegmentsToEntries(details.segments || []);
          if (details.duration) {
            extra.durationSecs = Math.floor(details.duration);
            extra.duration = formatSecondsToTimeString(extra.durationSecs);
          }
        } catch (e) {
          console.warn('Could not fetch segments upon job completion:', e);
        }
        patchVideo(videoId, { ...patch, ...extra, status: 'ready', progress: undefined });
        showToast(
          job.status === 'completed'
            ? `Lecture indexing ready: ${title}`
            : `⚠️ "${title}" was indexed with errors (${job.error || 'a stage failed'}); results may be incomplete.`
        );
      },
      () => jobWatchers.current.delete(videoId)
    );
    jobWatchers.current.set(videoId, stop);
  };

  useEffect(() => {
    videoApi
      .getHardware()
      .then((info) => {
        setHardware(info);
        // Keep a remembered choice only if the server still offers it.
        setEffort((current) =>
          current && info.effort_levels.some((l) => l.level === current) ? current : info.default_effort
        );
      })
      .catch((err) => console.warn('Hardware effort levels unavailable:', err));
  }, []);

  const handleEffortChange = (level: EffortLevel) => {
    setEffort(level);
    try {
      window.localStorage.setItem(EFFORT_STORAGE_KEY, level);
    } catch {
      /* private mode: the choice just isn't remembered */
    }
  };

  // Initial Load: Fetch video list from backend if available
  useEffect(() => {
    let isMounted = true;
    async function loadBackendVideos() {
      try {
        const res = await videoApi.listVideos();
        if (isMounted && res.items && res.items.length > 0) {
          const loadedVideos: VideoItem[] = res.items.map((item) => ({
            id: item.video_id,
            title: item.title,
            duration: formatSecondsToTimeString(item.duration),
            durationSecs: item.duration,
            status: item.status,
            selected: true,
            entries: [],
            slideCount: item.slide_count,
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
          res.items
            .filter((item) => item.active_job_id)
            .forEach((item) => startWatchingJob(item.video_id, item.active_job_id as string, item.title));
        }
      } catch (err) {
        console.warn('Backend not currently reachable. Operating in local mode:', err);
      }
    }
    loadBackendVideos();
    return () => {
      isMounted = false;
    };
  }, []);

  // Video List Callbacks
  const handleSelectVideo = async (video: VideoItem) => {
    if (video.status === 'processing' && !video.searchable) {
      showToast(`⏳ "${video.title}" is still being indexed. Preview will be available once its first index is ready.`);
      return;
    }
    if (video.status === 'failed') {
      showToast(`❌ Indexing failed for "${video.title}". Please try re-uploading.`);
      return;
    }

    setVideos((prev) =>
      prev.map((v) => ({
        ...v,
        selected: v.id === video.id,
      }))
    );

    let targetVideo = {
      ...video,
      entries: [], // Reset entries: browsing library without query displays empty state
    };

    if (!video.durationSecs) {
      try {
        const details = await videoApi.getVideoDetails(video.id);
        targetVideo = {
          ...targetVideo,
          duration: formatSecondsToTimeString(details.duration),
          durationSecs: details.duration,
        };
        setVideos((prev) =>
          prev.map((v) => (v.id === video.id ? targetVideo : v))
        );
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
    if (!isSearchable(video)) {
      showToast(
        video.status === 'failed'
          ? `Cannot select "${video.title}": indexing failed.`
          : `Cannot select "${video.title}" yet: nothing is indexed so far.`
      );
      return;
    }
    setVideos((prev) =>
      prev.map((v) =>
        v.id === video.id ? { ...v, selected: !v.selected } : v
      )
    );
    const willBeSelected = !video.selected;
    showToast(`${willBeSelected ? 'Selected' : 'Deselected'} for search: ${video.title}`);
  };

  const handleDeleteVideo = async (video: VideoItem) => {
    const confirmed = window.confirm(
      `Are you sure you want to delete "${video.title}"? This action cannot be undone.`
    );
    if (!confirmed) return;

    jobWatchers.current.get(video.id)?.();
    jobWatchers.current.delete(video.id);
    try {
      await videoApi.deleteVideo(video.id);
    } catch (err) {
      // Keep the video in the list: the backend still has it.
      console.error('Delete request failed:', err);
      showToast(`❌ Could not delete "${video.title}": ${describeApiError(err)}`);
      return;
    }
    setVideos((prev) => prev.filter((v) => v.id !== video.id));
    if (selectedVideo?.id === video.id) {
      setSelectedVideo(null);
    }
    showToast(`Removed: ${video.title}`);
  };

  const handleToggleSelectAll = () => {
    const readyVideos = videos.filter(isSearchable);
    const allReadySelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);
    const nextState = !allReadySelected;
    setVideos((prev) =>
      prev.map((v) => (!isSearchable(v) ? { ...v, selected: false } : { ...v, selected: nextState }))
    );
    showToast(nextState ? 'Selected all searchable lectures for search' : 'Deselected all lectures');
  };

  const handleUploadVideo = async (file: File) => {
    const cleanName = file.name.replace(/\.[^/.]+$/, '');
    const localId = `upload-${Date.now()}`;

    const tempVideo = document.createElement('video');
    tempVideo.preload = 'metadata';
    tempVideo.src = URL.createObjectURL(file);

    let initialDurationStr = 'Processing...';
    let initialSecs = 0;

    tempVideo.onloadedmetadata = () => {
      URL.revokeObjectURL(tempVideo.src);
      const totalSecs = Math.floor(tempVideo.duration);
      initialDurationStr = formatSecondsToTimeString(totalSecs);
      initialSecs = totalSecs;
      setVideos((prev) =>
        prev.map((v) =>
          v.id === localId
            ? { ...v, duration: initialDurationStr, durationSecs: initialSecs }
            : v
        )
      );
    };

    const newVideo: VideoItem = {
      id: localId,
      title: cleanName,
      duration: initialDurationStr,
      file,
      selected: true,
      status: 'processing',
      entries: [],
    };

    setVideos((prev) => [newVideo, ...prev]);
    showToast(`Uploading: ${cleanName}`);

    try {
      const uploadRes = await videoApi.uploadVideo(file, cleanName, 'basic', effort ?? undefined);
      const assignedId = uploadRes.video_id || localId;
      const jobId = uploadRes.job_id;

      setVideos((prev) =>
        prev.map((v) =>
          v.id === localId
            ? { ...v, id: assignedId, jobId, status: 'processing' }
            : v
        )
      );
      if (selectedVideo?.id === localId) {
        setSelectedVideo((prev) => (prev ? { ...prev, id: assignedId, jobId, status: 'processing' } : null));
      }
      showToast(`Uploaded to server. Indexing initiated...`);

      if (jobId) {
        startWatchingJob(assignedId, jobId, cleanName);
      }
    } catch (err) {
      console.warn('Backend upload failed or offline. Retaining local video mode:', err);
      setVideos((prev) =>
        prev.map((v) => (v.id === localId ? { ...v, status: 'ready', selected: true } : v))
      );
    }
  };

  // Search Engine Callbacks
  const handleSearch = async (queryText: string) => {
    setSearchQuery(queryText);
    setSearchError(null);

    const readyVideos = videos.filter(isSearchable);
    if (readyVideos.length === 0) {
      showToast('⚠️ No indexed lectures available yet. Please upload a video first.');
      setSearchResults([]);
      setSearchWarnings([]);
      return;
    }

    const targetVideo =
      (selectedVideo && isSearchable(selectedVideo) ? selectedVideo : null) ||
      readyVideos.find((v) => v.selected) ||
      readyVideos[0];

    const targetVideoId = targetVideo.id;
    const searchId = ++latestSearchId.current;
    setIsSearching(true);

    try {
      const searchRes = await videoApi.search(queryText, targetVideoId, 'video', 5, 0.4);
      if (searchId !== latestSearchId.current) return; // a newer search has started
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
          ? `Search completed: ${mappedHits.length} matching moments found${partialNote}.`
          : 'No matching moments found.'
      );
    } catch (err) {
      if (searchId !== latestSearchId.current) return; // a newer search has started
      if (USE_MOCK) {
        console.warn('Backend search unavailable. Filtering mock hits (VITE_USE_MOCK=1):', err);
        const lower = queryText.toLowerCase();
        const filtered = INITIAL_SEARCH_HITS.filter(
          (hit) =>
            hit.videoTitle.toLowerCase().includes(lower) || hit.reason.toLowerCase().includes(lower)
        );
        setSearchResults(filtered);
        showToast(`[Mock mode] ${filtered.length} mock moments.`);
        return;
      }
      const message = describeApiError(err);
      console.error('Search request failed:', err);
      setSearchResults([]);
      setSearchWarnings([]);
      setSearchError(message);
      showToast(`❌ Search failed: ${message}`);
    } finally {
      if (searchId === latestSearchId.current) setIsSearching(false);
    }
  };

  const handleSelectSearchResult = async (hit: SearchHitItem) => {
    // Locate the video in the videos list
    let target = videos.find((v) => v.id === hit.videoId || v.title === hit.videoTitle);

    // Strictly filter searchResults to matched moments belonging to THIS video only!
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
        text: h.reason || (h.evidence?.speechSnippet || h.evidence?.slideSnippet || 'Matched query moment'),
        thumbnailUrl: h.keyframeThumbnailUrl,
        evidence: h.evidence,
      };
    });

    // If target has no duration, attempt to fetch details for duration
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

  return (
    <>
      {/* Toast Notification */}
      {toastMessage && <div className="toast-notice">{toastMessage}</div>}

      {/* Screen Routing */}
      {activeScreen === 'input' || !selectedVideo ? (
        <div
          className="desktop-input-layout"
          data-node-id="1:6"
          data-name="Desktop - Input Layout"
        >
          {/* Header Title (Node 27:7) */}
          <h1 className="header-title" data-node-id="27:7">
            Lecture Segmentation Tool
          </h1>

          <div className="layout-content">
            <VideoList
              videos={videos}
              isCollapsed={isSidebarCollapsed}
              onToggleCollapse={() => setIsSidebarCollapsed((prev) => !prev)}
              onSelectVideo={handleSelectVideo}
              onToggleCheck={handleToggleCheck}
              onDeleteVideo={handleDeleteVideo}
              onToggleSelectAll={handleToggleSelectAll}
              onUploadVideo={handleUploadVideo}
              hardware={hardware}
              effort={effort}
              onEffortChange={handleEffortChange}
            />
            <VideoSearchLayout
              isSidebarCollapsed={isSidebarCollapsed}
              results={searchResults}
              query={searchQuery}
              errorMessage={searchError}
              warnings={searchWarnings}
              isSearching={isSearching}
              onSearch={handleSearch}
              onSelectResult={handleSelectSearchResult}
            />
          </div>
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
