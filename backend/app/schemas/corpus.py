from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class CorpusCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None

class CorpusResponse(BaseModel):
    corpus_id: str
    name: str
    description: Optional[str] = None
    video_count: int
    created_at: datetime

class CorpusListResponse(BaseModel):
    total: int
    items: List[CorpusResponse]
