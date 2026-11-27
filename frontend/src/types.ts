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

export type IndexedModality = 'visual' | 'asr' | 'ocr';

export interface StageProgress {
  stage: string; // segmenting | visual_indexing | transcribing | ocr | finalizing
  status: 'pending' | 'running' | 'done' | 'failed' | 'skipped';
  percent: number;
  done: number;
  total?: number;
  unit?: string;
  message?: string;
  error?: string;
}

export interface IndexingProgress {
  jobStatus: string;
  percent: number;
  detail?: string;
  stages: StageProgress[];
  /** Hardware effort level of the job and the CPU threads it may use. */
  effort?: string;
  cpuThreads?: number;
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
  entries?: TimestampEntry[];
  /** Progressive indexing: a processing video can already be searched (with partial results). */
  searchable?: boolean;
  indexedModalities?: IndexedModality[];
  ocrSlidesIndexed?: number;
  slideCount?: number;
  /** Live per-stage progress while a job runs. */
  progress?: IndexingProgress;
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
  /** The video was still being indexed: the hit came from a partial index. */
  partialIndex?: boolean;
  indexedModalities?: IndexedModality[];
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  hits?: SearchHitItem[];
}

export type ActiveScreen = 'input' | 'preview';

/** Ready videos, and processing videos whose partial index can already be searched. */
export function isSearchable(video: VideoItem): boolean {
  return video.status === 'ready' || (video.status === 'processing' && !!video.searchable);
}
