from fastapi import APIRouter, status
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
def create_corpus(req: CorpusCreateRequest):
    return CorpusService.create_corpus(req=req)

@router.get(
    "",
    response_model=CorpusListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Corpora",
    description="Retrieve a list of video collections.",
)
def list_corpora():
    return CorpusService.list_corpora()
