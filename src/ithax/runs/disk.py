"""A run and the disk it writes to (#812): whether there is room to start, which failures are a
full disk's, and what the user is told.

A full disk is E560, a run's end or the refusal of its start. What stops a run may be another
disk than the project's (``/tmp``, ``/dev/shm``), and the error does not say which, so the
message does not either. A folder that takes no run for any
other reason (it may only be read) is E186, as for a save.
"""

from __future__ import annotations

import errno
from pathlib import Path

from ithax.engines.adapter import RunIssue
from ithax.files import free_space, remove_tree
from ithax.model.issues import Issue
from ithax.runs.lock import RunLock

__all__ = [
    "DISK_FULL",
    "MIN_FREE_BYTES",
    "abandon",
    "issue_of",
    "no_room",
    "refusal",
]

DISK_FULL = "E560"
#: The least free space a run starts with (proposed): a small run's folder takes far less, and
#: a disk with less is about to fail whatever else writes to it.
MIN_FREE_BYTES = 64 * 2**20
_FULL = (errno.ENOSPC, errno.EDQUOT)


_FREE_IT = "Free some space on the disk that holds the project, then run again."


def _full(message: str, hint: str = _FREE_IT) -> Issue:
    return Issue(
        code=DISK_FULL,
        component=None,
        path="",
        message=message,
        hint=hint,
    )


def no_room(folder: Path) -> Issue | None:
    """E560 when the disk of ``folder``, which may not be there yet, has less than
    ``MIN_FREE_BYTES`` free; ``None`` too when that cannot be read: a write then says it."""
    place = next((path for path in (folder, *folder.parents) if path.is_dir()), folder)
    free = free_space(place)
    if free is None or free >= MIN_FREE_BYTES:
        return None
    return _full(
        f"The disk that holds the project has less than {MIN_FREE_BYTES // 2**20} MiB free, "
        "so the run was not started."
    )


def _is_full(error: BaseException | None) -> bool:
    """Whether a full disk, or a used-up quota, raised ``error`` or what led to it."""
    seen: set[int] = set()
    while error is not None and id(error) not in seen:
        if isinstance(error, OSError) and error.errno in _FULL:
            return True
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return False


def issue_of(error: BaseException | None) -> Issue | None:
    """The issue a run that ``error`` stopped ends with, when it is not an engine's error: the
    model's own (``RunIssue``, #74), or E560."""
    if isinstance(error, RunIssue):
        return error.issue
    if _is_full(error):
        return _full(
            "A disk that the run writes to is full, so the run stopped.",
            "Free some space on the disk that holds the project, and on the one that holds "
            "temporary files when that is another, then run again.",
        )
    return None


def refusal(runs_root: Path, error: OSError) -> Issue:
    """Why a run could not be made in ``runs_root``: E560 or E186."""
    if _is_full(error):
        return _full("The disk that holds the project is full, so the run was not started.")
    return Issue(
        code="E186",
        component=None,
        path="",
        message=f"The folder '{runs_root}' cannot be written, so the run was not started: "
        f"{error.strerror or error}.",
        hint="Check that the folder may be written to, or copy the project to one that may.",
    )


def abandon(folder: Path, lock: RunLock | None) -> None:
    """Removes the folder of a run that could not be made; never raises."""
    if lock is not None:
        lock.release(remove=True)
    remove_tree(folder)
