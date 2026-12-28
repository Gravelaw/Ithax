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

``silent`` asks many folders with a few threads: one more thread whenever none has come back
for a moment, up to ``MOST_AT_ONCE`` beside those that wait for a silent folder.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Collection
from pathlib import Path

__all__ = ["ANSWERED_S", "LIMIT_S", "MOST_AT_ONCE", "FolderChecks", "FolderSilent"]

#: How long a folder may take to answer (proposed).
LIMIT_S = 3.0
#: How long an answer stands, so that one request asks once (proposed).
ANSWERED_S = 1.0
#: The threads that ask at once, those of silent folders not counted.
MOST_AT_ONCE = 8
#: How long to wait for a folder before another thread asks the next one meanwhile.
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
        #: When a thread began to ask; ``None`` while it waits for one.
        self.begun: float | None = None
        self.answered = threading.Event()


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

    def _question(self, folder: Path) -> tuple[_Question, bool]:
        """The question to ``folder`` under way, and whether the caller is to ask it."""
        with self._lock:
            question = self._under_way.get(folder)
            if question is not None:
                return question, False
            question = self._under_way[folder] = _Question()
            return question, True

    def _put(self, folder: Path, question: _Question) -> None:
        """Asks ``question``, in the thread that may have to wait."""
        try:
            _ask(folder)
        finally:
            with self._lock:
                del self._under_way[folder]
                self._answered[folder] = time.monotonic()
            question.answered.set()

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
        waiting: dict[Path, _Question] = {}
        mine: list[tuple[Path, _Question]] = []
        for folder in dict.fromkeys(folders):
            if self._answered_lately(folder):
                continue
            question, first = self._question(folder)
            waiting[folder] = question
            if first:
                mine.append((folder, question))
        mine.reverse()  # taken from the end, in the order given
        return self._waited(waiting, mine)

    def _walk(self, mine: list[tuple[Path, _Question]]) -> None:
        while True:  # bound: each turn takes one of ``mine``
            with self._lock:
                if not mine:
                    return
                folder, question = mine.pop()
            question.begun = time.monotonic()
            self._put(folder, question)

    def _waited(
        self, waiting: dict[Path, _Question], mine: list[tuple[Path, _Question]]
    ) -> set[Path]:
        """The folders of ``waiting`` that are silent, while threads ask ``mine``."""
        unanswered: set[Path] = set()
        threads = 0
        while waiting:  # bound: each question answers, or is older than LIMIT_S
            now = time.monotonic()
            for folder, question in list(waiting.items()):
                if question.answered.is_set():
                    del waiting[folder]
                elif question.begun is not None and now - question.begun >= LIMIT_S:
                    unanswered.add(folder)
                    del waiting[folder]
            if mine and threads - len(unanswered) < MOST_AT_ONCE:
                threads += 1
                self._walk_beside(mine)
            if waiting:
                next(iter(waiting.values())).answered.wait(_MOMENT_S)
        return unanswered

    def _walk_beside(self, mine: list[tuple[Path, _Question]]) -> None:
        walk = threading.Thread(target=self._walk, args=(mine,), name="folder-ask", daemon=True)
        try:
            walk.start()
        except RuntimeError:  # no thread to be had: nobody may wait for what none will ask
            self._walk(mine)
