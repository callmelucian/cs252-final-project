from pydantic import BaseModel, Field, model_validator
from typing import List, Optional, Literal
from app.schemas.common import FigureType, SearchModality

class SearchTarget(BaseModel):
    """What to search.

    * ``{"type": "video", "id": "<video_id>"}``: one video.
    * ``{"type": "videos", "ids": ["<video_id>", ...]}``: several videos (e.g. every video
      checked in the UI); results from all of them are ranked together.
    * ``{"type": "corpus", "id": "<corpus_id>"}``: every video in a corpus.
    """

    type: Literal["video", "videos", "corpus"]
    id: Optional[str] = None
    ids: Optional[List[str]] = None

    @model_validator(mode="after")
    def _check_ids(self) -> "SearchTarget":
        if self.type == "videos":
            if not self.ids:
                raise ValueError("target.ids must list at least one video id when target.type is 'videos'.")
        elif not self.id:
            raise ValueError(f"target.id is required when target.type is '{self.type}'.")
        return self

    def describe(self) -> str:
        """Short text for logs."""
        if self.type == "videos":
            return f"videos={self.ids}"
        return f"{self.type}='{self.id}'"

class SearchRequest(BaseModel):
    query: str
    target: SearchTarget
    max_results: int = Field(default=5, ge=1, le=20)
    min_confidence: float = Field(default=0.40, ge=0.0, le=1.0)
    enable_vlm_verification: bool = True
    # AI model that verifies results; omitted = the server's configured verifier.
    ai_provider: Optional[Literal["gemini", "claude", "hf_local", "none"]] = None

class QuerySchema(BaseModel):
    """Parsed query. Every field is applied by retrieval:

    * ``topic``: the prompt minus parsed constraints; used for dense retrieval and the
      ranker's content-word relevance gate / modality attribution.
    * ``on_screen_text``: quoted text; OCR phrase matches are boosted.
    * ``figure_type``: segments containing that figure type are boosted.
    * ``temporal``: "first half" / "second half"; only segments whose midpoint lies in
      that half of their video are kept.
    """
    raw_prompt: str
    topic: Optional[str] = None
    on_screen_text: Optional[str] = None
    figure_type: Optional[FigureType] = None
    temporal: Optional[Literal["first half", "second half"]] = None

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
