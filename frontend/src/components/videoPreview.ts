import type { VideoItem, TimestampEntry } from '../types';
import arrowLeftSvg from '../assets/arrow-left.svg';
import playBadgeSvg from '../assets/play-badge.svg';
import playControlSvg from '../assets/play-control.svg';
import pauseControlSvg from '../assets/pause-control.svg';
import volumeSvg from '../assets/volume.svg';

export interface VideoPreviewProps {
  video: VideoItem;
  initialSeekSeconds?: number;
  onBack: () => void;
  onToast: (msg: string) => void;
}

export function createVideoPreviewComponent(props: VideoPreviewProps): {
  element: HTMLElement;
  seekTo: (seconds: number) => void;
} {
  const container = document.createElement('div');
  container.className = 'desktop-video-preview';
  container.setAttribute('data-node-id', '27:64');
  container.setAttribute('data-name', 'Desktop - Video Preview');

  // Preview Header (Node 35:3)
  const header = document.createElement('div');
  header.className = 'preview-header';
  header.setAttribute('data-node-id', '35:3');

  // Back Button (Node 35:4)
  const backBtn = document.createElement('a');
  backBtn.className = 'back-button';
  backBtn.setAttribute('data-node-id', '35:4');
  backBtn.title = 'Return to input screen';

  const backIcon = document.createElement('img');
  backIcon.src = arrowLeftSvg;
  backIcon.className = 'back-button-icon';
  backIcon.alt = 'Back';

  const backText = document.createElement('span');
  backText.className = 'back-button-text';
  backText.setAttribute('data-node-id', '35:6');
  backText.textContent = 'BACK TO INPUT';

  backBtn.appendChild(backIcon);
  backBtn.appendChild(backText);
  backBtn.addEventListener('click', (e) => {
    e.preventDefault();
    pausePlayback();
    props.onBack();
  });

  const previewTitle = document.createElement('h1');
  previewTitle.className = 'preview-title';
  previewTitle.setAttribute('data-node-id', '35:7');
  previewTitle.textContent = 'Video Preview';

  header.appendChild(backBtn);
  header.appendChild(previewTitle);
  container.appendChild(header);

  // Main Panels Container (Node 35:11)
  const panels = document.createElement('div');
  panels.className = 'preview-panels';
  panels.setAttribute('data-node-id', '35:11');

  // -------------------------------------------------------------
  // Left Panel: Video Playback Panel (Node 35:12)
  // -------------------------------------------------------------
  const playbackPanel = document.createElement('div');
  playbackPanel.className = 'video-playback-panel';
  playbackPanel.setAttribute('data-node-id', '35:12');

  // Video Title Block (Node 35:14)
  const videoHeaderBlock = document.createElement('div');
  videoHeaderBlock.className = 'video-header-block';
  videoHeaderBlock.setAttribute('data-node-id', '35:14');

  const videoHeaderTitle = document.createElement('h2');
  videoHeaderTitle.className = 'video-header-title';
  videoHeaderTitle.setAttribute('data-node-id', '35:15');
  videoHeaderTitle.textContent = props.video.title;

  const videoHeaderSub = document.createElement('p');
  videoHeaderSub.className = 'video-header-subtitle';
  videoHeaderSub.setAttribute('data-node-id', '35:16');
  videoHeaderSub.textContent = `Preview playback • ${props.video.duration} total duration`;

  videoHeaderBlock.appendChild(videoHeaderTitle);
  videoHeaderBlock.appendChild(videoHeaderSub);
  playbackPanel.appendChild(videoHeaderBlock);

  // Video Player Container (Node 35:20)
  const playerContainer = document.createElement('div');
  playerContainer.className = 'video-player-container';
  playerContainer.setAttribute('data-node-id', '35:20');

  // Video Canvas (Node 35:21) - Click to toggle play/pause
  const canvas = document.createElement('div');
  canvas.className = 'video-canvas';
  canvas.setAttribute('data-node-id', '35:21');
  canvas.title = 'Click video to Play / Pause';

  let videoElement: HTMLVideoElement | null = null;
  if (props.video.file) {
    videoElement = document.createElement('video');
    videoElement.src = URL.createObjectURL(props.video.file);
    videoElement.playsInline = true;
    canvas.appendChild(videoElement);
  }

  // Play Badge Center (Node 35:22)
  const playBadge = document.createElement('div');
  playBadge.className = 'play-badge-center';
  playBadge.setAttribute('data-node-id', '35:22');

  const playBadgeIcon = document.createElement('img');
  playBadgeIcon.src = playBadgeSvg;
  playBadgeIcon.className = 'play-badge-icon';
  playBadgeIcon.alt = 'Play';

  const playBadgeText = document.createElement('span');
  playBadgeText.className = 'play-badge-text';
  playBadgeText.setAttribute('data-node-id', '35:24');
  playBadgeText.textContent = 'Preview';

  playBadge.appendChild(playBadgeIcon);
  playBadge.appendChild(playBadgeText);
  canvas.appendChild(playBadge);

  playerContainer.appendChild(canvas);

  // Playback Controls (Node 35:25)
  const controlsBar = document.createElement('div');
  controlsBar.className = 'playback-controls-bar';
  controlsBar.setAttribute('data-node-id', '35:25');

  // State: Always reset to 0:00 start unless a timestamp is explicitly provided
  const totalSeconds = props.video.durationSecs || 768; // default ~12:48
  let currentSeconds = props.initialSeekSeconds !== undefined ? props.initialSeekSeconds : 0;
  let isPlaying = false;
  let isMuted = false;
  let timerId: number | null = null;

  function formatTime(secs: number): string {
    const mins = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    return `${mins.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  }

  // Progress Row (Node 35:26)
  const progressRow = document.createElement('div');
  progressRow.className = 'progress-row';

  const progressTrack = document.createElement('div');
  progressTrack.className = 'progress-track';
  progressTrack.setAttribute('data-node-id', '35:27');

  const progressFill = document.createElement('div');
  progressFill.className = 'progress-fill';
  progressFill.setAttribute('data-node-id', '35:28');

  progressTrack.appendChild(progressFill);

  const progressTimestamps = document.createElement('div');
  progressTimestamps.className = 'progress-timestamps';
  progressTimestamps.setAttribute('data-node-id', '35:29');

  const currentTimeText = document.createElement('span');
  currentTimeText.setAttribute('data-node-id', '35:30');
  currentTimeText.textContent = formatTime(currentSeconds);

  const totalTimeText = document.createElement('span');
  totalTimeText.setAttribute('data-node-id', '35:31');
  totalTimeText.textContent = props.video.duration;

  progressTimestamps.appendChild(currentTimeText);
  progressTimestamps.appendChild(totalTimeText);

  progressRow.appendChild(progressTrack);
  progressRow.appendChild(progressTimestamps);
  controlsBar.appendChild(progressRow);

  // Control Row (Node 35:32) - Only Play/Pause Button and Volume Button
  const controlRow = document.createElement('div');
  controlRow.className = 'control-row';

  const actionsLeft = document.createElement('div');
  actionsLeft.className = 'playback-actions-left';
  actionsLeft.setAttribute('data-node-id', '35:33');

  // Play/Pause Toggle Button (Node 35:34)
  const playBtn = document.createElement('button');
  playBtn.type = 'button';
  playBtn.className = 'playback-action-btn play-toggle-btn';
  playBtn.setAttribute('data-node-id', '35:34');
  playBtn.title = 'Play';

  const playIcon = document.createElement('img');
  playIcon.src = playControlSvg;
  playIcon.style.width = '18px';
  playIcon.style.height = '18px';
  playBtn.appendChild(playIcon);

  // Volume Button (Node 35:40)
  const volumeBtn = document.createElement('button');
  volumeBtn.type = 'button';
  volumeBtn.className = 'playback-action-btn volume-toggle-btn';
  volumeBtn.setAttribute('data-node-id', '35:40');
  volumeBtn.title = 'Toggle Volume';

  const volumeIcon = document.createElement('img');
  volumeIcon.src = volumeSvg;
  volumeIcon.style.width = '18px';
  volumeIcon.style.height = '18px';
  volumeBtn.appendChild(volumeIcon);

  actionsLeft.appendChild(playBtn);
  actionsLeft.appendChild(volumeBtn);

  // Playback Meta Right (Node 35:42)
  const metaRight = document.createElement('div');
  metaRight.className = 'playback-meta-right';
  metaRight.setAttribute('data-node-id', '35:42');

  const metaBigTime = document.createElement('p');
  metaBigTime.className = 'playback-meta-time';
  metaBigTime.setAttribute('data-node-id', '35:43');
  metaBigTime.textContent = formatTime(currentSeconds);

  const metaStatus = document.createElement('p');
  metaStatus.className = 'playback-meta-status';
  metaStatus.setAttribute('data-node-id', '35:44');
  metaStatus.textContent = 'Preview paused';

  metaRight.appendChild(metaBigTime);
  metaRight.appendChild(metaStatus);

  controlRow.appendChild(actionsLeft);
  controlRow.appendChild(metaRight);
  controlsBar.appendChild(controlRow);

  playerContainer.appendChild(controlsBar);
  playbackPanel.appendChild(playerContainer);
  panels.appendChild(playbackPanel);

  // -------------------------------------------------------------
  // Right Panel: Timestamped Content Panel (Node 35:45)
  // -------------------------------------------------------------
  const contentPanel = document.createElement('div');
  contentPanel.className = 'timestamped-content-panel';
  contentPanel.setAttribute('data-node-id', '35:45');

  // Content Header (Node 35:46)
  const contentHeader = document.createElement('div');
  contentHeader.className = 'content-header';
  contentHeader.setAttribute('data-node-id', '35:46');

  const titleBlock = document.createElement('div');
  titleBlock.className = 'content-title-block';
  titleBlock.setAttribute('data-node-id', '35:47');

  const mainTitle = document.createElement('h2');
  mainTitle.className = 'content-main-title';
  mainTitle.setAttribute('data-node-id', '35:48');
  mainTitle.textContent = 'Timestamped Content';

  const subTitle = document.createElement('p');
  subTitle.className = 'content-sub-title';
  subTitle.setAttribute('data-node-id', '35:49');
  subTitle.textContent = props.video.title;

  titleBlock.appendChild(mainTitle);
  titleBlock.appendChild(subTitle);

  const contentMeta = document.createElement('div');
  contentMeta.className = 'content-meta-block';
  contentMeta.setAttribute('data-node-id', '35:50');

  const entriesCount = props.video.entries ? props.video.entries.length : 0;
  const metaEntries = document.createElement('p');
  metaEntries.className = 'content-meta-entries';
  metaEntries.setAttribute('data-node-id', '35:51');
  metaEntries.textContent = `${entriesCount} entries`;

  const metaContentStatus = document.createElement('p');
  metaContentStatus.className = 'content-meta-status';
  metaContentStatus.setAttribute('data-node-id', '35:52');
  metaContentStatus.textContent = 'Static preview';

  contentMeta.appendChild(metaEntries);
  contentMeta.appendChild(metaContentStatus);

  contentHeader.appendChild(titleBlock);
  contentHeader.appendChild(contentMeta);
  contentPanel.appendChild(contentHeader);

  // Content Cards List (Node 35:53)
  const cardsList = document.createElement('div');
  cardsList.className = 'content-cards-list';
  cardsList.setAttribute('data-node-id', '35:53');

  const entries: TimestampEntry[] = props.video.entries || [];
  const cardElements: HTMLElement[] = [];

  if (entries.length === 0) {
    const emptyCard = document.createElement('div');
    emptyCard.className = 'empty-entries-state';
    emptyCard.textContent = 'No timestamped segments generated for this lecture yet.';
    cardsList.appendChild(emptyCard);
  } else {
    entries.forEach((entry, idx) => {
      const card = document.createElement('div');
      card.className = 'content-card';
      card.setAttribute('data-node-id', `content-card-${idx + 1}`);

      const cardHeader = document.createElement('div');
      cardHeader.className = 'card-header-row';

      const timestampSpan = document.createElement('span');
      timestampSpan.className = 'card-timestamp';
      timestampSpan.textContent = entry.timestamp;

      const confBadge = document.createElement('div');
      confBadge.className = 'card-confidence-badge';
      confBadge.textContent = `Confidence ${entry.confidence}%`;

      cardHeader.appendChild(timestampSpan);
      cardHeader.appendChild(confBadge);

      const summaryText = document.createElement('p');
      summaryText.className = 'card-summary-text';
      summaryText.textContent = entry.text;

      card.appendChild(cardHeader);
      card.appendChild(summaryText);

      card.addEventListener('click', () => {
        seekTo(entry.seconds);
        startPlayback();
        highlightCard(idx);
        props.onToast(`Jumped to [${entry.timestamp}]`);
      });

      cardElements.push(card);
      cardsList.appendChild(card);
    });
  }

  contentPanel.appendChild(cardsList);
  panels.appendChild(contentPanel);
  container.appendChild(panels);

  // -------------------------------------------------------------
  // Playback Control Functions
  // -------------------------------------------------------------
  function updateUI() {
    const pct = Math.min(100, Math.max(0, (currentSeconds / totalSeconds) * 100));
    progressFill.style.width = `${pct}%`;
    const formatted = formatTime(currentSeconds);
    currentTimeText.textContent = formatted;
    metaBigTime.textContent = formatted;
  }

  function highlightCard(activeIdx: number) {
    cardElements.forEach((el, idx) => {
      if (idx === activeIdx) {
        el.classList.add('active-card');
      } else {
        el.classList.remove('active-card');
      }
    });
  }

  function startPlayback() {
    if (isPlaying) return;
    isPlaying = true;
    metaStatus.textContent = 'Preview playing';
    playBadge.style.display = 'none';
    playIcon.src = pauseControlSvg;
    playBtn.title = 'Pause';

    if (videoElement) {
      videoElement.play().catch(() => {});
    }

    if (timerId !== null) clearInterval(timerId);
    timerId = window.setInterval(() => {
      if (currentSeconds >= totalSeconds) {
        pausePlayback();
        currentSeconds = 0;
      } else {
        currentSeconds += 1;
      }
      updateUI();
    }, 1000);
  }

  function pausePlayback() {
    isPlaying = false;
    metaStatus.textContent = 'Preview paused';
    playBadge.style.display = 'flex';
    playIcon.src = playControlSvg;
    playBtn.title = 'Play';

    if (videoElement) {
      videoElement.pause();
    }

    if (timerId !== null) {
      clearInterval(timerId);
      timerId = null;
    }
  }

  function togglePlayback() {
    if (isPlaying) {
      pausePlayback();
    } else {
      startPlayback();
    }
  }

  function seekTo(secs: number) {
    currentSeconds = Math.min(totalSeconds, Math.max(0, secs));
    if (videoElement) {
      videoElement.currentTime = currentSeconds;
    }
    updateUI();
  }

  // Scrubber click handler
  progressTrack.addEventListener('click', (e) => {
    const rect = progressTrack.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const ratio = Math.max(0, Math.min(1, clickX / rect.width));
    seekTo(Math.floor(ratio * totalSeconds));
  });

  // Toggle playback via Play button
  playBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    togglePlayback();
  });

  // Toggle playback by clicking on the video canvas or play badge
  canvas.addEventListener('click', () => {
    togglePlayback();
  });

  volumeBtn.addEventListener('click', () => {
    isMuted = !isMuted;
    if (videoElement) {
      videoElement.muted = isMuted;
    }
    props.onToast(isMuted ? 'Muted' : 'Unmuted');
  });

  // Initial UI refresh
  updateUI();

  return {
    element: container,
    seekTo,
  };
}
