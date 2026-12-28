"""The last runs' ``summary.json`` and findings, kept for ``GET .../summary`` (#1107).

A finished run does not change, and the findings of a plan of 100,000 decisions take over half a
second, most of it to build the model that ran. The Model screen asks for them at each opening
and after each edit, and nothing else in the service went on meanwhile.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from pathlib import Path
from typing import Any

__all__ = ["TICK_NS", "RecentFindings", "mark_of"]

#: The coarsest step of a file system's clock the service allows for (FAT's is 2 s).
TICK_NS = 2_000_000_000
#: The runs kept: the one on the Model screen, and those looked at beside it in Results.
KEPT = 4

#: A run's ``summary.json`` and its findings, as the answer gives them.
Found = tuple[dict[str, Any], list[dict[str, Any]]]


def mark_of(path: Path) -> tuple[int, int, int, int] | None:
    """What changes when the file at ``path`` does; ``None`` for one that cannot be read, or that
    changed within one tick of its clock, as it may change again and look the same."""
    try:
        stat = path.stat()
    except OSError:
        return None
    if time.time_ns() - max(stat.st_mtime_ns, stat.st_ctime_ns) <= TICK_NS:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


class RecentFindings:
    """The findings of the last ``KEPT`` runs asked for, by all that they are made from."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._found: OrderedDict[Hashable, Found] = OrderedDict()

    def of(self, files: tuple[Path, ...], *made_from: Hashable, make: Callable[[], Found]) -> Found:
        """What ``make`` gives, or gave for the same ``files``, unchanged since, and the same
        ``made_from``. Its caller changes nothing in it."""
        marks = tuple(mark_of(path) for path in files)
        if None in marks:
            return make()
        key = (files, marks, made_from)
        with self._lock:
            if key in self._found:
                self._found.move_to_end(key)
                return self._found[key]
        found = make()
        with self._lock:
            self._found[key] = found
            while len(self._found) > KEPT:  # bound: one is taken out each time
                self._found.popitem(last=False)
        return found
