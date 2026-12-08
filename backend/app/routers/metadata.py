from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import UPLOADS_DIR, get_db
from app.core.deps import get_current_user, require_admin
from app.core.paths import resolve_stored_path
from app.models.db_models import UserModel
from app.services.access_service import get_video_for_edit, get_video_for_view
from app.schemas.metadata import (
    VideoStreamMetadata,
    VideoMetadataDetail,
    CanonicalVideoMetadata,
    MetadataImportResponse,
)
from app.services.metadata_extractor import MetadataExtractor
from app.services.metadata_service import MetadataService

import os

router = APIRouter(prefix="/videos", tags=["Metadata"])

@router.get(
    "/{video_id}/metadata",
    response_model=VideoMetadataDetail,
    status_code=status.HTTP_200_OK,
    summary="Get Detailed Video Metadata",
    description="Retrieve comprehensive technical stream info, OCR blocks, word-level timestamps, and figure annotations for a video.",
)
def get_video_metadata(
    video_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_video_for_view(db, video_id, user)
    return MetadataService.get_video_metadata(db=db, video_id=video_id)

@router.post(
    "/{video_id}/metadata/extract",
    response_model=VideoStreamMetadata,
    status_code=status.HTTP_200_OK,
    summary="Extract Video Stream Metadata",
    description="Inspects the raw video file using OpenCV and updates duration, resolution, fps, frame count, and file size in the database.",
)
def extract_stream_metadata(
    video_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video = get_video_for_edit(db, video_id, user)

    file_path = resolve_stored_path(video.file_path, UPLOADS_DIR)
    if not file_path or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": f"Source video file for '{video_id}' not found on disk."},
        )

    stream_meta = MetadataExtractor.extract_stream_metadata(file_path)
    MetadataService.save_stream_metadata(db=db, video_id=video_id, meta=stream_meta)
    return stream_meta

@router.get(
    "/{video_id}/metadata/export",
    response_model=CanonicalVideoMetadata,
    status_code=status.HTTP_200_OK,
    summary="Export Canonical Video Metadata",
    description="Exports the complete video and slide segments into the standardized canonical metadata.json format.",
)
def export_canonical_metadata(
    video_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_video_for_view(db, video_id, user)
    return MetadataService.export_canonical_metadata(db=db, video_id=video_id)

def require_admin_endpoints() -> None:
    """Admin/dev-only endpoints are off unless ENABLE_ADMIN_ENDPOINTS=1."""
    if os.getenv("ENABLE_ADMIN_ENDPOINTS", "0").strip().lower() not in ("1", "true", "yes"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ADMIN_ENDPOINTS_DISABLED",
                "message": "This endpoint is disabled. Set ENABLE_ADMIN_ENDPOINTS=1 on the backend to use it.",
            },
        )


@router.post(
    "/{video_id}/metadata/import",
    response_model=MetadataImportResponse,
    status_code=status.HTTP_200_OK,
    summary="Import Canonical Video Metadata",
    description=(
        "Ingests an offline-generated canonical metadata.json into SQLite and rebuilds search indices. "
        "Admin/dev only: returns 403 ADMIN_ENDPOINTS_DISABLED unless ENABLE_ADMIN_ENDPOINTS=1, and requires an admin session."
    ),
    dependencies=[Depends(require_admin_endpoints), Depends(require_admin)],
)
def import_canonical_metadata(
    video_id: str,
    payload: CanonicalVideoMetadata,
    db: Session = Depends(get_db),
):
    return MetadataService.import_canonical_metadata(
        db=db,
        video_id=video_id,
        data=payload,
    )
