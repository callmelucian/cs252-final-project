import React, { useState, useEffect, useRef } from 'react';
import type { VideoItem, ActiveScreen, TimestampEntry, SearchHitItem } from './types';
import { INITIAL_VIDEOS, INITIAL_SEARCH_HITS } from './data';
import { VideoList } from './components/VideoList';
import { VideoSearchLayout } from './components/VideoSearchLayout';
import { VideoPreview } from './components/VideoPreview';
import { videoApi, type BackendSegmentSummary } from './services/api';

// Demo/mock data is only used when explicitly enabled (VITE_USE_MOCK=1); otherwise the
// UI always reflects the real backend, including its failures.
const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1';
// Id prefix of a video that has not (yet) been accepted by the server.
const LOCAL_UPLOAD_PREFIX = 'upload-';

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
          }));

          const firstReady = loadedVideos.find((v) => v.status !== 'processing');
          if (firstReady) {
            setSelectedVideo(firstReady);
          } else if (loadedVideos.length > 0) {
            setSelectedVideo(loadedVideos[0]);
          }

          setVideos(loadedVideos);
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
    if (video.status === 'processing') {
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
      // A failed upload only exists in this browser (local id): nothing to delete on the server.
      if (!video.id.startsWith(LOCAL_UPLOAD_PREFIX)) {
        await videoApi.deleteVideo(video.id);
      }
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
    const readyVideos = videos.filter((v) => v.status !== 'processing' && v.status !== 'failed');
    const allReadySelected = readyVideos.length > 0 && readyVideos.every((v) => v.selected);
    const nextState = !allReadySelected;
    setVideos((prev) =>
      prev.map((v) =>
        v.status === 'processing' || v.status === 'failed'
          ? { ...v, selected: false }
          : { ...v, selected: nextState }
      )
    );
    showToast(nextState ? 'Selected all ready lectures for search' : 'Deselected all lectures');
  };

  const handleUploadVideo = async (file: File) => {
    const cleanName = file.name.replace(/\.[^/.]+$/, '');
    const localId = `${LOCAL_UPLOAD_PREFIX}${Date.now()}`;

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
      const uploadRes = await videoApi.uploadVideo(file, cleanName, 'basic');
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
        const intervalId = window.setInterval(async () => {
          try {
            const statusRes = await videoApi.getJobStatus(jobId);
            if (statusRes.status === 'completed') {
              window.clearInterval(intervalId);

              let fetchedEntries: TimestampEntry[] = [];
              let durationSecs = initialSecs;
              let durationStr = initialDurationStr;

              try {
                const details = await videoApi.getVideoDetails(assignedId);
                fetchedEntries = mapBackendSegmentsToEntries(details.segments || []);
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
                        entries: fetchedEntries,
                        duration: durationStr,
                        durationSecs,
                      }
                    : v
                )
              );
              if (selectedVideo?.id === assignedId || selectedVideo?.id === localId) {
                setSelectedVideo((prev) =>
                  prev
                    ? {
                        ...prev,
                        id: assignedId,
                        status: 'ready',
                        selected: true,
                        entries: fetchedEntries,
                        duration: durationStr,
                        durationSecs,
                      }
                    : null
                );
              }
              showToast(`Lecture indexing ready: ${cleanName}`);
            } else if (statusRes.status === 'failed') {
              window.clearInterval(intervalId);
              setVideos((prev) =>
                prev.map((v) => (v.id === assignedId ? { ...v, status: 'failed' } : v))
              );
              showToast(`Indexing failed for: ${cleanName}`);
            }
          } catch (e) {
            // Keep polling
          }
        }, 2000);
      }
    } catch (err) {
      // The server does not have this video, so it cannot be searched: show it as failed.
      console.error('Upload failed:', err);
      setVideos((prev) =>
        prev.map((v) => (v.id === localId ? { ...v, status: 'failed', selected: false } : v))
      );
      showToast(`❌ Upload failed for "${cleanName}": ${describeApiError(err)}`);
    }
  };

  // Search Engine Callbacks
  const handleSearch = async (queryText: string) => {
    setSearchQuery(queryText);
    setSearchError(null);

    const readyVideos = videos.filter((v) => v.status !== 'processing' && v.status !== 'failed');
    if (readyVideos.length === 0) {
      showToast('⚠️ No indexed lectures available yet. Please upload a video first.');
      setSearchResults([]);
      return;
    }

    const targetVideo =
      (selectedVideo && selectedVideo.status !== 'processing' ? selectedVideo : null) ||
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
