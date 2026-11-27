import axios from 'axios';

export const apiClient = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

export interface BackendCorpusItem {
  corpus_id: string;
  name: string;
  description?: string;
  video_count: number;
  created_at: string;
}

export interface BackendCorpusListResponse {
  total: number;
  items: BackendCorpusItem[];
}

export interface BackendVideoListItem {
  video_id: string;
  title: string;
  duration: number;
  status: 'ready' | 'processing' | 'failed';
  slide_count: number;
  corpus_id?: string;
  created_at: string;
  updated_at: string;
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

export interface BackendVideoDetailResponse {
  video_id: string;
  title: string;
  duration: number;
  status: 'ready' | 'processing' | 'failed';
  resolution: string;
  fps: number;
  corpus_id?: string;
  slide_count: number;
  segments: BackendSegmentSummary[];
  created_at: string;
}

export interface BackendUploadResponse {
  video_id: string;
  title: string;
  job_id: string;
  status: string;
  message: string;
}

export interface BackendJobStatusResponse {
  job_id: string;
  video_id: string;
  status: 'queued' | 'segmenting' | 'transcribing' | 'ocr' | 'figure_detection' | 'indexing' | 'completed' | 'failed';
  progress_percent: number;
  detail_message?: string;
  error?: string;
  started_at: string;
  finished_at?: string;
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
}

export type BackendSearchTarget =
  | { type: 'video'; id: string }
  | { type: 'videos'; ids: string[] }
  | { type: 'corpus'; id: string };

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

  // List all uploaded videos
  async listVideos(): Promise<BackendVideoListResponse> {
    const res = await apiClient.get<BackendVideoListResponse>('/videos', {
      params: { limit: 100 },
    });
    return res.data;
  },

  // Get single video details with segments breakdown
  async getVideoDetails(videoId: string): Promise<BackendVideoDetailResponse> {
    const res = await apiClient.get<BackendVideoDetailResponse>(`/videos/${encodeURIComponent(videoId)}`);
    return res.data;
  },

  // Upload video file (optionally assigned to a corpus folder)
  async uploadVideo(file: File, title?: string, corpusId?: string): Promise<BackendUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    if (title) formData.append('title', title);
    if (corpusId) formData.append('corpus_id', corpusId);

    const res = await apiClient.post<BackendUploadResponse>('/videos/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 300000,
    });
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
    minConfidence: number = 0.4
  ): Promise<BackendSearchResponse> {
    const res = await apiClient.post<BackendSearchResponse>(
      '/search',
      {
        query,
        target,
        max_results: maxResults,
        min_confidence: minConfidence,
        enable_vlm_verification: true,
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
