"""Preserve unchanged managed files whose metadata permits inode reuse."""

from __future__ import annotations

import os
from pathlib import Path
import stat


def _reusable_stat(path: Path, destination: Path, mode: int) -> os.stat_result | None:
    try:
        info = path.lstat()
        parent = destination.parent.stat()
    except OSError:
        return None
    expected_gid = parent.st_gid if parent.st_mode & stat.S_ISGID else os.getegid()
    if (
        stat.S_ISREG(info.st_mode)
        and stat.S_IMODE(info.st_mode) == mode
        and info.st_uid == os.geteuid()
        and info.st_gid == expected_gid
        and info.st_nlink == 1
    ):
        return info
    return None


def is_reusable_file(path: Path, mode: int) -> bool:
    """Check the metadata of a file whose content has already been verified."""
    return _reusable_stat(path, path, mode) is not None


def try_link_unchanged(source: Path, destination: Path, mode: int) -> bool:
    """Try to stage a byte-identical file. The caller writes a fresh copy on failure."""
    before = _reusable_stat(source, destination, mode)
    if before is None:
        return False
    try:
        os.link(source, destination, follow_symlinks=False)
    except (OSError, NotImplementedError):
        return False

    # Check that the source was not swapped or shared while the link was made.
    after = destination.lstat()
    if (
        os.path.samestat(before, after)
        and after.st_mode == before.st_mode
        and after.st_uid == before.st_uid
        and after.st_gid == before.st_gid
        and after.st_nlink == 2
    ):
        return True
    destination.unlink()
    return False
