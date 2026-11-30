import mimetypes
from pathlib import Path
from typing import Optional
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

    if range_header:
        try:
            h = range_header.replace("bytes=", "").strip()
            parts = h.split("-")
            start = int(parts[0]) if parts[0] else 0
            end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
        except ValueError:
            start = 0
            end = file_size - 1

        end = min(end, file_size - 1)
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
