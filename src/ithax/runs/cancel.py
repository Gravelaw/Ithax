"""A run's cancel token, shared with a spawned worker only while the worker runs (#298).

The run keeps its own flag, a ``threading.Event``. A worker in another process needs a
``multiprocessing`` event, which holds a named semaphore registered with the multiprocessing
resource tracker. A run object can end up in a reference cycle (a callback stored on an
object the run holds), and on Python 3.12 the cycle collector can then finalize the event
while the resource tracker is registering another semaphore, which raises
``ReentrantCallError`` as an unraisable exception. So the process event exists only for
the duration of ``for_worker``: it is created there, set if the run was already cancelled,
and released when the block ends, freed by reference count rather than by the collector.
"""

from __future__ import annotations

import multiprocessing
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from multiprocessing.synchronize import Event as ProcessEvent

__all__ = ["RunCancel"]


class RunCancel:
    """Set when the run is to stop. ``is_set`` and ``set`` are safe from any thread."""

    def __init__(self) -> None:
        self._flag = threading.Event()
        self._lock = threading.Lock()
        self._shared: ProcessEvent | None = None

    def is_set(self) -> bool:
        return self._flag.is_set()

    def set(self) -> None:
        """Sets the flag, and the event of the worker running now, if there is one."""
        with self._lock:
            self._flag.set()
            if self._shared is not None:
                self._shared.set()

    @contextmanager
    def for_worker(self) -> Iterator[ProcessEvent]:
        """A spawn-context event for one worker: already set when the run was cancelled,
        and set by ``set`` until the block ends."""
        shared = multiprocessing.get_context("spawn").Event()
        with self._lock:
            if self._flag.is_set():
                shared.set()
            self._shared = shared
        try:
            yield shared
        finally:
            with self._lock:
                self._shared = None
