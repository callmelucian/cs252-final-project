"""
Portable storage paths for media files referenced from SQLite.

``videos.file_path`` is stored relative to ``UPLOADS_DIR`` and ``segments.keyframe_path``
relative to ``KEYFRAMES_DIR`` (POSIX separators), so one database works on a Windows
host and inside the Docker container, where the same bind-mounted folders live at
different absolute locations.

Rows written by older versions hold absolute host paths (e.g. ``F:\\proj\\backend\\uploads\\vid_x.mp4``
or ``/app/uploads/vid_x.mp4``). ``resolve_stored_path`` still finds those files: it uses
the absolute path when it exists on this machine, otherwise re-anchors the path's tail
under the configured storage directory.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Optional, Union

PathLike = Union[str, Path]


def _pure(raw: str):
    """Parse a stored path written on either OS."""
    if "\\" in raw or (len(raw) > 1 and raw[1] == ":"):
        return PureWindowsPath(raw)
    return PurePosixPath(raw)


def is_within(path: Path, base_dir: Path) -> bool:
    """True when ``path`` resolves to ``base_dir`` or somewhere under it."""
    try:
        path.resolve().relative_to(base_dir.resolve())
        return True
    except ValueError:
        return False


def to_stored_path(path: PathLike, base_dir: Path) -> str:
    """Path to store in the DB: relative to ``base_dir`` (POSIX) when inside it, else absolute."""
    p = Path(path)
    if not p.is_absolute():
        p = base_dir / p
    try:
        return p.resolve().relative_to(base_dir.resolve()).as_posix()
    except ValueError:
        return str(p)


def resolve_stored_path(stored: Optional[str], base_dir: Path, max_tail: int = 3) -> Optional[Path]:
    """Absolute path on this machine for a stored (relative or legacy absolute) path.

    Returns a path inside ``base_dir`` for relative values (never escaping it), the
    stored path itself for an absolute path that exists here, else the first existing
    ``base_dir / <last 1..max_tail components>``; None when nothing usable exists.
    """
    if not stored:
        return None
    pure = _pure(stored)
    if not pure.is_absolute() and not pure.drive:
        candidate = (base_dir / Path(*pure.parts)).resolve() if pure.parts else None
        if candidate is None or not is_within(candidate, base_dir):
            return None
        return candidate

    native = Path(stored)
    if native.is_absolute() and native.exists():
        return native
    parts = [p for p in pure.parts if p not in (pure.anchor, pure.drive, "\\", "/")]
    for n in range(1, min(max_tail, len(parts)) + 1):
        candidate = (base_dir / Path(*parts[-n:])).resolve()
        if candidate.exists() and is_within(candidate, base_dir):
            return candidate
    return None
