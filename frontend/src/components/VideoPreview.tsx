import React, { useState, useEffect, useRef } from 'react';
import { PanelRightOpen, PanelRightClose, Maximize, Minimize, FastForward, Gauge } from 'lucide-react';
import type { VideoItem, TimestampEntry } from '../types';
import { LectureOutline, OutlineToggle } from './lecture-outline/LectureOutline';
import arrowLeftSvg from '../assets/arrow-left.svg';
import playBadgeSvg from '../assets/play-badge.svg';
import playControlSvg from '../assets/play-control.svg';
import pauseControlSvg from '../assets/pause-control.svg';
import volumeSvg from '../assets/volume.svg';
import volumeMutedSvg from '../assets/volume-muted.svg';

export interface VideoPreviewProps {
  /** The open video; `video.entries` holds all of its extracted slide segments. */
  video: VideoItem;
  /** Search hits in this video when opened from a search result, else null/undefined. */
  matchedEntries?: TimestampEntry[] | null;
  initialSeekSeconds?: number;
  canOpenOutline?: boolean;
  canEditOutline?: boolean;
  renderOutlineNotebookMenu?: React.ComponentProps<typeof LectureOutline>['renderSaveMoment'];
  onBack: () => void;
  onToast: (msg: string) => void;
}

type EntriesView = 'matched' | 'all';

// Proportional time mapping (segment timeline squeezed onto a shorter media file) is a
// demo aid for mock segments over a short test clip. With the real backend, segment
// times come from the media itself, so a mismatch is a bug to surface, not to hide.
const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1';
const DURATION_MISMATCH_TOLERANCE_S = 5;

/** Id of the entry whose [start, end) window contains `secs`, or null. */
function entryIdAt(list: TimestampEntry[], secs: number): string | null {
  const found = list.find((e) => secs >= e.seconds && secs < (e.endSeconds ?? e.seconds + 60));
  return found ? found.id : null;
}

function formatTime(secs: number): string {
  if (isNaN(secs) || secs < 0) return '00:00';
  const mins = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${mins.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

export const VideoPreview: React.FC<VideoPreviewProps> = ({
  video,
  matchedEntries,
  initialSeekSeconds = 0,
  canOpenOutline = false,
  canEditOutline = false,
  renderOutlineNotebookMenu,
  onBack,
  onToast,
}) => {
  const allEntries = video?.entries || [];
  const hasMatches = !!matchedEntries && matchedEntries.length > 0;
  const [view, setView] = useState<EntriesView>(hasMatches ? 'matched' : 'all');
  const showingMatches = view === 'matched' && hasMatches;
  const entries: TimestampEntry[] = showingMatches ? matchedEntries! : allEntries;

  // Opening another video or a new search result starts on the matched moments again.
  useEffect(() => {
    setView(matchedEntries && matchedEntries.length > 0 ? 'matched' : 'all');
  }, [matchedEntries, video?.id]);

  const timelineEnd = (list: TimestampEntry[]) =>
    list.reduce((max, e) => Math.max(max, e.endSeconds ?? e.seconds), 0);
  const computedDuration = Math.max(
    video?.durationSecs || 0,
    timelineEnd(allEntries),
    timelineEnd(matchedEntries || [])
  );

  const [totalSeconds, setTotalSeconds] = useState<number>(computedDuration);
  const [currentSeconds, setCurrentSeconds] = useState<number>(initialSeekSeconds || 0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [volume, setVolume] = useState<number>(1);
  const [isMuted, setIsMuted] = useState<boolean>(false);
  const [isAdjustingVolume, setIsAdjustingVolume] = useState<boolean>(false);
  const prevVolumeRef = useRef<number>(1);
  const volumeTimerRef = useRef<number | null>(null);
  const [activeEntryId, setActiveEntryId] = useState<string | null>(null);
  const [videoSrc, setVideoSrc] = useState<string>('');
  const [isContentOpen, setIsContentOpen] = useState<boolean>(false);
  const [outlineTime, setOutlineTime] = useState<number | null>(null);
  const [areControlsVisible, setAreControlsVisible] = useState<boolean>(false);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
  const [isDraggingScrubber, setIsDraggingScrubber] = useState<boolean>(false);
  const [isCanvasPressed, setIsCanvasPressed] = useState<boolean>(false);
  const [isSpeedDragging, setIsSpeedDragging] = useState<boolean>(false);
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(1);
  const [isAdjustingSpeed, setIsAdjustingSpeed] = useState<boolean>(false);
  const prevSpeedRef = useRef<number>(1.5);
  const baseSpeedBeforeDragRef = useRef<number>(1);
  const speedTimerRef = useRef<number | null>(null);

  // Scrubber hover frame preview state
  const [hoverState, setHoverState] = useState<{
    visible: boolean;
    pct: number;
    seconds: number;
    fallbackThumb?: string;
    label?: string;
  }>({ visible: false, pct: 0, seconds: 0 });
  const [hasCapturedFrame, setHasCapturedFrame] = useState<boolean>(false);

  const pendingSeekRef = useRef<number | null>(initialSeekSeconds || 0);
  const playerContainerRef = useRef<HTMLDivElement>(null);
  const videoCanvasRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const previewVideoRef = useRef<HTMLVideoElement>(null);
  const previewCanvasRef = useRef<HTMLCanvasElement>(null);
  const lastPreviewSeekAtRef = useRef<number>(0);
  const isPreviewSeekingRef = useRef<boolean>(false);
  const hideControlsTimeoutRef = useRef<number | null>(null);
  const progressTrackRef = useRef<HTMLDivElement>(null);
  const canvasStartPosRef = useRef<{ x: number; y: number } | null>(null);
  const canvasLastYRef = useRef<number>(0);
  const didSpeedDragRef = useRef<boolean>(false);
  const speedHoldTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const handleFullscreenChange = () => {
      const active = document.fullscreenElement === playerContainerRef.current;
      setIsFullscreen(active);
      if (active) {
        setIsContentOpen(false);
      }
    };
    document.addEventListener('fullscreenchange', handleFullscreenChange);
    return () => {
      document.removeEventListener('fullscreenchange', handleFullscreenChange);
    };
  }, []);

  const toggleFullscreen = async () => {
    try {
      if (!document.fullscreenElement && playerContainerRef.current) {
        await playerContainerRef.current.requestFullscreen();
      } else if (document.fullscreenElement) {
        await document.exitFullscreen();
      }
    } catch (err) {
      console.warn('Fullscreen toggle failed:', err);
    }
  };

  const revealControls = () => {
    setAreControlsVisible(true);
    if (hideControlsTimeoutRef.current !== null) {
      window.clearTimeout(hideControlsTimeoutRef.current);
    }
    hideControlsTimeoutRef.current = window.setTimeout(() => {
      setAreControlsVisible(false);
    }, 5000);
  };

  const handlePlayerMouseLeave = () => {
    if (hideControlsTimeoutRef.current !== null) {
      window.clearTimeout(hideControlsTimeoutRef.current);
      hideControlsTimeoutRef.current = null;
    }
    setAreControlsVisible(false);
    setHoverState((prev) => (prev.visible ? { ...prev, visible: false } : prev));
  };

  useEffect(() => {
    return () => {
      if (hideControlsTimeoutRef.current !== null) {
        window.clearTimeout(hideControlsTimeoutRef.current);
      }
      if (volumeTimerRef.current !== null) {
        window.clearTimeout(volumeTimerRef.current);
      }
      if (speedHoldTimerRef.current !== null) {
        window.clearTimeout(speedHoldTimerRef.current);
      }
      if (speedTimerRef.current !== null) {
        window.clearTimeout(speedTimerRef.current);
      }
    };
  }, []);

  const applyPlaybackSpeed = (speed: number) => {
    setPlaybackSpeed(speed);
    if (videoRef.current) {
      videoRef.current.playbackRate = speed;
    }
  };

  const showSpeedLevelBriefly = () => {
    setIsAdjustingSpeed(true);
    if (speedTimerRef.current !== null) {
      window.clearTimeout(speedTimerRef.current);
    }
    speedTimerRef.current = window.setTimeout(() => {
      setIsAdjustingSpeed(false);
    }, 1200);
  };

  const handleSpeedToggle = () => {
    if (playbackSpeed !== 1) {
      prevSpeedRef.current = playbackSpeed;
      applyPlaybackSpeed(1);
      showSpeedLevelBriefly();
      onToast('Speed: 1.00x');
    } else {
      const targetSpeed = prevSpeedRef.current !== 1 ? prevSpeedRef.current : 1.5;
      applyPlaybackSpeed(targetSpeed);
      showSpeedLevelBriefly();
      onToast(`Speed: ${targetSpeed.toFixed(2)}x`);
    }
  };

  const handleSpeedChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newSpeed = parseFloat(e.target.value);
    applyPlaybackSpeed(newSpeed);
    if (newSpeed !== 1) {
      prevSpeedRef.current = newSpeed;
    }
    showSpeedLevelBriefly();
    revealControls();
  };

  const computeSpeedFromClientY = (clientY: number) => {
    if (!videoCanvasRef.current) return 1;
    const rect = videoCanvasRef.current.getBoundingClientRect();
    // Apply 150px comfort margin from both top (0.25x) and bottom (2.00x), clamped on tiny viewports.
    const margin = Math.min(150, Math.floor(rect.height * 0.35));
    const targetTop = rect.top + margin;
    const targetBottom = rect.bottom - margin;
    const effectiveHeight = targetBottom - targetTop;
    if (effectiveHeight <= 0) return 1;
    const minSpeed = 0.25;
    const maxSpeed = 2.0;
    const distFromTargetBottom = Math.max(0, Math.min(effectiveHeight, targetBottom - clientY));
    const ratioFromTop = 1 - distFromTargetBottom / effectiveHeight;
    const rawSpeed = minSpeed + ratioFromTop * (maxSpeed - minSpeed);
    return Math.round(rawSpeed * 20) / 20;
  };

  const handleCanvasMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    didSpeedDragRef.current = false;
    baseSpeedBeforeDragRef.current = playbackSpeed;
    canvasStartPosRef.current = { x: e.clientX, y: e.clientY };
    canvasLastYRef.current = e.clientY;
    setIsCanvasPressed(true);
  };

  const handleCanvasClick = () => {
    if (didSpeedDragRef.current) {
      didSpeedDragRef.current = false;
      return;
    }
    togglePlayback();
  };

  useEffect(() => {
    if (!isCanvasPressed) return;

    const handleWindowMouseMove = (ev: MouseEvent) => {
      canvasLastYRef.current = ev.clientY;
      if (!didSpeedDragRef.current && canvasStartPosRef.current) {
        const dx = Math.abs(ev.clientX - canvasStartPosRef.current.x);
        if (dx >= 5) {
          didSpeedDragRef.current = true;
          setIsSpeedDragging(true);
        }
      }
      if (didSpeedDragRef.current) {
        applyPlaybackSpeed(computeSpeedFromClientY(ev.clientY));
      }
    };

    const handleWindowMouseUp = () => {
      setIsCanvasPressed(false);
      setIsSpeedDragging(false);
      if (didSpeedDragRef.current) {
        applyPlaybackSpeed(baseSpeedBeforeDragRef.current);
      }
    };

    window.addEventListener('mousemove', handleWindowMouseMove);
    window.addEventListener('mouseup', handleWindowMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleWindowMouseMove);
      window.removeEventListener('mouseup', handleWindowMouseUp);
    };
  }, [isCanvasPressed]);

  // Stable video stream generation: local Blob URL or backend HTTP byte-range stream
  useEffect(() => {
    setHasCapturedFrame(false);
    isPreviewSeekingRef.current = false;
    if (video && video.file) {
      const url = URL.createObjectURL(video.file);
      setVideoSrc(url);
      return () => {
        URL.revokeObjectURL(url);
      };
    } else if (video?.id && (video?.status === 'ready' || video?.searchable)) {
      // Ready, or still indexing but already searchable (the uploaded file streams fine).
      // Connect to backend byte-range video streaming endpoint (Touchpoint D)
      setVideoSrc(`/api/v1/media/videos/${encodeURIComponent(video.id)}`);
    } else {
      setVideoSrc('');
    }
  }, [video?.file, video?.id, video?.status, video?.searchable]);

  // Keep volume and mute state synchronized with the HTML5 video element
  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.volume = isMuted ? 0 : volume;
      videoRef.current.muted = isMuted;
    }
  }, [videoSrc, volume, isMuted]);

  const applyVideoSeek = (secs: number) => {
    if (!videoRef.current) return;
    try {
      const vidDur = videoRef.current.duration;
      if (!isNaN(vidDur) && vidDur > 0) {
        if (USE_MOCK && vidDur < totalSeconds - DURATION_MISMATCH_TOLERANCE_S) {
          const ratio = Math.max(0, Math.min(1, secs / totalSeconds));
          videoRef.current.currentTime = Math.min(Math.max(0, vidDur - 0.1), ratio * vidDur);
        } else {
          videoRef.current.currentTime = Math.min(vidDur, Math.max(0, secs));
        }
      } else {
        videoRef.current.currentTime = Math.max(0, secs);
      }
    } catch (err) {
      console.warn('Seek error:', err);
    }
  };

  // Synchronize state when switching video or seek point
  useEffect(() => {
    setTotalSeconds(computedDuration);

    const targetSeek = initialSeekSeconds || 0;
    setCurrentSeconds(targetSeek);
    setIsPlaying(false);
    pendingSeekRef.current = targetSeek;

    setActiveEntryId(entryIdAt(entries, targetSeek));

    if (videoRef.current && videoRef.current.readyState >= 1) {
      applyVideoSeek(targetSeek);
      pendingSeekRef.current = null;
    }
  }, [video, matchedEntries, initialSeekSeconds]);

  // Simulation timer (used if no real video stream exists)
  useEffect(() => {
    if (videoSrc || !isPlaying) return;

    const interval = window.setInterval(() => {
      setCurrentSeconds((prev) => {
        if (prev >= totalSeconds) {
          setIsPlaying(false);
          return 0;
        }
        return prev + 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [isPlaying, totalSeconds, videoSrc]);

  const togglePlayback = () => {
    if (!videoRef.current || !videoSrc) {
      // Simulation mode
      setIsPlaying((prev) => !prev);
      return;
    }

    if (videoRef.current.paused) {
      const playPromise = videoRef.current.play();
      if (playPromise !== undefined) {
        playPromise
          .then(() => setIsPlaying(true))
          .catch((err) => {
            console.warn('Playback error:', err);
            setIsPlaying(true);
          });
      }
    } else {
      try {
        videoRef.current.pause();
      } catch (err) {
        console.warn('Pause error:', err);
      }
      setIsPlaying(false);
    }
  };

  const seekTo = (secs: number) => {
    const clamped = Math.min(totalSeconds, Math.max(0, secs));
    setCurrentSeconds(clamped);
    applyVideoSeek(clamped);

    setActiveEntryId(entryIdAt(entries, clamped));
  };

  const getTrackPositionFromClientX = (clientX: number) => {
    if (!progressTrackRef.current || totalSeconds <= 0) return null;
    const rect = progressTrackRef.current.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return {
      ratio,
      seconds: Math.floor(ratio * totalSeconds),
    };
  };

  const updateHoverPreviewAtClientX = (clientX: number) => {
    const pos = getTrackPositionFromClientX(clientX);
    if (!pos) return;
    const { ratio, seconds: hoverSecs } = pos;

    const matchedEntry = entries.find((entry) => {
      const start = entry.seconds;
      const end = entry.endSeconds ?? start + 60;
      return hoverSecs >= start && hoverSecs < end;
    });

    setHoverState({
      visible: true,
      pct: ratio * 100,
      seconds: hoverSecs,
      fallbackThumb: matchedEntry?.thumbnailUrl,
      label: matchedEntry?.text,
    });

    const pv = previewVideoRef.current;
    if (pv && videoSrc && pv.readyState >= 1) {
      const now = Date.now();
      if (!isPreviewSeekingRef.current && now - lastPreviewSeekAtRef.current >= 90) {
        const pvDur = pv.duration;
        if (!isNaN(pvDur) && pvDur > 0) {
          const targetTime =
            pvDur < totalSeconds - 5
              ? Math.min(Math.max(0, pvDur - 0.1), ratio * pvDur)
              : Math.min(pvDur, Math.max(0, hoverSecs));
          if (Math.abs(pv.currentTime - targetTime) >= 0.25) {
            isPreviewSeekingRef.current = true;
            lastPreviewSeekAtRef.current = now;
            pv.currentTime = targetTime;
          }
        }
      }
    }
  };

  const handleScrubberClick = (e: React.MouseEvent<HTMLDivElement>) => {
    e.stopPropagation();
    const pos = getTrackPositionFromClientX(e.clientX);
    if (!pos) return;
    seekTo(pos.seconds);
  };

  const handleScrubberMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    setIsDraggingScrubber(true);
    revealControls();
    const pos = getTrackPositionFromClientX(e.clientX);
    if (pos) {
      seekTo(pos.seconds);
      updateHoverPreviewAtClientX(e.clientX);
    }
  };

  const handleScrubberMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    updateHoverPreviewAtClientX(e.clientX);
  };

  const handleScrubberMouseLeave = () => {
    if (!isDraggingScrubber) {
      setHoverState((prev) => (prev.visible ? { ...prev, visible: false } : prev));
    }
  };

  useEffect(() => {
    if (!isDraggingScrubber) return;

    const handleWindowMouseMove = (ev: MouseEvent) => {
      revealControls();
      const pos = getTrackPositionFromClientX(ev.clientX);
      if (pos) {
        seekTo(pos.seconds);
        updateHoverPreviewAtClientX(ev.clientX);
      }
    };

    const handleWindowMouseUp = () => {
      setIsDraggingScrubber(false);
      if (!progressTrackRef.current?.matches(':hover')) {
        setHoverState((prev) => (prev.visible ? { ...prev, visible: false } : prev));
      }
    };

    window.addEventListener('mousemove', handleWindowMouseMove);
    window.addEventListener('mouseup', handleWindowMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleWindowMouseMove);
      window.removeEventListener('mouseup', handleWindowMouseUp);
    };
  }, [isDraggingScrubber, totalSeconds, videoSrc, entries]);

  const handlePreviewVideoSeeked = () => {
    isPreviewSeekingRef.current = false;
    const pv = previewVideoRef.current;
    const canvas = previewCanvasRef.current;
    if (!pv || !canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    try {
      const vw = pv.videoWidth || canvas.width;
      const vh = pv.videoHeight || canvas.height;
      const scale = Math.min(canvas.width / vw, canvas.height / vh);
      const drawW = vw * scale;
      const drawH = vh * scale;
      const offsetX = (canvas.width - drawW) / 2;
      const offsetY = (canvas.height - drawH) / 2;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(pv, offsetX, offsetY, drawW, drawH);
      setHasCapturedFrame(true);
    } catch (err) {
      // Ignore cross-origin or transient decode errors
    }
  };

  const handleCardClick = (entryId: string | null, secs: number, ts: string) => {
    seekTo(secs);
    setActiveEntryId(entryId);
    if (videoRef.current && videoSrc) {
      videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
    } else {
      setIsPlaying(true);
    }
    onToast(`Jumped to [${ts}]`);
  };

  const isEffectivelyMuted = isMuted || volume === 0;

  const handleVolumeToggle = () => {
    if (isEffectivelyMuted) {
      // Unmute: restore previous non-zero volume
      const restoredVol = prevVolumeRef.current > 0 ? prevVolumeRef.current : 1;
      setIsMuted(false);
      setVolume(restoredVol);
      if (videoRef.current) {
        videoRef.current.muted = false;
        videoRef.current.volume = restoredVol;
      }
      onToast(`Unmuted (${Math.round(restoredVol * 100)}%)`);
    } else {
      // Mute: save current volume
      prevVolumeRef.current = volume;
      setIsMuted(true);
      if (videoRef.current) {
        videoRef.current.muted = true;
      }
      onToast('Muted');
    }
  };

  const showVolumeLevelBriefly = () => {
    setIsAdjustingVolume(true);
    if (volumeTimerRef.current !== null) {
      window.clearTimeout(volumeTimerRef.current);
    }
    volumeTimerRef.current = window.setTimeout(() => {
      setIsAdjustingVolume(false);
    }, 1200);
  };

  const handleVolumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newVol = parseFloat(e.target.value);
    setVolume(newVol);
    showVolumeLevelBriefly();
    if (videoRef.current) {
      videoRef.current.volume = newVol;
    }
    if (newVol === 0) {
      setIsMuted(true);
      if (videoRef.current) {
        videoRef.current.muted = true;
      }
    } else {
      prevVolumeRef.current = newVol;
      if (isMuted) {
        setIsMuted(false);
        if (videoRef.current) {
          videoRef.current.muted = false;
        }
      }
    }
  };

  const handleTimeUpdate = () => {
    if (videoRef.current) {
      const vidDur = videoRef.current.duration;
      let sec = 0;
      if (USE_MOCK && !isNaN(vidDur) && vidDur > 0 && vidDur < totalSeconds - DURATION_MISMATCH_TOLERANCE_S) {
        // Mock demo only: map proportional video time back to the segment timeline
        const ratio = videoRef.current.currentTime / vidDur;
        sec = Math.floor(ratio * totalSeconds);
      } else {
        sec = Math.floor(videoRef.current.currentTime);
      }
      setCurrentSeconds(sec);

      const currentId = entryIdAt(entries, sec);
      if (currentId !== null) {
        setActiveEntryId(currentId);
      }
    }
  };

  const handleLoadedMetadata = () => {
    if (videoRef.current && videoRef.current.duration && !isNaN(videoRef.current.duration)) {
      const vidDur = Math.floor(videoRef.current.duration);
      if (vidDur > totalSeconds) {
        setTotalSeconds(vidDur);
      } else if (!USE_MOCK && vidDur < totalSeconds - DURATION_MISMATCH_TOLERANCE_S) {
        // The media is the source of truth for playback; report the mismatch instead of
        // silently rescaling every seek.
        console.warn(
          `Segment timeline (${formatTime(totalSeconds)}) is longer than the video (${formatTime(vidDur)}) for "${video?.title}".`
        );
        onToast(
          `⚠️ Slide timeline (${formatTime(totalSeconds)}) is longer than the video (${formatTime(vidDur)}); later segments may be unreachable.`
        );
        setTotalSeconds(vidDur);
      }
    }
    const seekTarget = pendingSeekRef.current !== null ? pendingSeekRef.current : initialSeekSeconds;
    if (seekTarget !== null && seekTarget >= 0) {
      applyVideoSeek(seekTarget);
      setCurrentSeconds(seekTarget);
      pendingSeekRef.current = null;
    }
  };

  const progressPct =
    totalSeconds > 0
      ? Math.min(100, Math.max(0, (currentSeconds / totalSeconds) * 100))
      : 0;

  return (
    <div className="desktop-video-preview" data-node-id="27:64" data-name="Desktop - Video Preview">
      {/* Header (Node 35:3) */}
      <div className="preview-header" data-node-id="35:3">
        {/* Back Button (Node 35:4) */}
        <button
          type="button"
          className="back-button"
          data-node-id="35:4"
          title="Return to input screen"
          onClick={() => {
            if (videoRef.current) {
              try {
                videoRef.current.pause();
              } catch (e) {}
            }
            setIsPlaying(false);
            onBack();
          }}
        >
          <img src={arrowLeftSvg} className="back-button-icon" alt="Back" />
          <span className="back-button-text" data-node-id="35:6">
            BACK TO INPUT
          </span>
        </button>

        <h1 className="preview-title" data-node-id="35:7">
          Video Preview
        </h1>
        {canOpenOutline && (
          <OutlineToggle open={outlineTime !== null}
            onClick={() => setOutlineTime(outlineTime === null ? currentSeconds : null)} />
        )}
      </div>

      {/* Main Panels (Node 35:11) */}
      <div className={outlineTime === null ? 'preview-panels' : 'preview-panels outline-preview-host'} data-node-id="35:11">
        {/* Left Panel: Video Playback Panel (Node 35:12) */}
        <div className="video-playback-panel" data-node-id="35:12">
          {/* Video Title Block (Node 35:14) */}
          <div className="video-header-block" data-node-id="35:14">
            <h2 className="video-header-title" data-node-id="35:15">
              {video?.title || 'Lecture Video'}
            </h2>
          </div>

          {/* Video Player Container (Node 35:20) */}
          <div
            ref={playerContainerRef}
            className="video-player-container"
            data-node-id="35:20"
            onMouseEnter={revealControls}
            onMouseMove={revealControls}
            onMouseLeave={handlePlayerMouseLeave}
          >
            {/* Canvas - Click to Play / Pause, Horizontal Drag to Adjust Speed */}
            <div
              ref={videoCanvasRef}
              className={`video-canvas ${isSpeedDragging ? 'is-speed-dragging' : ''}`}
              data-node-id="35:21"
              title="Click to Play / Pause, or drag horizontally to adjust speed (0.25x–2x)"
              onMouseDown={handleCanvasMouseDown}
              onClick={handleCanvasClick}
            >
              {videoSrc && (
                <>
                  <video
                    ref={videoRef}
                    src={videoSrc}
                    playsInline
                    onTimeUpdate={handleTimeUpdate}
                    onLoadedMetadata={handleLoadedMetadata}
                    onCanPlay={() => {
                      if (pendingSeekRef.current !== null) {
                        applyVideoSeek(pendingSeekRef.current);
                        pendingSeekRef.current = null;
                      }
                    }}
                    onPlay={() => setIsPlaying(true)}
                    onPause={() => setIsPlaying(false)}
                    onEnded={() => {
                      setIsPlaying(false);
                    }}
                    onError={() => {
                      // Fall back cleanly to simulated playback if media file not on server disk
                      console.warn('Video stream binary unavailable, falling back to simulated preview.');
                      setVideoSrc('');
                    }}
                  />
                  {/* Hidden preview decoder for YouTube-style timeline frame hover */}
                  <video
                    ref={previewVideoRef}
                    src={videoSrc}
                    preload="metadata"
                    playsInline
                    muted
                    crossOrigin="anonymous"
                    onSeeked={handlePreviewVideoSeeked}
                    style={{ display: 'none' }}
                  />
                </>
              )}

              {/* Dynamic Drag-to-Adjust-Speed Indicator */}
              {isSpeedDragging && (
                <div className="speed-drag-indicator" style={{ pointerEvents: 'none' }}>
                  <FastForward size={16} />
                  <span className="speed-drag-value">{playbackSpeed.toFixed(2)}x</span>
                  <span className="speed-drag-hint">Higher = 0.25x • Lower = 2.00x</span>
                </div>
              )}

              {/* Play Badge Center (shown when paused and not speed-dragging) */}
              {!isPlaying && !isSpeedDragging && (
                <div
                  className="play-badge-center"
                  data-node-id="35:22"
                  style={{ pointerEvents: 'none' }}
                >
                  <img src={playBadgeSvg} className="play-badge-icon" alt="Play" />
                  <span className="play-badge-text" data-node-id="35:24">
                    Preview
                  </span>
                </div>
              )}
            </div>

            {/* Playback Controls Bar (Node 35:25) */}
            <div
              className={`playback-controls-bar ${areControlsVisible && !isSpeedDragging ? 'is-visible' : ''}`}
              data-node-id="35:25"
            >
              {/* Progress Scrubber */}
              <div className="progress-row">
                {/* Floating YouTube-style Frame Preview Tooltip */}
                {hoverState.visible && (
                  <div
                    className="scrubber-hover-preview"
                    style={{
                      left: `clamp(88px, ${hoverState.pct}%, calc(100% - 88px))`,
                    }}
                  >
                    <div className="scrubber-preview-frame">
                      <canvas
                        ref={previewCanvasRef}
                        width={160}
                        height={90}
                        className="scrubber-preview-canvas"
                        style={{ display: videoSrc && hasCapturedFrame ? 'block' : 'none' }}
                      />
                      {(!videoSrc || !hasCapturedFrame) && hoverState.fallbackThumb && (
                        <img
                          src={hoverState.fallbackThumb}
                          alt="Frame preview"
                          className="scrubber-preview-img"
                        />
                      )}
                      {(!videoSrc || !hasCapturedFrame) && !hoverState.fallbackThumb && (
                        <div className="scrubber-preview-placeholder">
                          {formatTime(hoverState.seconds)}
                        </div>
                      )}
                    </div>
                    <div className="scrubber-preview-meta">
                      <span className="scrubber-preview-time">{formatTime(hoverState.seconds)}</span>
                      {hoverState.label && (
                        <span className="scrubber-preview-label">{hoverState.label}</span>
                      )}
                    </div>
                  </div>
                )}

                <div
                  ref={progressTrackRef}
                  className={`progress-track ${isDraggingScrubber ? 'is-dragging' : ''}`}
                  data-node-id="35:27"
                  onClick={handleScrubberClick}
                  onMouseDown={handleScrubberMouseDown}
                  onMouseMove={handleScrubberMouseMove}
                  onMouseLeave={handleScrubberMouseLeave}
                >
                  {hoverState.visible && (
                    <div
                      className="progress-hover-fill"
                      style={{ width: `${hoverState.pct}%` }}
                    />
                  )}
                  <div
                    className="progress-fill"
                    data-node-id="35:28"
                    style={{ width: `${progressPct}%` }}
                  />
                  <div
                    className="progress-thumb"
                    style={{ left: `${progressPct}%` }}
                  />
                </div>
                <div className="progress-timestamps" data-node-id="35:29">
                  <span data-node-id="35:30">{formatTime(currentSeconds)}</span>
                  <span data-node-id="35:31">
                    {formatTime(totalSeconds)}
                  </span>
                </div>
              </div>

              {/* Action Buttons Row */}
              <div className="control-row">
                <div className="playback-actions-left" data-node-id="35:33">
                  {/* Single Play / Pause Button */}
                  <button
                    type="button"
                    className="playback-action-btn play-toggle-btn"
                    data-node-id="35:34"
                    title={isPlaying ? 'Pause' : 'Play'}
                    onClick={(e) => {
                      e.stopPropagation();
                      togglePlayback();
                    }}
                  >
                    <img
                      src={isPlaying ? pauseControlSvg : playControlSvg}
                      style={{ width: '18px', height: '18px' }}
                      alt={isPlaying ? 'Pause' : 'Play'}
                    />
                  </button>

                  {/* Volume Control Group */}
                  <div className="volume-control-group" data-node-id="35:40">
                    <button
                      type="button"
                      className="playback-action-btn volume-toggle-btn"
                      title={isEffectivelyMuted ? 'Unmute' : 'Mute'}
                      onClick={(e) => {
                        e.stopPropagation();
                        handleVolumeToggle();
                      }}
                    >
                      <img
                        src={isEffectivelyMuted ? volumeMutedSvg : volumeSvg}
                        style={{ width: '18px', height: '18px' }}
                        alt={isEffectivelyMuted ? 'Muted' : 'Volume'}
                      />
                    </button>

                    <div className="volume-slider-wrapper">
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.01"
                        value={isEffectivelyMuted ? 0 : volume}
                        onChange={handleVolumeChange}
                        className="volume-slider"
                        aria-label="Volume slider"
                        title={`Volume: ${Math.round((isEffectivelyMuted ? 0 : volume) * 100)}%`}
                        style={{
                          background: `linear-gradient(to right, #ffffff 0%, #ffffff ${
                            (isEffectivelyMuted ? 0 : volume) * 100
                          }%, rgba(255, 255, 255, 0.2) ${
                            (isEffectivelyMuted ? 0 : volume) * 100
                          }%, rgba(255, 255, 255, 0.2) 100%)`,
                        }}
                        onClick={(e) => e.stopPropagation()}
                      />
                    </div>
                    <span className={`volume-level-label ${isAdjustingVolume ? 'is-visible' : ''}`}>
                      {Math.round((isEffectivelyMuted ? 0 : volume) * 100)}%
                    </span>
                  </div>
                </div>

                {/* Right Controls: Speed Control + Timestamped Content Toggle + Fullscreen */}
                <div className="playback-actions-right">
                  {/* Speed Control Group (reuses volume control design) */}
                  <div className="volume-control-group speed-control-group">
                    <span
                      className={`volume-level-label speed-level-label ${
                        isAdjustingSpeed || playbackSpeed !== 1 ? 'is-visible' : ''
                      }`}
                    >
                      {playbackSpeed.toFixed(2)}x
                    </span>
                    <div className="volume-slider-wrapper">
                      <input
                        type="range"
                        min="0.25"
                        max="2"
                        step="0.05"
                        value={playbackSpeed}
                        onChange={handleSpeedChange}
                        className="volume-slider"
                        aria-label="Playback speed slider"
                        title={`Playback speed: ${playbackSpeed.toFixed(2)}x`}
                        style={{
                          background: `linear-gradient(to right, #ffffff 0%, #ffffff ${
                            ((playbackSpeed - 0.25) / 1.75) * 100
                          }%, rgba(255, 255, 255, 0.2) ${
                            ((playbackSpeed - 0.25) / 1.75) * 100
                          }%, rgba(255, 255, 255, 0.2) 100%)`,
                        }}
                        onClick={(e) => e.stopPropagation()}
                      />
                    </div>
                    <button
                      type="button"
                      className={`playback-action-btn speed-toggle-btn ${playbackSpeed !== 1 ? 'is-active' : ''}`}
                      title={playbackSpeed !== 1 ? `Reset speed to 1.00x (currently ${playbackSpeed.toFixed(2)}x)` : 'Toggle playback speed'}
                      aria-label="Playback speed"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleSpeedToggle();
                      }}
                    >
                      <Gauge size={18} />
                    </button>
                  </div>

                  <button
                    type="button"
                    className={`playback-action-btn moments-panel-toggle-btn ${isContentOpen ? 'is-active' : ''}`}
                    title={isContentOpen ? 'Hide timestamped content' : 'Show timestamped content'}
                    aria-label={isContentOpen ? 'Hide timestamped content' : 'Show timestamped content'}
                    onClick={(e) => {
                      e.stopPropagation();
                      if (document.fullscreenElement) {
                        document.exitFullscreen().catch(() => {});
                        setIsContentOpen(true);
                      } else {
                        setIsContentOpen((prev) => !prev);
                      }
                    }}
                  >
                    {isContentOpen ? <PanelRightClose size={18} /> : <PanelRightOpen size={18} />}
                  </button>

                  <button
                    type="button"
                    className="playback-action-btn fullscreen-toggle-btn"
                    title={isFullscreen ? 'Exit fullscreen' : 'Fullscreen'}
                    aria-label={isFullscreen ? 'Exit fullscreen' : 'Fullscreen'}
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleFullscreen();
                    }}
                  >
                    {isFullscreen ? <Minimize size={18} /> : <Maximize size={18} />}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Right Panel: Timestamped Content Panel (Node 35:45) */}
        <div
          className={`timestamped-content-panel ${isContentOpen ? '' : 'is-collapsed'}`}
          data-node-id="35:45"
        >
          {/* Header */}
          <div className="content-header" data-node-id="35:46">
            <div className="content-title-block" data-node-id="35:47">
              <h2 className="content-main-title" data-node-id="35:48">
                {showingMatches ? 'Matched Moments' : 'Slide Segments'}
              </h2>
            </div>
            <div className="content-meta-block" data-node-id="35:50">
              <p className="content-meta-entries" data-node-id="35:51">
                {entries.length}{' '}
                {showingMatches
                  ? entries.length === 1 ? 'moment' : 'moments'
                  : entries.length === 1 ? 'segment' : 'segments'}
              </p>
              {hasMatches ? (
                <button
                  type="button"
                  className="content-view-toggle"
                  onClick={() => setView(showingMatches ? 'all' : 'matched')}
                  title={showingMatches ? 'Show every extracted slide segment' : 'Show only the search matches'}
                >
                  {showingMatches ? `View all segments (${allEntries.length})` : `View matched moments (${matchedEntries!.length})`}
                </button>
              ) : (
                <p className="content-meta-status" data-node-id="35:52">
                  All extracted slides
                </p>
              )}
            </div>
          </div>

          {/* Cards List */}
          <div className="content-cards-list" data-node-id="35:53">
            {entries.length === 0 ? (
              <div className="empty-entries-state">
                <p className="empty-entries-title">No slide segments</p>
                <p className="empty-entries-desc">
                  No slide segments were extracted for this lecture (or they could not be loaded).
                </p>
              </div>
            ) : (
              entries.map((entry, idx) => (
                <div
                  key={entry.id}
                  className={`content-card ${activeEntryId === entry.id ? 'active-card' : ''}`}
                  data-node-id={`content-card-${idx + 1}`}
                  onClick={() => handleCardClick(entry.id, entry.seconds, entry.timestamp)}
                >
                  <div className="card-header-row">
                    <span className="card-timestamp">
                      {entry.timestamp}{entry.endTimestamp ? ` – ${entry.endTimestamp}` : ''}
                    </span>
                    <div className="card-confidence-badge">
                      {entry.confidence >= 0
                        ? `Confidence ${Math.round(entry.confidence > 1 ? entry.confidence : entry.confidence * 100)}%`
                        : 'Extracted'}
                    </div>
                  </div>
                  <p className="card-summary-text">{entry.text}</p>
                  {(entry.evidence?.speechSnippet || entry.evidence?.slideSnippet) && (
                    <div
                      className="card-evidence-box"
                      style={{
                        marginTop: '8px',
                        paddingTop: '8px',
                        borderTop: '1px solid rgba(255, 255, 255, 0.08)',
                        fontSize: '14px',
                        color: '#9ca3af',
                      }}
                    >
                      {entry.evidence.speechSnippet && (
                        <p style={{ margin: '0 0 4px 0', display: 'flex', gap: '6px' }}>
                          <span>🎙️</span>
                          <span style={{ fontStyle: 'italic', color: '#d1d5db' }}>{entry.evidence.speechSnippet}</span>
                        </p>
                      )}
                      {entry.evidence.slideSnippet && (
                        <p style={{ margin: 0, display: 'flex', gap: '6px' }}>
                          <span>📝</span>
                          <span style={{ fontStyle: 'italic', color: '#d1d5db' }}>{entry.evidence.slideSnippet}</span>
                        </p>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
        {canOpenOutline && outlineTime !== null && (
          <LectureOutline
            videos={[video]}
            videoId={video.id}
            focusTime={outlineTime}
            canEdit={canEditOutline}
            onClose={() => setOutlineTime(null)}
            onToast={onToast}
            onJump={(seconds) => handleCardClick(entryIdAt(entries, seconds), seconds, formatTime(seconds))}
            renderSaveMoment={renderOutlineNotebookMenu}
          />
        )}
      </div>
    </div>
  );
};
