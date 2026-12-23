"""The run lock: how E191 tells whether a run's process is alive (spec 1 "Run folder and
results"; AKS-103).

The process that drives a run holds an exclusive lock on ``worker.lock`` in the run folder
from creation until the run reaches a final state. The operating system releases the lock
when that process ends, however it ends, and a process id that is reused cannot hold it,
so "the worker is not alive" is "the lock can be taken" (or the file is gone).

The lock itself is ``ithax.file_lock``, whose names this module gives on.
"""

from __future__ import annotations

from ithax.file_lock import (
    Locker,
    PosixLocker,
    RunLock,
    WindowsLocker,
    default_locker,
    is_held,
    take_lock,
)

__all__ = [
    "LOCK_FILE",
    "Locker",
    "PosixLocker",
    "RunLock",
    "WindowsLocker",
    "default_locker",
    "is_held",
    "take_lock",
]

LOCK_FILE = "worker.lock"
