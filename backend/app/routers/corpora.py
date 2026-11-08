from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.schemas.corpus import CorpusCreateRequest, CorpusResponse, CorpusListResponse
from app.services.corpus_service import CorpusService

router = APIRouter(prefix="/corpora", tags=["Corpora"])

@router.post(
    "",
    response_model=CorpusResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Corpus",
    description="Create a named collection/folder to group multiple lecture videos.",
)
def create_corpus(req: CorpusCreateRequest, db: Session = Depends(get_db)):
    return CorpusService.create_corpus(db=db, req=req)

@router.get(
    "",
    response_model=CorpusListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Corpora",
    description="Retrieve a list of video collections.",
)
def list_corpora(db: Session = Depends(get_db)):
    return CorpusService.list_corpora(db=db)
