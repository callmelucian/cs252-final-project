import './style.css';
import type { VideoItem, ChatMessage, ActiveScreen } from './types';
import { INITIAL_VIDEOS, INITIAL_MESSAGES } from './data';
import { createVideoListComponent } from './components/videoList';
import { createChatStreamComponent } from './components/chatStream';
import { createVideoPreviewComponent } from './components/videoPreview';

function showToast(message: string) {
  const existing = document.querySelector('.toast-notice');
  if (existing) {
    existing.remove();
  }

  const toast = document.createElement('div');
  toast.className = 'toast-notice';
  toast.textContent = message;
  document.body.appendChild(toast);

  setTimeout(() => {
    toast.remove();
  }, 3000);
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

function initApp() {
  const appContainer = document.querySelector<HTMLDivElement>('#app');
  if (!appContainer) return;

  let activeScreen: ActiveScreen = 'input';
  let videos: VideoItem[] = [...INITIAL_VIDEOS];
  let messages: ChatMessage[] = [...INITIAL_MESSAGES];
  let selectedVideo: VideoItem | null = videos.length > 0 ? videos[0] : null;
  let initialSeekSeconds: number | undefined = undefined;

  function render() {
    if (!appContainer) return;
    appContainer.innerHTML = '';

    if (activeScreen === 'input') {
      // -------------------------------------------------------------
      // 1. DESKTOP - INPUT LAYOUT (1440x800)
      // -------------------------------------------------------------
      const rootLayout = document.createElement('div');
      rootLayout.className = 'desktop-input-layout';
      rootLayout.setAttribute('data-node-id', '1:6');
      rootLayout.setAttribute('data-name', 'Desktop - Input Layout');

      // Top Header Title
      const headerTitle = document.createElement('h1');
      headerTitle.className = 'header-title';
      headerTitle.setAttribute('data-node-id', '27:7');
      headerTitle.textContent = 'Lecture Segmentation Tool';
      rootLayout.appendChild(headerTitle);

      const contentRow = document.createElement('div');
      contentRow.className = 'layout-content';

      // Video List Component
      const videoListComp = createVideoListComponent({
        videos,
        onSelectVideo: (selected) => {
          videos = videos.map((v) => ({
            ...v,
            selected: v.id === selected.id,
          }));
          selectedVideo = selected;
          videoListComp.updateVideos(videos);

          // Navigate to video preview on item select, resetting to start (00:00)
          activeScreen = 'preview';
          initialSeekSeconds = 0;
          render();
          showToast(`Opening preview: ${selected.title}`);
        },
        onToggleCheck: (toggled) => {
          videos = videos.map((v) =>
            v.id === toggled.id ? { ...v, selected: !v.selected } : v
          );
          videoListComp.updateVideos(videos);
          const isNowSelected = videos.find((v) => v.id === toggled.id)?.selected;
          showToast(`${isNowSelected ? 'Checked' : 'Unchecked'}: ${toggled.title}`);
        },
        onDeleteVideo: (deleted) => {
          videos = videos.filter((v) => v.id !== deleted.id);
          videoListComp.updateVideos(videos);
          showToast(`Removed: ${deleted.title}`);
        },
        onToggleSelectAll: () => {
          const allSelected = videos.length > 0 && videos.every((v) => v.selected);
          const nextState = !allSelected;
          videos = videos.map((v) => ({ ...v, selected: nextState }));
          videoListComp.updateVideos(videos);
          showToast(nextState ? 'Selected all lectures' : 'Deselected all lectures');
        },
        onUploadVideo: (file) => {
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
            videoListComp.updateVideos(videos);
          };

          videos = [newVideo, ...videos.map((v) => ({ ...v, selected: false }))];
          selectedVideo = newVideo;
          videoListComp.updateVideos(videos);
          showToast(`Uploaded: ${cleanName}`);
        },
      });

      // Chat Stream Component
      const chatStreamComp = createChatStreamComponent({
        messages,
        onSendMessage: (text) => {
          const userMsg: ChatMessage = {
            id: `msg-${Date.now()}`,
            sender: 'user',
            text,
          };
          messages.push(userMsg);
          chatStreamComp.addMessage(userMsg);

          setTimeout(() => {
            const aiMsg: ChatMessage = {
              id: `msg-${Date.now() + 1}`,
              sender: 'assistant',
              text: `Analyzing your query...\n\n⏱ [02:44 - 06:12] — Relevant discussion found with 91% confidence.\n\nYou can click the timestamp above to jump directly to this section in the video player.`,
            };
            messages.push(aiMsg);
            chatStreamComp.addMessage(aiMsg);
          }, 700);
        },
        onTimestampClick: (range) => {
          // Parse start timestamp (e.g. 14:20 or 02:44)
          const startTime = range.split('-')[0].trim();
          initialSeekSeconds = parseTimestampToSeconds(startTime);
          activeScreen = 'preview';
          render();
          showToast(`Seeking to [${startTime}] in Video Preview`);
        },
      });

      contentRow.appendChild(videoListComp.element);
      contentRow.appendChild(chatStreamComp.element);
      rootLayout.appendChild(contentRow);
      appContainer.appendChild(rootLayout);
    } else if (selectedVideo) {
      // -------------------------------------------------------------
      // 2. DESKTOP - VIDEO PREVIEW (1440x800)
      // -------------------------------------------------------------
      const videoPreviewComp = createVideoPreviewComponent({
        video: selectedVideo,
        initialSeekSeconds,
        onBack: () => {
          activeScreen = 'input';
          render();
        },
        onToast: (msg) => {
          showToast(msg);
        },
      });

      appContainer.appendChild(videoPreviewComp.element);
    } else {
      activeScreen = 'input';
      render();
    }
  }

  render();
}

initApp();
