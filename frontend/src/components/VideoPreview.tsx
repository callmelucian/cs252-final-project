import React, { useState, useEffect, useRef } from 'react';
import type { VideoItem, TimestampEntry } from '../types';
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
  const prevVolumeRef = useRef<number>(1);
  const [activeEntryId, setActiveEntryId] = useState<string | null>(null);
  const [videoSrc, setVideoSrc] = useState<string>('');

  const pendingSeekRef = useRef<number | null>(initialSeekSeconds || 0);
  const videoRef = useRef<HTMLVideoElement>(null);
  const progressTrackRef = useRef<HTMLDivElement>(null);

  // Stable video stream generation: local Blob URL or backend HTTP byte-range stream
  useEffect(() => {
    if (video && video.file) {
      const url = URL.createObjectURL(video.file);
      setVideoSrc(url);
      return () => {
        URL.revokeObjectURL(url);
      };
    } else if (video?.id && video?.status === 'ready') {
      // Connect to backend byte-range video streaming endpoint (Touchpoint D)
      setVideoSrc(`/api/v1/media/videos/${encodeURIComponent(video.id)}`);
    } else {
      setVideoSrc('');
    }
  }, [video?.file, video?.id, video?.status]);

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

  const handleScrubberClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!progressTrackRef.current) return;
    const rect = progressTrackRef.current.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const ratio = Math.max(0, Math.min(1, clickX / rect.width));
    seekTo(Math.floor(ratio * totalSeconds));
  };

  const handleCardClick = (entryId: string, secs: number, ts: string) => {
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

  const handleVolumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newVol = parseFloat(e.target.value);
    setVolume(newVol);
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
      </div>

      {/* Main Panels (Node 35:11) */}
      <div className="preview-panels" data-node-id="35:11">
        {/* Left Panel: Video Playback Panel (Node 35:12) */}
        <div className="video-playback-panel" data-node-id="35:12">
          {/* Video Title Block (Node 35:14) */}
          <div className="video-header-block" data-node-id="35:14">
            <h2 className="video-header-title" data-node-id="35:15">
              {video?.title || 'Lecture Video'}
            </h2>
            <p className="video-header-subtitle" data-node-id="35:16">
              Preview playback • {formatTime(totalSeconds)} total duration
            </p>
          </div>

          {/* Video Player Container (Node 35:20) */}
          <div className="video-player-container" data-node-id="35:20">
            {/* Canvas - Click to Play / Pause */}
            <div
              className="video-canvas"
              data-node-id="35:21"
              title="Click video to Play / Pause"
              onClick={togglePlayback}
            >
              {videoSrc && (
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
              )}

              {/* Play Badge Center (shown when paused) */}
              {!isPlaying && (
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
            <div className="playback-controls-bar" data-node-id="35:25">
              {/* Progress Scrubber */}
              <div className="progress-row">
                <div
                  ref={progressTrackRef}
                  className="progress-track"
                  data-node-id="35:27"
                  onClick={handleScrubberClick}
                >
                  <div
                    className="progress-fill"
                    data-node-id="35:28"
                    style={{ width: `${progressPct}%` }}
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
                  </div>
                </div>

                {/* Right Meta */}
                <div className="playback-meta-right" data-node-id="35:42">
                  <p className="playback-meta-time" data-node-id="35:43">
                    {formatTime(currentSeconds)}
                  </p>
                  <p className="playback-meta-status" data-node-id="35:44">
                    {isPlaying ? 'Preview playing' : 'Preview paused'}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Right Panel: Timestamped Content Panel (Node 35:45) */}
        <div className="timestamped-content-panel" data-node-id="35:45">
          {/* Header */}
          <div className="content-header" data-node-id="35:46">
            <div className="content-title-block" data-node-id="35:47">
              <h2 className="content-main-title" data-node-id="35:48">
                {showingMatches ? 'Matched Moments' : 'Slide Segments'}
              </h2>
              <p className="content-sub-title" data-node-id="35:49">
                {video?.title || 'Lecture Video'}
              </p>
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
                        fontSize: '12px',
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
      </div>
    </div>
  );
};
