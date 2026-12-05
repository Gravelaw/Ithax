"""Whether a process the tests started has ended, read from ``/proc``, in one place (#389).

A process can exit between the open of ``/proc/<pid>/stat`` and its read, and the read then
raises ``ProcessLookupError`` (ESRCH): #185 found it in one copy of this check, and #389 in
another that still lacked it. ``tests/test_conventions.py`` fails on a read of
``/proc/<pid>/stat`` anywhere in ``tests`` but here, and on a clean-up ``os.kill`` that
does not allow for the process having gone.
"""

import contextlib
import os
from pathlib import Path


def process_ended(pid: int) -> bool:
    """Whether ``pid`` has ended: gone, gone while its ``stat`` was read, or a zombie no
    one has reaped yet."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except (FileNotFoundError, ProcessLookupError):
        return True
    return stat[stat.rindex(")") + 2] == "Z"


def process_alive(pid: int) -> bool:
    """Whether ``pid`` still runs."""
    return not process_ended(pid)


def kill_quietly(pid: int, number: int) -> None:
    """Send signal ``number`` to ``pid`` in a clean-up, where it may already have gone."""
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, number)
