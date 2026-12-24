"""The one place a process is read from ``/proc``, and so the one place that takes a process
as ended because it cannot be read (third review of #686; ``tests/test_conventions.py``).

Only "no such file" (``ENOENT``) and "no such process" (``ESRCH``) mean that. Any other error,
such as no descriptor left (``EMFILE``), says nothing of the process: whoever stops processes
is told that the reading is not whole, and never takes an unread process as gone.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

__all__ = ["PROC", "Process", "read_process", "read_processes"]

PROC = Path("/proc")


class Process(NamedTuple):
    """One process of ``/proc``: its id, state (``Z``: a zombie), parent and group."""

    pid: int
    state: str
    parent: int
    group: int


def read_process(proc: Path, pid: int | str, name: str) -> str | None:
    """The file ``name`` of process ``pid``; ``None`` when the process has ended. Any other
    failure to read it raises ``OSError``."""
    try:
        return (proc / str(pid) / name).read_text(encoding="ascii", errors="replace")
    except (FileNotFoundError, ProcessLookupError):
        return None


def read_processes(proc: Path = PROC) -> tuple[list[Process], bool]:
    """The processes in ``proc``, and whether that is all of them: ``False`` when ``proc``
    cannot be listed, or a process that has not ended cannot be read."""
    try:
        names = [entry.name for entry in proc.iterdir() if entry.name.isdigit()]
    except OSError:
        return [], False
    found: list[Process] = []
    whole = True
    for name in names:
        try:
            stat = read_process(proc, name, "stat")
        except OSError:
            whole = False
            continue
        if stat is not None:
            # "pid (comm) state ppid pgrp ...": comm may hold spaces and parentheses.
            state, parent, group = stat[stat.rindex(")") + 2 :].split()[:3]
            found.append(Process(int(name), state, int(parent), int(group)))
    return found, whole
