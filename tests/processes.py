"""Whether a process the tests started has ended, read from ``/proc``, in one place (#389).

A process can exit between the open of ``/proc/<pid>/stat`` and its read, and the read then
raises ``ProcessLookupError`` (ESRCH): #185 found it in one copy of this check, and #389 in
another that still lacked it. ``tests/test_conventions.py`` fails on a read of
``/proc/<pid>/stat`` anywhere in ``tests`` but here, and on a clean-up ``os.kill`` that
does not allow for the process having gone.
"""

import contextlib
import ctypes
import errno
import os
import signal
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

#: A signal that no process outlives: Windows has no SIGKILL, and there SIGTERM is one.
KILL = getattr(signal, "SIGKILL", signal.SIGTERM)


#: How ``os.abort`` ends a process: by SIGABRT, or on Windows with STATUS_STACK_BUFFER_OVERRUN.
ABORTED = -signal.SIGABRT if os.name == "posix" else 0xC0000409


def _ended_on_windows(pid: int) -> bool:
    kernel32: Any = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined,unused-ignore]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return True
    try:
        return bool(kernel32.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0)
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def runs_as(process: subprocess.Popen[bytes] | subprocess.Popen[str], pid: int) -> bool:
    """Whether ``pid``, as the program of ``process`` gives it, is that process. The
    ``python.exe`` of a Windows environment starts the real Python as a child, whose id
    differs."""
    return pid == process.pid or os.name == "nt"


def process_ended(pid: int) -> bool:
    """Whether ``pid`` has ended: gone, gone while its ``stat`` was read, or a zombie no
    one has reaped yet."""
    if os.name == "nt":
        return _ended_on_windows(pid)
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except (FileNotFoundError, ProcessLookupError):
        return True
    return stat[stat.rindex(")") + 2] == "Z"


def process_alive(pid: int) -> bool:
    """Whether ``pid`` still runs."""
    return not process_ended(pid)


def kill_quietly(pid: int, number: int) -> None:
    """Send signal ``number`` to ``pid`` in a clean-up, where it may already have gone."""
    # Windows says "access is denied" or "the parameter is incorrect" of one that has ended.
    with contextlib.suppress(OSError if os.name == "nt" else ProcessLookupError):
        os.kill(pid, number)


def processes_naming(text: str, *also: str) -> list[int]:
    """The live processes whose command line holds ``text`` and each of ``also``."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes()
            state = (entry / "stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            continue
        if all(part.encode() in command for part in (text, *also)) and state != "Z":
            found.append(int(entry.name))
    return found


def unreadable_processes(
    monkeypatch: pytest.MonkeyPatch,
    code: int = errno.EMFILE,
    now: Callable[[], bool] = lambda: True,
) -> None:
    """While ``now()``, reading any file of a process in ``/proc`` fails with ``code`` (no
    descriptor left, unless given); listing ``/proc`` still works."""
    original = Path.read_text

    def read_text(path: Path, *arguments: Any, **options: Any) -> str:
        if path.parts[1:2] == ("proc",) and now():
            raise OSError(code, os.strerror(code))
        return original(path, *arguments, **options)

    monkeypatch.setattr(Path, "read_text", read_text)
