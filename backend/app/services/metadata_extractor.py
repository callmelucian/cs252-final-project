from pathlib import Path
from typing import Union
import cv2

from app.schemas.metadata import VideoStreamMetadata

class MetadataExtractor:
    """
    Extracts real video stream and container metadata from video files
    using OpenCV (cv2.VideoCapture).
    """

    @staticmethod
    def extract_stream_metadata(file_path: Union[str, Path]) -> VideoStreamMetadata:
        path = Path(file_path)
        if not path.is_file():
            return VideoStreamMetadata(
                duration=0.0,
                fps=30.0,
                width=1920,
                height=1080,
                resolution="1920x1080",
                frame_count=0,
                file_size_bytes=0,
            )

        file_size = path.stat().st_size

        try:
            cap = cv2.VideoCapture(str(path))
            if not cap.isOpened():
                return VideoStreamMetadata(
                    duration=0.0,
                    fps=30.0,
                    width=1920,
                    height=1080,
                    resolution="1920x1080",
                    frame_count=0,
                    file_size_bytes=file_size,
                )

            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            if fps <= 0.0 or fps > 240.0:
                fps = 30.0

            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080)
            cap.release()

            duration = round(frame_count / fps, 2) if frame_count > 0 and fps > 0 else 0.0
            resolution = f"{width}x{height}"

            return VideoStreamMetadata(
                duration=duration,
                fps=round(fps, 2),
                width=width,
                height=height,
                resolution=resolution,
                frame_count=frame_count,
                file_size_bytes=file_size,
            )
        except Exception:
            return VideoStreamMetadata(
                duration=0.0,
                fps=30.0,
                width=1920,
                height=1080,
                resolution="1920x1080",
                frame_count=0,
                file_size_bytes=file_size,
            )
