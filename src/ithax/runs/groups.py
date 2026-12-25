"""The run worker's process group: every process an engine starts is stopped with it (#316).

The worker leads its own process group (``lead_group`` in the worker, ``adopt_group`` in
the service, the race-free pair), so every program an adapter starts, and anything those
start, shares it unless it makes a session of its own. When the worker has ended, for any
reason (a normal end, a cancel, a limit, a watch that failed), ``end_group`` stops what is
left of the group: SIGTERM, a wait of ``grace_s`` for its members to end, then SIGKILL,
whether or not the group's leader has ended. A leader that exits on SIGTERM can leave a
member that ignores it, so members are counted, not the leader. The SIGKILL step runs even
if the SIGTERM step fails, and the wait after it is bounded: a member that outlives SIGKILL
(uninterruptible sleep) is reported, not waited on forever (``AGENTS.md``: a process left
behind after a stop is P1).

Members are read from ``/proc`` by process group, leaving out zombies, which an init that
never reaps (a container's) would otherwise keep in the group. Where ``/proc`` is missing
(macOS), or it or a process in it cannot be read (no descriptor left; second and third
reviews of #686), ``os.killpg(group, 0)`` tells whether any member is left. Windows has
no process groups: there ``adopt_group`` puts the worker in a job and ``end_group`` ends what the
job still holds, at once, since Windows has no signal that asks a process to end (#833).
"""

from __future__ import annotations

import contextlib
import os
import signal
import time
from collections.abc import Callable
from pathlib import Path

from ithax import windows
from ithax.runs.proc import PROC, read_processes

__all__ = ["adopt_group", "end_group", "group_members", "lead_group"]

#: How often ``end_group`` looks at the group while it waits.
POLL_S = 0.05


def lead_group() -> None:
    """In the worker: make it the leader of a process group of its own."""
    if hasattr(os, "setpgid"):
        with contextlib.suppress(OSError):  # already a leader, or not allowed: no group
            os.setpgid(0, 0)


def adopt_group(pid: int) -> None:
    """In the service, just after starting worker ``pid``: the same, from the parent's side,
    so the group exists whichever of the two runs first."""
    if hasattr(os, "setpgid"):
        with contextlib.suppress(OSError):  # the worker has exec'd or ended: it does it
            os.setpgid(pid, pid)
    else:
        windows.contain(pid)


def group_members(group: int, proc: Path = PROC) -> list[int]:
    """The live processes of process group ``group``: zombies are left out. When none is
    found but not every process in ``proc`` could be read, ``[group]`` while any member is
    left, else empty."""
    processes, whole = read_processes(proc)
    members = [found.pid for found in processes if found.group == group and found.state != "Z"]
    if members or whole:
        return members
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):  # none left, or none that can be signalled
        return []
    return [group]


def _signal(group: int, signum: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):  # every member ended
        os.killpg(group, signum)


def _wait_empty(group: int, seconds: float) -> list[int]:
    """Waits at most ``seconds`` for ``group`` to have no live member; those left."""
    deadline = time.monotonic() + seconds
    left = group_members(group)
    while left and time.monotonic() < deadline:  # a poll with a deadline (P22)
        time.sleep(POLL_S)
        left = group_members(group)
    return left


def end_group(group: int, grace_s: float, kill_wait_s: float, log: Callable[[str], None]) -> None:
    """Stops what is left of process group ``group``: SIGTERM, ``grace_s``, then SIGKILL
    and a wait of at most ``kill_wait_s``. Never the caller's own group."""
    if not hasattr(os, "killpg"):
        windows.end(group)
        return
    if group <= 1 or group == os.getpgrp():
        return
    found = group_members(group)
    if not found:
        return
    try:
        _signal(group, signal.SIGTERM)
        left = _wait_empty(group, grace_s)
    finally:
        left = group_members(group)
        if left:
            _signal(group, signal.SIGKILL)
            left = _wait_empty(group, kill_wait_s)
        log(f"stopped {len(found)} process(es) the worker's engine left running")
        if left:
            log(f"{len(left)} process(es) did not end even when killed: {left}")
