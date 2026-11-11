import React, { useState, useEffect } from 'react';
import type { VideoItem, ChatMessage, ActiveScreen, TimestampEntry } from './types';
import { INITIAL_VIDEOS, INITIAL_MESSAGES } from './data';
import { VideoList } from './components/VideoList';
import { ChatStream } from './components/ChatStream';
import { VideoPreview } from './components/VideoPreview';
import { videoApi, type BackendSegmentSummary } from './services/api';

function formatSecondsToTimeString(totalSecs: number): string {
  if (isNaN(totalSecs) || totalSecs < 0) return '00:00';
  const mins = Math.floor(totalSecs / 60);
  const secs = Math.floor(totalSecs % 60);
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

function parseTimestampToSeconds(ts: string): number {
  const parts = ts.split(':');
  if (parts.length === 2) {
    const m = parseInt(parts[0], 10) || 0;
    const s = parseInt(parts[1], 10) || 0;
    return m * 60 + s;
  }
  return 0;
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
  const [messages, setMessages] = useState<ChatMessage[]>(INITIAL_MESSAGES);
  const [selectedVideo, setSelectedVideo] = useState<VideoItem | null>(
    videos.length > 0 ? videos[0] : null
  );
  const [initialSeekSeconds, setInitialSeekSeconds] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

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
            selected: false,
            entries: [],
          }));

          // Default selection to first ready video
          const firstReady = loadedVideos.find((v) => v.status !== 'processing');
          if (firstReady) {
            firstReady.selected = true;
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

    // Touchpoint C: If video segments are not yet loaded, fetch them from backend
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
      // Local deletion even if backend is offline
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

    // Compute duration locally for instant fallback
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
      selected: false,
      status: 'processing',
      entries: [],
    };

    setVideos((prev) => [newVideo, ...prev]);
    showToast(`Uploading: ${cleanName}`);

    // Call backend upload endpoint (Touchpoint A)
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

      // Poll background job status until completed
      if (jobId) {
        const intervalId = window.setInterval(async () => {
          try {
            const statusRes = await videoApi.getJobStatus(jobId);
            if (statusRes.status === 'completed') {
              window.clearInterval(intervalId);

              // Immediately fetch generated slide segments and details from backend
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
            // Wait for next poll tick
          }
        }, 2000);
      }
    } catch (err) {
      console.warn('Backend upload failed or offline. Retaining local video mode:', err);
      // Mark as ready in local session if backend unreachable
      setVideos((prev) =>
        prev.map((v) => (v.id === localId ? { ...v, status: 'ready', selected: true } : v))
      );
    }
  };

  // Chat Stream Callbacks (Touchpoint B)
  const handleSendMessage = async (text: string) => {
    const userMsg: ChatMessage = {
      id: `msg-${Date.now()}`,
      sender: 'user',
      text,
    };
    setMessages((prev) => [...prev, userMsg]);

    const targetVideo =
      (selectedVideo && selectedVideo.status !== 'processing' ? selectedVideo : null) ||
      videos.find((v) => v.selected && v.status !== 'processing') ||
      videos.find((v) => v.status !== 'processing') ||
      null;

    const targetVideoId = targetVideo ? targetVideo.id : 'vid_9f8a2c1b';

    try {
      const searchRes = await videoApi.search(text, targetVideoId, 'video', 5, 0.4);
      const mappedHits = searchRes.hits.map((h) => ({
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

      const summaryText =
        mappedHits.length > 0
          ? `Found ${mappedHits.length} relevant moment${mappedHits.length > 1 ? 's' : ''} in the lecture:`
          : 'No confident matching moment found for this query.';

      const aiMsg: ChatMessage = {
        id: `msg-${Date.now() + 1}`,
        sender: 'assistant',
        text: summaryText,
        hits: mappedHits,
      };

      setMessages((prev) => [...prev, aiMsg]);

      // Highlight / populate search hits in preview cards for this video
      if (mappedHits.length > 0 && targetVideo) {
        const hitEntries = mappedHits.map((h) => ({
          id: h.segmentId,
          timestamp: formatSecondsToTimeString(h.timestamp),
          seconds: h.timestamp,
          confidence: Math.round(h.confidence * 100),
          text: h.reason,
          thumbnailUrl: h.keyframeThumbnailUrl,
        }));

        setVideos((prev) =>
          prev.map((v) => (v.id === targetVideo.id ? { ...v, entries: hitEntries } : v))
        );
        if (selectedVideo?.id === targetVideo.id) {
          setSelectedVideo((prev) => (prev ? { ...prev, entries: hitEntries } : null));
        }
      }
    } catch (err) {
      console.warn('Backend search unavailable. Using fallback response:', err);
      setTimeout(() => {
        const aiMsg: ChatMessage = {
          id: `msg-${Date.now() + 1}`,
          sender: 'assistant',
          text: `Analyzing your query...\n\n⏱ [02:44 - 06:12] - Relevant discussion found with 91% confidence.\n\nYou can click the timestamp above to jump directly to this section in the video player.`,
        };
        setMessages((prev) => [...prev, aiMsg]);
      }, 700);
    }
  };

  const handleTimestampClick = (range: string, hitSeconds?: number) => {
    const readyVideos = videos.filter((v) => v.status !== 'processing' && v.status !== 'failed');
    if (!selectedVideo && readyVideos.length === 0) {
      showToast('Please upload or select an indexed lecture video first');
      return;
    }
    const targetVid = (selectedVideo && selectedVideo.status !== 'processing') ? selectedVideo : readyVideos[0];
    if (targetVid) {
      setSelectedVideo(targetVid);
    }

    const secs =
      typeof hitSeconds === 'number'
        ? hitSeconds
        : parseTimestampToSeconds(range.split('-')[0].trim());

    setInitialSeekSeconds(secs);
    setActiveScreen('preview');
    showToast(`Seeking to [${formatSecondsToTimeString(secs)}] in Video Preview`);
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
              onSelectVideo={handleSelectVideo}
              onToggleCheck={handleToggleCheck}
              onDeleteVideo={handleDeleteVideo}
              onToggleSelectAll={handleToggleSelectAll}
              onUploadVideo={handleUploadVideo}
            />
            <ChatStream
              messages={messages}
              onSendMessage={handleSendMessage}
              onTimestampClick={handleTimestampClick}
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
