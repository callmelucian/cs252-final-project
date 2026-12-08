from pydantic import BaseModel, Field, field_validator
from typing import List, Optional
from datetime import datetime

NAME_MAX_LEN = 255


def _clean_name(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("name must not be empty")
    return cleaned


class CorpusCreateRequest(BaseModel):
    name: str = Field(..., max_length=NAME_MAX_LEN)
    description: Optional[str] = None

    _name = field_validator("name")(_clean_name)


class CorpusUpdateRequest(BaseModel):
    """Rename a corpus and/or change its description; omitted fields stay as they are."""
    name: Optional[str] = Field(None, max_length=NAME_MAX_LEN)
    description: Optional[str] = None

    _name = field_validator("name")(_clean_name)


class CorpusMergeRequest(BaseModel):
    target_corpus_id: str


class CorpusResponse(BaseModel):
    corpus_id: str
    name: str
    description: Optional[str] = None
    video_count: int
    owner_id: Optional[str] = None
    can_edit: bool = True
    created_at: datetime

class CorpusListResponse(BaseModel):
    total: int
    items: List[CorpusResponse]
