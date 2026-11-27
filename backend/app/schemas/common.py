from enum import Enum
from pydantic import BaseModel
from typing import Optional

class PreprocessingMode(str, Enum):
    BASIC = "basic"
    DEEP = "deep"

class VideoStatus(str, Enum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"

class JobStage(str, Enum):
    QUEUED = "queued"
    SEGMENTING = "segmenting"
    VISUAL_INDEXING = "visual_indexing"
    TRANSCRIBING = "transcribing"
    OCR = "ocr"
    FIGURE_DETECTION = "figure_detection"  # legacy (figures now run with OCR)
    INDEXING = "indexing"  # legacy
    FINALIZING = "finalizing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"  # searchable, but a stage failed
    FAILED = "failed"


TERMINAL_JOB_STATUSES = {"completed", "completed_with_errors", "failed"}

class FigureType(str, Enum):
    CHART = "chart"
    DIAGRAM = "diagram"
    IMAGE = "image"
    TABLE = "table"
    EQUATION = "equation"
    CODE = "code"

class SearchModality(str, Enum):
    OCR = "ocr"
    ASR = "asr"
    VISUAL = "visual"

class ErrorDetail(BaseModel):
    code: str
    message: str

class ErrorResponse(BaseModel):
    detail: ErrorDetail
