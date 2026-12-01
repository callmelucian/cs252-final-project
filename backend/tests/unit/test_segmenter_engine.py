"""
Tests for Module 1: Visual Slide Segmenter & Keyframe Extractor.
Validates Default mock segmenter, PySceneDetectVisualSegmenter (ndhuy module),
dHash64, pHash, keyframe extraction, and orchestrator environment flag wiring.
"""
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from app.schemas.pipeline import SegmentRecord
from app.pipeline.ingestion.segmenter import (
    DefaultVisualSegmenter,
    FastVisualSegmenter,
    PHashVisualSegmenter,
    PySceneDetectVisualSegmenter,
    _enforce_max_duration,
    _grid_diff,
    dhash64,
    _hamming,
    _phash_hex,
    _select_keyframe_index,
)
from app.pipeline.orchestrator import get_default_segmenter_stage


def test_default_segmenter_regression(tmp_path):
    """Verify Default mock segmenter strictly produces valid SegmentRecord items."""
    import asyncio
    kf_dir = tmp_path / "keyframes"
    segmenter = DefaultVisualSegmenter()

    records = asyncio.run(
        segmenter.process(
            video_path=Path("mock.mp4"),
            keyframe_dir=kf_dir,
            video_id="vid_test",
        )
    )

    assert len(records) == 5
    for idx, seg in enumerate(records):
        assert isinstance(seg, SegmentRecord)
        assert seg.index == idx + 1  # 1-based sequential index
        assert seg.end_time > seg.start_time
        assert Path(seg.keyframe_path).exists()
        assert seg.keyframe_hash.startswith("hash_vid_test_")


def test_dhash64_deterministic(tmp_path):
    """Verify 64-bit difference hash generates 16-hex char fingerprint."""
    import cv2
    img_path = tmp_path / "test_slide.jpg"
    img = np.zeros((100, 100), dtype=np.uint8)
    # create horizontal gradient
    img[:, :50] = 50
    img[:, 50:] = 200
    cv2.imwrite(str(img_path), img)

    h = dhash64(img_path)
    assert isinstance(h, str)
    assert len(h) == 16
    assert dhash64(img_path) == h


def test_pyscenedetect_missing_import():
    """Verify clean ImportError raised when scenedetect is not installed."""
    import asyncio
    segmenter = PySceneDetectVisualSegmenter()

    with patch.dict(sys.modules, {"scenedetect": None}):
        with pytest.raises(ImportError) as exc_info:
            asyncio.run(
                segmenter.process(
                    video_path=Path("lecture.mp4"),
                    keyframe_dir=Path("keyframes"),
                    video_id="lec_01",
                )
            )
        assert "scenedetect is required" in str(exc_info.value)


def test_pyscenedetect_mocked_execution(tmp_path):
    """Mock SceneManager & ContentDetector to test PySceneDetect segment creation."""
    import asyncio

    video_path = tmp_path / "lecture.mp4"
    video_path.touch()
    kf_dir = tmp_path / "keyframes"

    # Mock video object returned by open_video
    mock_video = MagicMock()
    mock_video.frame_rate = 30.0
    mock_video.duration.get_seconds.return_value = 120.0

    # Mock scene boundaries at t=0.0, 45.0, 90.0
    scene1 = MagicMock()
    scene1.get_seconds.return_value = 0.0
    scene2 = MagicMock()
    scene2.get_seconds.return_value = 45.0
    scene3 = MagicMock()
    scene3.get_seconds.return_value = 90.0

    mock_manager = MagicMock()
    mock_manager.get_scene_list.return_value = [(scene1, None), (scene2, None), (scene3, None)]

    mock_scenedetect = MagicMock()
    mock_scenedetect.open_video.return_value = mock_video
    mock_scenedetect.SceneManager.return_value = mock_manager

    with patch.dict(sys.modules, {"scenedetect": mock_scenedetect}), \
         patch("app.pipeline.ingestion.segmenter._grab_keyframe", return_value=True):

        segmenter = PySceneDetectVisualSegmenter(threshold=8.0)
        segments = asyncio.run(
            segmenter.process(
                video_path=video_path,
                keyframe_dir=kf_dir,
                video_id="vid_01",
            )
        )

        assert len(segments) == 3
        assert segments[0].index == 1
        assert segments[0].start_time == 0.0
        assert segments[0].end_time == 45.0

        assert segments[1].index == 2
        assert segments[1].start_time == 45.0
        assert segments[1].end_time == 90.0

        assert segments[2].index == 3
        assert segments[2].start_time == 90.0
        assert segments[2].end_time == 120.0


def test_phash_and_hamming_helpers():
    """Verify perceptual hashing produces deterministic hex and distance."""
    img_a = np.zeros((100, 100), dtype=np.uint8)
    h_a = _phash_hex(img_a)
    assert isinstance(h_a, str)
    assert len(h_a) == 16
    assert _hamming(h_a, h_a) == 0

    img_b = np.tile(np.arange(0, 255, 2.55, dtype=np.uint8), (100, 1))
    h_b = _phash_hex(img_b)
    dist = _hamming(h_a, h_b)
    assert dist > 0


def test_select_keyframe_index():
    """Verify keyframe index selection in trailing 30%."""
    diffs = {
        24: 5.0,
        25: 0.5,
        26: 3.0,
        27: 4.0,
        28: 2.0,
        29: 1.0,
        30: 2.0,
    }
    chosen = _select_keyframe_index(diffs, start_sec=10, end_sec=30)
    assert chosen == 25


def test_orchestrator_segmenter_env_flag():
    """Verify orchestrator dynamically switches segmenter stage according to USE_REAL_SEGMENTER & SEGMENTER_BACKEND."""
    with patch.dict(os.environ, {"USE_REAL_SEGMENTER": "0"}):
        stage = get_default_segmenter_stage()
        assert isinstance(stage, DefaultVisualSegmenter)

    with patch.dict(os.environ, {"USE_REAL_SEGMENTER": "1", "SEGMENTER_BACKEND": "fast"}):
        stage_fast = get_default_segmenter_stage()
        assert isinstance(stage_fast, FastVisualSegmenter)

    with patch.dict(os.environ, {"USE_REAL_SEGMENTER": "1", "SEGMENTER_BACKEND": "pyscenedetect"}):
        stage_psd = get_default_segmenter_stage()
        assert isinstance(stage_psd, PySceneDetectVisualSegmenter)


def test_fast_segmenter_detects_slides_ignores_corner_pip_and_enforces_max_duration(tmp_path):
    """
    FastVisualSegmenter detects slide transitions on a synthetic lecture video,
    ignores small localized presenter webcam motion, and enforces max_duration.
    """
    import asyncio
    import cv2

    video_path = tmp_path / "lecture_pip.mp4"
    fps, w, h = 10, 320, 180
    out = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    # 2 slides x 12s each, with a noisy corner PiP (bottom-right 40x30) blinking every frame
    slide_colors = [(20, 20, 20), (230, 230, 230)]
    for i in range(24 * fps):
        frame = np.full((h, w, 3), slide_colors[i // (12 * fps)], dtype=np.uint8)
        pip_val = 255 if (i % 2 == 0) else 0
        frame[h - 30 : h, w - 40 : w] = pip_val
        out.write(frame)
    out.release()

    kf_dir = tmp_path / "kf_fast"
    seen = []
    seg = FastVisualSegmenter(threshold=8.0, sample_fps=2.0)
    with patch("shutil.which", return_value=None):  # exercise OpenCV fallback deterministically
        records = asyncio.run(
            seg.process(
                video_path=video_path,
                keyframe_dir=kf_dir,
                video_id="vid_fast",
                min_duration=5.0,
                max_duration=10.0,
                progress_callback=lambda d, t, u, m: seen.append((d, t, u, m)),
            )
        )

    # 2 slides of 12s split by max_duration=10s -> 4 segments (no false PiP cuts)
    assert len(records) == 4
    assert all(r.end_time - r.start_time <= 10.01 for r in records)
    assert all(Path(r.keyframe_path).exists() for r in records)
    assert all(len(r.keyframe_hash) == 16 for r in records)
    assert seen and seen[-1][0] == pytest.approx(100.0)


def test_grid_diff_and_enforce_max_duration():
    prev = np.zeros((180, 320), dtype=np.uint8)
    cur = prev.copy()
    cur[140:180, 260:320] = 255  # small corner PiP change (< 10% of frame)
    cell_pct, global_mad = _grid_diff(prev, cur)
    assert cell_pct < 5.0
    assert global_mad < 15.0
    assert _enforce_max_duration([0.0, 250.0], 100.0) == [0.0, 83.33, 166.67, 250.0]


def _write_lecture_with_short_flashes(path, fps=30, w=320, h=180):
    """Synthetic lecture: 6 s slides with 1 s and 0.5 s slides in between (all < min_duration)."""
    import cv2

    durations = [6.0, 1.0, 1.0, 6.0, 0.5, 6.0]
    colors = [(255, 255, 255), (0, 0, 0), (0, 0, 255), (0, 255, 0), (255, 0, 0), (0, 255, 255)]
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for idx, (dur, color) in enumerate(zip(durations, colors)):
        for _ in range(int(round(dur * fps))):
            frame = np.full((h, w, 3), color, dtype=np.uint8)
            cv2.putText(frame, f"slide {idx}", (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (128, 128, 128), 2)
            out.write(frame)
    out.release()


@pytest.mark.parametrize("segmenter_cls", [PySceneDetectVisualSegmenter, FastVisualSegmenter])
def test_segmenters_never_cut_before_min_duration(tmp_path, segmenter_cls):
    """
    Regression: PySceneDetect counts min_scene_len in real video frames, but it was
    divided by the frame skip, so a 5 s minimum became ~0.3 s and 0.5 s segments appeared.
    Every segment except the last (which ends at the video's end) must be >= min_duration.
    """
    import asyncio

    pytest.importorskip("scenedetect")
    video_path = tmp_path / "flipping.mp4"
    _write_lecture_with_short_flashes(video_path)

    segs = asyncio.run(
        segmenter_cls().process(
            video_path=video_path, keyframe_dir=tmp_path / "kf", video_id="v", min_duration=5.0
        )
    )
    assert len(segs) >= 2, "the synthetic video should be cut at least once"
    for s in segs[:-1]:
        assert s.end_time - s.start_time >= 5.0 - 0.05, (segmenter_cls.__name__, s.start_time, s.end_time)
