import React, { useState, useRef, useEffect } from 'react';
import type { ChatMessage, SearchHitItem } from '../types';
import sendButtonSvg from '../assets/send-button.svg';

export interface ChatStreamProps {
  messages: ChatMessage[];
  onSendMessage: (text: string) => void;
  onTimestampClick: (range: string, hitSeconds?: number) => void;
}

function formatSecs(secs: number): string {
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

export const ChatStream: React.FC<ChatStreamProps> = ({
  messages,
  onSendMessage,
  onTimestampClick,
}) => {
  const [inputText, setInputText] = useState('');
  const messageStreamRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (messageStreamRef.current) {
      messageStreamRef.current.scrollTop = messageStreamRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSend = () => {
    const trimmed = inputText.trim();
    if (!trimmed) return;
    onSendMessage(trimmed);
    setInputText('');
    if (textareaRef.current) {
      textareaRef.current.style.height = '28px';
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInputText(e.target.value);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      const newHeight = Math.min(Math.max(textareaRef.current.scrollHeight, 28), 120);
      textareaRef.current.style.height = `${newHeight}px`;
    }
  };

  // Helper to format fallback assistant text with clickable timestamp pills
  const renderFallbackAssistantContent = (text: string) => {
    const timestampRegex = /⏱?\s*\[(\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2})\]/g;
    const elements: React.ReactNode[] = [];
    let lastIndex = 0;
    let match: RegExpExecArray | null;
    let keyIdx = 0;

    while ((match = timestampRegex.exec(text)) !== null) {
      if (match.index > lastIndex) {
        elements.push(text.slice(lastIndex, match.index));
      }

      const rawRange = match[1];
      elements.push(
        <span
          key={`ts-${keyIdx++}`}
          className="timestamp-pill"
          title={`Jump to ${rawRange}`}
          onClick={(e) => {
            e.stopPropagation();
            onTimestampClick(rawRange);
          }}
        >
          ⏱ [{rawRange}]
        </span>
      );

      lastIndex = timestampRegex.lastIndex;
    }

    if (lastIndex < text.length) {
      elements.push(text.slice(lastIndex));
    }

    return elements;
  };

  // Render a rich multimodal search hit card (Touchpoint B)
  const renderHitCard = (hit: SearchHitItem) => {
    const startStr = formatSecs(hit.timestamp);
    const endStr = formatSecs(hit.endTimestamp);
    const rangeStr = `${startStr} - ${endStr}`;
    const confPct = Math.round(hit.confidence * 100);

    return (
      <div key={`hit-${hit.segmentId}`} className="search-hit-card">
        {/* Main Body Layout: Frame Preview Thumbnail + Content Column */}
        <div className="hit-card-main-layout">
          {/* Keyframe Video Frame Preview Thumbnail */}
          <div
            className="hit-thumbnail-container"
            title={`Preview lecture slide at ${startStr} (Click to jump)`}
            onClick={(e) => {
              e.stopPropagation();
              onTimestampClick(rangeStr, hit.timestamp);
            }}
          >
            {hit.keyframeThumbnailUrl ? (
              <img
                src={hit.keyframeThumbnailUrl}
                alt={`Keyframe at ${startStr}`}
                className="hit-thumbnail-img"
                onError={(e) => {
                  (e.currentTarget as HTMLElement).style.display = 'none';
                  const parent = e.currentTarget.parentElement;
                  const fallback = parent?.querySelector('.hit-thumbnail-fallback');
                  if (fallback) (fallback as HTMLElement).style.display = 'flex';
                }}
              />
            ) : null}
            <div
              className="hit-thumbnail-fallback"
              style={{ display: hit.keyframeThumbnailUrl ? 'none' : 'flex' }}
            >
              <div className="fallback-slide-icon">🖼</div>
              <span className="fallback-slide-text">Slide @ {startStr}</span>
            </div>
            <div className="hit-thumbnail-overlay">
              <span className="hit-play-pill">▶ {startStr}</span>
            </div>
          </div>

          {/* Right Content Column */}
          <div className="hit-content-column">
            {/* Header row: Pill + Confidence + Modalities */}
            <div className="hit-header-row">
              <span
                className="timestamp-pill hit-pill"
                title={`Jump to ${rangeStr}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onTimestampClick(rangeStr, hit.timestamp);
                }}
              >
                ⏱ [{rangeStr}]
              </span>

              <span className="confidence-pill" title={`Confidence: ${confPct}%`}>
                {confPct}% Confidence
              </span>

              <div className="modalities-group">
                {hit.matchedModalities.map((mod) => (
                  <span key={mod} className={`modality-badge modality-${mod}`}>
                    {mod.toUpperCase()}
                  </span>
                ))}
              </div>
            </div>

            {/* Human-readable Reason explanation */}
            <p className="hit-reason">{hit.reason}</p>

            {/* Level 1 Clarification: Evidence Accordion */}
            {(hit.evidence?.slideSnippet || hit.evidence?.speechSnippet) && (
              <details className="evidence-accordion">
                <summary className="evidence-summary">
                  Why this section? (Show Evidence)
                </summary>
                <div className="evidence-details">
                  {hit.evidence.slideSnippet && (
                    <div className="evidence-item">
                      <span className="evidence-label">Slide Text (OCR):</span>
                      <span className="evidence-text">“{hit.evidence.slideSnippet}”</span>
                    </div>
                  )}
                  {hit.evidence.speechSnippet && (
                    <div className="evidence-item">
                      <span className="evidence-label">Spoken Audio (ASR):</span>
                      <span className="evidence-text">“{hit.evidence.speechSnippet}”</span>
                    </div>
                  )}
                </div>
              </details>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="chat-panel" data-node-id="7:8" data-name="Chat Layout">
      {/* Message Stream */}
      <div
        ref={messageStreamRef}
        className="message-stream"
        data-node-id="7:10"
        data-name="Message Stream"
      >
        {messages.length === 0 ? (
          <div className="empty-chat-state">
            Ask questions to search, query, and segment your lectures.
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`chat-row ${msg.sender === 'user' ? 'user-row' : 'assistant-row'}`}
              data-node-id={msg.id}
            >
              {msg.sender === 'user' ? (
                <div className="user-bubble" data-name="Chat Bubble">
                  <p className="user-bubble-text">{msg.text}</p>
                </div>
              ) : (
                <div className="assistant-bubble" data-name="Chat Bubble">
                  <div className="assistant-bubble-text">
                    {msg.hits && msg.hits.length > 0 ? (
                      <>
                        {msg.text && <p className="assistant-summary-text">{msg.text}</p>}
                        <div className="hits-container">
                          {msg.hits.map(renderHitCard)}
                        </div>
                      </>
                    ) : (
                      renderFallbackAssistantContent(msg.text)
                    )}
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {/* Prompt Input Box */}
      <div className="prompt-box" data-node-id="7:9" data-name="Prompt Input Box">
        <textarea
          ref={textareaRef}
          className="prompt-textarea"
          data-node-id="10:4"
          placeholder="Ask anything about lecture topics, formulas, or timestamps..."
          rows={1}
          value={inputText}
          onChange={handleInputChange}
          onKeyDown={handleKeyDown}
        />
        <button
          type="button"
          className="send-button"
          data-node-id="16:5"
          data-name="Send Button"
          title="Send Prompt"
          onClick={handleSend}
        >
          <img src={sendButtonSvg} className="send-button-icon" alt="Send" />
        </button>
      </div>
    </div>
  );
};
