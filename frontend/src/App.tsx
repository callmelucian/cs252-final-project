import React, { useState, useEffect, useRef, useCallback } from 'react';
import type { VideoItem, ActiveScreen, TimestampEntry, SearchHitItem } from './types';
import { INITIAL_VIDEOS, INITIAL_SEARCH_HITS } from './data';
import { VideoList } from './components/VideoList';
import { VideoSearchLayout } from './components/VideoSearchLayout';
import { VideoPreview } from './components/VideoPreview';
import { videoApi, type BackendSegmentSummary, type BackendJobStatusResponse } from './services/api';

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

const JOB_POLL_INTERVAL_MS = 2000;

function isNotFound(err: unknown): boolean {
  return (err as { response?: { status?: number } })?.response?.status === 404;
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
  // Only the latest search may update the results (older, slower responses are ignored).
  const latestSearchId = useRef(0);

  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage((current) => (current === msg ? null : current));
    }, 3000);
  };

  // Job pollers keyed by video id: one per processing video, cleared on completion,
  // failure, deletion and unmount.
  const pollersRef = useRef<Map<string, number>>(new Map());
  const pollInFlightRef = useRef<Set<string>>(new Set());

  const stopPolling = useCallback((videoId: string) => {
    const intervalId = pollersRef.current.get(videoId);
    if (intervalId !== undefined) {
      window.clearInterval(intervalId);
      pollersRef.current.delete(videoId);
    }
    pollInFlightRef.current.delete(videoId);
  }, []);

  useEffect(() => {
    const pollers = pollersRef.current;
    return () => {
      pollers.forEach((intervalId) => window.clearInterval(intervalId));
      pollers.clear();
    };
  }, []);

  /** Apply a partial update to a video in the list and, if open, in the preview. */
  const patchVideo = useCallback((videoId: string, patch: Partial<VideoItem>) => {
    setVideos((prev) => prev.map((v) => (v.id === videoId ? { ...v, ...patch } : v)));
    setSelectedVideo((prev) => (prev && prev.id === videoId ? { ...prev, ...patch } : prev));
  }, []);

  const startPolling = useCallback(
    (videoId: string, jobId: string, title: string) => {
      if (pollersRef.current.has(videoId)) return;

      const tick = async () => {
        if (pollInFlightRef.current.has(videoId)) return; // previous request still running
        pollInFlightRef.current.add(videoId);
        let statusRes: BackendJobStatusResponse;
        try {
          statusRes = await videoApi.getJobStatus(jobId);
        } catch (err) {
          pollInFlightRef.current.delete(videoId);
          if (isNotFound(err)) {
            stopPolling(videoId); // job (and usually the video) no longer exists
          }
          return; // transient error: keep polling
        }
        pollInFlightRef.current.delete(videoId);
        if (!pollersRef.current.has(videoId)) return; // stopped (e.g. deleted) meanwhile

        if (statusRes.status === 'completed') {
          stopPolling(videoId);
          const patch: Partial<VideoItem> = {
            status: 'ready',
            selected: true,
            jobStage: 'completed',
            progressPercent: 100,
            jobDetail: statusRes.detail_message ?? undefined,
          };
          try {
            const details = await videoApi.getVideoDetails(videoId);
            patch.entries = mapBackendSegmentsToEntries(details.segments || []);
            if (details.duration) {
              patch.durationSecs = Math.floor(details.duration);
              patch.duration = formatSecondsToTimeString(patch.durationSecs);
            }
          } catch (e) {
            console.warn('Could not fetch segments upon job completion:', e);
          }
          patchVideo(videoId, patch);
          showToast(`Lecture indexing ready: ${title}`);
        } else if (statusRes.status === 'failed') {
          stopPolling(videoId);
          const reason = statusRes.error || statusRes.detail_message || 'Indexing failed';
          patchVideo(videoId, {
            status: 'failed',
            selected: false,
            jobStage: 'failed',
            errorMessage: reason,
          });
          showToast(`❌ Indexing failed for "${title}": ${reason}`);
        } else {
          patchVideo(videoId, {
            jobStage: statusRes.status,
            progressPercent: statusRes.progress_percent,
            jobDetail: statusRes.detail_message ?? undefined,
          });
        }
      };

      const intervalId = window.setInterval(tick, JOB_POLL_INTERVAL_MS);
      pollersRef.current.set(videoId, intervalId);
      void tick();
    },
    [patchVideo, stopPolling]
  );

  // Initial load: fetch the video list and resume polling for videos still being indexed.
  useEffect(() => {
    let isMounted = true;
    async function loadBackendVideos() {
      try {
        const res = await videoApi.listVideos();
        if (!isMounted || !res.items || res.items.length === 0) return;
        const loadedVideos: VideoItem[] = res.items.map((item) => ({
          id: item.video_id,
          title: item.title,
          duration: formatSecondsToTimeString(item.duration),
          durationSecs: item.duration,
          status: item.status,
          selected: item.status === 'ready',
          jobId: item.latest_job?.job_id,
          jobStage: item.latest_job?.status,
          progressPercent: item.latest_job?.progress_percent,
          jobDetail: item.latest_job?.detail_message ?? undefined,
          errorMessage: item.status === 'failed' ? item.latest_job?.error ?? undefined : undefined,
          entries: [],
        }));

        setVideos(loadedVideos);
        loadedVideos.forEach((v) => {
          if (v.status === 'processing' && v.jobId) startPolling(v.id, v.jobId, v.title);
        });
      } catch (err) {
        console.warn('Could not load the video list from the backend:', err);
        if (isMounted && !USE_MOCK) {
          showToast(`❌ Could not load lectures: ${describeApiError(err)}`);
        }
      }
    }
    loadBackendVideos();
    return () => {
      isMounted = false;
    };
  }, [startPolling]);

  // Video List Callbacks
  const handleSelectVideo = async (video: VideoItem) => {
    if (video.status === 'processing') {
      showToast(`⏳ "${video.title}" is still being indexed. Preview will be available once indexing finishes.`);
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
    if (video.status !== 'ready') {
      showToast(`Cannot select "${video.title}" for search while indexing.`);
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

    try {
      await videoApi.deleteVideo(video.id);
    } catch (err) {
      // Keep the video in the list: the backend still has it.
      console.error('Delete request failed:', err);
      showToast(`❌ Could not delete "${video.title}": ${describeApiError(err)}`);
      return;
    }
    stopPolling(video.id);
    setVideos((prev) => prev.filter((v) => v.id !== video.id));
    if (selectedVideo?.id === video.id) {
      setSelectedVideo(null);
    }
    showToast(`Removed: ${video.title}`);
  };

  const handleToggleSelectAll = () => {
    const readyVideos = videos.filter((v) => v.status === 'ready');
    const allReadySelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);
    const nextState = !allReadySelected;
    setVideos((prev) =>
      prev.map((v) => (v.status === 'ready' ? { ...v, selected: nextState } : { ...v, selected: false }))
    );
    showToast(nextState ? 'Selected all ready lectures for search' : 'Deselected all lectures');
  };

  const handleUploadVideo = async (file: File) => {
    const cleanName = file.name.replace(/\.[^/.]+$/, '');
    const localId = `upload-${Date.now()}`;

    const tempVideo = document.createElement('video');
    tempVideo.preload = 'metadata';
    tempVideo.src = URL.createObjectURL(file);

    tempVideo.onloadedmetadata = () => {
      URL.revokeObjectURL(tempVideo.src);
      const totalSecs = Math.floor(tempVideo.duration);
      // The local id is replaced by the backend id once the upload returns; match either.
      setVideos((prev) =>
        prev.map((v) =>
          (v.id === localId || v.file === file) && !v.durationSecs
            ? { ...v, duration: formatSecondsToTimeString(totalSecs), durationSecs: totalSecs }
            : v
        )
      );
    };
    tempVideo.onerror = () => URL.revokeObjectURL(tempVideo.src);

    const newVideo: VideoItem = {
      id: localId,
      title: cleanName,
      duration: 'Uploading...',
      file,
      selected: false,
      status: 'processing',
      jobStage: 'queued',
      progressPercent: 0,
      jobDetail: 'Uploading video file...',
      entries: [],
    };

    setVideos((prev) => [newVideo, ...prev]);
    showToast(`Uploading: ${cleanName}`);

    let assignedId: string;
    let jobId: string;
    try {
      const uploadRes = await videoApi.uploadVideo(file, cleanName);
      assignedId = uploadRes.video_id;
      jobId = uploadRes.job_id;
    } catch (err) {
      if (USE_MOCK) {
        // Demo mode only: keep the file as a locally playable video.
        console.warn('Backend upload failed; keeping local video (VITE_USE_MOCK=1):', err);
        setVideos((prev) =>
          prev.map((v) => (v.id === localId ? { ...v, status: 'ready', selected: true } : v))
        );
        return;
      }
      const message = describeApiError(err);
      console.error('Upload failed:', err);
      setVideos((prev) =>
        prev.map((v) =>
          v.id === localId ? { ...v, status: 'failed', selected: false, errorMessage: message } : v
        )
      );
      showToast(`❌ Upload failed for "${cleanName}": ${message}`);
      return;
    }

    setVideos((prev) =>
      prev.map((v) =>
        v.id === localId
          ? { ...v, id: assignedId, jobId, status: 'processing', jobStage: 'queued', progressPercent: 0 }
          : v
      )
    );
    showToast(`Uploaded to server. Indexing initiated...`);
    startPolling(assignedId, jobId, cleanName);
  };

  // Search Engine Callbacks
  const handleSearch = async (queryText: string) => {
    setSearchQuery(queryText);
    setSearchError(null);

    const readyVideos = videos.filter((v) => v.status === 'ready');
    if (readyVideos.length === 0) {
      showToast('⚠️ No indexed lectures available yet. Please upload a video first.');
      setSearchResults([]);
      return;
    }

    // Search every checked, fully indexed video.
    const targetVideoIds = readyVideos.filter((v) => v.selected).map((v) => v.id);
    if (targetVideoIds.length === 0) {
      showToast('⚠️ Select at least one indexed lecture to search.');
      setSearchResults([]);
      return;
    }

    const searchId = ++latestSearchId.current;
    setIsSearching(true);

    try {
      // Up to 5 moments per searched video, capped by the backend's limit of 20.
      const maxResults = Math.min(20, 5 * targetVideoIds.length);
      const searchRes = await videoApi.search(queryText, targetVideoIds, maxResults, 0.4);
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
      }));

      setSearchResults(mappedHits);
      showToast(
        mappedHits.length > 0
          ? `Search completed: ${mappedHits.length} matching moments found.`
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
            />
            <VideoSearchLayout
              isSidebarCollapsed={isSidebarCollapsed}
              results={searchResults}
              query={searchQuery}
              errorMessage={searchError}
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
