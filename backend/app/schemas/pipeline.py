from __future__ import annotations

from enum import Enum
from typing import List, Optional, Tuple, Dict, Any
from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class FigureType(str, Enum):
    """Visual figure classification."""
    CHART = "chart"
    DIAGRAM = "diagram"
    IMAGE = "image"
    TABLE = "table"
    EQUATION = "equation"
    CODE = "code"
    OTHER = "other"


class SearchModality(str, Enum):
    """Modalities contributing to candidate matches."""
    OCR = "ocr"
    ASR = "asr"
    VISUAL = "visual"


# ---------------------------------------------------------------------------
# Part 1: Offline Video Processing Pipeline (Ingestion Schemas)
# ---------------------------------------------------------------------------

class SegmentRecord(BaseModel):
    """Output contract for Module 1: Visual Slide Segmenter & Keyframe Extractor."""
    index: int = Field(..., ge=1, description="1-based sequential slide index")
    start_time: float = Field(..., ge=0.0, description="Beginning timestamp in seconds (>= 0.0)")
    end_time: float = Field(..., ge=0.0, description="Ending timestamp in seconds (> start_time)")
    keyframe_path: str = Field(..., description="Relative or absolute path to the extracted keyframe image")
    keyframe_hash: str = Field(..., description="Perceptual hash string for slide deduplication")

    @field_validator("end_time")
    @classmethod
    def validate_duration(cls, v: float, info) -> float:
        start = info.data.get("start_time")
        if start is not None and v < start:
            raise ValueError(f"end_time ({v}) must be greater than or equal to start_time ({start})")
        return v


class TimedWordRecord(BaseModel):
    """Word-level alignment schema for Module 2: ASR Speech Engine."""
    word: str = Field(..., description="Transcribed spoken token")
    start: float = Field(..., ge=0.0, description="Word start timestamp in seconds")
    end: float = Field(..., ge=0.0, description="Word end timestamp in seconds")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Confidence score [0.0, 1.0]")

    @field_validator("end")
    @classmethod
    def validate_word_end(cls, v: float, info) -> float:
        start = info.data.get("start")
        if start is not None and v < start:
            raise ValueError(f"end ({v}) must be >= start ({start})")
        return v


class ASRResultRecord(BaseModel):
    """Output contract for Module 2: Automated Speech Recognition (ASR) Engine."""
    full_transcript: str = Field("", description="Complete continuous transcript")
    words: List[TimedWordRecord] = Field(default_factory=list, description="Word-level alignments")


class OCRBlockRecord(BaseModel):
    """Localized text region for Module 3: OCR & Mathematical Formula Engine."""
    text: str = Field(..., description="Recognized text or formula")
    bbox: List[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Normalized coordinates [x1, y1, x2, y2] in [0.0, 1.0]"
    )
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Recognition confidence [0.0, 1.0]")
    is_formula: bool = Field(False, description="Whether this block represents a mathematical formula")
    latex: Optional[str] = Field(None, description="Decoded LaTeX representation if is_formula is True")

    @field_validator("bbox")
    @classmethod
    def validate_normalized_bbox(cls, v: List[float]) -> List[float]:
        for coord in v:
            if not (0.0 <= coord <= 1.0):
                raise ValueError(f"Coordinate {coord} out of normalized range [0.0, 1.0]")
        x1, y1, x2, y2 = v
        if x2 < x1 or y2 < y1:
            raise ValueError(f"Invalid bounding box ordering: [x1={x1}, y1={y1}, x2={x2}, y2={y2}]")
        return v


class OCRResultRecord(BaseModel):
    """Output contract for Module 3: Optical Character Recognition (OCR) Engine."""
    full_text: str = Field("", description="Concatenated slide text content")
    blocks: List[OCRBlockRecord] = Field(default_factory=list, description="Extracted localized text regions")


class FigureRecord(BaseModel):
    """Output contract for Module 4: Visual Figure & Chart Detector / De-Renderer."""
    type: FigureType = Field(FigureType.DIAGRAM, description="Categorical classification")
    bbox: List[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Normalized coordinates [x1, y1, x2, y2] in [0.0, 1.0]"
    )
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Detection confidence [0.0, 1.0]")
    dominant_colors: List[str] = Field(default_factory=list, description="Hex color strings (e.g. ['#1A2B3C'])")
    table_data: Optional[str] = Field(None, description="Markdown/CSV de-rendered table data if chart/table")
    subtype: Optional[str] = Field(None, description="Finer figure type, e.g. bar_chart, line_plot, flowchart (chart_processor)")
    title: Optional[str] = Field(None, description="Figure title read by a vision-language model (chart_processor)")
    description: Optional[str] = Field(
        None, description="Searchable text of the figure: axes, series, colours, summary (chart_processor)"
    )

    @field_validator("bbox")
    @classmethod
    def validate_normalized_bbox(cls, v: List[float]) -> List[float]:
        for coord in v:
            if not (0.0 <= coord <= 1.0):
                raise ValueError(f"Coordinate {coord} out of normalized range [0.0, 1.0]")
        x1, y1, x2, y2 = v
        if x2 < x1 or y2 < y1:
            raise ValueError(f"Invalid bounding box ordering: [x1={x1}, y1={y1}, x2={x2}, y2={y2}]")
        return v


class DenseEmbeddingRecord(BaseModel):
    """Output contract for Module 5: Dense Embedding Generator."""
    embedding: List[float] = Field(..., description="L2-normalized dense vector float array")
    dimension: int = Field(..., description="Vector dimensionality (e.g., 768 for SigLIP 2 or 384 for MiniLM)")
    target: str = Field(..., description="Embedding target: 'multimodal', 'text', or 'visual'")

    @field_validator("dimension")
    @classmethod
    def validate_dimension(cls, v: int, info) -> int:
        emb = info.data.get("embedding")
        if emb is not None and len(emb) != v:
            raise ValueError(f"Embedding length ({len(emb)}) does not match declared dimension ({v})")
        return v


# ---------------------------------------------------------------------------
# Part 2: Online Query Processing Pipeline (Retrieval Schemas)
# ---------------------------------------------------------------------------

from app.schemas.search import QuerySchema


class ScoredCandidate(BaseModel):
    """Candidate match item for Lexical and Vector retrieval modules."""
    segment_id: str = Field(..., description="Matched lecture segment identifier")
    score: float = Field(..., description="Relevance score (BM25 score >= 0.0 or cosine sim [-1.0, 1.0])")


class CandidateRecord(BaseModel):
    """Output contract for Module 9: Multimodal Score Fusion & Candidate Ranker."""
    segment_id: str = Field(..., description="Matched lecture segment identifier")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Fused composite match confidence score")
    matched_modalities: List[SearchModality] = Field(
        default_factory=list,
        description="Modalities contributing to this candidate match"
    )


class VLMVerificationRecord(BaseModel):
    """Output contract for Module 10: Vision-Language Model (VLM) Visual Verifier."""
    is_verified: bool = Field(..., description="Boolean verification confirmation")
    adjusted_confidence: float = Field(..., ge=0.0, le=1.0, description="Refined confidence score [0.0, 1.0]")
    reason: str = Field(..., max_length=500, description="Natural-language justification (< 500 chars)")


# ---------------------------------------------------------------------------
# Re-exports / Schema Aliases
# ---------------------------------------------------------------------------
__all__ = [
    "FigureType",
    "SearchModality",
    "SegmentRecord",
    "TimedWordRecord",
    "ASRResultRecord",
    "OCRBlockRecord",
    "OCRResultRecord",
    "FigureRecord",
    "DenseEmbeddingRecord",
    "QuerySchema",
    "ScoredCandidate",
    "CandidateRecord",
    "VLMVerificationRecord",
]
