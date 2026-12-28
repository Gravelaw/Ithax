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
#: The most that the files of the runs kept hold together. Read, a file takes up to nine times its
#: size; a plan of 100,000 decisions has 6 MiB of files, and a larger run is made each time.
MOST_BYTES = 16 * 2**20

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
    """The findings of the last ``KEPT`` runs asked for, whose files hold ``MOST_BYTES`` at most
    together, by what they are made from. The installed templates, whose key measure a finding
    may name, are taken not to change while the service runs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._found: OrderedDict[tuple[Path, ...], tuple[Hashable, int, Found]] = OrderedDict()

    def of(self, files: tuple[Path, ...], *made_from: Hashable, make: Callable[[], Found]) -> Found:
        """What ``make`` gives, or gave for the same ``files``, unchanged since, and the same
        ``made_from``. Its caller changes nothing in it."""
        marks = [mark for path in files if (mark := mark_of(path)) is not None]
        size = sum(mark[1] for mark in marks)
        if len(marks) < len(files) or size > MOST_BYTES:
            return make()
        stamp = (tuple(marks), made_from)
        with self._lock:
            kept = self._found.get(files)
            if kept is not None and kept[0] == stamp:
                self._found.move_to_end(files)
                return kept[2]
        found = make()
        with self._lock:
            self._found.pop(files, None)
            self._found[files] = (stamp, size, found)
            while (  # bound: one is taken out each time, and the newest alone is within both
                len(self._found) > KEPT
                or sum(held for _, held, _ in self._found.values()) > MOST_BYTES
            ):
                self._found.popitem(last=False)
        return found
