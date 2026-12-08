"""Centralized authorization predicates and query filters for videos, corpora, and notebooks."""
from typing import Optional, Set
from fastapi import HTTPException, status
from sqlalchemy import false
from sqlalchemy.orm import Query, Session

from app.models.db_models import CorpusModel, NotebookModel, UserModel, VideoModel


def is_admin(user: Optional[UserModel]) -> bool:
    return user is not None and user.role == "admin"


def can_view_video(user: Optional[UserModel], video: VideoModel) -> bool:
    return is_admin(user) or (user is not None and video.owner_id == user.id)


def can_edit_video(user: Optional[UserModel], video: VideoModel) -> bool:
    return is_admin(user) or (user is not None and video.owner_id == user.id)


def can_view_corpus(user: Optional[UserModel], corpus: CorpusModel) -> bool:
    return is_admin(user) or (user is not None and corpus.owner_id == user.id)


def can_edit_corpus(user: Optional[UserModel], corpus: CorpusModel) -> bool:
    return is_admin(user) or (user is not None and corpus.owner_id == user.id)


def filter_viewable_videos(query: Query, user: Optional[UserModel]) -> Query:
    if is_admin(user):
        return query
    if user is None:
        return query.filter(false())
    return query.filter(VideoModel.owner_id == user.id)


def filter_viewable_corpora(query: Query, user: Optional[UserModel]) -> Query:
    if is_admin(user):
        return query
    if user is None:
        return query.filter(false())
    return query.filter(CorpusModel.owner_id == user.id)


def get_video_for_view(db: Session, video_id: str, user: Optional[UserModel]) -> VideoModel:
    video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
    if video is None or not can_view_video(user, video):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
        )
    return video


def get_video_for_edit(db: Session, video_id: str, user: UserModel) -> VideoModel:
    video = get_video_for_view(db, video_id, user)
    if not can_edit_video(user, video):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN",
                "message": "You do not have permission to modify this lecture.",
            },
        )
    return video


def get_corpus_for_view(db: Session, corpus_id: str, user: Optional[UserModel]) -> CorpusModel:
    corpus = db.query(CorpusModel).filter(CorpusModel.id == corpus_id).first()
    if corpus is None or not can_view_corpus(user, corpus):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CORPUS_NOT_FOUND", "message": f"Corpus '{corpus_id}' not found."},
        )
    return corpus


def get_corpus_for_edit(db: Session, corpus_id: str, user: UserModel) -> CorpusModel:
    corpus = get_corpus_for_view(db, corpus_id, user)
    if not can_edit_corpus(user, corpus):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN",
                "message": "You do not have permission to modify this corpus.",
            },
        )
    return corpus


def get_notebook_for_access(db: Session, notebook_id: str, user: UserModel) -> NotebookModel:
    nb = db.query(NotebookModel).filter(NotebookModel.id == notebook_id).first()
    if nb is None or (not is_admin(user) and nb.owner_id != user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOTEBOOK_NOT_FOUND", "message": f"Notebook '{notebook_id}' not found."},
        )
    return nb


def accessible_video_ids(db: Session, user: Optional[UserModel]) -> Optional[Set[str]]:
    """Return None when unrestricted (admin), or the set of video IDs the caller may search."""
    if is_admin(user):
        return None
    rows = filter_viewable_videos(db.query(VideoModel.id), user).all()
    return {row[0] for row in rows}
