export type VideoProcessingStatus = 'ready' | 'processing' | 'failed' | 'queued';

export interface TimestampEntry {
  id: string;
  timestamp: string;
  seconds: number;
  endSeconds?: number;
  endTimestamp?: string;
  confidence: number;
  text: string;
  thumbnailUrl?: string;
  hasFigures?: boolean;
  evidence?: ChatEvidence;
}

export interface VideoItem {
  id: string;
  title: string;
  duration: string;
  durationSecs?: number;
  file?: File;
  selected?: boolean;
  status?: VideoProcessingStatus;
  jobId?: string;
  progressPercent?: number;
  entries?: TimestampEntry[];
}

export interface ChatEvidence {
  slideSnippet?: string;
  speechSnippet?: string;
}

export interface SearchHitItem {
  hitRank: number;
  videoId: string;
  videoTitle: string;
  segmentId: string;
  timestamp: number;
  endTimestamp: number;
  confidence: number;
  reason: string;
  matchedModalities: ('ocr' | 'asr' | 'visual')[];
  keyframeThumbnailUrl?: string;
  evidence?: ChatEvidence;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  hits?: SearchHitItem[];
}

export type ActiveScreen = 'input' | 'preview';
