import json
import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import KEYFRAMES_DIR
from app.core.paths import resolve_stored_path
from app.models.db_models import NotebookItemModel, NotebookModel, SegmentModel, UserModel, VideoModel
from app.services.access_service import get_notebook_for_access, get_video_for_view, is_admin
from app.pipeline.notes.study_note import BaseStudyNoteGenerator, StudyNoteMoment
from app.schemas.notebook import (
    NotebookCreateRequest,
    NotebookDetailResponse,
    NotebookItemCreateRequest,
    NotebookItemResponse,
    NotebookListResponse,
    NotebookResponse,
    NotebookUpdateRequest,
    StudyNoteInfo,
    StudyNoteResponse,
)

logger = logging.getLogger("app.services.notebook")

# Notebooks whose study note is being generated. Each generation is a paid/quota-limited
# Gemini request, so a second click (or tab) for the same notebook is refused, not queued.
_generating: set = set()


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _study_note_info(nb: NotebookModel) -> Optional[StudyNoteInfo]:
    if not nb.study_note_markdown or nb.study_note_generated_at is None:
        return None
    return StudyNoteInfo(
        engine=nb.study_note_engine or "",
        ai_generated=bool(nb.study_note_ai_generated),
        generated_at=nb.study_note_generated_at,
        item_count=nb.study_note_item_count or 0,
    )


def _summary(nb: NotebookModel, item_count: int) -> NotebookResponse:
    return NotebookResponse(
        notebook_id=nb.id,
        name=nb.name,
        description=nb.description,
        item_count=item_count,
        created_at=nb.created_at,
        updated_at=nb.updated_at or nb.created_at,
        study_note=_study_note_info(nb),
    )


def resolve_moment_segment(db: Session, item: NotebookItemModel) -> Optional[SegmentModel]:
    """The video's current segment for a saved moment.

    The saved segment id while it still exists; after a reprocess (new segment ids) the
    segment that contains the moment's midpoint, else the one overlapping it most.
    """
    if item.segment_id:
        seg = (
            db.query(SegmentModel)
            .filter(SegmentModel.id == item.segment_id, SegmentModel.video_id == item.video_id)
            .first()
        )
        if seg is not None:
            return seg
    mid = (item.start_time + item.end_time) / 2.0
    seg = (
        db.query(SegmentModel)
        .filter(
            SegmentModel.video_id == item.video_id,
            SegmentModel.start_time <= mid,
            SegmentModel.end_time >= mid,
        )
        .order_by(SegmentModel.start_time)
        .first()
    )
    if seg is not None:
        return seg
    overlapping = (
        db.query(SegmentModel)
        .filter(
            SegmentModel.video_id == item.video_id,
            SegmentModel.start_time < item.end_time,
            SegmentModel.end_time > item.start_time,
        )
        .all()
    )
    if not overlapping:
        return None
    return max(overlapping, key=lambda s: min(s.end_time, item.end_time) - max(s.start_time, item.start_time))


def _item_response(db: Session, item: NotebookItemModel) -> NotebookItemResponse:
    seg = resolve_moment_segment(db, item)
    thumb = f"/api/v1/media/keyframes/{item.video_id}/{seg.id}.jpg" if seg is not None else None
    return NotebookItemResponse(
        item_id=item.id,
        notebook_id=item.notebook_id,
        video_id=item.video_id,
        video_title=item.video.title if item.video is not None else item.video_id,
        segment_id=seg.id if seg is not None else item.segment_id,
        timestamp=item.start_time,
        end_timestamp=item.end_time,
        keyframe_thumbnail_url=thumb,
        query=item.query,
        reason=item.reason,
        slide_snippet=item.slide_snippet,
        speech_snippet=item.speech_snippet,
        added_at=item.added_at,
    )


def _figure_notes(seg: SegmentModel) -> List[str]:
    try:
        figures = json.loads(seg.figures_json or "[]")
    except (TypeError, ValueError):
        return []
    notes = []
    for fig in figures if isinstance(figures, list) else []:
        if not isinstance(fig, dict):
            continue
        kind = fig.get("subtype") or fig.get("type") or "figure"
        head = " — ".join(
            " ".join(str(fig[k]).split()) for k in ("title", "description") if fig.get(k) and str(fig[k]).strip()
        )
        table = str(fig.get("table_data") or "").strip()
        if head or table:
            # "<kind>: <title — description>" then, on the next lines, the de-rendered table.
            notes.append(f"{kind}: {head or 'table'}" + (f"\n{table}" if table else ""))
    return notes


def _moment(db: Session, item: NotebookItemModel) -> StudyNoteMoment:
    seg = resolve_moment_segment(db, item)
    title = item.video.title if item.video is not None else item.video_id
    if seg is None:
        # The video's segments are gone (e.g. reprocess failed): use the search snapshot.
        return StudyNoteMoment(
            video_title=title,
            start_time=item.start_time,
            end_time=item.end_time,
            ocr_text=item.slide_snippet or "",
            asr_text=item.speech_snippet or "",
            query=item.query,
        )
    return StudyNoteMoment(
        video_title=title,
        start_time=item.start_time,
        end_time=item.end_time,
        ocr_text=seg.ocr_text or item.slide_snippet or "",
        asr_text=seg.asr_transcript or item.speech_snippet or "",
        figure_notes=_figure_notes(seg),
        query=item.query,
        keyframe_path=resolve_stored_path(seg.keyframe_path, KEYFRAMES_DIR),
    )


class NotebookService:
    @staticmethod
    def get_or_404(db: Session, notebook_id: str, user: Optional[UserModel] = None) -> NotebookModel:
        if user is not None:
            return get_notebook_for_access(db, notebook_id, user)
        nb = db.query(NotebookModel).filter(NotebookModel.id == notebook_id).first()
        if nb is None:
            raise _error(404, "NOTEBOOK_NOT_FOUND", f"Notebook '{notebook_id}' not found.")
        return nb

    @staticmethod
    def _count(db: Session, notebook_id: str) -> int:
        return db.query(NotebookItemModel.id).filter(NotebookItemModel.notebook_id == notebook_id).count()

    @staticmethod
    def create_notebook(
        db: Session,
        req: NotebookCreateRequest,
        user: Optional[UserModel] = None,
    ) -> NotebookResponse:
        now = _now()
        nb = NotebookModel(
            owner_id=user.id if user is not None else None,
            name=req.name,
            description=req.description,
            created_at=now,
            updated_at=now,
        )
        db.add(nb)
        db.commit()
        db.refresh(nb)
        return _summary(nb, 0)

    @staticmethod
    def list_notebooks(
        db: Session,
        user: Optional[UserModel] = None,
        all_users: bool = False,
    ) -> NotebookListResponse:
        counts = dict(
            db.query(NotebookItemModel.notebook_id, func.count(NotebookItemModel.id))
            .group_by(NotebookItemModel.notebook_id)
            .all()
        )
        query = db.query(NotebookModel)
        if user is not None and not (all_users and is_admin(user)):
            query = query.filter(NotebookModel.owner_id == user.id)
        notebooks = query.order_by(NotebookModel.created_at, NotebookModel.id).all()
        items = [_summary(nb, counts.get(nb.id, 0)) for nb in notebooks]
        return NotebookListResponse(total=len(items), items=items)

    @staticmethod
    def get_notebook(
        db: Session, notebook_id: str, user: Optional[UserModel] = None
    ) -> NotebookDetailResponse:
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        items = [_item_response(db, it) for it in nb.items]
        return NotebookDetailResponse(**_summary(nb, len(items)).model_dump(), items=items)

    @staticmethod
    def update_notebook(
        db: Session,
        notebook_id: str,
        req: NotebookUpdateRequest,
        user: Optional[UserModel] = None,
    ) -> NotebookResponse:
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        if req.name is not None:
            nb.name = req.name
        if "description" in req.model_fields_set:
            nb.description = req.description
        nb.updated_at = _now()
        db.commit()
        db.refresh(nb)
        return _summary(nb, NotebookService._count(db, nb.id))

    @staticmethod
    def delete_notebook(db: Session, notebook_id: str, user: Optional[UserModel] = None) -> None:
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        db.delete(nb)  # items go with it (ORM delete-orphan + FK cascade)
        db.commit()

    @staticmethod
    def add_item(
        db: Session,
        notebook_id: str,
        req: NotebookItemCreateRequest,
        user: Optional[UserModel] = None,
    ) -> NotebookItemResponse:
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        if user is not None:
            video = get_video_for_view(db, req.video_id, user)
        else:
            video = db.query(VideoModel).filter(VideoModel.id == req.video_id).first()
            if video is None:
                raise _error(404, "VIDEO_NOT_FOUND", f"Video '{req.video_id}' not found.")

        dup = db.query(NotebookItemModel).filter(
            NotebookItemModel.notebook_id == nb.id, NotebookItemModel.video_id == video.id
        )
        if req.segment_id:
            dup = dup.filter(NotebookItemModel.segment_id == req.segment_id)
        else:
            dup = dup.filter(NotebookItemModel.start_time == req.timestamp)
        if dup.first() is not None:
            raise _error(
                409, "NOTEBOOK_ITEM_EXISTS", f"This moment of '{video.title}' is already in notebook '{nb.name}'."
            )

        if req.segment_id and (
            db.query(SegmentModel.id)
            .filter(SegmentModel.id == req.segment_id, SegmentModel.video_id == video.id)
            .first()
            is None
        ):
            raise _error(
                404, "SEGMENT_NOT_FOUND", f"Segment '{req.segment_id}' not found in video '{video.id}'."
            )

        item = NotebookItemModel(
            notebook_id=nb.id,
            video_id=video.id,
            segment_id=req.segment_id,
            start_time=req.timestamp,
            end_time=max(req.end_timestamp, req.timestamp),
            query=req.query,
            reason=req.reason,
            slide_snippet=req.slide_snippet,
            speech_snippet=req.speech_snippet,
            added_at=_now(),
        )
        db.add(item)
        nb.updated_at = _now()
        db.commit()
        db.refresh(item)
        return _item_response(db, item)

    @staticmethod
    def remove_item(
        db: Session, notebook_id: str, item_id: str, user: Optional[UserModel] = None
    ) -> None:
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        item = (
            db.query(NotebookItemModel)
            .filter(NotebookItemModel.id == item_id, NotebookItemModel.notebook_id == nb.id)
            .first()
        )
        if item is None:
            raise _error(404, "NOTEBOOK_ITEM_NOT_FOUND", f"Item '{item_id}' not found in notebook '{notebook_id}'.")
        db.delete(item)
        nb.updated_at = _now()
        db.commit()

    @staticmethod
    def _note_response(nb: NotebookModel, warning: Optional[str] = None) -> StudyNoteResponse:
        return StudyNoteResponse(
            notebook_id=nb.id,
            notebook_name=nb.name,
            markdown=nb.study_note_markdown or "",
            engine=nb.study_note_engine or "",
            ai_generated=bool(nb.study_note_ai_generated),
            generated_at=nb.study_note_generated_at,
            item_count=nb.study_note_item_count or 0,
            warning=warning,
        )

    @staticmethod
    def get_study_note(
        db: Session, notebook_id: str, user: Optional[UserModel] = None
    ) -> StudyNoteResponse:
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        if _study_note_info(nb) is None:
            raise _error(404, "STUDY_NOTE_NOT_FOUND", f"Notebook '{nb.name}' has no study note yet.")
        return NotebookService._note_response(nb)

    @staticmethod
    async def create_study_note(
        db: Session,
        notebook_id: str,
        generator: BaseStudyNoteGenerator,
        user: Optional[UserModel] = None,
    ) -> StudyNoteResponse:
        """Build the moments (lecture order), ask the generator for a note, store it on the notebook."""
        nb = NotebookService.get_or_404(db, notebook_id, user=user)
        items = sorted(nb.items, key=lambda it: ((it.video.title if it.video else ""), it.video_id, it.start_time))
        if not items:
            raise _error(
                400, "NOTEBOOK_EMPTY", f"Notebook '{nb.name}' has no moments yet: add search results to it first."
            )
        if nb.id in _generating:
            raise _error(
                409, "STUDY_NOTE_IN_PROGRESS", f"A study note for '{nb.name}' is already being generated."
            )
        moments = [_moment(db, it) for it in items]
        _generating.add(nb.id)
        try:
            result = await generator.process(nb.name, moments)
        finally:
            _generating.discard(nb.id)

        nb.study_note_markdown = result.markdown
        nb.study_note_engine = result.engine
        nb.study_note_ai_generated = result.ai_generated
        nb.study_note_generated_at = _now()
        nb.study_note_item_count = len(moments)
        db.commit()
        db.refresh(nb)
        logger.info(
            f"[Notebook] study note for '{nb.id}': engine={result.engine} moments={len(moments)} "
            f"ai={result.ai_generated}"
        )
        return NotebookService._note_response(nb, warning=result.warning)
