from __future__ import annotations
from datetime import datetime, timezone
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from app.schemas.common import FigureType, VideoStatus

# ---------------------------------------------------------------------------
# Stream & Technical Metadata
# ---------------------------------------------------------------------------

class VideoStreamMetadata(BaseModel):
    duration: float = Field(0.0, description="Duration in seconds")
    fps: float = Field(30.0, description="Frames per second")
    width: int = Field(1920, description="Width in pixels")
    height: int = Field(1080, description="Height in pixels")
    resolution: str = Field("1920x1080", description="Formatted resolution WIDTHxHEIGHT")
    frame_count: int = Field(0, description="Total video frame count")
    file_size_bytes: int = Field(0, description="Raw video file size in bytes")

# ---------------------------------------------------------------------------
# Detailed Segment Breakdown Schemas
# ---------------------------------------------------------------------------

class OCRBlockDetail(BaseModel):
    text: str
    bbox: List[float] = Field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])
    confidence: float = 1.0
    is_formula: bool = False
    latex: Optional[str] = None

class FigureDetail(BaseModel):
    type: FigureType = FigureType.DIAGRAM
    bbox: List[float] = Field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])
    dominant_colors: List[str] = Field(default_factory=list)
    confidence: float = 1.0
    # Filled by chart_processor; title and description are indexed for search, so an
    # export/import round trip must keep them.
    subtype: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    table_data: Optional[str] = None

class TimedWordDetail(BaseModel):
    word: str
    start: float
    end: float
    confidence: float = 1.0
    aligned: bool = True

class SegmentMetadataDetail(BaseModel):
    segment_id: str
    index: int
    start_time: float
    end_time: float
    keyframe_thumbnail_url: str
    keyframe_hash: Optional[str] = None
    ocr_text: str = ""
    ocr_blocks: List[OCRBlockDetail] = Field(default_factory=list)
    figures: List[FigureDetail] = Field(default_factory=list)
    asr_transcript: str = ""
    asr_words: List[TimedWordDetail] = Field(default_factory=list)
    has_figures: bool = False

# ---------------------------------------------------------------------------
# Detailed Video Metadata Response
# ---------------------------------------------------------------------------

class ModelsUsedSchema(BaseModel):
    segmenter: str = ""
    ocr: str = ""
    asr: str = ""

class VideoMetadataDetail(BaseModel):
    video_id: str
    title: str
    duration: float
    fps: float
    resolution: str
    frame_count: int = 0
    file_size_bytes: int = 0
    status: VideoStatus
    corpus_id: Optional[str] = None
    slide_count: int
    created_at: datetime
    updated_at: datetime
    segments: List[SegmentMetadataDetail] = Field(default_factory=list)

# ---------------------------------------------------------------------------
# Canonical metadata.json Contract (for pipeline import/export)
# ---------------------------------------------------------------------------

class CanonicalSegmentSchema(BaseModel):
    segment_id: str
    index: int
    start: float
    end: float
    keyframe: str = ""
    keyframe_hash: str = ""
    # Full slide text as stored at ingestion. Optional so older exports still import;
    # when missing, it is rebuilt from the non-formula OCR blocks.
    ocr_text: Optional[str] = None
    ocr: List[OCRBlockDetail] = Field(default_factory=list)
    figures: List[FigureDetail] = Field(default_factory=list)
    asr_transcript: str = ""
    asr_words: List[TimedWordDetail] = Field(default_factory=list)

class CanonicalVideoMetadata(BaseModel):
    schema_version: str = "1.0.0"
    video_id: str
    title: str = ""
    duration: float = 0.0
    video_path: str = ""
    fps: float = 30.0
    resolution: Optional[Dict[str, int]] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    models_used: ModelsUsedSchema = Field(default_factory=ModelsUsedSchema)
    segments: List[CanonicalSegmentSchema] = Field(default_factory=list)

class MetadataImportResponse(BaseModel):
    status: str = "success"
    video_id: str
    slide_count: int
    duration: float
    warning: Optional[str] = "Importing metadata bypasses normal ingestion pipeline and should not be used in normal circumstances."
    message: str = "Canonical metadata imported successfully."
