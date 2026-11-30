from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.db_models import CorpusModel, VideoModel
from app.schemas.corpus import (
    CorpusCreateRequest,
    CorpusListResponse,
    CorpusMergeRequest,
    CorpusResponse,
    CorpusUpdateRequest,
)


def _not_found(corpus_id: str) -> HTTPException:
    return HTTPException(
        status_code=404,
        detail={"code": "CORPUS_NOT_FOUND", "message": f"Corpus '{corpus_id}' not found."},
    )


def _response(db: Session, corpus: CorpusModel) -> CorpusResponse:
    count = db.query(VideoModel.id).filter(VideoModel.corpus_id == corpus.id).count()
    return CorpusResponse(
        corpus_id=corpus.id,
        name=corpus.name,
        description=corpus.description,
        video_count=count,
        created_at=corpus.created_at,
    )


class CorpusService:
    @staticmethod
    def get_or_404(db: Session, corpus_id: str) -> CorpusModel:
        corpus = db.query(CorpusModel).filter(CorpusModel.id == corpus_id).first()
        if corpus is None:
            raise _not_found(corpus_id)
        return corpus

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
        return _response(db, corpus)

    @staticmethod
    def list_corpora(db: Session) -> CorpusListResponse:
        corpora = db.query(CorpusModel).order_by(CorpusModel.created_at, CorpusModel.id).all()
        items = [_response(db, c) for c in corpora]
        return CorpusListResponse(total=len(items), items=items)

    @staticmethod
    def update_corpus(db: Session, corpus_id: str, req: CorpusUpdateRequest) -> CorpusResponse:
        corpus = CorpusService.get_or_404(db, corpus_id)
        if req.name is not None:
            corpus.name = req.name
        if "description" in req.model_fields_set:
            corpus.description = req.description
        db.commit()
        db.refresh(corpus)
        return _response(db, corpus)

    @staticmethod
    def delete_corpus(db: Session, corpus_id: str) -> None:
        """Delete a corpus; its videos are kept and become uncategorized."""
        corpus = CorpusService.get_or_404(db, corpus_id)
        # Explicit, so it also holds when SQLite foreign keys are off.
        db.query(VideoModel).filter(VideoModel.corpus_id == corpus_id).update(
            {VideoModel.corpus_id: None}, synchronize_session=False
        )
        db.delete(corpus)
        db.commit()

    @staticmethod
    def merge_corpus(db: Session, corpus_id: str, req: CorpusMergeRequest) -> CorpusResponse:
        """Move every video of `corpus_id` into the target corpus, then delete `corpus_id`."""
        if req.target_corpus_id == corpus_id:
            raise HTTPException(
                status_code=400,
                detail={"code": "CORPUS_MERGE_SELF", "message": "A corpus cannot be merged into itself."},
            )
        source = CorpusService.get_or_404(db, corpus_id)
        target = CorpusService.get_or_404(db, req.target_corpus_id)
        db.query(VideoModel).filter(VideoModel.corpus_id == source.id).update(
            {VideoModel.corpus_id: target.id}, synchronize_session=False
        )
        db.delete(source)
        db.commit()
        db.refresh(target)
        return _response(db, target)
