from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.corpus import NAME_MAX_LEN, _clean_name

SNIPPET_MAX_LEN = 2000


class NotebookCreateRequest(BaseModel):
    name: str = Field(..., max_length=NAME_MAX_LEN)
    description: Optional[str] = None

    _name = field_validator("name")(_clean_name)


class NotebookUpdateRequest(BaseModel):
    """Rename a notebook and/or change its description; omitted fields stay as they are."""
    name: Optional[str] = Field(None, max_length=NAME_MAX_LEN)
    description: Optional[str] = None

    _name = field_validator("name")(_clean_name)


class NotebookItemCreateRequest(BaseModel):
    """A search hit to save. The fields mirror `SearchHit` so the UI can send a hit as is."""
    video_id: str
    segment_id: Optional[str] = None
    timestamp: float = Field(..., ge=0.0)
    end_timestamp: float = Field(..., ge=0.0)
    query: Optional[str] = Field(None, max_length=SNIPPET_MAX_LEN)
    reason: Optional[str] = Field(None, max_length=SNIPPET_MAX_LEN)
    slide_snippet: Optional[str] = Field(None, max_length=SNIPPET_MAX_LEN)
    speech_snippet: Optional[str] = Field(None, max_length=SNIPPET_MAX_LEN)

    @model_validator(mode="after")
    def _check_range(self) -> "NotebookItemCreateRequest":
        if self.end_timestamp < self.timestamp:
            raise ValueError("end_timestamp must not be before timestamp.")
        return self


class NotebookItemResponse(BaseModel):
    item_id: str
    notebook_id: str
    video_id: str
    video_title: str
    segment_id: Optional[str] = None
    timestamp: float
    end_timestamp: float
    keyframe_thumbnail_url: Optional[str] = None
    query: Optional[str] = None
    reason: Optional[str] = None
    slide_snippet: Optional[str] = None
    speech_snippet: Optional[str] = None
    added_at: datetime


class StudyNoteInfo(BaseModel):
    """Summary of the notebook's stored study note (no Markdown body)."""
    engine: str
    ai_generated: bool
    generated_at: datetime
    item_count: int


class NotebookResponse(BaseModel):
    notebook_id: str
    name: str
    description: Optional[str] = None
    item_count: int
    created_at: datetime
    updated_at: datetime
    study_note: Optional[StudyNoteInfo] = None


class NotebookListResponse(BaseModel):
    total: int
    items: List[NotebookResponse]


class NotebookDetailResponse(NotebookResponse):
    items: List[NotebookItemResponse]


class StudyNoteResponse(BaseModel):
    notebook_id: str
    notebook_name: str
    markdown: str
    engine: str
    # False when the note is an outline of the saved moments built without an AI model
    # (no Gemini key, or every Gemini model failed): see `warning`.
    ai_generated: bool
    generated_at: datetime
    item_count: int
    warning: Optional[str] = None
