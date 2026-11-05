import type { ChatMessage } from '../types';
import sendButtonSvg from '../assets/send-button.svg';

export interface ChatStreamProps {
  messages: ChatMessage[];
  onSendMessage: (text: string) => void;
  onTimestampClick?: (timestampRange: string) => void;
  onVideoMentionClick?: (videoName: string) => void;
}

export function createChatStreamComponent(props: ChatStreamProps): {
  element: HTMLElement;
  addMessage: (msg: ChatMessage) => void;
} {
  const panel = document.createElement('div');
  panel.className = 'chat-panel';
  panel.setAttribute('data-node-id', '7:8');
  panel.setAttribute('data-name', 'Chat Layout');

  // Message Stream
  const messageStream = document.createElement('div');
  messageStream.className = 'message-stream';
  messageStream.setAttribute('data-node-id', '7:10');
  messageStream.setAttribute('data-name', 'Message Stream');
  panel.appendChild(messageStream);

  function formatAssistantText(text: string): HTMLElement {
    const container = document.createElement('div');
    container.className = 'assistant-bubble-text';

    // Regex to match:
    // Group 1: Timestamps like ⏱ [14:20 - 18:45] or [14:20 - 18:45]
    // Group 2: Video mentions like Discrete_Math_Lec03.mp4 or Lecture 1 - Logic
    const tokenRegex = /(⏱?\s*\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\])|(\b[\w.-]+\.(?:mp4|mov|avi|mkv|webm|m4v)\b|Lecture\s+\d+\s*[-–—]\s*[A-Za-z0-9]+)/gi;

    let lastIndex = 0;
    let match: RegExpExecArray | null;

    while ((match = tokenRegex.exec(text)) !== null) {
      if (match.index > lastIndex) {
        container.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
      }

      const timestampMatch = match[1];
      const videoMatch = match[2];

      if (timestampMatch) {
        // Extract inner timestamp e.g. 14:20 - 18:45
        const innerMatch = timestampMatch.match(/\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}/);
        const rawRange = innerMatch ? innerMatch[0] : timestampMatch;

        const pill = document.createElement('span');
        pill.className = 'timestamp-pill';
        pill.textContent = timestampMatch.includes('⏱') ? timestampMatch.trim() : `⏱ [${rawRange}]`;
        pill.title = `Jump to ${rawRange}`;
        pill.addEventListener('click', (e) => {
          e.stopPropagation();
          if (props.onTimestampClick) {
            props.onTimestampClick(rawRange);
          }
        });
        container.appendChild(pill);
      } else if (videoMatch) {
        // Highlight video mention
        const highlight = document.createElement('span');
        highlight.className = 'video-mention-highlight';
        highlight.textContent = videoMatch;
        highlight.title = `Video reference: ${videoMatch}`;
        highlight.addEventListener('click', (e) => {
          e.stopPropagation();
          if (props.onVideoMentionClick) {
            props.onVideoMentionClick(videoMatch);
          }
        });
        container.appendChild(highlight);
      }

      lastIndex = tokenRegex.lastIndex;
    }

    if (lastIndex < text.length) {
      container.appendChild(document.createTextNode(text.slice(lastIndex)));
    }

    return container;
  }

  function appendMessageRow(msg: ChatMessage) {
    const row = document.createElement('div');
    row.className = `chat-row ${msg.sender === 'user' ? 'user-row' : 'assistant-row'}`;
    row.setAttribute('data-node-id', msg.id);

    if (msg.sender === 'user') {
      const bubble = document.createElement('div');
      bubble.className = 'user-bubble';
      bubble.setAttribute('data-name', 'Chat Bubble');

      const textEl = document.createElement('p');
      textEl.className = 'user-bubble-text';
      textEl.textContent = msg.text;

      bubble.appendChild(textEl);
      row.appendChild(bubble);
    } else {
      const bubble = document.createElement('div');
      bubble.className = 'assistant-bubble';
      bubble.setAttribute('data-name', 'Chat Bubble');

      bubble.appendChild(formatAssistantText(msg.text));
      row.appendChild(bubble);
    }

    messageStream.appendChild(row);
    messageStream.scrollTop = messageStream.scrollHeight;
  }

  // Populate initial messages
  props.messages.forEach(appendMessageRow);

  // Prompt Input Box
  const promptBox = document.createElement('div');
  promptBox.className = 'prompt-box';
  promptBox.setAttribute('data-node-id', '7:9');
  promptBox.setAttribute('data-name', 'Prompt Input Box');

  const textarea = document.createElement('textarea');
  textarea.className = 'prompt-textarea';
  textarea.setAttribute('data-node-id', '10:4');
  textarea.placeholder = 'Ask anything about lecture topics, formulas, or timestamps...';
  textarea.rows = 2;

  // Handle auto-expanding height
  textarea.addEventListener('input', () => {
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight, 120)}px`;
  });

  // Handle Enter to send (Shift+Enter for newline)
  textarea.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  });

  const sendBtn = document.createElement('button');
  sendBtn.type = 'button';
  sendBtn.className = 'send-button';
  sendBtn.setAttribute('data-node-id', '16:5');
  sendBtn.setAttribute('data-name', 'Send Button');
  sendBtn.title = 'Send Prompt';

  const sendIcon = document.createElement('img');
  sendIcon.src = sendButtonSvg;
  sendIcon.className = 'send-button-icon';
  sendIcon.alt = 'Send';
  sendBtn.appendChild(sendIcon);

  function handleSend() {
    const text = textarea.value.trim();
    if (!text) return;
    textarea.value = '';
    textarea.style.height = '48px';
    props.onSendMessage(text);
  }

  sendBtn.addEventListener('click', handleSend);

  promptBox.appendChild(textarea);
  promptBox.appendChild(sendBtn);
  panel.appendChild(promptBox);

  return {
    element: panel,
    addMessage: (msg: ChatMessage) => {
      appendMessageRow(msg);
    },
  };
}
