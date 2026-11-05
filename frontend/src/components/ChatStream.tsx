import React, { useState, useRef, useEffect } from 'react';
import type { ChatMessage } from '../types';
import sendButtonSvg from '../assets/send-button.svg';

export interface ChatStreamProps {
  messages: ChatMessage[];
  onSendMessage: (text: string) => void;
  onTimestampClick: (range: string) => void;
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
      textareaRef.current.style.height = '48px';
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
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 120)}px`;
    }
  };

  // Helper to format assistant text with clickable timestamp pills
  const renderAssistantContent = (text: string) => {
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
                    {renderAssistantContent(msg.text)}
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
          rows={2}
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
