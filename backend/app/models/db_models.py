import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Float,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    Text,
)
from sqlalchemy.orm import relationship
from app.core.database import Base

def generate_id(prefix: str = "id") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"

class UserModel(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("usr"))
    username = Column(String(128), unique=True, nullable=False, index=True)
    display_name = Column(String(255), nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(String(16), nullable=False, default="user")  # user | admin
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_login_at = Column(DateTime, nullable=True)

    sessions = relationship(
        "SessionModel",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class SessionModel(Base):
    __tablename__ = "sessions"

    # Primary key is SHA-256(raw_token); raw token lives only in the HttpOnly cookie.
    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime, nullable=False)
    remember_session = Column(Boolean, nullable=False, default=False)
    user_agent = Column(String(512), nullable=True)

    user = relationship("UserModel", back_populates="sessions")


class CorpusModel(Base):
    __tablename__ = "corpora"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("corp"))
    owner_id = Column(String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    # Deleting a corpus must not delete its videos: they stay, with corpus_id set to NULL
    # (matching the FK's ondelete="SET NULL"). No delete/delete-orphan cascade here.
    videos = relationship("VideoModel", back_populates="corpus", cascade="save-update, merge", passive_deletes=True)

class VideoModel(Base):
    __tablename__ = "videos"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("vid"))
    corpus_id = Column(String(64), ForeignKey("corpora.id", ondelete="SET NULL"), nullable=True)
    owner_id = Column(String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    duration = Column(Float, default=0.0)
    resolution = Column(String(32), default="1920x1080")
    fps = Column(Float, default=30.0)
    frame_count = Column(Integer, default=0)
    file_size_bytes = Column(Integer, default=0)
    status = Column(String(32), default="ready")  # ready, processing, failed
    slide_count = Column(Integer, default=0)
    # Progressive indexing: bumped on every index publish; > 0 means the video is searchable
    # (possibly only partially while status == "processing").
    index_version = Column(Integer, default=0)
    indexed_modalities = Column(Text, default="[]")  # JSON list of "visual" | "asr" | "ocr"
    ocr_slides_indexed = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    corpus = relationship("CorpusModel", back_populates="videos")
    segments = relationship("SegmentModel", back_populates="video", cascade="all, delete-orphan", order_by="SegmentModel.start_time")
    jobs = relationship("JobModel", back_populates="video", cascade="all, delete-orphan")

class SegmentModel(Base):
    __tablename__ = "segments"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("seg"))
    video_id = Column(String(64), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    segment_index = Column(Integer, nullable=False)
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    keyframe_hash = Column(String(64), nullable=True)
    keyframe_path = Column(String(512), nullable=True)
    ocr_text = Column(Text, default="")
    ocr_json = Column(Text, default="[]")  # Detailed list of OCR blocks with bounding boxes and confidence
    asr_transcript = Column(Text, default="")
    asr_words_json = Column(Text, default="[]")  # Detailed list of word-level timestamps [{word, start, end, confidence}]
    has_figures = Column(Boolean, default=False)
    figures_json = Column(Text, default="[]")  # List of figure metadata dictionaries

    # Relationships
    video = relationship("VideoModel", back_populates="segments")

class JobModel(Base):
    __tablename__ = "jobs"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("job"))
    video_id = Column(String(64), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    # Legacy column kept so existing SQLite files keep working; ingestion has a single
    # pipeline now (no basic/deep modes), so it is not read anywhere.
    mode = Column(String(32), default="basic")
    effort = Column(String(16), nullable=True)  # hardware effort level (app.core.hardware); NULL = server default
    status = Column(String(32), default="queued")  # queued, segmenting, transcribing, ocr, figure_detection, indexing, completed, failed
    progress_percent = Column(Integer, default=0)
    detail_message = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    finished_at = Column(DateTime, nullable=True)

    # Relationships
    video = relationship("VideoModel", back_populates="jobs")
    stages = relationship(
        "JobStageModel",
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="JobStageModel.position",
    )


class JobStageModel(Base):
    """Live progress of one ingestion stage of a job (see app.pipeline.progress)."""
    __tablename__ = "job_stages"

    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    stage = Column(String(32), primary_key=True)  # segmenting, visual_indexing, transcribing, ocr, finalizing
    position = Column(Integer, default=0)  # display order
    status = Column(String(16), default="pending")  # pending, running, done, failed, skipped
    done = Column(Float, default=0.0)
    total = Column(Float, nullable=True)
    unit = Column(String(16), nullable=True)  # "s" (seconds of media), "slides"
    message = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    job = relationship("JobModel", back_populates="stages")


class NotebookModel(Base):
    """A study notebook: video moments the user saved from search results.

    The latest AI study note generated from the notebook is stored on the row
    (study_note_*), so it can be shown again without another model call.
    """
    __tablename__ = "notebooks"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("nb"))
    owner_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    study_note_markdown = Column(Text, nullable=True)
    study_note_engine = Column(String(64), nullable=True)  # Gemini model name, or "offline-outline"
    study_note_ai_generated = Column(Boolean, default=False)
    study_note_generated_at = Column(DateTime, nullable=True)
    study_note_item_count = Column(Integer, default=0)  # moments the note was built from

    items = relationship(
        "NotebookItemModel",
        back_populates="notebook",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="NotebookItemModel.added_at",
    )


class NotebookItemModel(Base):
    """One saved video moment.

    Reprocessing a video replaces its segments (new segment ids), so a moment is
    identified by video_id + time range; segment_id is only the id at the time it was
    saved. Search-time context (query, reason, snippets) is kept as a snapshot. Deleting
    the video deletes its saved moments (FK cascade).
    """
    __tablename__ = "notebook_items"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("nbi"))
    notebook_id = Column(String(64), ForeignKey("notebooks.id", ondelete="CASCADE"), nullable=False, index=True)
    video_id = Column(String(64), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    segment_id = Column(String(64), nullable=True)
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    query = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)
    slide_snippet = Column(Text, nullable=True)
    speech_snippet = Column(Text, nullable=True)
    added_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    notebook = relationship("NotebookModel", back_populates="items")
    video = relationship("VideoModel")
