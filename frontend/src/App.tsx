import React, { useState, useEffect } from 'react';
import type { VideoItem, ActiveScreen, TimestampEntry, SearchHitItem } from './types';
import { INITIAL_VIDEOS, INITIAL_SEARCH_HITS } from './data';
import { VideoList } from './components/VideoList';
import { VideoSearchLayout } from './components/VideoSearchLayout';
import { VideoPreview } from './components/VideoPreview';
import { videoApi, type BackendSegmentSummary } from './services/api';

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
    confidence: 100,
    text: seg.ocr_text_preview || 'Slide segment',
    thumbnailUrl: seg.keyframe_thumbnail_url,
  }));
}

export const App: React.FC = () => {
  const [activeScreen, setActiveScreen] = useState<ActiveScreen>('input');
  const [videos, setVideos] = useState<VideoItem[]>(INITIAL_VIDEOS);
  const [selectedVideo, setSelectedVideo] = useState<VideoItem | null>(
    videos.length > 0 ? videos[0] : null
  );
  const [initialSeekSeconds, setInitialSeekSeconds] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  // Collapsible Sidebar & Search Layout States
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);
  const [searchResults, setSearchResults] = useState<SearchHitItem[]>(INITIAL_SEARCH_HITS);
  const [searchQuery, setSearchQuery] = useState<string>('');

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

    let targetVideo = video;

    if (!video.entries || video.entries.length === 0) {
      try {
        const details = await videoApi.getVideoDetails(video.id);
        const segmentEntries = mapBackendSegmentsToEntries(details.segments || []);
        targetVideo = {
          ...video,
          entries: segmentEntries,
          duration: formatSecondsToTimeString(details.duration),
          durationSecs: details.duration,
        };
        setVideos((prev) =>
          prev.map((v) => (v.id === video.id ? targetVideo : v))
        );
      } catch (err) {
        console.warn('Could not fetch video segments from backend:', err);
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
    try {
      await videoApi.deleteVideo(video.id);
    } catch (e) {
      // Local deletion fallback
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
      console.warn('Backend upload failed or offline. Retaining local video mode:', err);
      setVideos((prev) =>
        prev.map((v) => (v.id === localId ? { ...v, status: 'ready', selected: true } : v))
      );
    }
  };

  // Search Engine Callbacks
  const handleSearch = async (queryText: string) => {
    setSearchQuery(queryText);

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

    try {
      const searchRes = await videoApi.search(queryText, targetVideoId, 'video', 5, 0.4);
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
      showToast(`Search completed: ${mappedHits.length} matching moments found.`);
    } catch (err) {
      console.warn('Backend search unavailable. Filtering local hits:', err);
      // Filter or update mock hits based on query keywords
      const lower = queryText.toLowerCase();
      const filtered = INITIAL_SEARCH_HITS.filter(
        (hit) =>
          hit.videoTitle.toLowerCase().includes(lower) ||
          hit.reason.toLowerCase().includes(lower) ||
          lower.includes('how') ||
          lower.includes('prove') ||
          lower.includes('statement') ||
          lower.includes('logic') ||
          lower.includes('number') ||
          lower.includes('lecture')
      );
      setSearchResults(filtered.length > 0 ? filtered : INITIAL_SEARCH_HITS);
      showToast(`Search preview: ${filtered.length > 0 ? filtered.length : INITIAL_SEARCH_HITS.length} matching moments.`);
    }
  };

  const handleSelectSearchResult = async (hit: SearchHitItem) => {
    // Locate the video in the videos list
    let target = videos.find((v) => v.id === hit.videoId || v.title === hit.videoTitle);

    const hitConfPct = Math.round(hit.confidence > 1 ? hit.confidence : hit.confidence * 100);

    let entries = target?.entries ? [...target.entries] : [];

    // If target has no entries yet, attempt to load them from backend
    if (target && entries.length === 0) {
      try {
        const details = await videoApi.getVideoDetails(target.id);
        entries = mapBackendSegmentsToEntries(details.segments || []);
      } catch (err) {
        console.warn('Could not fetch video segments from backend:', err);
      }
    }

    if (entries.length > 0) {
      // Synchronize entries with matching search hits
      entries = entries.map((entry) => {
        // Direct match with the clicked search hit
        if (entry.id === hit.segmentId || Math.abs(entry.seconds - hit.timestamp) < 2) {
          return {
            ...entry,
            confidence: hitConfPct,
            text: hit.reason || entry.text,
          };
        }
        // Also sync any other hit for this video present in searchResults
        const otherHit = searchResults.find(
          (h) =>
            h.videoId === hit.videoId &&
            (h.segmentId === entry.id || Math.abs(h.timestamp - entry.seconds) < 2)
        );
        if (otherHit) {
          const otherConf = Math.round(otherHit.confidence > 1 ? otherHit.confidence : otherHit.confidence * 100);
          return {
            ...entry,
            confidence: otherConf,
            text: otherHit.reason || entry.text,
          };
        }
        return entry;
      });
    } else {
      // Fallback: construct entry from search hit
      entries = [
        {
          id: hit.segmentId,
          timestamp: formatSecondsToTimeString(hit.timestamp),
          seconds: hit.timestamp,
          confidence: hitConfPct,
          text: hit.reason,
          thumbnailUrl: hit.keyframeThumbnailUrl,
        },
      ];
    }

    const updatedTarget: VideoItem = target
      ? { ...target, entries }
      : {
          id: hit.videoId,
          title: hit.videoTitle,
          duration: '12:48',
          durationSecs: 768,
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
