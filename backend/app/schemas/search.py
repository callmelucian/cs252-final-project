from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from app.schemas.common import FigureType, SearchModality

class SearchTarget(BaseModel):
    type: Literal["video", "corpus"]
    id: str

class SearchRequest(BaseModel):
    query: str
    target: SearchTarget
    max_results: int = Field(default=5, ge=1, le=20)
    min_confidence: float = Field(default=0.40, ge=0.0, le=1.0)
    enable_vlm_verification: bool = True

class VisualAttrs(BaseModel):
    shapes: List[str] = []
    colors: List[str] = []

class QuerySchema(BaseModel):
    raw_prompt: str
    topic: Optional[str] = None
    on_screen_text: Optional[str] = None
    figure_type: Optional[FigureType] = None
    visual_attrs: Optional[VisualAttrs] = None
    temporal: Optional[str] = None

class SearchHit(BaseModel):
    hit_rank: int
    video_id: str
    video_title: str
    segment_id: str
    timestamp: float
    end_timestamp: float
    confidence: float
    reason: str
    matched_modalities: List[SearchModality]
    keyframe_thumbnail_url: str
    slide_snippet: Optional[str] = None
    speech_snippet: Optional[str] = None
    # The video is still being indexed: this hit came from a partial index.
    partial_index: bool = False
    indexed_modalities: List[str] = []

class SearchResponse(BaseModel):
    query: str
    parsed_schema: QuerySchema
    results_count: int
    hits: List[SearchHit]
    # e.g. "'Lecture 3' is still being indexed (...); results may be incomplete."
    warnings: List[str] = []
