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

export interface CorpusFolder {
  id: string;
  name: string;
  description?: string;
  createdAt?: string;
}

export interface VideoItem {
  id: string;
  title: string;
  duration: string;
  durationSecs?: number;
  file?: File;
  selected?: boolean;
  isLocalOnly?: boolean;
  status?: VideoProcessingStatus;
  jobId?: string;
  corpusId?: string;
  sizeBytes?: number;
  progressPercent?: number;
  statusDetail?: string;
  slideCount?: number;
  entries?: TimestampEntry[];
}

export type UploadQueueStatus = 'pending' | 'uploading' | 'processing' | 'completed' | 'failed';

export interface UploadQueueItem {
  id: string;
  file: File;
  title: string;
  sizeBytes: number;
  corpusId?: string;
  status: UploadQueueStatus;
  progressPercent: number;
  detailMessage: string;
  stageLabel: string;
  videoId?: string;
  jobId?: string;
  error?: string;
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

export type SearchSortMode = 'confidence_desc' | 'confidence_asc' | 'timestamp_asc';

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  hits?: SearchHitItem[];
}

export type ActiveScreen = 'input' | 'preview';

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  initials: string;
}

export interface PipelinePreferences {
  enableOcrVlm: boolean;
  transcriptionModel: 'whisper-large-v3' | 'whisper-medium' | 'whisper-small';
  enableSemanticSegmentation: boolean;
}
