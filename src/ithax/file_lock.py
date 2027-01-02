"""An exclusive lock on a file, held by a process (AKS-103): the run lock
(``ithax.runs.lock``) and the service lock (``ithax.service_protocol.SERVICE_LOCK``) are two
of them. It is below every layer, so that the launcher, which may not import
``ithax.runs``, takes the service lock with the same code (review of PR #663).

The operating system releases the lock when the process that holds it ends, however it ends,
and a process id that is reused cannot hold it.

Platform-neutral (spec 3 "Architecture"): ``fcntl.flock`` on Linux and macOS, whose lock
belongs to the open file, so a second open file of the same process is refused too;
``msvcrt.locking`` on Windows, on one byte far past the file's end, since Windows lets no other
process read a locked byte. Both modules are imported when
used, so this module imports on every platform.
"""

from __future__ import annotations

import contextlib
import errno
import importlib
import os
from pathlib import Path
from typing import Protocol

from ithax import files

__all__ = [
    "Locker",
    "PosixLocker",
    "RunLock",
    "WindowsLocker",
    "default_locker",
    "is_held",
    "take_lock",
]


class Locker(Protocol):
    """Takes and releases an exclusive lock on an open file, without waiting."""

    def lock(self, fd: int) -> bool:
        """``True`` when the lock was taken, ``False`` when another holds it."""
        ...

    def unlock(self, fd: int) -> None: ...


class PosixLocker:
    """``fcntl.flock`` (Linux and macOS)."""

    def __init__(self) -> None:
        self._fcntl = importlib.import_module("fcntl")

    def lock(self, fd: int) -> bool:
        try:
            self._fcntl.flock(fd, self._fcntl.LOCK_EX | self._fcntl.LOCK_NB)
        except OSError as refused:
            return refused.errno == errno.EBADF and self._share(fd)
        return True

    def _share(self, fd: int) -> bool:
        """NFS gives an exclusive lock only to a file open for writing. A shared one, refused
        while another holds the exclusive one, tells as much of a file opened to read."""
        try:
            self._fcntl.flock(fd, self._fcntl.LOCK_SH | self._fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def unlock(self, fd: int) -> None:
        self._fcntl.flock(fd, self._fcntl.LOCK_UN)


class WindowsLocker:
    """``msvcrt.locking`` on the byte at ``AT`` (Windows)."""

    #: Past the end of any lock file, so that a copy or an export can read the file (#833).
    AT = 2**30

    def __init__(self) -> None:
        self._msvcrt = importlib.import_module("msvcrt")

    def lock(self, fd: int) -> bool:
        os.lseek(fd, self.AT, os.SEEK_SET)  # msvcrt locks from the file's current position
        try:
            self._msvcrt.locking(fd, self._msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def unlock(self, fd: int) -> None:
        os.lseek(fd, self.AT, os.SEEK_SET)
        self._msvcrt.locking(fd, self._msvcrt.LK_UNLCK, 1)


def default_locker(os_name: str = os.name) -> Locker:
    """The locker for the platform named by ``os_name`` (``os.name``)."""
    return WindowsLocker() if os_name == "nt" else PosixLocker()


class RunLock:
    """A lock this process holds on a lock file."""

    def __init__(self, path: Path, fd: int, locker: Locker) -> None:
        self.path = path
        self._fd: int | None = fd
        self._locker = locker

    def release(self, *, remove: bool = False) -> None:
        """Releases the lock and closes the file, then removes it when ``remove``; a
        second call does nothing. Never raises: whoever lets go is done with the lock, and a
        file that cannot be removed (another program has it open, the disk may only be read or is
        gone) is left there, its lock free (#812)."""
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        with contextlib.suppress(OSError):
            self._locker.unlock(fd)
        with contextlib.suppress(OSError):  # which releases it too
            os.close(fd)
        if remove:
            with contextlib.suppress(OSError):
                files.remove(self.path)


def take_lock(path: Path, *, create: bool = True, locker: Locker | None = None) -> RunLock:
    """Takes the lock on ``path``, creating the file (holding this process id, for a
    person reading the folder) unless ``create`` is false. Raises ``BlockingIOError``
    when another holds it, and ``FileNotFoundError`` when the file is missing and
    ``create`` is false."""
    chosen = default_locker() if locker is None else locker
    flags = os.O_RDWR | (os.O_CREAT if create else 0)
    fd = os.open(path, flags, 0o644)
    try:
        if not chosen.lock(fd):
            raise BlockingIOError(f"the lock {path} is held by another process")
        if create:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, str(os.getpid()).encode("ascii"))
    except BaseException:  # a full disk: closed, or the lock would be held for good
        os.close(fd)
        raise
    return RunLock(path, fd, chosen)


def _open_to_ask(path: Path) -> int:
    """``path`` opened to ask for its lock: for reading alone where it may only be read."""
    try:
        return os.open(path, os.O_RDWR)
    except OSError as refused:
        if refused.errno not in (errno.EROFS, errno.EACCES, errno.EPERM):
            raise
        return os.open(path, os.O_RDONLY)


def is_held(path: Path, *, locker: Locker | None = None) -> bool:
    """Whether a live process holds the lock on ``path``; ``False`` when the file is
    missing. The lock is not kept."""
    chosen = default_locker() if locker is None else locker
    try:
        fd = _open_to_ask(path)
    except FileNotFoundError:
        return False
    if chosen.lock(fd):
        RunLock(path, fd, chosen).release()
        return False
    os.close(fd)
    return True
