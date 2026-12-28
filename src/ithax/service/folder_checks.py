"""Looking at a project's folder without waiting for ever for one that does not answer (spec 3
"Service rules"; #844).

A folder on a network drive that has gone, or on a USB stick that was pulled, can hold every
read of it for minutes or for good, and a thread that waits there cannot be stopped. The
service answers its requests from 40 threads, so a few looks at such a folder would leave none
for the other projects.

``FolderChecks.run`` therefore makes each look in a thread of its own and waits for it only so
long: ``FolderSilent`` then says that the folder does not answer. While a look at a folder is
older than the limit, no further one is begun: the answer is ``FolderSilent`` at once. So a
folder keeps at most the threads begun within one limit, and it is used again as soon as the
oldest look comes back.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

__all__ = ["LISTED_S", "USED_S", "FolderChecks", "FolderLook", "FolderSilent"]

#: How long the list of projects waits for all their folders together (proposed).
LISTED_S = 2.0
#: How long a use of one project waits for its folder (proposed): longer, since a save under
#: way there is waited for too.
USED_S = 10.0


class FolderSilent(Exception):
    """The folder gave no answer within the limit."""

    def __init__(self, folder: Path) -> None:
        super().__init__(str(folder))
        self.folder = folder


class FolderLook[T]:
    """One look at a folder, under way in its own thread."""

    def __init__(self, checks: FolderChecks, folder: Path, step: Callable[[], T]) -> None:
        self._checks = checks
        self.folder = folder
        self._step = step
        self._ended = threading.Event()
        self._found: list[T] = []
        self._raised: Exception | None = None
        self.begun = time.monotonic()

    def go(self) -> None:
        """Makes the look, and keeps what it found or raised."""
        try:
            self._found.append(self._step())
        except Exception as error:  # raised again in the caller's thread, by ``answer``
            self._raised = error
        finally:
            self._checks.ended(self)
            self._ended.set()

    def answer(self, until: float) -> T:
        """What the look found; ``FolderSilent`` when it has not ended by ``until``
        (``time.monotonic``)."""
        if not self._ended.wait(max(until - time.monotonic(), 0.0)):
            raise FolderSilent(self.folder)
        if self._raised is not None:
            raise self._raised
        return self._found[0]


class FolderChecks:
    """The looks at project folders that are under way."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._under_way: dict[Path, list[FolderLook[Any]]] = {}

    def begin[T](self, folder: Path, step: Callable[[], T], limit_s: float) -> FolderLook[T]:
        """``step``, which looks at ``folder``, begun; ``FolderSilent`` when an earlier look
        there has been waiting for ``limit_s`` already."""
        look = FolderLook(self, folder, step)
        with self._lock:
            waiting = self._under_way.setdefault(folder, [])
            if waiting and look.begun - waiting[0].begun >= limit_s:
                raise FolderSilent(folder)
            waiting.append(look)
        try:
            threading.Thread(target=look.go, name="folder-look", daemon=True).start()
        except RuntimeError:  # no thread to be had: nothing of it stays behind
            self.ended(look)
            raise FolderSilent(folder) from None
        return look

    def ended(self, look: FolderLook[Any]) -> None:
        """Forgets ``look``, which has come back."""
        with self._lock:
            waiting = self._under_way[look.folder]
            waiting.remove(look)
            if not waiting:
                del self._under_way[look.folder]

    def run[T](self, folder: Path, step: Callable[[], T], limit_s: float = USED_S) -> T:
        """What ``step`` finds in ``folder``, or raises; ``FolderSilent`` after ``limit_s``."""
        return self.begin(folder, step, limit_s).answer(time.monotonic() + limit_s)
