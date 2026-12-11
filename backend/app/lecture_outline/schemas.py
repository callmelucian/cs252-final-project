from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, StringConstraints


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Status = Literal["idle", "waiting", "queued", "running", "ready", "unavailable", "failed"]
Source = Literal["slide", "speech"]


class KeyMoment(BaseModel):
    time: float
    text: str
    source: Source
    segment_id: str | None = None
    end_time: float | None = None


class Chapter(BaseModel):
    title: Title
    start: float
    end: float
    moments: list[KeyMoment] = Field(default_factory=list)


class OutlineState(BaseModel):
    status: Status
    progress: int = 0
    message: str
    sources: list[Source] = Field(default_factory=list)
    chapters: list[Chapter] = Field(default_factory=list)
    version: int = 0


class ChapterEdit(BaseModel):
    title: Title
    start: FiniteFloat = Field(ge=0)


class OutlineEdit(BaseModel):
    version: int = Field(ge=1)
    chapters: list[ChapterEdit] = Field(min_length=1, max_length=200)
