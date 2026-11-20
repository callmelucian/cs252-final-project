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
    TRANSCRIBING = "transcribing"
    OCR = "ocr"
    FIGURE_DETECTION = "figure_detection"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"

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
