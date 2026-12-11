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
  ownerId?: string;
  canEdit?: boolean;
  createdAt?: string;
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
  isLocalOnly?: boolean;
  status?: VideoProcessingStatus;
  jobId?: string;
  corpusId?: string;
  sizeBytes?: number;
  progressPercent?: number;
  statusDetail?: string;
  slideCount?: number;
  ownerId?: string;
  canEdit?: boolean;
  entries?: TimestampEntry[];
  /** Progressive indexing: a processing video can already be searched (with partial results). */
  searchable?: boolean;
  indexedModalities?: IndexedModality[];
  ocrSlidesIndexed?: number;
  /** Live per-stage progress while a job runs. */
  progress?: IndexingProgress;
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
  /** The video was still being indexed: the hit came from a partial index. */
  partialIndex?: boolean;
  indexedModalities?: IndexedModality[];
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
  username: string;
  name: string;
  email: string;
  initials: string;
  role: 'user' | 'admin';
}

/** Per-browser search preferences (Settings modal). The upload effort level is stored separately. */
export type AIProvider = 'gemini' | 'claude' | 'hf_local' | 'none';

export interface PipelinePreferences {
  /** Send ranked candidates to the AI verifier (Gemini, or the local text check without a key). */
  enableVerification: boolean;
  /** AI model for result verification and study notes; 'none' keeps everything on the server. */
  aiProvider: AIProvider;
  /** Maximum number of matching moments per search (backend limit: 20). */
  maxResults: 5 | 10 | 20;
}

/** Ready videos, and processing videos whose partial index can already be searched. */
/** Id prefix of a sidebar row whose upload the server has not accepted (yet). */
export const LOCAL_UPLOAD_ID_PREFIX = 'upload-';

/** True when the video exists on the server (not a preview-only file or a failed/pending upload). */
export function isServerVideo(video: VideoItem): boolean {
  return !video.isLocalOnly && !video.id.startsWith(LOCAL_UPLOAD_ID_PREFIX);
}

export function isSearchable(video: VideoItem): boolean {
  return video.status === 'ready' || (video.status === 'processing' && !!video.searchable);
}

/** Summary of a notebook's stored study note. */
export interface StudyNoteInfo {
  engine: string;
  aiGenerated: boolean;
  generatedAt: string;
  itemCount: number;
}

/** A notebook of saved video moments (Notebooks drawer, "Add to notebook" menu). */
export interface NotebookSummary {
  id: string;
  name: string;
  description?: string;
  itemCount: number;
  updatedAt?: string;
  studyNote?: StudyNoteInfo;
}

export interface NotebookMoment {
  id: string;
  notebookId: string;
  videoId: string;
  videoTitle: string;
  segmentId?: string;
  timestamp: number;
  endTimestamp: number;
  thumbnailUrl?: string;
  query?: string;
  reason?: string;
  slideSnippet?: string;
  speechSnippet?: string;
  addedAt: string;
}

export interface NotebookDetail extends NotebookSummary {
  items: NotebookMoment[];
}

export interface StudyNote {
  notebookId: string;
  notebookName: string;
  markdown: string;
  engine: string;
  /** False: a model-free outline of the moments, not an AI note (see `warning`). */
  aiGenerated: boolean;
  generatedAt: string;
  itemCount: number;
  warning?: string;
}

/** Key of a saved moment, used to show which notebooks already hold a search hit. */
export function momentKey(videoId: string, segmentId?: string | null, timestamp?: number): string {
  return segmentId ? `${videoId}|${segmentId}` : `${videoId}@${timestamp ?? 0}`;
}
