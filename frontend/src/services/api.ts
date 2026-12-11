import axios from 'axios';

export const apiClient = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

let unauthorizedHandler: (() => void) | null = null;

export function registerUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

const AUTH_EXEMPT_401_PATHS = ['/auth/me', '/auth/login', '/auth/register', '/auth/logout'];

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = (error as { response?: { status?: number }; config?: { url?: string } })?.response?.status;
    const url = (error as { config?: { url?: string } })?.config?.url ?? '';
    if (status === 401 && unauthorizedHandler && !AUTH_EXEMPT_401_PATHS.some((p) => url.includes(p))) {
      unauthorizedHandler();
    }
    return Promise.reject(error);
  }
);

export interface BackendOutlineMoment {
  time: number;
  text: string;
  source: 'slide' | 'speech';
  segment_id: string | null;
  end_time: number | null;
}

export interface BackendOutlineChapter {
  title: string;
  start: number;
  end: number;
  moments: BackendOutlineMoment[];
}

export interface BackendOutlineState {
  status: 'idle' | 'waiting' | 'queued' | 'running' | 'ready' | 'unavailable' | 'failed';
  progress: number;
  message: string;
  sources: ('slide' | 'speech')[];
  chapters: BackendOutlineChapter[];
  version: number;
}

export const lectureOutlineApi = {
  async read(videoId: string, signal: AbortSignal): Promise<BackendOutlineState> {
    const response = await apiClient.get<BackendOutlineState>(`/videos/${encodeURIComponent(videoId)}/outline`, { signal });
    return response.data;
  },

  async start(videoId: string, signal: AbortSignal): Promise<BackendOutlineState> {
    const response = await apiClient.post<BackendOutlineState>(`/videos/${encodeURIComponent(videoId)}/outline`, undefined, { signal });
    return response.data;
  },

  async save(videoId: string, version: number, chapters: Pick<BackendOutlineChapter, 'title' | 'start'>[]): Promise<BackendOutlineState> {
    const response = await apiClient.patch<BackendOutlineState>(`/videos/${encodeURIComponent(videoId)}/outline`, { version, chapters });
    return response.data;
  },
};

export interface BackendCorpusItem {
  corpus_id: string;
  name: string;
  description?: string;
  video_count: number;
  owner_id?: string | null;
  can_edit?: boolean;
  created_at: string;
}

export interface BackendCorpusListResponse {
  total: number;
  items: BackendCorpusItem[];
}

export type BackendModality = 'visual' | 'asr' | 'ocr';

/** Progressive indexing state, on video list items, video details and job status. */
export interface BackendIndexState {
  searchable: boolean;
  indexed_modalities: BackendModality[];
  ocr_slides_indexed: number;
  active_job_id?: string | null;
}

export interface BackendVideoListItem extends BackendIndexState {
  video_id: string;
  title: string;
  duration: number;
  status: 'ready' | 'processing' | 'failed';
  slide_count: number;
  corpus_id?: string;
  owner_id?: string | null;
  can_edit?: boolean;
  created_at: string;
  updated_at: string;
}

export interface BackendMoveVideosResponse {
  corpus_id: string | null;
  moved: number;
  not_found: string[];
}

export interface BackendVideoListResponse {
  total: number;
  items: BackendVideoListItem[];
}

export interface BackendSegmentSummary {
  segment_id: string;
  start_time: number;
  end_time: number;
  keyframe_thumbnail_url: string;
  ocr_text_preview: string;
  has_figures: boolean;
}

export interface BackendVideoDetailResponse extends BackendIndexState {
  video_id: string;
  title: string;
  duration: number;
  status: 'ready' | 'processing' | 'failed';
  resolution: string;
  fps: number;
  corpus_id?: string;
  slide_count: number;
  segments: BackendSegmentSummary[];
  owner_id?: string | null;
  can_edit?: boolean;
  created_at: string;
}

export interface BackendUploadResponse {
  video_id: string;
  title: string;
  job_id: string;
  status: string;
  message: string;
}

export interface BackendReprocessResponse {
  video_id: string;
  job_id: string;
  status: string;
  message: string;
  effort?: EffortLevel | null;
}

export interface BackendReindexResponse {
  video_id: string;
  segments_indexed: number;
  previous_embedding_dim?: number | null;
  embedding_dim: number;
}

export interface BackendJobStage {
  stage: string;
  status: 'pending' | 'running' | 'done' | 'failed' | 'skipped';
  done: number;
  total?: number | null;
  unit?: string | null;
  progress_percent: number;
  message?: string | null;
  error?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
}

export type BackendJobStatus =
  | 'queued'
  | 'segmenting'
  | 'visual_indexing'
  | 'transcribing'
  | 'ocr'
  | 'figure_detection'
  | 'indexing'
  | 'finalizing'
  | 'completed'
  | 'completed_with_errors'
  | 'failed';

export const TERMINAL_JOB_STATUSES: BackendJobStatus[] = ['completed', 'completed_with_errors', 'failed'];

export type EffortLevel = 'low' | 'balanced' | 'high' | 'max';

/** CPU threads an ingestion job may use per engine. */
export interface BackendThreadBudget {
  total: number;
  asr: number;
  ocr: number;
  embed: number;
  video: number;
}

export interface BackendEffortLevelInfo {
  level: EffortLevel;
  label: string;
  description: string;
  cpu_share: number;
  cpu_threads: BackendThreadBudget;
}

export interface BackendHardwareInfo {
  cpu_count: number;
  default_effort: EffortLevel;
  effort_levels: BackendEffortLevelInfo[];
}

export interface BackendPipelineStageInfo {
  stage: 'segmenter' | 'asr' | 'ocr' | 'figures' | 'embedder' | 'verifier' | string;
  label: string;
  engine: string;
  real: boolean;
  detail?: string | null;
}

export interface BackendAIProviderInfo {
  id: 'gemini' | 'claude' | 'hf_local' | 'none';
  label: string;
  available: boolean;
  model?: string | null;
  unavailable_reason?: string | null;
}

export interface BackendSystemInfo {
  ai_providers?: BackendAIProviderInfo[];
  cpu_count: number;
  default_effort: EffortLevel;
  max_upload_bytes: number;
  allowed_extensions: string[];
  pipeline: BackendPipelineStageInfo[];
  storage: {
    videos: number;
    used_bytes: number;
    quota_bytes?: number;
    disk_free_bytes?: number | null;
    disk_total_bytes?: number | null;
  };
}

export interface BackendJobStatusResponse extends BackendIndexState {
  job_id: string;
  video_id: string;
  status: BackendJobStatus;
  progress_percent: number;
  detail_message?: string;
  error?: string;
  started_at: string;
  finished_at?: string;
  stages: BackendJobStage[];
  slide_count: number;
  effort?: EffortLevel | null;
  cpu_threads?: BackendThreadBudget;
}

export interface BackendSearchHit {
  hit_rank: number;
  video_id: string;
  video_title: string;
  segment_id: string;
  timestamp: number;
  end_timestamp: number;
  confidence: number;
  reason: string;
  matched_modalities: ('ocr' | 'asr' | 'visual')[];
  keyframe_thumbnail_url: string;
  slide_snippet?: string;
  speech_snippet?: string;
  partial_index?: boolean;
  indexed_modalities?: BackendModality[];
}

export interface BackendQuerySchema {
  raw_prompt: string;
  topic?: string;
  on_screen_text?: string;
  figure_type?: string;
  visual_attrs?: {
    shapes: string[];
    colors: string[];
  };
  temporal?: string;
}

export interface BackendSearchResponse {
  query: string;
  parsed_schema: BackendQuerySchema;
  results_count: number;
  hits: BackendSearchHit[];
  warnings?: string[];
}

export type BackendSearchTarget =
  | { type: 'video'; id: string }
  | { type: 'videos'; ids: string[] }
  | { type: 'corpus'; id: string };

export interface BackendStudyNoteInfo {
  engine: string;
  ai_generated: boolean;
  generated_at: string;
  item_count: number;
}

export interface BackendNotebook {
  notebook_id: string;
  name: string;
  description?: string | null;
  item_count: number;
  created_at: string;
  updated_at: string;
  study_note?: BackendStudyNoteInfo | null;
}

export interface BackendNotebookListResponse {
  total: number;
  items: BackendNotebook[];
}

export interface BackendNotebookItem {
  item_id: string;
  notebook_id: string;
  video_id: string;
  video_title: string;
  segment_id?: string | null;
  timestamp: number;
  end_timestamp: number;
  keyframe_thumbnail_url?: string | null;
  query?: string | null;
  reason?: string | null;
  slide_snippet?: string | null;
  speech_snippet?: string | null;
  added_at: string;
}

export interface BackendNotebookDetail extends BackendNotebook {
  items: BackendNotebookItem[];
}

export interface BackendNotebookItemCreate {
  video_id: string;
  segment_id?: string;
  timestamp: number;
  end_timestamp: number;
  query?: string;
  reason?: string;
  slide_snippet?: string;
  speech_snippet?: string;
}

export interface BackendStudyNote {
  notebook_id: string;
  notebook_name: string;
  markdown: string;
  engine: string;
  /** False: a model-free outline (no Gemini key, or every model failed); `warning` says why. */
  ai_generated: boolean;
  generated_at: string;
  item_count: number;
  warning?: string | null;
}

/** Notebooks of saved video moments and their AI study notes. */
export const notebookApi = {
  async list(): Promise<BackendNotebookListResponse> {
    const res = await apiClient.get<BackendNotebookListResponse>('/notebooks');
    return res.data;
  },

  async create(name: string, description?: string): Promise<BackendNotebook> {
    const res = await apiClient.post<BackendNotebook>('/notebooks', { name, description });
    return res.data;
  },

  async get(notebookId: string): Promise<BackendNotebookDetail> {
    const res = await apiClient.get<BackendNotebookDetail>(`/notebooks/${encodeURIComponent(notebookId)}`);
    return res.data;
  },

  async update(notebookId: string, patch: { name?: string; description?: string | null }): Promise<BackendNotebook> {
    const res = await apiClient.patch<BackendNotebook>(`/notebooks/${encodeURIComponent(notebookId)}`, patch);
    return res.data;
  },

  async remove(notebookId: string): Promise<void> {
    await apiClient.delete(`/notebooks/${encodeURIComponent(notebookId)}`);
  },

  async addItem(notebookId: string, item: BackendNotebookItemCreate): Promise<BackendNotebookItem> {
    const res = await apiClient.post<BackendNotebookItem>(
      `/notebooks/${encodeURIComponent(notebookId)}/items`,
      item
    );
    return res.data;
  },

  async removeItem(notebookId: string, itemId: string): Promise<void> {
    await apiClient.delete(
      `/notebooks/${encodeURIComponent(notebookId)}/items/${encodeURIComponent(itemId)}`
    );
  },

  // One AI request per call (the server refuses a second one for the same notebook while it runs).
  async createStudyNote(
    notebookId: string,
    aiProvider?: 'gemini' | 'claude' | 'hf_local' | 'none'
  ): Promise<BackendStudyNote> {
    const res = await apiClient.post<BackendStudyNote>(
      `/notebooks/${encodeURIComponent(notebookId)}/study-note`,
      undefined,
      // Long Markdown answers, possibly after climbing the model ladder.
      { timeout: 180000, params: { ai_provider: aiProvider } }
    );
    return res.data;
  },

  async getStudyNote(notebookId: string): Promise<BackendStudyNote> {
    const res = await apiClient.get<BackendStudyNote>(`/notebooks/${encodeURIComponent(notebookId)}/study-note`);
    return res.data;
  },
};

export interface BackendAuthConfig {
  allow_registration: boolean;
  allow_user_uploads: boolean;
}

export interface BackendUser {
  user_id: string;
  username: string;
  display_name: string;
  initials: string;
  role: 'user' | 'admin';
  is_active: boolean;
  created_at: string;
  last_login_at?: string | null;
}

export interface BackendAdminUser extends BackendUser {
  video_count: number;
}

export interface BackendAdminUserListResponse {
  total: number;
  items: BackendAdminUser[];
}

export const authApi = {
  async getConfig(): Promise<BackendAuthConfig> {
    const res = await apiClient.get<BackendAuthConfig>('/auth/config');
    return res.data;
  },

  async me(): Promise<BackendUser> {
    const res = await apiClient.get<BackendUser>('/auth/me');
    return res.data;
  },

  async login(
    identifier: string,
    password: string,
    rememberSession: boolean
  ): Promise<BackendUser> {
    const res = await apiClient.post<BackendUser>('/auth/login', {
      identifier,
      password,
      remember_session: rememberSession,
    });
    return res.data;
  },

  async register(
    username: string,
    password: string,
    displayName: string | undefined,
    rememberSession: boolean
  ): Promise<BackendUser> {
    const res = await apiClient.post<BackendUser>('/auth/register', {
      username,
      password,
      display_name: displayName || undefined,
      remember_session: rememberSession,
    });
    return res.data;
  },

  async logout(): Promise<void> {
    await apiClient.post('/auth/logout');
  },

  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await apiClient.post('/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    });
  },

  async deleteAccount(password: string): Promise<void> {
    await apiClient.delete('/auth/me', {
      data: { password },
    });
  },
};

export const usersApi = {
  async list(): Promise<BackendAdminUserListResponse> {
    const res = await apiClient.get<BackendAdminUserListResponse>('/users');
    return res.data;
  },

  async create(payload: {
    username: string;
    password: string;
    display_name?: string;
    role: 'user' | 'admin';
  }): Promise<BackendAdminUser> {
    const res = await apiClient.post<BackendAdminUser>('/users', payload);
    return res.data;
  },

  async update(
    userId: string,
    patch: {
      display_name?: string;
      role?: 'user' | 'admin';
      is_active?: boolean;
      new_password?: string;
    }
  ): Promise<BackendAdminUser> {
    const res = await apiClient.patch<BackendAdminUser>(`/users/${encodeURIComponent(userId)}`, patch);
    return res.data;
  },

  async remove(userId: string): Promise<void> {
    await apiClient.delete(`/users/${encodeURIComponent(userId)}`);
  },
};

export const videoApi = {
  // List all corpora / folders
  async listCorpora(): Promise<BackendCorpusListResponse> {
    const res = await apiClient.get<BackendCorpusListResponse>('/corpora');
    return res.data;
  },

  // Create a new corpus folder
  async createCorpus(name: string, description?: string): Promise<BackendCorpusItem> {
    const res = await apiClient.post<BackendCorpusItem>('/corpora', {
      name,
      description,
    });
    return res.data;
  },

  // Rename a corpus folder and/or change its description
  async updateCorpus(
    corpusId: string,
    patch: { name?: string; description?: string | null }
  ): Promise<BackendCorpusItem> {
    const res = await apiClient.patch<BackendCorpusItem>(`/corpora/${encodeURIComponent(corpusId)}`, patch);
    return res.data;
  },

  // Delete a corpus folder (its videos become uncategorized)
  async deleteCorpus(corpusId: string): Promise<void> {
    await apiClient.delete(`/corpora/${encodeURIComponent(corpusId)}`);
  },

  // Move every video of a corpus into another one, then delete the source corpus
  async mergeCorpus(sourceCorpusId: string, targetCorpusId: string): Promise<BackendCorpusItem> {
    const res = await apiClient.post<BackendCorpusItem>(
      `/corpora/${encodeURIComponent(sourceCorpusId)}/merge`,
      { target_corpus_id: targetCorpusId }
    );
    return res.data;
  },

  // Rename a video and/or move it to a corpus (corpusId null = uncategorized)
  async updateVideo(
    videoId: string,
    patch: { title?: string; corpus_id?: string | null }
  ): Promise<BackendVideoListItem> {
    const res = await apiClient.patch<BackendVideoListItem>(`/videos/${encodeURIComponent(videoId)}`, patch);
    return res.data;
  },

  // Move several videos to one corpus (null = uncategorized)
  async moveVideos(videoIds: string[], corpusId: string | null): Promise<BackendMoveVideosResponse> {
    const res = await apiClient.post<BackendMoveVideosResponse>('/videos/move', {
      video_ids: videoIds,
      corpus_id: corpusId,
    });
    return res.data;
  },

  // List all uploaded videos (the server returns at most 100 per page, so read every page)
  async listVideos(): Promise<BackendVideoListResponse> {
    const PAGE = 100;
    const items: BackendVideoListItem[] = [];
    let total = 0;
    do {
      const res = await apiClient.get<BackendVideoListResponse>('/videos', {
        params: { limit: PAGE, offset: items.length },
      });
      total = res.data.total;
      items.push(...res.data.items);
      if (res.data.items.length === 0) break; // list shrank while paging
    } while (items.length < total);
    return { total, items };
  },

  // Get single video details with segments breakdown
  async getVideoDetails(videoId: string): Promise<BackendVideoDetailResponse> {
    const res = await apiClient.get<BackendVideoDetailResponse>(`/videos/${encodeURIComponent(videoId)}`);
    return res.data;
  },

  // Engines behind each pipeline stage, upload limits and storage used on the server
  async getSystemInfo(): Promise<BackendSystemInfo> {
    const res = await apiClient.get<BackendSystemInfo>('/system/info');
    return res.data;
  },

  // Hardware effort levels the user can choose, with this server's thread counts
  async getHardware(): Promise<BackendHardwareInfo> {
    const res = await apiClient.get<BackendHardwareInfo>('/system/hardware');
    return res.data;
  },

  // Upload video file (optionally assigned to a corpus folder, at a hardware effort level)
  async uploadVideo(
    file: File,
    title?: string,
    corpusId?: string,
    effort?: EffortLevel
  ): Promise<BackendUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    if (title) formData.append('title', title);
    if (corpusId) formData.append('corpus_id', corpusId);
    if (effort) formData.append('effort', effort);

    const res = await apiClient.post<BackendUploadResponse>('/videos/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      // Lecture files are hundreds of MB: no time limit on the upload itself
      // (the shared 30 s client timeout would abort it).
      timeout: 0,
    });
    return res.data;
  },

  // Re-run the whole ingestion pipeline on a stored video (409 while a job is running)
  async reprocessVideo(videoId: string, effort?: EffortLevel): Promise<BackendReprocessResponse> {
    const res = await apiClient.post<BackendReprocessResponse>(
      `/videos/${encodeURIComponent(videoId)}/reprocess`,
      effort ? { effort } : {}
    );
    return res.data;
  },

  // Re-embed a video's stored segments and rebuild its search index (no OCR/ASR re-run)
  async reindexVideo(videoId: string): Promise<BackendReindexResponse> {
    const res = await apiClient.post<BackendReindexResponse>(
      `/videos/${encodeURIComponent(videoId)}/reindex`,
      undefined,
      { timeout: 300000 }
    );
    return res.data;
  },

  // Delete a video
  async deleteVideo(videoId: string): Promise<void> {
    await apiClient.delete(`/videos/${encodeURIComponent(videoId)}`);
  },

  // Poll background job status
  async getJobStatus(jobId: string): Promise<BackendJobStatusResponse> {
    const res = await apiClient.get<BackendJobStatusResponse>(`/jobs/${encodeURIComponent(jobId)}`);
    return res.data;
  },

  // Execute natural language multimodal search across a video, multiple videos, or a corpus
  async search(
    query: string,
    target: BackendSearchTarget,
    maxResults: number = 5,
    minConfidence: number = 0.4,
    enableVerification: boolean = true,
    aiProvider?: 'gemini' | 'claude' | 'hf_local' | 'none'
  ): Promise<BackendSearchResponse> {
    const res = await apiClient.post<BackendSearchResponse>(
      '/search',
      {
        query,
        target,
        max_results: maxResults,
        min_confidence: minConfidence,
        enable_vlm_verification: enableVerification,
        ai_provider: aiProvider,
      },
      {
        // AI verification may climb the Gemini model ladder (busy/out-of-quota models): allow up to 90s.
        timeout: 90000,
      }
    );
    return res.data;
  },

  // Helper to get video streaming URL (Touchpoint D)
  getVideoStreamUrl(videoId: string): string {
    return `/api/v1/media/videos/${encodeURIComponent(videoId)}`;
  },

  // Helper to get keyframe thumbnail URL
  getKeyframeUrl(videoId: string, segmentId: string): string {
    return `/api/v1/media/keyframes/${encodeURIComponent(videoId)}/${encodeURIComponent(segmentId)}.jpg`;
  },
};

/**
 * Follow a job's live progress. Uses the Server-Sent Events stream
 * (GET /jobs/{id}/events) and falls back to polling GET /jobs/{id} every 2 s when
 * EventSource is unavailable or the stream breaks. Calls onUpdate for every change;
 * stops by itself once the job completes or fails, or when the job is deleted (onGone).
 * Returns a function that stops watching.
 */
// Browsers open at most 6 HTTP/1.1 connections per site, and every live event stream keeps
// one busy for the whole job. Past this many streams, further jobs are polled instead, so
// search, listing and thumbnails still get connections while many lectures are indexing.
const MAX_LIVE_JOB_STREAMS = 3;
let liveJobStreams = 0;

export function watchJob(
  jobId: string,
  onUpdate: (status: BackendJobStatusResponse) => void,
  onGone?: () => void
): () => void {
  let stopped = false;
  let source: EventSource | null = null;
  let pollTimer: number | undefined;

  const closeStream = () => {
    if (!source) return;
    source.close();
    source = null;
    liveJobStreams -= 1;
  };

  const stop = () => {
    stopped = true;
    closeStream();
    if (pollTimer !== undefined) window.clearTimeout(pollTimer);
  };

  const handle = (status: BackendJobStatusResponse) => {
    if (stopped) return;
    onUpdate(status);
    if (TERMINAL_JOB_STATUSES.includes(status.status)) stop();
  };

  const poll = async () => {
    if (stopped) return;
    try {
      handle(await videoApi.getJobStatus(jobId));
    } catch (err) {
      const httpStatus = (err as { response?: { status?: number } })?.response?.status;
      if (httpStatus === 404) {
        stop();
        onGone?.();
        return;
      }
    }
    if (!stopped) pollTimer = window.setTimeout(poll, 2000);
  };

  if (typeof EventSource === 'undefined' || liveJobStreams >= MAX_LIVE_JOB_STREAMS) {
    poll();
    return stop;
  }

  source = new EventSource(`/api/v1/jobs/${encodeURIComponent(jobId)}/events`);
  liveJobStreams += 1;
  source.addEventListener('progress', (e) => {
    try {
      handle(JSON.parse((e as MessageEvent).data) as BackendJobStatusResponse);
    } catch (err) {
      console.warn('Malformed job progress event:', err);
    }
  });
  source.addEventListener('gone', () => {
    stop();
    onGone?.();
  });
  source.onerror = () => {
    // Stream broke (proxy, network, server restart): fall back to polling.
    if (stopped) return;
    closeStream();
    poll();
  };
  return stop;
}
