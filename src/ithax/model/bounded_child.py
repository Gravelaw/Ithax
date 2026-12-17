"""A child process that decodes what a user supplies, within bounds (fourth review of PR #539;
`docs/decisions/2026-12-15-parquet-in-a-child-process.md`).

Third-party decoders (pyarrow's C++ for Parquet; later openpyxl and PySD) are not trusted in
the service's own process: a damaged file can abort them, or make them decode gigabytes.
``run_child`` runs ``python -I -m <module>`` with the bytes on standard input and reads its
answer, with every resource bounded in one place:

- **memory**: the child limits its own data segment (``RLIMIT_DATA``, heap and private
  mappings) with ``limit_self`` before it reads anything. Not ``RLIMIT_AS``: an allocator that
  reserves address space ahead of use (mimalloc, Arrow's default) and each extra thread make
  address space far exceed use, so an address-space limit refused honest files depending on
  the machine's core count. The child's environment also picks the system allocator for
  Arrow and pins Arrow's threads (``CHILD_ENVIRONMENT``);
- **time**: the parent ends the child after ``wall_seconds``, and the child limits its own
  processor time (``RLIMIT_CPU``) so it cannot run on if the parent is killed; on Linux it
  also dies with its parent (``PR_SET_PDEATHSIG``);
- **answer**: the parent reads at most ``answer_bytes`` of standard output and
  ``error_bytes`` of standard error; more ends the child.

Any end but a complete answer and exit status 0 is ``ChildFailed``, which the caller turns
into its own refusal.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Literal

__all__ = ["CHILD_ENVIRONMENT", "ChildFailed", "ChildLimits", "limit_self", "run_child"]

#: The child's environment beside the parent's: Arrow's system allocator, which reserves no
#: address space ahead of use, and two threads for Arrow and for OpenMP-based libraries.
CHILD_ENVIRONMENT: Mapping[str, str] = {
    "ARROW_DEFAULT_MEMORY_POOL": "system",
    "OMP_NUM_THREADS": "2",
    "ARROW_IO_THREADS": "2",
}

#: How long the parent waits for its reader threads once the child has ended or been ended.
_DRAIN_S = 5.0
_CHUNK = 1 << 16


@dataclass(frozen=True)
class ChildLimits:
    """The bounds of one child: its data segment, its processor and wall time, and the most
    of its standard output and standard error the parent reads."""

    memory_bytes: int
    cpu_seconds: int
    wall_seconds: float
    answer_bytes: int
    error_bytes: int = 1 << 16

    def arguments(self) -> list[str]:
        """What the child is told, for ``limit_self``."""
        return ["--memory", str(self.memory_bytes), "--cpu", str(self.cpu_seconds)]


class ChildFailed(Exception):
    """The child gave no answer: it could not start, ran out of time, answered more than
    allowed, or ended with another status (an abort, a signal, a limit). ``details`` holds
    the end of its standard error, for the log only."""

    def __init__(
        self, reason: Literal["start", "time", "answer", "exit"], details: str = ""
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.details = details


def limit_self(memory_bytes: int, cpu_seconds: int) -> None:
    """In the child, first: limits its data segment and processor time where the platform
    has ``resource``, and on Linux ends it with its parent."""
    try:
        import resource
    except ImportError:  # pragma: no cover - Windows has no resource module (B4)
        return
    resource.setrlimit(resource.RLIMIT_DATA, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
    if sys.platform.startswith("linux"):
        parent = os.getppid()
        with contextlib.suppress(OSError, AttributeError):
            libc = ctypes.CDLL(None, use_errno=True)
            libc.prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
        if os.getppid() != parent:  # pragma: no cover - the parent died in between
            os._exit(1)


def _read(stream: IO[bytes], cap: int, into: bytearray, over: Callable[[], None]) -> None:
    """Reads ``stream`` into ``into`` until it closes, or until it holds more than ``cap``
    bytes, when it calls ``over`` (which ends the child)."""
    while True:  # bound: the stream's end, or cap + one chunk bytes
        chunk = stream.read(_CHUNK)
        if not chunk:
            return
        into += chunk
        if len(into) > cap:
            over()
            return


def _end(child: subprocess.Popen[bytes]) -> None:
    """Ends the child and anything it started (its own session)."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(child.pid, signal.SIGKILL)


def _write(stream: IO[bytes], data: bytes) -> None:
    with contextlib.suppress(BrokenPipeError, OSError):
        stream.write(data)
    with contextlib.suppress(BrokenPipeError, OSError):
        stream.close()


def run_child(module: str, arguments: Sequence[str], data: bytes, limits: ChildLimits) -> bytes:
    """The answer of ``python -I -m module *arguments *limits`` given ``data`` on standard
    input, within ``limits``; ``ChildFailed`` for anything else."""
    command = [sys.executable, "-I", "-m", module, *arguments, *limits.arguments()]
    try:
        child = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, **CHILD_ENVIRONMENT},
            start_new_session=True,
        )
    except OSError as failed:
        raise ChildFailed("start", str(failed)) from None
    assert child.stdin and child.stdout and child.stderr
    answer, errors = bytearray(), bytearray()
    over = threading.Event()

    def too_much() -> None:
        over.set()
        _end(child)

    threads = [
        threading.Thread(target=_write, args=(child.stdin, data), daemon=True),
        threading.Thread(
            target=_read, args=(child.stdout, limits.answer_bytes, answer, too_much), daemon=True
        ),
        threading.Thread(
            target=_read, args=(child.stderr, limits.error_bytes, errors, too_much), daemon=True
        ),
    ]
    for thread in threads:
        thread.start()
    timed_out = False
    try:
        child.wait(timeout=limits.wall_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _end(child)
        child.wait(timeout=_DRAIN_S)  # ends: SIGKILL cannot be caught
    finally:
        for thread in threads:
            thread.join(_DRAIN_S)
        for stream in (child.stdout, child.stderr):
            with contextlib.suppress(OSError):
                stream.close()
    details = bytes(errors[-2000:]).decode("utf-8", "replace")
    if timed_out:
        raise ChildFailed("time", details)
    if over.is_set():
        raise ChildFailed("answer", details)
    if child.returncode != 0:
        raise ChildFailed("exit", f"status {child.returncode}: {details}")
    return bytes(answer)
