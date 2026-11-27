import React, { useState, useEffect, useRef } from 'react';
import type { SearchHitItem } from '../types';
import searchIconSvg from '../assets/search-icon.svg';

export interface VideoSearchLayoutProps {
  isSidebarCollapsed: boolean;
  results: SearchHitItem[];
  query: string;
  /** Set when the last search request failed; shown instead of the "no matches" state. */
  errorMessage?: string | null;
  /** Backend warnings, e.g. a searched video is still being indexed. */
  warnings?: string[];
  isSearching?: boolean;
  onSearch: (query: string) => void;
  onSelectResult: (hit: SearchHitItem) => void;
}

// Shown in turn while a search runs; the last one stays until the response arrives.
const SEARCH_STAGES: { after: number; text: string }[] = [
  { after: 0, text: 'Finding candidate moments in slides and speech…' },
  { after: 2, text: 'Checking candidate slides with the AI verifier…' },
  { after: 10, text: 'Still verifying — the AI model is busy, trying a backup model…' },
];

const SearchWaiting: React.FC<{ query: string }> = ({ query }) => {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 500);
    return () => window.clearInterval(timer);
  }, []);

  const stage = [...SEARCH_STAGES].reverse().find((s) => elapsed >= s.after) ?? SEARCH_STAGES[0];

  return (
    <div className="search-waiting-state" role="status" aria-live="polite">
      <div className="search-waiting-spinner" aria-hidden="true" />
      <p className="empty-search-title">Searching for “{query}”</p>
      <p className="empty-search-desc">{stage.text}</p>
      <p className="search-waiting-elapsed">{elapsed}s</p>
    </div>
  );
};

function formatDuration(secs: number): string {
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

export const VideoSearchLayout: React.FC<VideoSearchLayoutProps> = ({
  isSidebarCollapsed,
  results,
  query,
  errorMessage,
  warnings = [],
  isSearching = false,
  onSearch,
  onSelectResult,
}) => {
  const [inputValue, setInputValue] = useState(query || '');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const adjustTextareaHeight = () => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      const scrollHeight = textareaRef.current.scrollHeight;
      const newHeight = Math.min(Math.max(scrollHeight, 24), 100);
      textareaRef.current.style.height = `${newHeight}px`;
    }
  };

  useEffect(() => {
    setInputValue(query || '');
    adjustTextareaHeight();
  }, [query]);

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = inputValue.trim();
    if (trimmed && !isSearching) {
      onSearch(trimmed);
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInputValue(e.target.value);
    adjustTextareaHeight();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div
      className={`video-search-layout ${isSidebarCollapsed ? 'sidebar-collapsed' : ''}`}
      data-node-id="7:8"
      data-name="Video Search Layout"
    >
      <div className="search-content-column">
        {/* Search Heading */}
        <div className="search-heading" data-node-id="91:226">
          <div className="search-heading-text">
            <h2 className="search-title" data-node-id="91:227">
              Search your videos
            </h2>
            <p className="search-subtitle" data-node-id="91:228">
              Find the exact moment across your uploaded lectures.
            </p>
          </div>
          <span className="search-preview-badge" data-node-id="91:229">
            RESULTS PREVIEW
          </span>
        </div>

        {/* Results Container */}
        <div className="ranked-video-results" data-node-id="91:230">
          {/* Result Count & Sorting (Only visible when results exist or after a search) */}
          {isSearching ? (
            <div className="results-meta-row">
              <span className="results-count">Searching…</span>
            </div>
          ) : results.length > 0 ? (
            <div className="results-meta-row" data-node-id="91:231">
              <span className="results-count" data-node-id="91:232">
                {results.length} matching {results.length === 1 ? 'moment' : 'moments'}
              </span>
              <span className="results-sorting" data-node-id="91:233">
                Confidence: high to low ↓
              </span>
            </div>
          ) : query && !errorMessage ? (
            <div className="results-meta-row" data-node-id="91:231">
              <span className="results-count" data-node-id="91:232">
                0 matching moments
              </span>
            </div>
          ) : null}

          {!isSearching && warnings.length > 0 && (
            <ul className="search-warnings" role="status">
              {warnings.map((w) => (
                <li key={w}>⚠️ {w}</li>
              ))}
            </ul>
          )}

          {/* Cards List */}
          <div className="search-cards-list">
            {isSearching ? (
              <SearchWaiting query={query} />
            ) : results.length === 0 ? (
              errorMessage ? (
                <div className="empty-search-state" role="alert">
                  <p className="empty-search-title">Search failed</p>
                  <p className="empty-search-desc">
                    Could not search for "{query}": {errorMessage}. Check that the backend is running and try again.
                  </p>
                </div>
              ) : query ? (
                <div className="empty-search-state">
                  <p className="empty-search-title">No matching moments found</p>
                  <p className="empty-search-desc">
                    No lecture segments matched "{query}". Try searching with different keywords.
                  </p>
                </div>
              ) : (
                <div className="empty-search-state">
                  <p className="empty-search-title">Search across your lectures</p>
                  <p className="empty-search-desc">
                    Find exact moments by concept, slide title, equation, or spoken topic.
                  </p>
                </div>
              )
            ) : (
              results.map((hit, idx) => {
                const rankNum = (idx + 1).toString().padStart(2, '0');
                const matchedTime = formatDuration(hit.timestamp);
                const matchedEndTime = hit.endTimestamp ? formatDuration(hit.endTimestamp) : null;

                return (
                  <div
                    key={`${hit.videoId}-${hit.segmentId}-${idx}`}
                    className="search-result-card"
                    data-node-id={idx === 0 ? '91:234' : idx === 1 ? '91:255' : '91:274'}
                    onClick={() => onSelectResult(hit)}
                  >
                    {/* Thumbnail Frame */}
                    <div className="result-thumbnail-box" data-node-id="91:235">
                      {hit.keyframeThumbnailUrl ? (
                        <>
                          <img
                            src={hit.keyframeThumbnailUrl}
                            className="result-thumbnail-img"
                            alt={hit.videoTitle}
                            onError={(e) => {
                              const img = e.currentTarget;
                              // Try index-based filename fallback (seg_001.jpg, seg_002.jpg, etc.)
                              const slideIndex = Math.floor((hit.timestamp || 0) / 180) + 1;
                              const indexFilename = `seg_${String(slideIndex).padStart(3, '0')}.jpg`;
                              const indexUrl = `/api/v1/media/keyframes/${encodeURIComponent(hit.videoId)}/${indexFilename}`;

                              if (!img.dataset.triedFallback && img.src !== indexUrl) {
                                img.dataset.triedFallback = 'true';
                                img.src = indexUrl;
                              } else {
                                img.style.display = 'none';
                                const fallback = img.parentElement?.querySelector('.result-thumbnail-fallback');
                                if (fallback) {
                                  (fallback as HTMLElement).style.display = 'flex';
                                }
                              }
                            }}
                          />
                          <div className="result-thumbnail-fallback" style={{ display: 'none' }}>
                            <span>{hit.videoTitle}</span>
                          </div>
                        </>
                      ) : (
                        <div className="result-thumbnail-fallback">
                          <span>{hit.videoTitle}</span>
                        </div>
                      )}

                      {/* Index Badge */}
                      <span className="thumbnail-index-badge">{rankNum}</span>

                      {/* Matched Frame Timestamp Badge */}
                      <span className="thumbnail-timestamp-badge">
                        {matchedTime}{matchedEndTime ? ` – ${matchedEndTime}` : ''}
                      </span>
                    </div>

                    {/* Card Information */}
                    <div className="result-info-box">
                      {/* Title & Confidence Row */}
                      <div className="result-title-row">
                        <h3 className="result-video-title">{hit.videoTitle}</h3>
                        <div className="result-pills">
                          {hit.partialIndex && (
                            <div
                              className="partial-pill"
                              title="This lecture is still being indexed; this match may change once indexing finishes."
                            >
                              Partial index
                            </div>
                          )}
                          <div className="confidence-pill">
                            {Math.round(hit.confidence > 1 ? hit.confidence : hit.confidence * 100)}% confidence
                          </div>
                        </div>
                      </div>

                      {/* Meta duration & match time */}
                      <p className="result-time-meta">
                        {hit.endTimestamp
                          ? `${formatDuration(hit.endTimestamp - hit.timestamp)} segment`
                          : 'Segment'}{' '}
                        · Matched {matchedTime}{matchedEndTime ? ` – ${matchedEndTime}` : ''}
                      </p>

                      {/* Reason Description */}
                      <p className="result-reason-text">{hit.reason}</p>

                      {/* Evidence Snippets (OCR / ASR) */}
                      {(hit.evidence?.slideSnippet || hit.evidence?.speechSnippet) && (
                        <div
                          className="evidence-snippets"
                          style={{
                            margin: '8px 0',
                            padding: '6px 10px',
                            background: 'rgba(255, 255, 255, 0.04)',
                            borderRadius: '6px',
                            borderLeft: '2px solid rgba(255, 255, 255, 0.2)',
                            fontSize: '12px',
                            color: '#9ca3af',
                          }}
                        >
                          {hit.evidence.speechSnippet && (
                            <p style={{ margin: '2px 0', display: 'flex', gap: '6px' }}>
                              <span>🎙️</span>
                              <em style={{ color: '#d1d5db', fontStyle: 'italic' }}>{hit.evidence.speechSnippet}</em>
                            </p>
                          )}
                          {hit.evidence.slideSnippet && (
                            <p style={{ margin: '2px 0', display: 'flex', gap: '6px' }}>
                              <span>📝</span>
                              <em style={{ color: '#d1d5db', fontStyle: 'italic' }}>{hit.evidence.slideSnippet}</em>
                            </p>
                          )}
                        </div>
                      )}

                      {/* Evidence Tags */}
                      <div className="evidence-tags-row">
                        {hit.matchedModalities?.map((modality) => {
                          const label =
                            modality === 'visual'
                              ? 'Visual'
                              : modality === 'ocr'
                              ? 'OCR'
                              : 'Audio';
                          return (
                            <span key={modality} className="evidence-pill">
                              {label}
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Video Search Bar */}
        <form
          className="video-search-bar"
          data-node-id="7:9"
          onSubmit={handleSubmit}
        >
          <img src={searchIconSvg} className="search-bar-icon" alt="" />
          <textarea
            ref={textareaRef}
            rows={1}
            className="search-bar-input"
            placeholder="Search by topic, equation, or spoken keyword..."
            value={inputValue}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
          />
          <button type="submit" className="search-bar-button" disabled={isSearching}>
            {isSearching ? 'Searching…' : 'Search'}
          </button>
        </form>
      </div>
    </div>
  );
};
