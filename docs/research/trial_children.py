"""Supervise the engine processes a research trial starts, so none outlives the trial.

Used by the spec 6 and 7 trial scripts that start engines with ``Popen`` (review of #303:
a terminated driver left both preCICE participants running; ``AGENTS.md`` treats a process
left behind after a stop as P1). ``tests/test_research_trials.py`` checks that no trial
script starts a process any other way, and that a driver killed with SIGTERM leaves no
child behind.

Each child starts in its own session (its own process group), so a stop reaches the
engine and anything it started (mpirun, a shell). ``supervise`` waits for every child
with a deadline. On the deadline, on a child that fails while ``stop_all_on_failure`` is
set, or on SIGTERM or SIGINT to the driver, it sends SIGTERM to every group, waits
``grace_s``, sends SIGKILL to every group, whether or not its leader has ended, and reaps
them all before it returns or re-raises. A trial is a script run by hand, never product
code.
"""

from __future__ import annotations

import os
import resource
import signal
import subprocess
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import IO


@dataclass
class Child:
    """One command to start: its arguments, folder, environment and log file."""

    cmd: Sequence[str]
    cwd: Path | None = None
    env: Mapping[str, str] | None = None
    log: Path | None = None


@dataclass
class Outcome:
    """How a child ended: exit code (negative for a signal), peak RSS in MB, wall time."""

    cmd: str
    returncode: int
    maxrss_mb: float
    wall_s: float
    stopped: bool = False


@dataclass
class _Running:
    child: Child
    proc: subprocess.Popen[bytes]
    started: float
    log: IO[bytes] | None = None
    outcome: Outcome | None = field(default=None)


class Stopped(RuntimeError):
    """The driver was asked to stop (SIGTERM or SIGINT) while children were running."""


@contextmanager
def _stop_on_signals() -> Iterator[None]:
    def handler(signum: int, _frame: FrameType | None) -> None:
        raise Stopped(f"signal {signum}")

    previous = {s: signal.signal(s, handler) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        yield
    finally:
        for s, h in previous.items():
            signal.signal(s, h)


def _reap(run: _Running, status: int, usage: resource.struct_rusage, stopped: bool) -> None:
    run.proc.returncode = os.waitstatus_to_exitcode(status)  # reaped here, not by Popen
    run.outcome = Outcome(
        " ".join(run.child.cmd),
        run.proc.returncode,
        usage.ru_maxrss / 1024.0,
        time.perf_counter() - run.started,
        stopped,
    )
    if run.log is not None:
        run.log.close()


def _poll(runs: list[_Running]) -> None:
    for run in runs:
        if run.outcome is None:
            pid, status, usage = os.wait4(run.proc.pid, os.WNOHANG)
            if pid:
                _reap(run, status, usage, stopped=False)


def _signal_groups(groups: Sequence[int], sig: int) -> None:
    for group in groups:
        try:
            os.killpg(group, sig)
        except ProcessLookupError:  # every process of that group has ended
            pass


def _stop_all(runs: list[_Running], grace_s: float) -> None:
    """SIGTERM every group, wait ``grace_s`` for the leaders, SIGKILL every group, reap.

    Groups are tracked apart from their leaders: a leader that exits on SIGTERM can leave
    a descendant that ignores it, so every group gets SIGKILL whether or not its leader
    has been reaped (review of #303)."""
    groups = [r.proc.pid for r in runs]  # each child leads its own session and group
    _signal_groups(groups, signal.SIGTERM)
    end = time.monotonic() + grace_s
    while time.monotonic() < end and any(r.outcome is None for r in runs):
        _poll(runs)
        time.sleep(0.05)
    _signal_groups(groups, signal.SIGKILL)
    for run in runs:  # after SIGKILL: a blocking wait cannot hang
        if run.outcome is None:
            _, status, usage = os.wait4(run.proc.pid, 0)
            _reap(run, status, usage, stopped=True)
    for run in runs:
        if run.outcome is not None and run.outcome.returncode < 0:
            run.outcome.stopped = True


def supervise(
    children: Sequence[Child],
    deadline_s: float,
    *,
    stop_all_on_failure: bool = True,
    grace_s: float = 5.0,
) -> list[Outcome]:
    """Start every child, wait for all of them within ``deadline_s``, and return how each ended.

    Nothing started here is left running when this returns or raises."""
    runs: list[_Running] = []
    with _stop_on_signals():
        try:
            for child in children:
                log = open(child.log, "wb") if child.log else None
                proc = subprocess.Popen(
                    list(child.cmd),
                    cwd=child.cwd,
                    env=dict(child.env) if child.env is not None else None,
                    stdout=log if log else None,
                    stderr=subprocess.STDOUT if log else None,
                    start_new_session=True,
                )
                runs.append(_Running(child, proc, time.perf_counter(), log))
            end = time.monotonic() + deadline_s
            while any(r.outcome is None for r in runs):
                _poll(runs)
                failed = any(r.outcome is not None and r.outcome.returncode != 0 for r in runs)
                if time.monotonic() > end or (stop_all_on_failure and failed):
                    break
                time.sleep(0.05)
        finally:
            _stop_all(runs, grace_s)
    return [r.outcome for r in runs if r.outcome is not None]


def run_one(child: Child, deadline_s: float) -> Outcome:
    """``supervise`` for a single child."""
    return supervise([child], deadline_s)[0]
