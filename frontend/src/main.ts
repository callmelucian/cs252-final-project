import './style.css';
import type { VideoItem, ChatMessage } from './types';
import { INITIAL_VIDEOS, INITIAL_MESSAGES } from './data';
import { createVideoListComponent } from './components/videoList';
import { createChatStreamComponent } from './components/chatStream';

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

function initApp() {
  const appContainer = document.querySelector<HTMLDivElement>('#app');
  if (!appContainer) return;

  let videos: VideoItem[] = [...INITIAL_VIDEOS];
  let messages: ChatMessage[] = [...INITIAL_MESSAGES];

  // Root Layout Frame matching Figma (1440 x 800)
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

  // Content Row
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
      videoListComp.updateVideos(videos);
      showToast(`Selected: ${selected.title}`);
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
      };

      // Try detecting video duration using a temporary video element
      const tempVideo = document.createElement('video');
      tempVideo.preload = 'metadata';
      tempVideo.src = URL.createObjectURL(file);
      tempVideo.onloadedmetadata = () => {
        URL.revokeObjectURL(tempVideo.src);
        const totalSecs = Math.floor(tempVideo.duration);
        const mins = Math.floor(totalSecs / 60);
        const secs = totalSecs % 60;
        newVideo.duration = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
        videoListComp.updateVideos(videos);
      };

      videos = [newVideo, ...videos.map((v) => ({ ...v, selected: false }))];
      videoListComp.updateVideos(videos);
      showToast(`Uploaded video: ${cleanName}`);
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

      // Determine active selected video name for mention
      const activeVideo = videos.find((v) => v.selected) || videos[0];
      const videoName = activeVideo ? `${activeVideo.title}.mp4` : 'Discrete_Math_Lec03.mp4';

      // Simulate realistic AI assistant response
      setTimeout(() => {
        const aiMsg: ChatMessage = {
          id: `msg-${Date.now() + 1}`,
          sender: 'assistant',
          text: `Analyzing your query regarding the video ${videoName}...\n\n⏱ [05:10 - 08:30] — Relevant discussion found with 91% confidence.\n\nYou can click the timestamp above to preview this segment.`,
        };
        messages.push(aiMsg);
        chatStreamComp.addMessage(aiMsg);
      }, 700);
    },
    onTimestampClick: (range) => {
      showToast(`Timestamp selected: ${range}`);
    },
    onVideoMentionClick: (videoName) => {
      showToast(`Referenced video: ${videoName}`);
    },
  });

  contentRow.appendChild(videoListComp.element);
  contentRow.appendChild(chatStreamComp.element);
  rootLayout.appendChild(contentRow);

  appContainer.innerHTML = '';
  appContainer.appendChild(rootLayout);
}

initApp();
