from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.db_models import UserModel
from app.schemas.corpus import (
    CorpusCreateRequest,
    CorpusListResponse,
    CorpusMergeRequest,
    CorpusResponse,
    CorpusUpdateRequest,
)
from app.services.corpus_service import CorpusService

router = APIRouter(prefix="/corpora", tags=["Corpora"])

@router.post(
    "",
    response_model=CorpusResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Corpus",
    description="Create a named collection/folder to group multiple lecture videos.",
)
def create_corpus(
    req: CorpusCreateRequest,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CorpusService.create_corpus(db=db, req=req, user=user)

@router.get(
    "",
    response_model=CorpusListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Corpora",
    description="Retrieve a list of video collections, oldest first.",
)
def list_corpora(
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CorpusService.list_corpora(db=db, user=user)

@router.patch(
    "/{corpus_id}",
    response_model=CorpusResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Corpus",
    description="Rename a corpus and/or change its description. Omitted fields are left unchanged.",
)
def update_corpus(
    corpus_id: str,
    req: CorpusUpdateRequest,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CorpusService.update_corpus(db=db, corpus_id=corpus_id, req=req, user=user)

@router.delete(
    "/{corpus_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Corpus",
    description="Delete a corpus. Its videos are kept and become uncategorized (corpus_id = null).",
)
def delete_corpus(
    corpus_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    CorpusService.delete_corpus(db=db, corpus_id=corpus_id, user=user)
    return None

@router.post(
    "/{corpus_id}/merge",
    response_model=CorpusResponse,
    status_code=status.HTTP_200_OK,
    summary="Merge Corpus",
    description="Move every video of this corpus into `target_corpus_id`, then delete this corpus. Returns the target.",
)
def merge_corpus(
    corpus_id: str,
    req: CorpusMergeRequest,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CorpusService.merge_corpus(db=db, corpus_id=corpus_id, req=req, user=user)
