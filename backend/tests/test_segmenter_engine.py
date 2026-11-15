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
    PHashVisualSegmenter,
    PySceneDetectVisualSegmenter,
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
    """Verify orchestrator dynamically switches segmenter stage according to USE_REAL_SEGMENTER."""
    with patch.dict(os.environ, {"USE_REAL_SEGMENTER": "0"}):
        stage = get_default_segmenter_stage()
        assert isinstance(stage, DefaultVisualSegmenter)

    with patch.dict(os.environ, {"USE_REAL_SEGMENTER": "1"}):
        stage_real = get_default_segmenter_stage()
        assert isinstance(stage_real, PySceneDetectVisualSegmenter)
