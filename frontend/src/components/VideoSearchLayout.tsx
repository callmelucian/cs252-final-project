import React, { useState, useEffect, useRef, useMemo } from 'react';
import { ArrowUpDown } from 'lucide-react';
import type { CorpusFolder, NotebookSummary, SearchHitItem, SearchSortMode, VideoItem } from '../types';
import { momentKey } from '../types';
import { AddToNotebookMenu } from './AddToNotebookMenu';
import arrowRightSvg from '../assets/figma/arrow-right.svg';
import promptSearchSvg from '../assets/figma/prompt-search.svg';

export interface ScopeChip {
  key: string;
  label: string;
  count: number;
}

export interface VideoSearchLayoutProps {
  results: SearchHitItem[];
  videos: VideoItem[];
  folders: CorpusFolder[];
  scopeChips: ScopeChip[];
  query: string;
  errorMessage?: string | null;
  /** Backend warnings, e.g. a searched video is still being indexed. */
  warnings?: string[];
  isSearching?: boolean;
  onSearch: (query: string) => void;
  onSelectResult: (hit: SearchHitItem) => void;
  outlineButton?: React.ReactNode;
  onReviewChapter?: (hit: SearchHitItem) => void;
  /** Notebooks offered by each result's "Add to notebook" menu; omit to hide the menu. */
  notebooks?: NotebookSummary[];
  /** momentKey(video, segment) -> ids of the notebooks that already hold that moment. */
  savedMoments?: Map<string, Set<string>>;
  onAddToNotebook?: (hit: SearchHitItem, notebookId: string) => Promise<void>;
  onCreateNotebookAndAdd?: (hit: SearchHitItem, name: string) => Promise<void>;
}

const NO_NOTEBOOKS = new Set<string>();

const SEARCH_STAGES: { after: number; text: string }[] = [
  { after: 0, text: 'Finding candidate moments in slides and speech…' },
  { after: 2, text: 'Checking candidate slides with the AI verifier…' },
  { after: 10, text: 'Still verifying — the AI model is busy, trying a backup model…' },
];

const SORT_LABELS: Record<SearchSortMode, string> = {
  confidence_desc: 'Sort: High confidence',
  confidence_asc: 'Sort: Low confidence',
  timestamp_asc: 'Sort: Earliest moment',
};

const SORT_ORDER: SearchSortMode[] = ['confidence_desc', 'confidence_asc', 'timestamp_asc'];

const SearchWaiting: React.FC<{ query: string }> = ({ query }) => {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(
      () => setElapsed(Math.floor((Date.now() - started) / 1000)),
      500
    );
    return () => window.clearInterval(timer);
  }, []);

  const stage =
    [...SEARCH_STAGES].reverse().find((s) => elapsed >= s.after) ?? SEARCH_STAGES[0];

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
  if (isNaN(secs) || secs < 0) return '00:00';
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

function formatModalityLabel(modality: 'ocr' | 'asr' | 'visual'): string {
  if (modality === 'visual') return 'Visual';
  if (modality === 'ocr') return 'OCR';
  return 'Audio';
}

export const VideoSearchLayout: React.FC<VideoSearchLayoutProps> = ({
  results,
  videos,
  folders,
  scopeChips,
  query,
  errorMessage,
  warnings = [],
  isSearching = false,
  onSearch,
  onSelectResult,
  outlineButton,
  onReviewChapter,
  notebooks = [],
  savedMoments,
  onAddToNotebook,
  onCreateNotebookAndAdd,
}) => {
  const [inputValue, setInputValue] = useState(query || '');
  const [sortMode, setSortMode] = useState<SearchSortMode>('confidence_desc');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const adjustTextareaHeight = () => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      const scrollHeight = textareaRef.current.scrollHeight;
      const newHeight = Math.min(Math.max(scrollHeight, 24), 96);
      textareaRef.current.style.height = `${newHeight}px`;
    }
  };

  useEffect(() => {
    setInputValue(query || '');
    adjustTextareaHeight();
  }, [query]);

  const videoLookup = useMemo(() => {
    const map = new Map<string, VideoItem>();
    for (const v of videos) {
      map.set(v.id, v);
    }
    return map;
  }, [videos]);

  const folderLookup = useMemo(() => {
    const map = new Map<string, string>();
    for (const f of folders) {
      map.set(f.id, f.name);
    }
    return map;
  }, [folders]);

  const sortedResults = useMemo(() => {
    const list = [...results];
    if (sortMode === 'confidence_desc') {
      list.sort((a, b) => b.confidence - a.confidence);
    } else if (sortMode === 'confidence_asc') {
      list.sort((a, b) => a.confidence - b.confidence);
    } else {
      list.sort((a, b) => a.timestamp - b.timestamp);
    }
    return list;
  }, [results, sortMode]);

  const cycleSortMode = () => {
    const idx = SORT_ORDER.indexOf(sortMode);
    setSortMode(SORT_ORDER[(idx + 1) % SORT_ORDER.length]);
  };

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
    <main
      className="search-discovery-canvas"
      data-node-id="176:816"
      data-name="MainSearchDiscoveryCanvas"
    >
      {/* Top Canvas Controls & Scope Bar */}
      <div className="canvas-top-bar" data-node-id="176:817">
        <div className="canvas-heading-row" data-node-id="176:818">
          <div className="canvas-heading-left">
            <h2 className="canvas-title" data-node-id="176:820">
              Search your videos
            </h2>
            <span className="canvas-heading-dot">•</span>
            <p className="canvas-subtitle" data-node-id="176:824">
              Query semantic moments, spoken explanations, and board notes.
            </p>
          </div>
          <span className="canvas-results-count" data-node-id="176:826">
            {isSearching
              ? 'SEARCHING…'
              : `${sortedResults.length} ${sortedResults.length === 1 ? 'RESULT' : 'RESULTS'}`}
          </span>
        </div>

        <div className="canvas-scope-row" data-node-id="176:828">
          <div className="canvas-scope-chips">
            <span className="scope-label">Scope:</span>
            {scopeChips.length === 0 ? (
              <span className="scope-chip scope-chip-muted">No lectures selected</span>
            ) : (
              scopeChips.map((chip) => (
                <span key={chip.key} className="scope-chip">
                  {chip.label} ({chip.count})
                </span>
              ))
            )}
          </div>

          <div className="outline-toolbar-actions">
            <button
              type="button"
              className="sort-dropdown-btn"
              data-node-id="176:838"
              onClick={cycleSortMode}
              title="Change result sort order"
            >
              <span>{SORT_LABELS[sortMode]}</span>
              <ArrowUpDown size={14} strokeWidth={2} aria-hidden="true" />
            </button>
            {outlineButton}
          </div>
        </div>
      </div>

      {/* Results Card List Area */}
      <div className="results-list-area" data-node-id="176:845">
        {!isSearching && warnings.length > 0 && (
          <ul className="search-warnings" role="status">
            {warnings.map((w) => (
              <li key={w}>⚠️ {w}</li>
            ))}
          </ul>
        )}
        {isSearching ? (
          <SearchWaiting query={query} />
        ) : sortedResults.length === 0 ? (
          errorMessage ? (
            <div className="empty-search-state" role="alert">
              <p className="empty-search-title">Search failed</p>
              <p className="empty-search-desc">
                Could not search for “{query}”: {errorMessage}. Check that the backend is running and try again.
              </p>
            </div>
          ) : query ? (
            <div className="empty-search-state">
              <p className="empty-search-title">No matching moments found</p>
              <p className="empty-search-desc">
                No lecture segments matched “{query}”. Try searching with different keywords or expanding your selected scope.
              </p>
            </div>
          ) : (
            <div className="empty-search-state">
              <p className="empty-search-title">Search across your lectures</p>
              <p className="empty-search-desc">
                Ask a question below to find exact moments by concept, slide text, equation, or spoken explanation.
              </p>
            </div>
          )
        ) : (
          sortedResults.map((hit, idx) => {
            const matchedTime = formatDuration(hit.timestamp);
            const confPct = Math.round(hit.confidence > 1 ? hit.confidence : hit.confidence * 100);
            const videoMeta = videoLookup.get(hit.videoId);
            const folderName =
              (videoMeta?.corpusId && folderLookup.get(videoMeta.corpusId)) || 'Uncategorized';
            const shortFolder = folderName.split(' - ')[0] || folderName;
            const videoDurLabel = videoMeta?.duration || formatDuration(hit.endTimestamp || hit.timestamp);
            const evidenceList =
              hit.matchedModalities && hit.matchedModalities.length > 0
                ? hit.matchedModalities.map(formatModalityLabel).join(', ')
                : 'Visual, Audio';

            return (
              <article
                key={`${hit.videoId}-${hit.segmentId}-${idx}`}
                className="discovery-result-card"
                onClick={() => onSelectResult(hit)}
              >
                {/* Thumbnail */}
                <div className="discovery-card-thumb">
                  {hit.keyframeThumbnailUrl ? (
                    <>
                      <img
                        src={hit.keyframeThumbnailUrl}
                        className="discovery-thumb-img"
                        alt={hit.videoTitle}
                        onError={(e) => {
                          // No keyframe for this segment: show the title placeholder rather
                          // than guessing another file (a guess can show the wrong slide).
                          const img = e.currentTarget;
                          img.style.display = 'none';
                          const fallback = img.parentElement?.querySelector('.discovery-thumb-fallback');
                          if (fallback) {
                            (fallback as HTMLElement).style.display = 'flex';
                          }
                        }}
                      />
                      <div className="discovery-thumb-fallback" style={{ display: 'none' }}>
                        <span>{hit.videoTitle}</span>
                      </div>
                    </>
                  ) : (
                    <div className="discovery-thumb-fallback">
                      <span>{hit.videoTitle}</span>
                    </div>
                  )}

                  <span className="discovery-thumb-timestamp">{matchedTime}</span>
                </div>

                {/* Body */}
                <div className="discovery-card-body">
                  <div className="discovery-card-top">
                    <div className="discovery-card-header-row">
                      <div className="discovery-card-title-group">
                        <h3 className="discovery-card-title">{hit.videoTitle}</h3>
                        <p className="discovery-card-meta">
                          <span>{shortFolder}</span>
                          <span>•</span>
                          <span>{videoDurLabel} duration</span>
                        </p>
                      </div>

                      <div className="discovery-card-badges">
                        {hit.partialIndex && (
                          <span
                            className="partial-pill"
                            title="This lecture is still being indexed; this match may change once indexing finishes."
                          >
                            Partial index
                          </span>
                        )}
                        <div className="discovery-confidence-badge">
                          <span className="confidence-dot" />
                          <span>{confPct}%</span>
                        </div>
                      </div>
                    </div>

                    <p className="discovery-card-reason">{hit.reason}</p>

                    {(hit.evidence?.speechSnippet || hit.evidence?.slideSnippet) && (
                      <div className="discovery-evidence-snippets">
                        {hit.evidence.speechSnippet && (
                          <p className="discovery-snippet-line">
                            <span className="snippet-tag">ASR</span>
                            <span>{hit.evidence.speechSnippet}</span>
                          </p>
                        )}
                        {hit.evidence.slideSnippet && (
                          <p className="discovery-snippet-line">
                            <span className="snippet-tag">OCR</span>
                            <span>{hit.evidence.slideSnippet}</span>
                          </p>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="discovery-card-footer">
                    <div className="discovery-evidence-row">
                      <span className="evidence-prefix">Evidence:</span>
                      <span className="evidence-values">{evidenceList}</span>
                    </div>

                    <div className="discovery-card-actions">
                      {onReviewChapter && (
                        <button type="button" className="new-folder-btn outline-toggle" onClick={(e) => {
                          e.stopPropagation();
                          onReviewChapter(hit);
                        }}>
                          Review chapter
                        </button>
                      )}
                      {onAddToNotebook && onCreateNotebookAndAdd && (
                        <AddToNotebookMenu
                          notebooks={notebooks}
                          savedIn={savedMoments?.get(momentKey(hit.videoId, hit.segmentId, hit.timestamp)) ?? NO_NOTEBOOKS}
                          onAdd={(notebookId) => onAddToNotebook(hit, notebookId)}
                          onCreateAndAdd={(name) => onCreateNotebookAndAdd(hit, name)}
                        />
                      )}
                      <button
                        type="button"
                        className="discovery-jump-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectResult(hit);
                        }}
                      >
                        <span>Jump to {matchedTime}</span>
                        <img src={arrowRightSvg} width={12} height={12} alt="" />
                      </button>
                    </div>
                  </div>
                </div>
              </article>
            );
          })
        )}
      </div>

      {/* Floating Bottom Prompt / Search AI Bar */}
      <div className="prompt-bar-container" data-node-id="176:957">
        <form className="prompt-bar-shell" data-node-id="176:958" onSubmit={handleSubmit}>
          <div className="prompt-bar-icon-wrap">
            <img src={promptSearchSvg} width={20} height={20} alt="" />
          </div>

          <textarea
            ref={textareaRef}
            rows={1}
            className="prompt-bar-textarea"
            placeholder="How do I prove a statement?"
            value={inputValue}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
          />

          <button
            type="submit"
            className="prompt-bar-submit"
            data-node-id="176:967"
            disabled={isSearching || !inputValue.trim()}
          >
            {isSearching ? 'Searching…' : 'Search'}
          </button>
        </form>
      </div>
    </main>
  );
};
