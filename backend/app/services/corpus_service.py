from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from app.models.db_models import CorpusModel
from app.schemas.corpus import CorpusCreateRequest, CorpusResponse, CorpusListResponse

class CorpusService:
    @staticmethod
    def create_corpus(db: Session, req: CorpusCreateRequest) -> CorpusResponse:
        corpus = CorpusModel(
            name=req.name,
            description=req.description,
            created_at=datetime.now(timezone.utc),
        )
        db.add(corpus)
        db.commit()
        db.refresh(corpus)
        return CorpusResponse(
            corpus_id=corpus.id,
            name=corpus.name,
            description=corpus.description,
            video_count=len(corpus.videos) if corpus.videos else 0,
            created_at=corpus.created_at,
        )

    @staticmethod
    def list_corpora(db: Session) -> CorpusListResponse:
        corpora = db.query(CorpusModel).all()
        items = [
            CorpusResponse(
                corpus_id=c.id,
                name=c.name,
                description=c.description,
                video_count=len(c.videos) if c.videos else 0,
                created_at=c.created_at,
            )
            for c in corpora
        ]
        return CorpusListResponse(
            total=len(items),
            items=items,
        )
