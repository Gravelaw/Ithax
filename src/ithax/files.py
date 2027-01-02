"""The one way the product replaces a file: write a temporary file in the same folder, flush
it to disk, then rename it over the target (docs/retrospective/proposed-agent-setup.md, P5;
#99). A reader sees the old file or the new one, never half of either, and a write that
fails leaves the old file and no temporary behind.

``atomic_write`` takes the new bytes; ``atomic_write_with`` takes a writer for formats whose
library writes to a path itself (Parquet, SQLite). The temporary file is
``.<hash of name>.<pid>.<thread>.tmp`` beside the target (``temporary_path``), so two writers never
share one. With ``mode``, the file is created with exactly that mode, whatever the umask;
without, it gets what ``open`` gives. Ruff's ``banned-api`` sends every other
``os.replace`` and ``os.rename`` here, and ``tests/test_conventions.py`` the method forms.

The multi-file commit of ``ithax.service.commit`` writes its temporaries with
``write_synced`` and names them with ``temporary_path``, but renames them itself, with
``move``: its order and roll-back are its own.

``move`` is the one rename: on Windows a file that any program has open cannot be renamed or
replaced, and a virus scanner or the search index opens a new file for a moment, so it tries
again for a while (#833). ``remove`` is the one removal of a file, for the same reason.

``remove_tree`` is the one way the product removes a folder; the same rule bans ``shutil.rmtree``.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

__all__ = [
    "atomic_write",
    "atomic_write_with",
    "free_space",
    "is_temporary",
    "move",
    "open_read",
    "remove",
    "remove_tree",
    "sync_folder",
    "temporary_path",
    "write_synced",
]

#: The mode a new file is created with when none is asked for, before the umask.
_OPEN_MODE = 0o666
#: How long ``move`` tries again while another program holds a file (Windows), and how often.
HELD_WAIT_S = 2.0
_HELD_LOOK_S = 0.02
# Windows' "access is denied" and "the file is used by another process": the first is also
# what a target that is a folder gives, which waiting does not change.
_HELD = (5, 32)
# How many hexadecimal digits of the target name's hash a temporary name carries.
_TAG_LENGTH = 16


def temporary_path(path: Path) -> Path:
    """The temporary file beside ``path`` that this process and thread write first. Its
    name is short whatever ``path``'s is, so a long target name (200 UTF-8 bytes) does not
    make it longer than a file system takes; the target name's hash keeps two targets in
    one folder apart (review of PR #480)."""
    tag = hashlib.sha256(path.name.encode("utf-8")).hexdigest()[:_TAG_LENGTH]
    return path.with_name(f".{tag}.{os.getpid()}.{threading.get_ident()}.tmp")


# The name ``temporary_path`` gives, ``.<hash>.<process id>.<thread id>.tmp``, or a file
# named after one: a name it begins, followed by ``-`` (SQLite's ``-journal``, ``-wal`` and
# ``-shm`` beside a temporary database; review of PR #480).
_TEMPORARY = re.compile(rf"\.[0-9a-f]{{{_TAG_LENGTH}}}\.[0-9]+\.[0-9]+\.tmp(?:-.*)?", re.DOTALL)


def is_temporary(name: str) -> bool:
    """Whether ``name`` is one ``temporary_path`` gives, or a file named after one (what a
    library writes beside it, such as SQLite's journal), so a file of that name is part of
    a write in progress or left behind by one that stopped, never of the folder's content
    (an export leaves it out; review of PR #480)."""
    return _TEMPORARY.fullmatch(name) is not None


# Windows flushes only a file open for writing, and opens no folder so. Elsewhere a folder
# opens for reading alone.
_WINDOWS = os.name == "nt"
_SYNC_FLAGS = os.O_RDWR if _WINDOWS else os.O_RDONLY


def _sync(path: Path) -> None:
    descriptor = os.open(path, _SYNC_FLAGS)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def sync_folder(folder: Path) -> None:
    """Flushes the rename to disk. A system that cannot open a folder (Windows) has
    nothing to flush this way."""
    with contextlib.suppress(OSError):
        _sync(folder)


def _while_held[T](step: Callable[[], T], held: Callable[[PermissionError], bool]) -> T:
    """``step``'s answer. While it is refused for a file that ``held`` says another program
    has open, it is tried again for ``HELD_WAIT_S`` from the first refusal, so at least once
    however slow the machine is; then the refusal is raised."""
    deadline: float | None = None
    while True:  # bound: deadline, HELD_WAIT_S
        try:
            return step()
        except PermissionError as refused:
            now = time.monotonic()
            if not held(refused) or (deadline is not None and now >= deadline):
                raise
            deadline = now + HELD_WAIT_S if deadline is None else deadline
        time.sleep(_HELD_LOOK_S)


def _is_held(refused: PermissionError) -> bool:
    return getattr(refused, "winerror", None) in _HELD


def move(source: Path, target: Path) -> None:
    """Renames ``source`` to ``target``, replacing a file there. Where Windows refuses because
    a program has one of them open, it tries again for ``HELD_WAIT_S``, then raises."""
    _while_held(
        lambda: os.replace(source, target),
        lambda refused: _is_held(refused) and not target.is_dir(),
    )


def remove(path: Path) -> None:
    """Removes the file ``path``, if it is there, waiting for a program that has it open as
    ``move`` does."""
    _while_held(lambda: path.unlink(missing_ok=True), _is_held)


def open_read(path: Path) -> BinaryIO:
    """``path`` opened to read its bytes: how a file that ``move`` may replace meanwhile is
    opened. On Windows that is refused for the moment the rename takes, so it waits as ``move``
    does; the reader sees the old file or the new one there too."""
    # ``open`` gives no Windows error code.
    return _while_held(lambda: path.open("rb"), lambda _refused: _WINDOWS and not path.is_dir())


def is_link(path: Path) -> bool:
    """Whether ``path`` is a symbolic link or a Windows junction."""
    is_junction = getattr(os.path, "isjunction", None)  # Python 3.12 and later
    return path.is_symlink() or (is_junction is not None and bool(is_junction(path)))


def remove_tree(folder: Path) -> bool:
    """Removes ``folder`` and everything in it; whether nothing of that name is left. What
    cannot be removed stays, and never raises, however deep it is: ``shutil.rmtree`` calls
    itself once a level on Python 3.12, and holds a descriptor open for each on every release,
    so what it leaves is walked again with neither (review of #721). A link is not followed."""
    with contextlib.suppress(RecursionError):  # ``ignore_errors`` covers ``OSError`` alone
        shutil.rmtree(folder, ignore_errors=True)
    linked = os.path.islink(folder) or os.path.isjunction(folder)
    if os.path.isdir(folder) and not linked:
        for where, folders, files in os.walk(folder, topdown=False):  # which does not recurse
            for name in files:
                _remove(os.unlink, os.path.join(where, name))
            for name in folders:
                path = os.path.join(where, name)
                _remove(os.unlink if os.path.islink(path) else os.rmdir, path)
        _remove(os.rmdir, str(folder))
    return not os.path.lexists(folder)


def _remove(how: Callable[[str], None], path: str) -> None:
    with contextlib.suppress(OSError):
        how(path)


def free_space(folder: Path) -> int | None:
    """The bytes free on the disk of ``folder``, which is there; ``None`` when that is not known:
    it cannot be read, or the file system says that it holds nothing at all, as some network and
    FUSE ones do (#812)."""
    try:
        usage = shutil.disk_usage(folder)
    except OSError:
        return None
    return usage.free if usage.total > 0 else None


def write_synced(path: Path, data: bytes) -> None:
    """Writes ``data`` to ``path`` and flushes it to disk."""
    path.write_bytes(data)
    _sync(path)


def atomic_write_with(
    path: Path, writer: Callable[[Path], object], *, mode: int | None = None
) -> None:
    """Replaces ``path`` with what ``writer`` writes to the temporary path it is given,
    an empty file created beforehand. Whatever ``writer`` or the rename raises is raised,
    after the temporary is removed."""
    temporary = temporary_path(path)
    remove(temporary)
    try:
        # Created here, exclusively and with its mode, so the writer fills a file that was
        # never readable more widely than ``mode``.
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        os.close(os.open(temporary, flags, _OPEN_MODE if mode is None else mode))
        if mode is not None:
            # The umask may have removed bits; ``mode`` is wanted exactly.
            os.chmod(temporary, mode)
        writer(temporary)
        _sync(temporary)
        move(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            remove(temporary)
        raise
    sync_folder(path.parent)


def atomic_write(path: Path, data: bytes, *, mode: int | None = None) -> None:
    """Replaces ``path`` with ``data``."""
    atomic_write_with(path, lambda temporary: temporary.write_bytes(data), mode=mode)
