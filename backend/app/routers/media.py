import mimetypes
from pathlib import Path
from typing import Optional, Tuple
from fastapi import APIRouter, HTTPException, Request, Depends, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from app.core.database import KEYFRAMES_DIR, get_db
from app.models.db_models import SegmentModel, VideoModel

router = APIRouter(prefix="/media", tags=["Media"])

CHUNK_SIZE = 1024 * 1024  # 1MB chunks


def _inside_keyframes_dir(path: Path) -> bool:
    try:
        path.resolve().relative_to(KEYFRAMES_DIR.resolve())
        return True
    except (ValueError, OSError):
        return False


def _resolve_keyframe_path(db: Session, video_id: str, segment_id: str) -> Optional[Path]:
    """
    Keyframe file for a segment. Segmenters write keyframes by slide index
    (keyframes/<video>/seg_001.jpg) while URLs use the database segment id, so the
    segment row's stored keyframe_path is used first. A file named <segment_id>.jpg
    in the video's keyframe folder is the fallback. Only files under KEYFRAMES_DIR
    are served (imported metadata can set keyframe_path to any string).
    """
    seg = (
        db.query(SegmentModel.keyframe_path)
        .filter(SegmentModel.id == segment_id, SegmentModel.video_id == video_id)
        .first()
    )
    candidates = []
    if seg and seg.keyframe_path:
        candidates.append(Path(seg.keyframe_path))
    candidates.append(KEYFRAMES_DIR / video_id / f"{segment_id}.jpg")
    for path in candidates:
        if path.is_file() and _inside_keyframes_dir(path):
            return path
    return None

@router.get(
    "/keyframes/{video_id}/{segment_id}.jpg",
    summary="Get Keyframe Thumbnail",
    response_class=FileResponse,
    responses={
        200: {"content": {"image/jpeg": {}}},
        404: {"description": "Keyframe not found"},
    },
)
def get_keyframe_thumbnail(video_id: str, segment_id: str, db: Session = Depends(get_db)):
    file_path = _resolve_keyframe_path(db, video_id, segment_id)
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
        headers={"Cache-Control": "public, max-age=86400"},
    )

class RangeNotSatisfiable(Exception):
    """The Range header is valid but no byte of it lies inside the file."""


def parse_byte_range(header: str, file_size: int) -> Optional[Tuple[int, int]]:
    """
    Parse a single-range `Range: bytes=...` header into an inclusive (start, end).

    Returns None when the header should be ignored and the whole file sent with 200
    (not a bytes range, malformed, start > end, or several ranges, which this server
    does not support). Raises RangeNotSatisfiable when the range starts past the end
    of the file or is an empty suffix (RFC 9110 section 14.1.2).
    """
    unit, _, spec = header.strip().partition("=")
    if unit.strip().lower() != "bytes" or not spec or "," in spec:
        return None
    first, sep, last = spec.strip().partition("-")
    first, last = first.strip(), last.strip()
    if not sep or not (first.isdigit() or (not first and last.isdigit())) or (last and not last.isdigit()):
        return None
    if not first:  # suffix range: the last N bytes
        suffix = int(last)
        if suffix == 0 or file_size == 0:
            raise RangeNotSatisfiable()
        return max(0, file_size - suffix), file_size - 1
    start = int(first)
    if last and int(last) < start:
        return None
    if start >= file_size:
        raise RangeNotSatisfiable()
    end = min(int(last), file_size - 1) if last else file_size - 1
    return start, end


@router.get("/videos/{video_id}", summary="Stream Video")
async def stream_video(video_id: str, request: Request, db: Session = Depends(get_db)):
    video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
    if not video or not video.file_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
        )

    file_path = Path(video.file_path)
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": f"Video file for '{video_id}' not found on disk."},
        )

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")

    media_type = mimetypes.guess_type(str(file_path))[0] or "video/mp4"

    try:
        byte_range = parse_byte_range(range_header, file_size) if range_header else None
    except RangeNotSatisfiable:
        raise HTTPException(
            status_code=416,  # Range Not Satisfiable
            detail={"code": "RANGE_NOT_SATISFIABLE", "message": f"Range '{range_header}' is outside the file."},
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    if byte_range is not None:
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
