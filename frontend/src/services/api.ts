import axios from 'axios';
import type { JobStage } from '../types';

export const apiClient = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

export interface BackendVideoJobSummary {
  job_id: string;
  status: JobStage;
  progress_percent: number;
  detail_message?: string | null;
  error?: string | null;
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
  /** Most recent ingestion job; used to resume progress polling after a reload. */
  latest_job?: BackendVideoJobSummary | null;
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
  status: JobStage;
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
  /** Position constraint applied by the backend (segments in that half of the video). */
  temporal?: 'first half' | 'second half' | null;
}

export interface BackendSearchResponse {
  query: string;
  parsed_schema: BackendQuerySchema;
  results_count: number;
  hits: BackendSearchHit[];
}

export const videoApi = {
  // List all uploaded videos: the endpoint is paginated (max 100 per page), so fetch
  // every page instead of silently showing only the first one.
  async listVideos(): Promise<BackendVideoListResponse> {
    const pageSize = 100;
    const items: BackendVideoListItem[] = [];
    let total = 0;
    for (let offset = 0; ; offset += pageSize) {
      const res = await apiClient.get<BackendVideoListResponse>('/videos', {
        params: { limit: pageSize, offset },
      });
      total = res.data.total;
      items.push(...res.data.items);
      if (res.data.items.length < pageSize || items.length >= total) break;
    }
    return { total, items };
  },

  // Get single video details with segments breakdown
  async getVideoDetails(videoId: string): Promise<BackendVideoDetailResponse> {
    const res = await apiClient.get<BackendVideoDetailResponse>(`/videos/${encodeURIComponent(videoId)}`);
    return res.data;
  },

  // Upload video file
  async uploadVideo(file: File, title?: string): Promise<BackendUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    if (title) formData.append('title', title);

    const res = await apiClient.post<BackendUploadResponse>('/videos/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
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

  // Execute natural language multimodal search over one or more videos.
  // Several ids are sent as target.type "videos" (results from all of them are ranked together).
  async search(
    query: string,
    videoIds: string[],
    maxResults: number = 5,
    minConfidence: number = 0.4
  ): Promise<BackendSearchResponse> {
    const target =
      videoIds.length === 1
        ? { type: 'video' as const, id: videoIds[0] }
        : { type: 'videos' as const, ids: videoIds };
    const res = await apiClient.post<BackendSearchResponse>('/search', {
      query,
      target,
      max_results: maxResults,
      min_confidence: minConfidence,
      enable_vlm_verification: true,
    }, {
      // AI verification may climb the Gemini model ladder (busy/out-of-quota models): allow up to 90s.
      timeout: 90000,
    });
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
