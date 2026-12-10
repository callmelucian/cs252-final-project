"""Unit tests for isolated DebugReporter and scene-change gating."""

import numpy as np
from chart_processor.debug import DebugReporter
from chart_processor.modules.video import is_frame_different


def test_debug_reporter_disabled_writes_nothing(tmp_path):
    reporter = DebugReporter(output_dir=tmp_path / "dbg", enabled=False)
    run_dir = reporter.prepare_video_dirs("sample_vid", tag="two-stage")
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    reporter.save_video_frame(run_dir, frame, "frame_000001.jpg", is_positive=True)
    reporter.write_video_reports(run_dir, "sample_vid.mp4", "two-stage", [], [], [], [])
    assert not (tmp_path / "dbg").exists()


def test_debug_reporter_enabled_writes_files(tmp_path):
    reporter = DebugReporter(output_dir=tmp_path / "dbg", enabled=True)
    run_dir = reporter.prepare_video_dirs("sample_vid", tag="two-stage")
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    reporter.save_video_frame(run_dir, frame, "frame_000001.jpg", is_positive=False)
    reporter.write_video_reports(
        run_dir,
        "sample_vid.mp4",
        "two-stage",
        ["- **Strategy:** `two-stage`"],
        [],
        [("frame_000001.jpg", 1, "00:00:00.000", "INFER")],
        [],
    )
    assert (run_dir / "no" / "frame_000001.jpg").exists()
    assert (run_dir / "yes.md").exists()
    assert (run_dir / "no.md").exists()


def test_scene_change_gating():
    f1 = np.zeros((180, 320, 3), dtype=np.uint8)
    changed, small1, _, _ = is_frame_different(f1, None)
    assert changed is True

    # Identical frame should be gated (unchanged)
    changed2, _, mad2, _ = is_frame_different(f1.copy(), small1)
    assert changed2 is False
    assert mad2 == 0.0

    # Large white block should trigger change
    f2 = f1.copy()
    f2[20:160, 40:280] = 255
    changed3, _, _, _ = is_frame_different(f2, small1)
    assert changed3 is True
