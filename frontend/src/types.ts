export interface TimestampEntry {
  id: string;
  timestamp: string;
  seconds: number;
  confidence: number;
  text: string;
}

export interface VideoItem {
  id: string;
  title: string;
  duration: string;
  durationSecs?: number;
  file?: File;
  selected?: boolean;
  entries?: TimestampEntry[];
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
}

export type ActiveScreen = 'input' | 'preview';
