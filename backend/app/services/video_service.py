from datetime import datetime, timezone
from typing import Optional
from fastapi import HTTPException
from app.schemas.video import (
    VideoUploadResponse,
    VideoListResponse,
    VideoListItem,
    VideoDetailResponse,
    SegmentSummary,
)
from app.schemas.common import PreprocessingMode, VideoStatus

class VideoService:
    @staticmethod
    def upload_video(
        filename: str,
        title: Optional[str] = None,
        mode: PreprocessingMode = PreprocessingMode.BASIC,
        corpus_id: Optional[str] = None,
    ) -> VideoUploadResponse:
        video_id = "vid_9f8a2c1b"
        job_id = "job_e7d23a10"
        display_title = title if title else filename
        return VideoUploadResponse(
            video_id=video_id,
            title=display_title,
            job_id=job_id,
            mode=mode,
            status="queued",
            message="Video uploaded successfully. Offline preprocessing initiated.",
        )

    @staticmethod
    def list_videos(
        corpus_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> VideoListResponse:
        sample_items = [
            VideoListItem(
                video_id="vid_9f8a2c1b",
                title="Stanford CS231n - Lecture 9 CNN Architectures",
                duration=4820.5,
                status=VideoStatus.READY,
                slide_count=52,
                corpus_id=corpus_id or "corp_ml_course_2026",
                created_at=datetime(2026, 10, 31, 14, 0, 0, tzinfo=timezone.utc),
                updated_at=datetime(2026, 10, 31, 14, 8, 12, tzinfo=timezone.utc),
            ),
            VideoListItem(
                video_id="vid_a1b2c3d4",
                title="MIT 6.S191 - Introduction to Deep Learning",
                duration=3200.0,
                status=VideoStatus.PROCESSING,
                slide_count=35,
                corpus_id=corpus_id or "corp_ml_course_2026",
                created_at=datetime(2026, 11, 1, 9, 30, 0, tzinfo=timezone.utc),
                updated_at=datetime(2026, 11, 1, 9, 32, 0, tzinfo=timezone.utc),
            ),
        ]
        if status:
            sample_items = [item for item in sample_items if item.status.value == status]
        return VideoListResponse(
            total=len(sample_items),
            items=sample_items[offset : offset + limit],
        )

    @staticmethod
    def get_video(video_id: str) -> VideoDetailResponse:
        if video_id != "vid_9f8a2c1b":
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )
        return VideoDetailResponse(
            video_id="vid_9f8a2c1b",
            title="Stanford CS231n - Lecture 9 CNN Architectures",
            duration=4820.5,
            status=VideoStatus.READY,
            resolution="1920x1080",
            fps=30.0,
            corpus_id="corp_ml_course_2026",
            slide_count=52,
            segments=[
                SegmentSummary(
                    segment_id="seg_001",
                    start_time=0.0,
                    end_time=45.2,
                    keyframe_thumbnail_url="/api/v1/media/keyframes/vid_9f8a2c1b/seg_001.jpg",
                    ocr_text_preview="CS231n: Convolutional Neural Networks for Visual Recognition...",
                    has_figures=False,
                ),
                SegmentSummary(
                    segment_id="seg_002",
                    start_time=45.2,
                    end_time=128.0,
                    keyframe_thumbnail_url="/api/v1/media/keyframes/vid_9f8a2c1b/seg_002.jpg",
                    ocr_text_preview="Agenda: AlexNet, VGG, GoogLeNet, ResNet...",
                    has_figures=True,
                ),
                SegmentSummary(
                    segment_id="seg_012",
                    start_time=774.0,
                    end_time=820.0,
                    keyframe_thumbnail_url="/api/v1/media/keyframes/vid_9f8a2c1b/seg_012.jpg",
                    ocr_text_preview="ILSVRC 2014 Winners: VGG (19 layers) Top-5 error...",
                    has_figures=True,
                ),
            ],
            created_at=datetime(2026, 10, 31, 14, 0, 0, tzinfo=timezone.utc),
        )

    @staticmethod
    def delete_video(video_id: str) -> None:
        if video_id != "vid_9f8a2c1b":
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )
        return None
