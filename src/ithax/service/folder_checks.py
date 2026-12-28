"""Asking a project's folder whether it answers, before a request reads it (spec 3 "Service
rules"; #844).

A folder on a network drive that has gone, or on a USB stick that was pulled, can hold every
read of it for minutes or for good, and a thread that waits there cannot be stopped. The
service answers its requests from 40 threads, so a few looks at such a folder would leave none
for the other projects.

``FolderChecks`` therefore asks first, with one small read made in another thread, and waits
for it only so long: ``FolderSilent`` says that the folder does not answer. A folder has at
most one question under way, which everyone who asks meanwhile shares; while it is older than
the limit the folder is silent at once, and it answers again as soon as that read comes back.
Only this question decides that a folder is silent, never how long the work in it takes: a long
save or a thousand runs to read are waited for.

``silent`` asks many folders with a few threads, and with one more for each that waits: no folder
stands in the queue behind one that does not answer.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Collection
from pathlib import Path

__all__ = ["ANSWERED_S", "LIMIT_S", "MOST_AT_ONCE", "FolderChecks", "FolderSilent"]

#: How long a folder may take to answer (proposed): a disk that sleeps needs some seconds.
LIMIT_S = 5.0
#: How long an answer stands, so that one request asks once (proposed).
ANSWERED_S = 1.0
#: The threads of one request that ask at once, those that have waited ``_WAITS_S`` not counted.
MOST_AT_ONCE = 8
_WAITS_S = 0.1
#: How often a request looks what has been answered.
_MOMENT_S = 0.02

#: The file whose first byte is read: a drive may still know a folder's name and give no file.
_ASKED = "project.json"


class FolderSilent(Exception):
    """The folder gave no answer within the limit."""

    def __init__(self, folder: Path) -> None:
        super().__init__(str(folder))
        self.folder = folder


class _Question:
    """One question to a folder, under way in some thread."""

    def __init__(self) -> None:
        self.begun = time.monotonic()
        self.answered = threading.Event()

    def waits(self, than_s: float) -> bool:
        """Whether it has had no answer for ``than_s``."""
        return not self.answered.is_set() and time.monotonic() - self.begun >= than_s


def _ask(folder: Path) -> None:
    """Reads a byte in ``folder``; any answer of the system counts, a refusal too."""
    with contextlib.suppress(OSError, ValueError), (folder / _ASKED).open("rb") as file:
        file.read(1)


class FolderChecks:
    """The questions to project folders that are under way, and the last answers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._under_way: dict[Path, _Question] = {}
        self._answered: dict[Path, float] = {}

    def _answered_lately(self, folder: Path) -> bool:
        now = time.monotonic()
        with self._lock:
            for each in [path for path, at in self._answered.items() if now - at >= ANSWERED_S]:
                del self._answered[each]
            return folder in self._answered

    def ask(self, folder: Path) -> None:
        """Returns once ``folder`` answers; ``FolderSilent`` when it does not in time."""
        if self.silent([folder]):
            raise FolderSilent(folder)

    def silent(self, folders: Collection[Path]) -> set[Path]:
        """Those of ``folders`` that do not answer."""
        waiting = [each for each in dict.fromkeys(folders) if not self._answered_lately(each)]
        left = waiting[::-1]  # taken from the end, in the order given
        asked: dict[Path, _Question] = {}
        silent: set[Path] = set()
        while waiting:  # bound: each folder is asked at once or soon, and has LIMIT_S from then
            with self._lock:
                busy = [each for each in asked.values() if not each.waits(_WAITS_S)]
                more = bool(left) and (
                    sum(not each.answered.is_set() for each in busy) < MOST_AT_ONCE
                )
            if more and not self._walk_beside(left, asked):
                return silent | set(waiting)  # no thread to be had, so none has answered
            with self._lock:
                begun = dict(asked)
            silent |= {each for each in waiting if each in begun and begun[each].waits(LIMIT_S)}
            waiting = [
                each
                for each in waiting
                if each not in silent and not (each in begun and begun[each].answered.is_set())
            ]
            first = next((begun[each] for each in waiting if each in begun), None)
            if waiting:
                (first.answered if first else threading.Event()).wait(_MOMENT_S)
        return silent

    def _walk_beside(self, left: list[Path], asked: dict[Path, _Question]) -> bool:
        """Asks the folders ``left`` in another thread; whether one could be started."""
        walk = threading.Thread(target=self._walk, args=(left, asked), name="ask", daemon=True)
        try:
            walk.start()
        except RuntimeError:
            with self._lock:
                left.clear()
            return False
        return True

    def _walk(self, left: list[Path], asked: dict[Path, _Question]) -> None:
        """Asks the folders ``left`` one after another, each unless another thread is asking
        it, and notes its question in ``asked``."""
        while True:  # bound: each turn takes one of ``left``
            with self._lock:
                if not left:
                    return
                folder = left.pop()
                question = self._under_way.get(folder)
                asked[folder] = question or _Question()
                if question is not None:
                    continue
                question = self._under_way[folder] = asked[folder]
            self._put(folder, question)

    def _put(self, folder: Path, question: _Question) -> None:
        """Asks ``question``, in the thread that may have to wait."""
        try:
            _ask(folder)
        finally:
            with self._lock:
                del self._under_way[folder]
                # An error that comes late is no answer: a drive that is gone gives those.
                if not question.waits(LIMIT_S):
                    self._answered[folder] = time.monotonic()
                question.answered.set()
