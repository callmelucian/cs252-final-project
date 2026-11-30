"""M1: media paths are stored relative to their storage dir and legacy absolute paths still resolve."""
from pathlib import Path

from app.core.paths import resolve_stored_path, to_stored_path


def test_to_stored_path_is_relative_inside_base(tmp_path):
    base = tmp_path / "keyframes"
    (base / "vid_1").mkdir(parents=True)
    assert to_stored_path(base / "vid_1" / "seg_001.jpg", base) == "vid_1/seg_001.jpg"
    outside = tmp_path / "elsewhere.jpg"
    assert to_stored_path(outside, base) == str(outside)


def test_resolve_relative_and_reject_escape(tmp_path):
    base = tmp_path / "uploads"
    base.mkdir()
    assert resolve_stored_path("vid_1.mp4", base) == (base / "vid_1.mp4").resolve()
    assert resolve_stored_path("../secret.txt", base) is None
    assert resolve_stored_path("", base) is None


def test_resolve_legacy_absolute_paths_from_other_hosts(tmp_path):
    base = tmp_path / "keyframes"
    (base / "vid_1").mkdir(parents=True)
    kf = base / "vid_1" / "seg_001.jpg"
    kf.write_bytes(b"jpg")
    # Written on a Windows host, read in the container (and vice versa).
    assert resolve_stored_path(r"F:\proj\backend\keyframes\vid_1\seg_001.jpg", base) == kf.resolve()
    assert resolve_stored_path("/app/keyframes/vid_1/seg_001.jpg", base) == kf.resolve()
    # An absolute path that exists here is used as is.
    assert resolve_stored_path(str(kf), base) == kf
    assert resolve_stored_path("/app/keyframes/vid_2/missing.jpg", base) is None
