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
  also dies with its parent (``PR_SET_PDEATHSIG``). Its threads (``CHILD_THREADS`` and the
  Python thread) use more processor time than wall time, so the processor limit is theirs
  times the wall limit, and is reached only when the parent is gone; a child it ends is
  ``ChildFailed("time")`` all the same (fifth review of PR #539);
- **on Windows** the child's own job object sets the same two limits, on the memory it commits and
  on its processor time (``ithax.windows``; #833);
- **answer**: the parent reads at most ``answer_bytes`` of standard output and
  ``error_bytes`` of standard error; more ends the child. A long answer goes into a file of the
  parent instead (``into``), and the child counts what it writes there;
- **number**: at most ``allow_children``'s count run at once, whoever asks; the next reads
  wait in line, in order, for at most ``TURN_WAIT_S`` (#655;
  `docs/decisions/2026-12-23-decode-children-at-once.md`). Who runs a child holds its turn
  and waits for no lock and no other turn, so the line always moves. A read this process
  makes itself, a CSV's, takes the one turn of a line of its own (``own_turn``), under the
  same rules;
- **life**: a child runs in a session of its own, so the service ends the ones still running
  itself when it stops, on every platform (``end_children``; #638).

Any end but a complete answer and exit status 0 is ``ChildFailed``, which the caller turns
into its own refusal; an end by the service's stop is ``ChildrenEnded``, which no reader
catches, since it says nothing of what was read.
"""

from __future__ import annotations

import contextlib
import ctypes
import math
import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Literal

from ithax import windows

__all__ = [
    "CHILD_ENVIRONMENT",
    "CHILD_THREADS",
    "MOST_CHILDREN",
    "MOST_WAITING",
    "TURN_WAIT_S",
    "ChildFailed",
    "ChildLimits",
    "ChildrenEnded",
    "allow_children",
    "children_for",
    "end_children",
    "limit_self",
    "own_turn",
    "run_child",
]

#: The threads the child's decoders may use beside its Python thread.
CHILD_THREADS = 2
#: The child's environment beside the parent's: Arrow's system allocator, which reserves no
#: address space ahead of use, and ``CHILD_THREADS`` threads for Arrow and for OpenMP-based
#: libraries.
CHILD_ENVIRONMENT: Mapping[str, str] = {
    "ARROW_DEFAULT_MEMORY_POOL": "system",
    "OMP_NUM_THREADS": str(CHILD_THREADS),
    "ARROW_IO_THREADS": str(CHILD_THREADS),
}
#: Processor time the child has beyond its threads' share of the wall limit: its start.
_CPU_GRACE_S = 10

#: The most children at once, whatever the machine's memory: each keeps up to three threads busy.
MOST_CHILDREN = 4
#: How long a read waits for its turn: more than the longest read takes to end or be ended, so
#: one that is first in line when it joins always gets one.
TURN_WAIT_S = 330.0
#: The most reads that wait, in both lines together: each holds one of the 40 threads that
#: serve every request.
MOST_WAITING = 16
#: A machine reports this share of its nominal memory, or more (as ``service.hardware``).
_MEMORY_SHARE = 0.9

#: How long the parent waits for its reader threads once the child has ended or been ended.
_DRAIN_S = 5.0
_CHUNK = 1 << 16


@dataclass(frozen=True)
class ChildLimits:
    """The bounds of one child: its data segment, its wall time (and from it its processor
    time), and the most of its standard output and standard error the parent reads."""

    memory_bytes: int
    wall_seconds: float
    answer_bytes: int
    error_bytes: int = 1 << 16

    @property
    def cpu_seconds(self) -> int:
        """The child's processor time: each of its threads busy for the whole wall limit."""
        return math.ceil(self.wall_seconds * (CHILD_THREADS + 1)) + _CPU_GRACE_S

    def arguments(self) -> list[str]:
        """What the child is told, for ``limit_self``."""
        return ["--memory", str(self.memory_bytes), "--cpu", str(self.cpu_seconds)]


class ChildFailed(Exception):
    """The child gave no answer: its turn did not come (``busy``) or it could not start, and
    nothing was read; it ran out of time, answered more than allowed, or ended with another
    status (an abort, a signal, a limit), which ``status`` holds. ``details`` holds the end of
    its standard error, for the log only."""

    def __init__(
        self,
        reason: Literal["busy", "start", "time", "answer", "exit"],
        details: str = "",
        status: int | None = None,
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.details = details
        self.status = status


class ChildrenEnded(Exception):
    """The child was ended, or not started, because the service is stopping
    (``end_children``). Not a ``ChildFailed``: a caller takes that for the fault of what the
    child read, and this says nothing of it (second review of PR #685)."""


def limit_self(memory_bytes: int, cpu_seconds: int) -> None:
    """In the child, first: limits its data segment and processor time where the platform
    has ``resource``, never above a hard limit it inherited, and on Linux ends it with its
    parent. On Windows a job of its own sets both, and the parent's job ends it."""
    try:
        import resource
    except ImportError:  # pragma: no cover - Windows
        windows.limit_this_process(memory_bytes, cpu_seconds)
        return
    for kind, soft, hard in (
        (resource.RLIMIT_DATA, memory_bytes, memory_bytes),
        (resource.RLIMIT_CPU, cpu_seconds, cpu_seconds + 1),
    ):
        inherited = resource.getrlimit(kind)[1]
        if inherited != resource.RLIM_INFINITY:
            soft, hard = min(soft, inherited), min(hard, inherited)
        if kind == resource.RLIMIT_CPU and soft >= hard > 1:
            # A second under the hard limit, so the end is SIGXCPU, the time refusal, and not
            # a bare SIGKILL (sixth review of PR #539).
            soft = hard - 1
        resource.setrlimit(kind, (soft, hard))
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
    """Ends the child and anything it started (its own session); where the platform has no
    process groups (Windows), the child and its job."""
    killpg = getattr(os, "killpg", None)
    with contextlib.suppress(ProcessLookupError, PermissionError):
        if killpg is None:
            windows.end(child.pid)
            child.kill()
        else:
            killpg(child.pid, signal.SIGKILL)


#: The children running now, for ``end_children`` and the count; held under ``_turn``, and so
#: is a child's start, so none is missed between its start and its entry here.
_running: set[subprocess.Popen[bytes]] = set()
#: Told of every change to ``_running``, ``_reading``, the lines and ``_allowed``.
_turn = threading.Condition()
#: The reads that wait to run a child, in order. ``end_children`` empties it, which is how a
#: read learns of the stop.
_line: deque[object] = deque()
#: The read this process makes itself now, if any, and those that wait to, in order; emptied
#: as ``_line`` is.
_reading: set[object] = set()
_own_line: deque[object] = deque()


@dataclass
class _Allowed:
    """How many children may run at once (``allow_children``)."""

    most: int = MOST_CHILDREN


_allowed = _Allowed()
#: Set by ``end_children``: this process starts no more children. A request's thread outlives
#: the serving, so it could start one after the last look (review of PR #685).
_ended = threading.Event()
#: How long ``end_children`` waits between two looks at what still runs.
_LOOK_S = 0.05


def children_for(memory: int | None, each: int) -> int:
    """How many children of ``each`` bytes may run at once on a machine of ``memory`` bytes:
    at most half of it (a run may take the other half), one where that is too little or not
    known, and never more than ``MOST_CHILDREN``."""
    if memory is None:
        return 1
    return min(MOST_CHILDREN, max(1, int(memory / _MEMORY_SHARE) // (2 * each)))


def allow_children(most: int | None = None) -> None:
    """Lets children start again after ``end_children``, at most ``most`` at once (``None``:
    as many as before): for a service that starts serving."""
    with _turn:
        _ended.clear()
        if most is not None:
            _allowed.most = most
        _turn.notify_all()


def end_children(wait_s: float) -> bool:
    """Ends every child running, each with its session, and lets no other start (``run_child``
    raises ``ChildrenEnded``) until ``allow_children``; returns once their readers have
    let go of them, at most ``wait_s`` later: whether all have. For the service's stop (#638):
    a child in a session of its own outlives its parent wherever there is no parent-death
    signal. Each reader gets ``ChildrenEnded``, those that wait for a turn at once."""
    deadline = time.monotonic() + wait_s
    with _turn:
        _ended.set()
        _line.clear()
        _own_line.clear()
        _turn.notify_all()
    while True:  # bound: deadline, wait_s
        with _turn:
            left = list(_running)
        for child in left:
            if child.returncode is None:
                _end(child)
        if not left or time.monotonic() >= deadline:
            return not left
        time.sleep(_LOOK_S)


#: The status of a child its processor limit ended: the signal ``RLIMIT_CPU`` sends first,
#: or on Windows the status its job gives it.
_OUT_OF_CPU = -getattr(signal, "SIGXCPU", 0) or windows.OUT_OF_TIME


def _write(stream: IO[bytes], data: bytes) -> None:
    with contextlib.suppress(BrokenPipeError, OSError):
        stream.write(data)
    with contextlib.suppress(BrokenPipeError, OSError):
        stream.close()


def _take_turn(line: deque[object], free: Callable[[], bool]) -> None:
    """Returns once the caller is first in ``line`` and a turn is ``free``, with ``_turn``
    held by the caller throughout, so the turn is the caller's until it lets go;
    ``ChildFailed("busy")`` when too many wait or the turn does not come, ``ChildrenEnded``
    when the service stops."""
    if _ended.is_set():
        raise ChildrenEnded
    waits = bool(line) or not free()
    if waits and len(_line) + len(_own_line) >= MOST_WAITING:
        raise ChildFailed("busy", f"{MOST_WAITING} reads wait already")
    place = object()
    line.append(place)

    def settled() -> bool:
        return place not in line or (line[0] is place and free())

    try:
        came = _turn.wait_for(settled, TURN_WAIT_S)
        if place not in line:
            raise ChildrenEnded
        if not came:
            raise ChildFailed("busy", f"no turn within {TURN_WAIT_S:g} s")
    finally:
        with contextlib.suppress(ValueError):
            line.remove(place)
        _turn.notify_all()  # the next is first now, and another turn may be free


@contextlib.contextmanager
def own_turn() -> Iterator[None]:
    """The one turn of the reads this process makes itself, held for the block: they share the
    interpreter's lock, so side by side they would take more memory and end no sooner. Waits,
    ``ChildFailed("busy")`` and ``ChildrenEnded`` as for a child's turn; a stop does not end
    the read itself. The block runs no child and waits for no lock."""
    reading = object()
    with _turn:
        _take_turn(_own_line, lambda: not _reading)
        _reading.add(reading)
    try:
        yield
    finally:
        with _turn:
            _reading.discard(reading)
            _turn.notify_all()


def _let_go(child: subprocess.Popen[bytes]) -> None:
    """Gives the child's turn to the next, once the child has ended: one whose reader failed
    (no thread could start) is ended here."""
    if child.poll() is None:
        _end(child)
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(timeout=_DRAIN_S)  # ends: SIGKILL cannot be caught
        for stream in (child.stdin, child.stdout, child.stderr):
            with contextlib.suppress(OSError):
                if stream is not None:
                    stream.close()
    windows.end(child.pid)
    with _turn:
        _running.discard(child)
        _turn.notify_all()


def run_child(
    module: str,
    arguments: Sequence[str],
    data: bytes,
    limits: ChildLimits,
    into: IO[bytes] | None = None,
) -> bytes:
    """The answer of ``python -I -m module *arguments *limits`` given ``data`` on standard
    input, within ``limits``, once its turn comes; ``ChildFailed`` for anything else, and
    ``ChildrenEnded`` when the service's stop ended the child or let none start. With ``into``,
    a file of the system's, the child's standard output is that file and the answer is empty
    (#606)."""
    command = [sys.executable, "-I", "-m", module, *arguments, *limits.arguments()]
    try:
        with _turn:
            _take_turn(_line, lambda: len(_running) < _allowed.most)
            child = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE if into is None else into,
                stderr=subprocess.PIPE,
                env={**os.environ, **CHILD_ENVIRONMENT},
                start_new_session=True,
            )
            windows.contain(child.pid)
            _running.add(child)
    except OSError as failed:
        raise ChildFailed("start", str(failed)) from None
    try:
        return _answer(child, data, limits)
    except ChildFailed:
        if _ended.is_set():
            raise ChildrenEnded from None
        raise
    finally:
        _let_go(child)


def _start_reader(thread: threading.Thread, child: subprocess.Popen[bytes]) -> None:
    """Starts ``thread`` for a pipe of ``child``; when it cannot, the child is ended, so that
    the threads already started end too, and it is ``ChildFailed("start")`` as for a child that
    cannot start (#725)."""
    try:
        thread.start()
    except RuntimeError as failed:
        _end(child)
        child.wait(timeout=_DRAIN_S)  # ends: SIGKILL cannot be caught
        raise ChildFailed("start", str(failed)) from None


def _answer(child: subprocess.Popen[bytes], data: bytes, limits: ChildLimits) -> bytes:
    """What ``child`` answers to ``data``; it has ended when this returns or raises."""
    assert child.stdin and child.stderr
    streams = [stream for stream in (child.stdin, child.stdout, child.stderr) if stream]
    answer, errors = bytearray(), bytearray()
    over = threading.Event()

    def too_much() -> None:
        over.set()
        _end(child)

    threads = [
        threading.Thread(target=_write, args=(child.stdin, data), daemon=True),
        threading.Thread(
            target=_read, args=(child.stderr, limits.error_bytes, errors, too_much), daemon=True
        ),
    ]
    if child.stdout is not None:
        reading = (child.stdout, limits.answer_bytes, answer, too_much)
        threads.append(threading.Thread(target=_read, args=reading, daemon=True))
    started: list[threading.Thread] = []
    timed_out = False
    try:
        for thread in threads:
            _start_reader(thread, child)
            started.append(thread)
        child.wait(timeout=limits.wall_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _end(child)
        child.wait(timeout=_DRAIN_S)  # ends: SIGKILL cannot be caught
    finally:
        for thread in started:
            thread.join(_DRAIN_S)
        for stream in streams:
            with contextlib.suppress(OSError):
                stream.close()
    details = bytes(errors[-2000:]).decode("utf-8", "replace")
    if timed_out or child.returncode == _OUT_OF_CPU:
        raise ChildFailed("time", details)
    if over.is_set():
        raise ChildFailed("answer", details)
    if child.returncode != 0:
        raise ChildFailed("exit", f"status {child.returncode}: {details}", child.returncode)
    return bytes(answer)
