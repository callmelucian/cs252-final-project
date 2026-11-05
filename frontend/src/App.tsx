import React, { useState } from 'react';
import type { VideoItem, ChatMessage, ActiveScreen } from './types';
import { INITIAL_VIDEOS, INITIAL_MESSAGES } from './data';
import { VideoList } from './components/VideoList';
import { ChatStream } from './components/ChatStream';
import { VideoPreview } from './components/VideoPreview';

function parseTimestampToSeconds(ts: string): number {
  const parts = ts.split(':');
  if (parts.length === 2) {
    const m = parseInt(parts[0], 10) || 0;
    const s = parseInt(parts[1], 10) || 0;
    return m * 60 + s;
  }
  return 0;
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

  // Video List Callbacks
  const handleSelectVideo = (video: VideoItem) => {
    setVideos((prev) =>
      prev.map((v) => ({
        ...v,
        selected: v.id === video.id,
      }))
    );
    setSelectedVideo(video);
    setInitialSeekSeconds(0);
    setActiveScreen('preview');
    showToast(`Opening preview: ${video.title}`);
  };

  const handleToggleCheck = (video: VideoItem) => {
    setVideos((prev) =>
      prev.map((v) =>
        v.id === video.id ? { ...v, selected: !v.selected } : v
      )
    );
    const willBeSelected = !video.selected;
    showToast(`${willBeSelected ? 'Checked' : 'Unchecked'}: ${video.title}`);
  };

  const handleDeleteVideo = (video: VideoItem) => {
    setVideos((prev) => prev.filter((v) => v.id !== video.id));
    if (selectedVideo?.id === video.id) {
      setSelectedVideo(null);
    }
    showToast(`Removed: ${video.title}`);
  };

  const handleToggleSelectAll = () => {
    const allSelected = videos.length > 0 && videos.every((v) => v.selected);
    const nextState = !allSelected;
    setVideos((prev) => prev.map((v) => ({ ...v, selected: nextState })));
    showToast(nextState ? 'Selected all lectures' : 'Deselected all lectures');
  };

  const handleUploadVideo = (file: File) => {
    const cleanName = file.name.replace(/\.[^/.]+$/, '');
    const newVideo: VideoItem = {
      id: `upload-${Date.now()}`,
      title: cleanName,
      duration: 'Processing...',
      file,
      selected: true,
      entries: [],
    };

    const tempVideo = document.createElement('video');
    tempVideo.preload = 'metadata';
    tempVideo.src = URL.createObjectURL(file);
    tempVideo.onloadedmetadata = () => {
      URL.revokeObjectURL(tempVideo.src);
      const totalSecs = Math.floor(tempVideo.duration);
      const mins = Math.floor(totalSecs / 60);
      const secs = totalSecs % 60;
      newVideo.duration = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
      newVideo.durationSecs = totalSecs;
      setVideos((prev) =>
        prev.map((v) => (v.id === newVideo.id ? { ...newVideo } : v))
      );
    };

    setVideos((prev) => [
      newVideo,
      ...prev.map((v) => ({ ...v, selected: false })),
    ]);
    setSelectedVideo(newVideo);
    showToast(`Uploaded: ${cleanName}`);
  };

  // Chat Stream Callbacks
  const handleSendMessage = (text: string) => {
    const userMsg: ChatMessage = {
      id: `msg-${Date.now()}`,
      sender: 'user',
      text,
    };
    setMessages((prev) => [...prev, userMsg]);

    setTimeout(() => {
      const aiMsg: ChatMessage = {
        id: `msg-${Date.now() + 1}`,
        sender: 'assistant',
        text: `Analyzing your query...\n\n⏱ [02:44 - 06:12] — Relevant discussion found with 91% confidence.\n\nYou can click the timestamp above to jump directly to this section in the video player.`,
      };
      setMessages((prev) => [...prev, aiMsg]);
    }, 700);
  };

  const handleTimestampClick = (range: string) => {
    if (!selectedVideo && videos.length === 0) {
      showToast('Please upload a lecture video first');
      return;
    }
    if (!selectedVideo && videos.length > 0) {
      setSelectedVideo(videos[0]);
    }
    const startTime = range.split('-')[0].trim();
    const secs = parseTimestampToSeconds(startTime);
    setInitialSeekSeconds(secs);
    setActiveScreen('preview');
    showToast(`Seeking to [${startTime}] in Video Preview`);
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
