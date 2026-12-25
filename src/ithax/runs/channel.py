"""The pipe between the service and a run's child process (#565).

Every read and write of it is here, for one reason: a child runs an engine, so it can stop at
any point, half-way through a message included, and a read or a write of a pipe then waits
for as long as it does. The service must not wait with it, since it is the service that ends
the child at the run's limits or on a cancel. So ``ChildLink``, the service's end, reads and
writes in threads of its own, and the loop that watches the child only ever takes what has
arrived, with a time limit (``take``), or leaves something to be sent (``give``). The threads
end when the child does.

A child may wait on its own end (``receive_task``, ``send``): the service ends it.

What the service sends is pickled, what a child sends is a ``Report``, JSON the service checks
(``ithax.runs.reports``).
"""

from __future__ import annotations

import contextlib
import queue
import threading
from multiprocessing.connection import Connection
from multiprocessing.context import SpawnContext
from multiprocessing.reduction import ForkingPickler
from typing import Any

from ithax.runs.reports import MAX_REPORT_BYTES, Report, UnreadableReport, decode, encode

__all__ = ["ChildLink", "receive_task", "send"]

#: How many messages may wait to be taken; a child that sends more waits.
_MAX_WAITING = 100
#: How often a thread with nowhere to put a message looks whether the link was closed.
_LOOK_S = 0.1


def send(connection: Connection, report: Report) -> None:
    """A child's message; ``ValueError`` for a fraction JSON cannot hold."""
    connection.send_bytes(encode(report))


def receive_task(connection: Connection) -> Any:  # noqa: ANN401 - whatever the service gave
    """What the service gave a child next: its task, or an answer to what it asked."""
    return connection.recv()  # ends: the service gives it, or has ended (EOFError)


class ChildLink:
    """The service's end of the pipe to one child; ``theirs`` is the child's, to be passed to
    its process and then closed with ``started``."""

    def __init__(self, context: SpawnContext) -> None:
        self._ours, self.theirs = context.Pipe()
        self._arrived: queue.Queue[bytes | UnreadableReport | None] = queue.Queue(_MAX_WAITING)
        self._to_send: queue.Queue[bytes | None] = queue.Queue()
        self._closed = threading.Event()
        self._ended = False
        self._threads: list[threading.Thread] = []

    def started(self) -> None:
        """The child has its end: closes this process's copy, so that the pipe ends with the
        child, and starts reading and writing."""
        self.theirs.close()
        for body in (self._read, self._write):
            thread = threading.Thread(target=body, name="ithax-child-link", daemon=True)
            thread.start()
            self._threads.append(thread)

    def give(self, task: object) -> None:
        """Leaves ``task`` to be sent, pickled now; never waits for the child."""
        self._to_send.put(bytes(ForkingPickler.dumps(task)))

    def take(self, timeout_s: float) -> Report | None:
        """The next message, or ``None`` when none is whole within ``timeout_s``. ``EOFError``
        once the child has closed its end, ``UnreadableReport`` for what is not a report."""
        if self._ended:
            raise EOFError
        try:
            found = self._arrived.get(timeout=timeout_s)
        except queue.Empty:
            return None
        if isinstance(found, bytes):
            return decode(found)
        self._ended = True
        if found is None:
            raise EOFError
        try:
            raise found
        finally:
            # The error's traceback keeps this frame, so ``found`` would close a cycle, and
            # the frames that called this one, kept with it, hold the worker's event: the
            # cycle collector would free it at any later moment (#860; ``RunCancel``).
            del found

    def close(self, within_s: float) -> None:
        """Ends the link once the child has ended. A thread still waiting on a child that
        could not be ended keeps the pipe, and ends with it."""
        self._closed.set()
        self._to_send.put(None)
        self.theirs.close()
        for thread in self._threads:
            thread.join(within_s)
        if not any(thread.is_alive() for thread in self._threads):
            self._ours.close()

    def _read(self) -> None:
        found: bytes | UnreadableReport | None = b""
        while isinstance(found, bytes):  # bound: the pipe's end, which the child's end brings
            try:
                found = self._ours.recv_bytes(MAX_REPORT_BYTES)  # ends: with the child
            except (EOFError, ConnectionResetError):
                found = None
            except OSError as problem:  # too long, or cut off by the child's end
                found = UnreadableReport(f"a report cannot be read: {problem}")
            self._leave(found)

    def _leave(self, found: bytes | UnreadableReport | None) -> None:
        while not self._closed.is_set():
            with contextlib.suppress(queue.Full):
                self._arrived.put(found, timeout=_LOOK_S)
                return

    def _write(self) -> None:
        with contextlib.suppress(OSError):  # the child ended: the reader says so
            while (data := self._to_send.get()) is not None:  # ends: ``close`` puts None
                self._ours.send_bytes(data)  # ends: with the child
