from datetime import datetime, timezone
from typing import Optional
from app.schemas.corpus import CorpusCreateRequest, CorpusResponse, CorpusListResponse

class CorpusService:
    @staticmethod
    def create_corpus(req: CorpusCreateRequest) -> CorpusResponse:
        return CorpusResponse(
            corpus_id="corp_ml_course_2026",
            name=req.name,
            description=req.description,
            video_count=0,
            created_at=datetime(2026, 11, 1, 15, 0, 0, tzinfo=timezone.utc),
        )

    @staticmethod
    def list_corpora() -> CorpusListResponse:
        sample_corpora = [
            CorpusResponse(
                corpus_id="corp_ml_course_2026",
                name="CS231n Computer Vision 2026",
                description="Stanford winter quarter lecture series on deep learning for vision",
                video_count=14,
                created_at=datetime(2026, 11, 1, 15, 0, 0, tzinfo=timezone.utc),
            )
        ]
        return CorpusListResponse(
            total=len(sample_corpora),
            items=sample_corpora,
        )
