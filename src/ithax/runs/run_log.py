"""A run's ``log.txt`` and the one way a line gets into it (third review of #686;
``tests/test_conventions.py``)."""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from ithax.runs.manifest import utc_text

__all__ = ["RUN_LOG_FILE", "RunLog"]

#: A run's log, in its folder.
RUN_LOG_FILE = "log.txt"


class RunLog:
    """The ``log.txt`` of the run in ``folder``; any thread may write to it.

    A line that cannot be written (a full disk, no descriptor left) is dropped and counted in
    the next one that can: the log tells of the run and never decides it, least of all whether
    its processes are stopped (``docs/decisions/2026-12-23-a-log-line-never-decides-a-run.md``).
    """

    def __init__(self, folder: Path) -> None:
        self._path = folder / RUN_LOG_FILE
        self._lost = 0
        self._writing = threading.Lock()  # held for one write, and for the count with it

    def write(self, at: datetime, text: str) -> None:
        """Appends ``text``, stamped with the UTC time of ``at``."""
        stamp = utc_text(at)
        with self._writing:
            lost = self._lost
            note = f"{stamp} {lost} earlier line(s) could not be written here\n" if lost else ""
            try:
                with self._path.open("a", encoding="utf-8", errors="backslashreplace") as stream:
                    stream.write(f"{note}{stamp} {text}\n")
            except OSError:
                self._lost += 1
            else:
                self._lost = 0
