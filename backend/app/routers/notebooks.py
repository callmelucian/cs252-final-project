from typing import Literal, Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.pipeline.notes import study_note
from app.schemas.notebook import (
    NotebookCreateRequest,
    NotebookDetailResponse,
    NotebookItemCreateRequest,
    NotebookItemResponse,
    NotebookListResponse,
    NotebookResponse,
    NotebookUpdateRequest,
    StudyNoteResponse,
)
from app.services.notebook_service import NotebookService

router = APIRouter(prefix="/notebooks", tags=["Notebooks"])


@router.post(
    "",
    response_model=NotebookResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Notebook",
    description="Create a notebook to collect video moments from search results.",
)
def create_notebook(req: NotebookCreateRequest, db: Session = Depends(get_db)):
    return NotebookService.create_notebook(db=db, req=req)


@router.get(
    "",
    response_model=NotebookListResponse,
    summary="List Notebooks",
    description="Every notebook, oldest first, with its moment count and study-note summary.",
)
def list_notebooks(db: Session = Depends(get_db)):
    return NotebookService.list_notebooks(db=db)


@router.get(
    "/{notebook_id}",
    response_model=NotebookDetailResponse,
    summary="Get Notebook",
    description="A notebook with its saved moments, in the order they were added.",
)
def get_notebook(notebook_id: str, db: Session = Depends(get_db)):
    return NotebookService.get_notebook(db=db, notebook_id=notebook_id)


@router.patch(
    "/{notebook_id}",
    response_model=NotebookResponse,
    summary="Update Notebook",
    description="Rename a notebook and/or change its description. Omitted fields are left unchanged.",
)
def update_notebook(notebook_id: str, req: NotebookUpdateRequest, db: Session = Depends(get_db)):
    return NotebookService.update_notebook(db=db, notebook_id=notebook_id, req=req)


@router.delete(
    "/{notebook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Notebook",
    description="Delete a notebook, its saved moments and its study note. Videos are not affected.",
)
def delete_notebook(notebook_id: str, db: Session = Depends(get_db)):
    NotebookService.delete_notebook(db=db, notebook_id=notebook_id)
    return None


@router.post(
    "/{notebook_id}/items",
    response_model=NotebookItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add Moment to Notebook",
    description="Save a search hit (video moment) in the notebook. 409 when that moment is already in it.",
)
def add_notebook_item(notebook_id: str, req: NotebookItemCreateRequest, db: Session = Depends(get_db)):
    return NotebookService.add_item(db=db, notebook_id=notebook_id, req=req)


@router.delete(
    "/{notebook_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove Moment from Notebook",
)
def remove_notebook_item(notebook_id: str, item_id: str, db: Session = Depends(get_db)):
    NotebookService.remove_item(db=db, notebook_id=notebook_id, item_id=item_id)
    return None


@router.post(
    "/{notebook_id}/study-note",
    response_model=StudyNoteResponse,
    summary="Create Study Note",
    description=(
        "Ask the AI (`ai_provider`: gemini by default, claude, or none or hf_local for an outline) for a Markdown study note built from the notebook's moments: their slide "
        "text, lecturer speech and slide images. Replaces the previous note. Without a Gemini key, or "
        "when every model fails, the note is a model-free outline (`ai_generated: false`, `warning` says why)."
    ),
)
async def create_study_note(
    notebook_id: str,
    ai_provider: Optional[Literal["gemini", "claude", "hf_local", "none"]] = None,
    db: Session = Depends(get_db),
):
    # Looked up on the module so tests can swap the generator.
    return await NotebookService.create_study_note(
        db=db, notebook_id=notebook_id, generator=study_note.study_note_generator_for(ai_provider)
    )


@router.get(
    "/{notebook_id}/study-note",
    response_model=StudyNoteResponse,
    summary="Get Study Note",
    description="The notebook's latest study note. 404 STUDY_NOTE_NOT_FOUND before one was created.",
)
def get_study_note(notebook_id: str, db: Session = Depends(get_db)):
    return NotebookService.get_study_note(db=db, notebook_id=notebook_id)
