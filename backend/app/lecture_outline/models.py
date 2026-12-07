from sqlalchemy import Column, ForeignKey, Integer, String, Text

from app.core.database import Base


class StoredOutline(Base):
    __tablename__ = "lecture_outlines"

    video_id = Column(String(64), ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)
    source_revision = Column(String(100), nullable=False)
    version = Column(Integer, nullable=False)
    payload = Column(Text, nullable=False)
