"""The run lock that tells E191 whether a run's process is alive (AKS-103)."""

import errno
import os
import subprocess
import sys
import time
import types
from pathlib import Path
from typing import Any

import pytest

from ithax import files
from ithax.runs.lock import (
    LOCK_FILE,
    PosixLocker,
    WindowsLocker,
    default_locker,
    is_held,
    take_lock,
)


def test_a_held_lock_is_seen_as_held_and_released_on_release(tmp_path: Path) -> None:
    path = tmp_path / LOCK_FILE
    assert not is_held(path)  # no file: nobody holds it
    lock = take_lock(path)
    assert path.read_text(encoding="ascii") == str(os.getpid())
    assert is_held(path)  # another open file of the same process is refused too
    lock.release()
    assert not is_held(path)
    assert path.exists()
    lock.release()  # a second release does nothing


def test_release_can_remove_the_file(tmp_path: Path) -> None:
    path = tmp_path / LOCK_FILE
    lock = take_lock(path)
    lock.release(remove=True)
    assert not path.exists()


def test_a_held_lock_cannot_be_taken_again(tmp_path: Path) -> None:
    path = tmp_path / LOCK_FILE
    lock = take_lock(path)
    with pytest.raises(BlockingIOError, match="held"):
        take_lock(path)
    lock.release()


def test_the_lock_is_released_when_its_process_ends(tmp_path: Path) -> None:
    path = tmp_path / LOCK_FILE
    code = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from ithax.runs.lock import take_lock\n"
        "take_lock(Path(sys.argv[1]))\n"
        "print('locked', flush=True)\n"
        "time.sleep(30)\n"
    )
    # As a context manager, so its output pipe is closed and the child waited for (P20).
    with subprocess.Popen(
        [sys.executable, "-c", code, str(path)], stdout=subprocess.PIPE, text=True
    ) as child:
        try:
            assert child.stdout is not None and child.stdout.readline().strip() == "locked"
            assert is_held(path)
        finally:
            child.kill()
            child.wait()
    # ``python.exe`` of a Windows environment ends just before the Python it started.
    deadline = time.monotonic() + 10
    while is_held(path):  # bound: deadline
        assert time.monotonic() < deadline, "the lock outlived its process"
        time.sleep(0.02)  # sleep: between two looks at the lock


def refuse_writing(monkeypatch: pytest.MonkeyPatch, path: Path, number: int) -> None:
    """``path`` cannot be opened for writing: ``number`` is why."""
    real = os.open

    def opened(name: Any, flags: int, *mode: Any, **where: Any) -> int:
        if Path(name) == path and flags & os.O_RDWR:
            raise OSError(number, os.strerror(number))
        return real(name, flags, *mode, **where)

    monkeypatch.setattr(os, "open", opened)


class FakeMsvcrt(types.ModuleType):
    """Stands in for Windows' ``msvcrt``: records calls; refuses while ``held``."""

    LK_NBLCK = 2
    LK_UNLCK = 0

    def __init__(self) -> None:
        super().__init__("msvcrt")
        self.calls: list[tuple[int, int, int]] = []
        self.held = False

    def locking(self, fd: int, mode: int, nbytes: int) -> None:
        self.calls.append((os.lseek(fd, 0, os.SEEK_CUR), mode, nbytes))
        if mode == self.LK_NBLCK and self.held:
            raise PermissionError(13, "locked")


def test_the_windows_locker_locks_one_byte_past_what_the_file_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeMsvcrt()
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    locker = WindowsLocker()
    path = tmp_path / LOCK_FILE
    lock = take_lock(path, locker=locker)
    assert fake.calls == [(WindowsLocker.AT, FakeMsvcrt.LK_NBLCK, 1)]
    assert path.read_text() == str(os.getpid())  # a locked byte could not be read (#833)
    lock.release()
    assert fake.calls[-1] == (WindowsLocker.AT, FakeMsvcrt.LK_UNLCK, 1)
    fake.held = True
    assert is_held(path, locker=locker)
    with pytest.raises(BlockingIOError):
        take_lock(path, locker=locker)


def test_the_locker_follows_the_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    if os.name == "posix":  # Windows has no fcntl to import
        assert isinstance(default_locker("posix"), PosixLocker)
    monkeypatch.setitem(sys.modules, "msvcrt", FakeMsvcrt())  # Windows' module, faked
    assert isinstance(default_locker("nt"), WindowsLocker)


@pytest.mark.parametrize("number", [errno.EACCES, errno.EROFS, errno.EIO, errno.ESTALE])
def test_a_lock_file_that_cannot_be_removed_is_left_and_the_lock_is_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    """Review of #900: the run is final by then, and an error would hide its end."""
    path = tmp_path / LOCK_FILE
    lock = take_lock(path)

    def refuse(_path: Path) -> None:
        raise OSError(number, os.strerror(number))

    monkeypatch.setattr(files, "remove", refuse)
    lock.release(remove=True)
    assert path.exists() and not is_held(path)


@pytest.mark.skipif(os.name == "nt", reason="flock")
def test_a_lock_whose_system_calls_fail_is_let_go_of_all_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Failing(PosixLocker):
        def unlock(self, fd: int) -> None:
            os.close(fd)  # so that the close fails too
            raise OSError(errno.ESTALE, "Stale file handle")

    path = tmp_path / LOCK_FILE
    take_lock(path, locker=Failing()).release()
    assert not is_held(path)


@pytest.mark.parametrize("call", ["ftruncate", "write"])
def test_a_lock_file_that_cannot_be_written_is_not_held_for_good(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    """Second review of #812: the descriptor leaked, its lock with it."""

    def full(*_: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    path = tmp_path / LOCK_FILE
    with monkeypatch.context() as patch:
        patch.setattr(os, call, full)
        with pytest.raises(OSError, match="No space left"):
            take_lock(path)
    assert not is_held(path)


@pytest.mark.parametrize("number", [errno.EROFS, errno.EACCES])
def test_a_lock_that_may_only_be_read_still_says_whether_it_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    path = tmp_path / LOCK_FILE
    lock = take_lock(path)
    refuse_writing(monkeypatch, path, number)
    assert is_held(path)
    lock.release()
    assert not is_held(path)


def test_a_lock_that_cannot_be_looked_at_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / LOCK_FILE
    take_lock(path).release()
    refuse_writing(monkeypatch, path, errno.EIO)
    with pytest.raises(OSError):
        is_held(path)


@pytest.mark.skipif(os.name == "nt", reason="flock")
def test_a_file_open_to_read_on_nfs_is_asked_for_a_shared_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """NFS refuses an exclusive lock on one with EBADF."""
    import fcntl

    path = tmp_path / LOCK_FILE
    lock, real = take_lock(path), fcntl.flock

    def nfs(fd: int, how: int) -> None:
        if how & fcntl.LOCK_EX:
            raise OSError(errno.EBADF, "Bad file descriptor")
        real(fd, how)

    monkeypatch.setattr(fcntl, "flock", nfs)
    assert is_held(path)
    lock.release()
    assert not is_held(path)
