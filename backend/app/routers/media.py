import mimetypes
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException, Request, Depends, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from app.core.database import KEYFRAMES_DIR, UPLOADS_DIR, get_db
from app.core.deps import get_current_user
from app.core.paths import is_within, resolve_stored_path
from app.models.db_models import SegmentModel, UserModel
from app.services.access_service import get_video_for_view

router = APIRouter(prefix="/media", tags=["Media"])

CHUNK_SIZE = 1024 * 1024  # 1MB chunks


def _parse_range(header: str, file_size: int):
    """Parse a single ``bytes=`` range (RFC 9110).

    Returns (start, end) inclusive, ``"unsatisfiable"`` (-> 416), or None when the header
    is malformed or asks for several ranges (it is then ignored and the whole file sent).
    """
    unit, _, spec = header.partition("=")
    if unit.strip().lower() != "bytes" or not spec or "," in spec:
        return None
    first, sep, last = spec.strip().partition("-")
    if not sep:
        return None
    try:
        if first == "":  # suffix range: the last N bytes
            suffix = int(last)
            if suffix <= 0 or file_size == 0:
                return "unsatisfiable"
            return max(0, file_size - suffix), file_size - 1
        start = int(first)
        end = int(last) if last else file_size - 1
    except ValueError:
        return None
    if start < 0 or end < 0:
        return None
    if start >= file_size or start > end:
        return "unsatisfiable"
    return start, min(end, file_size - 1)


@router.get(
    "/keyframes/{video_id}/{segment_id}.jpg",
    summary="Get Keyframe Thumbnail",
    response_class=FileResponse,
    responses={
        200: {"content": {"image/jpeg": {}}},
        404: {"description": "Keyframe not found"},
    },
)
def get_keyframe_thumbnail(
    video_id: str,
    segment_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_video_for_view(db, video_id, user)
    file_path = _keyframe_file(db, video_id, segment_id)
    if file_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "KEYFRAME_NOT_FOUND",
                "message": f"Thumbnail for segment '{segment_id}' in video '{video_id}' not found.",
            },
        )
    return FileResponse(
        str(file_path),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=86400"},
    )


def _keyframe_file(db: Session, video_id: str, segment_id: str) -> Optional[Path]:
    """The segment's stored keyframe (e.g. seg_001.jpg), else <video_id>/<segment_id>.jpg.

    Only files inside KEYFRAMES_DIR are ever served.
    """
    seg = (
        db.query(SegmentModel.keyframe_path)
        .filter(SegmentModel.id == segment_id, SegmentModel.video_id == video_id)
        .first()
    )
    candidates = []
    if seg is not None and seg.keyframe_path:
        candidates.append(resolve_stored_path(seg.keyframe_path, KEYFRAMES_DIR))
    candidates.append((KEYFRAMES_DIR / video_id / f"{segment_id}.jpg").resolve())
    for candidate in candidates:
        if candidate is not None and candidate.is_file() and is_within(candidate, KEYFRAMES_DIR):
            return candidate
    return None

@router.get("/videos/{video_id}", summary="Stream Video")
def stream_video(
    video_id: str,
    request: Request,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Plain def: the DB lookup and file stat run in a worker thread, not on the event loop
    # (the browser sends many range requests while a lecture plays).
    video = get_video_for_view(db, video_id, user)
    if not video.file_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
        )

    file_path = resolve_stored_path(video.file_path, UPLOADS_DIR)
    if file_path is None or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": f"Video file for '{video_id}' not found on disk."},
        )

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")

    media_type = mimetypes.guess_type(str(file_path))[0] or "video/mp4"

    byte_range = _parse_range(range_header, file_size) if range_header else None
    if byte_range == "unsatisfiable":
        raise HTTPException(
            status_code=416,  # Range Not Satisfiable
            detail={"code": "RANGE_NOT_SATISFIABLE", "message": f"Requested range cannot be served from a {file_size}-byte file."},
            headers={"Content-Range": f"bytes */{file_size}", "Accept-Ranges": "bytes"},
        )

    if isinstance(byte_range, tuple):
        start, end = byte_range
        content_length = (end - start) + 1

        def iterfile():
            with open(file_path, "rb") as f:
                f.seek(start)
                bytes_left = content_length
                while bytes_left > 0:
                    read_size = min(CHUNK_SIZE, bytes_left)
                    data = f.read(read_size)
                    if not data:
                        break
                    bytes_left -= len(data)
                    yield data

        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(content_length),
            "Content-Type": media_type,
        }
        return StreamingResponse(iterfile(), status_code=status.HTTP_206_PARTIAL_CONTENT, headers=headers)
    else:
        def iterfile():
            with open(file_path, "rb") as f:
                while chunk := f.read(CHUNK_SIZE):
                    yield chunk

        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
            "Content-Type": media_type,
        }
        return StreamingResponse(iterfile(), status_code=status.HTTP_200_OK, headers=headers)
