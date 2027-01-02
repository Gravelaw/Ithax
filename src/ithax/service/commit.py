"""Saving several files of a project folder as one change (spec 3 "Revision", AKS-111;
the data import, AKS-113; #71).

``replace_in_order(files)`` works in three steps:
1. It writes every file's final bytes to a synced temporary file beside its target.
2. It writes the commit record ``RECORD``, which names each temporary and its target. That
   write is the commit point: from then on the change is decided.
3. It renames the temporaries into place in the order given, and removes the record.

A failure before the record removes the temporaries and raises ``CommitFailed`` with
``pending`` false: nothing was saved, and the folder is as it was. A target that is a
folder is refused so, before anything is written, since no rename onto it can succeed.

After the record, nothing is ever put back: the change only goes forward (redo only,
``docs/research/m14-atomic-save.md``). A rename that fails raises ``CommitFailed`` with
``pending`` true: the record and the temporaries stay, and the next ``replay`` finishes the
change. The caller answers with its own coded issue and never shows the exception. The model
store saves ``model.json`` then ``project.json`` (the revision); a data import saves the file
then ``data/index.json``.

``replay(folder)`` finishes a recorded change. It renames each temporary that is still
there onto its target, in order; a rename already done has no temporary left, so a replay
can stop part-way and run again. It raises ``CommitFailed`` (``pending``) when the record
cannot be read or the renames fail, so a folder is never used with a change half done. The
projects store calls it on every use of a project folder (``ithax.service.projects_store``).

Every commit and every replay holds its folder's lock (``_held``, one per resolved folder
path, kept only while in use: ``ithax.service.lock_table``, #569) for the whole of it, from
writing or reading the record to removing it, so a replay never removes a record that a
later commit wrote (second review of PR #182). The
service is the only writer of a project folder (the interface and the MCP server go through
it), so a lock in the process is enough.

Neither ever raises anything but ``CommitFailed`` for a folder it cannot work in: one guard
over each whole call, from finding the lock to removing the record, maps every error in
``FILE_ERRORS`` (fourth review of PR #182, after a NUL, an unreadable folder and a symlink
loop each escaped one call).
"""

from __future__ import annotations

import contextlib
import logging
import os
import threading
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from ithax.files import atomic_write, move, remove, sync_folder, temporary_path, write_synced
from ithax.service.lock_table import LockTable
from ithax.strict_json import encode_json, read_json_object_file

__all__ = [
    "FILE_ERRORS",
    "RECORD",
    "CommitFailed",
    "NotOurs",
    "Overtaken",
    "Planned",
    "replace_in_order",
    "replay",
]

#: The commit record in the folder of a commit's files, while its renames are under way.
RECORD = ".ithax-commit.json"
#: The most it may hold to be read: it names a few files.
_MAX_BYTES = 2**20

_log = logging.getLogger(__name__)

#: What a filesystem call can raise for a folder it cannot work in: ``OSError``, ``ValueError``
#: (a NUL in a name) and ``RuntimeError`` (a symlink loop in ``Path.resolve`` on Python 3.11).
FILE_ERRORS: tuple[type[Exception], ...] = (OSError, ValueError, RuntimeError)

# One lock per folder (by resolved path), held for a whole commit or replay.
_LOCKS: LockTable[str] = LockTable(threading.Lock)


@dataclass(frozen=True)
class Planned:
    """A file to save: its path and its new bytes."""

    path: Path
    data: bytes


class CommitFailed(Exception):
    """The change is not in place. With ``pending`` false nothing was saved and the folder
    is as it was; with ``pending`` true the change is recorded and the next ``replay``
    finishes it."""

    def __init__(self, *, pending: bool) -> None:
        super().__init__("pending" if pending else "not saved")
        self.pending = pending


class Overtaken(CommitFailed):
    """Nothing was saved: just before the commit point the caller found that another program
    had changed the files it is about to replace (#811)."""

    def __init__(self) -> None:
        super().__init__(pending=False)


class NotOurs(CommitFailed):
    """The recorded change is not for this program to finish: a later Ithax's (#815)."""

    def __init__(self) -> None:
        super().__init__(pending=True)


def _held(folder: Path) -> AbstractContextManager[None]:
    """A hold of ``folder``'s lock, the same for every name of it."""
    return _LOCKS.held(str(folder.resolve()))


def replace_in_order(
    files: Sequence[Planned], still_ours: Callable[[], bool] = lambda: True
) -> None:
    """Saves ``files`` in order as one change; ``CommitFailed`` when it is not in place.
    ``still_ours`` is asked last, once every new byte is on the disk and before the commit
    record: when it says no, nothing is saved (``Overtaken``)."""
    folder = _one_folder(files)
    temporaries = [temporary_path(planned.path) for planned in files]
    try:
        hold = _held(folder)
    except FILE_ERRORS:
        _log.warning("The folder %s cannot be found.", folder, exc_info=True)
        raise CommitFailed(pending=False) from None
    with hold:
        if not _recorded(folder, files, temporaries, still_ours):
            raise CommitFailed(pending=False)
        _finish(folder, [(t.name, p.path.name) for p, t in zip(files, temporaries, strict=True)])


def _recorded(
    folder: Path,
    files: Sequence[Planned],
    temporaries: Sequence[Path],
    still_ours: Callable[[], bool],
) -> bool:
    """Writes the temporaries and then the record (the commit point); whether it got there.
    When it did not, the temporaries are removed and nothing was saved."""
    renames = [[t.name, p.path.name] for p, t in zip(files, temporaries, strict=True)]
    try:
        for planned in files:
            # A rename onto a folder can never be finished, so it is refused here, before
            # the commit point, with nothing saved.
            if planned.path.is_dir():
                raise IsADirectoryError(planned.path)
        for planned, temporary in zip(files, temporaries, strict=True):
            write_synced(temporary, planned.data)
        if not still_ours():
            _removed(temporaries)
            raise Overtaken
        atomic_write(folder / RECORD, encode_json({"renames": renames}))
    except FILE_ERRORS:
        _log.warning("Writing %s failed.", folder, exc_info=True)
        _removed(temporaries)
        return False
    return True


def _removed(temporaries: Sequence[Path]) -> None:
    for temporary in temporaries:
        with contextlib.suppress(*FILE_ERRORS):
            remove(temporary)


def _one_folder(files: Sequence[Planned]) -> Path:
    """The folder every file of a commit sits in; its record goes there."""
    folders = {planned.path.parent for planned in files}
    if len(folders) != 1:
        raise ValueError(
            f"a commit's files must sit in one folder, not {sorted(map(str, folders))}"
        )
    return folders.pop()


def _plain_name(name: object) -> bool:
    """Whether ``name`` is a file name with no folder part that the system can open."""
    if not isinstance(name, str) or name in ("", ".", ".."):
        return False
    forbidden = {"/", "\\", "\0", os.sep, *([os.altsep] if os.altsep else [])}
    return not any(character in name for character in forbidden)


def _renames(record: Path) -> list[tuple[str, str]] | None:
    """The record's renames, or ``None`` when it cannot be read as one: a list of pairs
    of plain file names."""
    try:
        document = read_json_object_file(record, _MAX_BYTES)
    except FILE_ERRORS:
        return None
    renames = document.get("renames")
    if not isinstance(renames, list) or not renames:
        return None
    pairs: list[tuple[str, str]] = []
    for pair in renames:
        if not (isinstance(pair, list) and len(pair) == 2 and all(map(_plain_name, pair))):
            return None
        pairs.append((pair[0], pair[1]))
    return pairs


def _finish(folder: Path, renames: Sequence[tuple[str, str]]) -> None:
    """Renames each temporary still in ``folder`` onto its target, in order, then removes
    the record; ``CommitFailed`` (``pending``) when that fails."""
    try:
        for source, target in renames:
            if (folder / source).exists():
                move(folder / source, folder / target)
        sync_folder(folder)
        remove(folder / RECORD)
    except FILE_ERRORS:
        _log.error("The change recorded in %s could not be finished.", folder, exc_info=True)
        raise CommitFailed(pending=True) from None


def replay(
    folder: Path, may_finish: Callable[[Mapping[str, Path]], bool] = lambda _pending: True
) -> bool:
    """Finishes the change recorded in ``folder``; whether there was one. It waits for a
    commit or replay of ``folder`` under way. ``CommitFailed`` (``pending``) when the
    record cannot be read or its renames fail. ``may_finish`` is asked first, with the files
    that are still to take their places, by the names of those; ``NotOurs``, and nothing is
    written, when it says no."""
    try:
        finished = _replay(folder, may_finish)
    except FILE_ERRORS:
        # A folder that cannot be looked into is refused as a recorded change is: the one
        # guard of the class (fourth review of PR #182).
        _log.error("The folder %s cannot be looked into for a commit.", folder, exc_info=True)
        raise CommitFailed(pending=True) from None
    if finished:
        _log.warning("A save interrupted in %s was finished.", folder)
    return finished


def _replay(folder: Path, may_finish: Callable[[Mapping[str, Path]], bool]) -> bool:
    """``replay`` without its guard: it may raise any of ``FILE_ERRORS``."""
    with _held(folder):
        record = folder / RECORD
        if not record.exists():
            return False
        renames = _renames(record)
        if renames is None:
            _log.error("The commit record %s cannot be read.", record)
            raise CommitFailed(pending=True)
        if not may_finish({target: folder / source for source, target in renames}):
            raise NotOurs
        _finish(folder, renames)
    return True
