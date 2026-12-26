"""The worker process: where an adapter's ``run`` runs (spec 1 "Run targets"; AKS-103).

A run on this machine starts ``ithax.runs.run_child`` (or, for a search, ``drive_child``) with
the ``spawn`` method; what such a process does first and how it learns that it is to stop are here.
Platform-neutral (spec 3 "Architecture": no fork-only process code), as is the other way in:

- ``python -m ithax.runs.worker <workdir> [--workers N]``: the entry point the remote and
  cluster targets invoke. ``<workdir>`` is ``runs/<run_id>/engine/`` with the
  engine's input already translated. It reads the adapter's name from ``engine.name`` in
  ``<workdir>/../manifest.json``, creates that installed adapter, and calls
  ``run(workdir, on_progress, cancel, N)``, ``N`` defaulting to 1; ``cancel`` is set once
  a file named ``CANCEL`` exists in ``<workdir>`` (spec 1 "Engine adapter interface"),
  looked at no more than every 0.05 s. It prints one JSON line per progress report,
  ``{"type": "progress", "fraction": ..., "message": ..., "live": ...}`` (spec 3 "Progress
  events"; ``live`` is a finished replication's metrics, ``ithax.runs.live``, when one finished),
  and exits with ``EXIT_DONE`` (0), ``EXIT_ERROR`` (1, the traceback on standard error),
  ``EXIT_USAGE`` (2: arguments, manifest or adapter unusable), ``EXIT_CANCELLED`` (3) or
  ``EXIT_ISSUE`` (4): the model stopped the run with a ``RunIssue`` (#74), printed as the
  line ``{"type": "issue", "issue": {...}}`` (the spec 1 issue object), the traceback on
  standard error, so the issue crosses SSH (M22, #432).
  It writes nothing itself; limits are enforced by the side that started it.
"""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
import signal
import sys
import time
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TextIO

from ithax.engines.adapter import CancelToken, EngineAdapter, Progress, RunIssue
from ithax.engines.registry import installed_adapters
from ithax.runs.exit_codes import (
    CANCEL_FILE,
    EXIT_CANCELLED,
    EXIT_DONE,
    EXIT_ERROR,
    EXIT_ISSUE,
    EXIT_USAGE,
)
from ithax.runs.live import live_of
from ithax.strict_json import json_text, read_json_object_file

__all__ = [
    "CANCEL_FILE",
    "EXIT_CANCELLED",
    "EXIT_DONE",
    "EXIT_ERROR",
    "EXIT_ISSUE",
    "EXIT_USAGE",
    "FileCancelToken",
    "WatchedToken",
    "interrupts_held",
    "main",
    "parent_alive",
    "release_interrupts",
]

#: The shortest time between two looks at the ``CANCEL`` file.
CANCEL_LOOK_INTERVAL_S = 0.05


class FileCancelToken:
    """Set once ``path`` exists; looks at the file at most every ``interval`` seconds of
    ``clock``, and stays set once it has seen it."""

    def __init__(
        self,
        path: Path,
        *,
        interval: float = CANCEL_LOOK_INTERVAL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._path = path
        self._interval = interval
        self._clock = clock
        self._next_look = clock()
        self._set = False

    def is_set(self) -> bool:
        if not self._set and self._clock() >= self._next_look:
            self._set = self._path.exists()
            self._next_look = self._clock() + self._interval
        return self._set


def parent_alive() -> bool:
    """Whether the process that started this one is still running; ``True`` in a process
    that multiprocessing did not start."""
    parent = multiprocessing.parent_process()
    return parent is None or parent.is_alive()


class WatchedToken:
    """Set when ``token`` is set or ``alive()`` says the starting process has ended, so a
    worker whose run has lost its driver stops (docs/DECISIONS.md, AKS-103)."""

    def __init__(self, token: CancelToken, alive: Callable[[], bool]) -> None:
        self._token = token
        self._alive = alive

    def is_set(self) -> bool:
        return self._token.is_set() or not self._alive()


@contextlib.contextmanager
def interrupts_held() -> Iterator[None]:
    """Around starting a worker: SIGINT is blocked in this thread, so the worker starts with
    it blocked, and one sent to it before ``release_interrupts`` waits, pending (#459).
    Python turns SIGINT into ``KeyboardInterrupt``, which code can swallow (a weakref
    callback while the spawned worker imports its adapter does), so the worker would go on
    and fail later with an unrelated error. Without ``pthread_sigmask`` (Windows) nothing
    is held."""
    if not hasattr(signal, "pthread_sigmask"):  # pragma: no cover - Windows
        yield
        return
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def release_interrupts() -> None:
    """In the worker, first: SIGINT takes the system's default action, ending the worker as
    SIGTERM and SIGHUP do, and is unblocked, so one held since the start ends it now."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if hasattr(signal, "pthread_sigmask"):  # Windows has neither the mask nor the hold
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})


def _engine_name(workdir: Path) -> str:
    manifest = read_json_object_file(workdir.parent / "manifest.json")
    name = manifest["engine"]["name"]
    if not isinstance(name, str):
        raise TypeError("engine.name is not text")
    return name


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    adapters: Mapping[str, EngineAdapter] | None = None,
) -> int:
    """``python -m ithax.runs.worker``; returns the exit status. ``adapters`` defaults to
    the installed adapters."""
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    parser = argparse.ArgumentParser(
        prog="python -m ithax.runs.worker",
        description="Run an engine adapter's run step in a run folder's engine/ folder.",
    )
    parser.add_argument("workdir", type=Path, help="the run folder's engine/ folder")
    parser.add_argument("--workers", type=int, default=1, help="processes to use (default 1)")
    arguments = parser.parse_args(argv)
    workdir: Path = arguments.workdir
    workers: int = arguments.workers
    if workers < 1:
        print(f"--workers must be 1 or more, not {workers}", file=err)
        return EXIT_USAGE
    try:
        name = _engine_name(workdir)
    except (OSError, ValueError, KeyError, TypeError) as problem:
        print(
            f"cannot read the engine name from {workdir.parent / 'manifest.json'}: {problem!r}",
            file=err,
        )
        return EXIT_USAGE
    adapter = (installed_adapters() if adapters is None else adapters).get(name)
    if adapter is None:
        print(f"the engine adapter {name!r} is not installed", file=err)
        return EXIT_USAGE

    def report(progress: Progress) -> None:
        live = live_of(progress)
        line = {
            "type": "progress",
            "fraction": progress.fraction,
            "message": progress.message,
            **({} if live is None else {"live": live.as_dict()}),
        }
        print(json_text(line, ascii_only=True), file=out, flush=True)

    token = FileCancelToken(workdir / CANCEL_FILE)
    try:
        adapter.run(workdir, report, token, workers)
    except RunIssue as stopped:  # the model stopped the run: its own issue (#74, #432)
        line = {"type": "issue", "issue": stopped.issue.as_dict()}
        print(json_text(line, ascii_only=True), file=out, flush=True)
        traceback.print_exc(file=err)
        return EXIT_ISSUE
    except Exception:
        traceback.print_exc(file=err)
        return EXIT_ERROR
    return EXIT_CANCELLED if token.is_set() else EXIT_DONE


if __name__ == "__main__":
    raise SystemExit(main())
