from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/media", tags=["Media"])

@router.get("/videos/{video_id}", summary="Stream Video")
def stream_video(video_id: str):
    # Placeholder: Actual video streaming with HTTP byte-range requires filesystem storage
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail={
            "code": "MEDIA_STREAMING_NOT_INITIALIZED",
            "message": "Video streaming is not configured in mock mode.",
        },
    )

@router.get("/keyframes/{video_id}/{segment_id}.jpg", summary="Get Keyframe Thumbnail")
def get_keyframe_thumbnail(video_id: str, segment_id: str):
    # Placeholder: Keyframe serving requires generated images on disk
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail={
            "code": "KEYFRAME_NOT_INITIALIZED",
            "message": "Keyframe thumbnail serving is not configured in mock mode.",
        },
    )
