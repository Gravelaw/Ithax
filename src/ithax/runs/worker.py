"""The worker process: where an adapter's ``run`` runs (spec 1 "Run targets"; AKS-103).

Two ways in, both platform-neutral (spec 3 "Architecture": no fork-only process code):

- ``child_main``: the function the ``local`` target starts with the ``spawn`` method. It
  creates the adapter's class with no arguments, calls ``run`` with the target's
  ``multiprocessing.Event`` as the token (``WatchedToken`` also reads as set once the
  process that started it has ended), and sends what happens through a pipe:
  ``("progress", fraction, message, scenario, metrics, units)`` for each report (the last
  three ``None`` unless the report carries live metrics, #116), then ``("finished",)`` or
  ``("error", traceback)``.
- ``python -m ithax.runs.worker <workdir> [--workers N]``: the entry point the remote and
  cluster targets invoke. ``<workdir>`` is ``runs/<run_id>/engine/`` with the
  engine's input already translated. It reads the adapter's name from ``engine.name`` in
  ``<workdir>/../manifest.json``, creates that installed adapter, and calls
  ``run(workdir, on_progress, cancel, N)``, ``N`` defaulting to 1; ``cancel`` is set once
  a file named ``CANCEL`` exists in ``<workdir>`` (spec 1 "Engine adapter interface"),
  looked at no more than every 0.05 s. It prints one JSON line per progress report,
  ``{"type": "progress", "fraction": ..., "message": ...}`` (spec 3 "Progress events"),
  with ``scenario``, ``metrics`` and ``units`` when the report carries live metrics,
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
import math
import multiprocessing
import signal
import sys
import time
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from multiprocessing.connection import Connection
from pathlib import Path
from typing import TextIO

from ithax.engines.adapter import CancelToken, EngineAdapter, Progress, RunIssue
from ithax.engines.registry import installed_adapters
from ithax.runs.groups import lead_group
from ithax.strict_json import json_text, read_json_object_file, real_in

__all__ = [
    "CANCEL_FILE",
    "EXIT_CANCELLED",
    "EXIT_DONE",
    "EXIT_ERROR",
    "EXIT_ISSUE",
    "EXIT_USAGE",
    "FileCancelToken",
    "WatchedToken",
    "child_main",
    "interrupts_held",
    "main",
    "parent_alive",
    "release_interrupts",
]

#: The file whose presence in ``workdir`` cancels a remote or cluster run.
CANCEL_FILE = "CANCEL"

EXIT_DONE = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_CANCELLED = 3
EXIT_ISSUE = 4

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


def progress_parts(
    progress: Progress,
) -> tuple[float, str, str | None, dict[str, float] | None, dict[str, str] | None]:
    """A report as the pipe carries it: fraction, message, and the live metrics' scenario,
    values and units, or ``None`` for each when it has none (#116)."""
    if progress.metrics is None:
        return progress.fraction, progress.message, None, None, None
    return (
        progress.fraction,
        progress.message,
        progress.scenario,
        dict(progress.metrics),
        dict(progress.units or {}),
    )


def progress_line(progress: Progress) -> dict[str, object]:
    """A report as the remote worker prints it: ``{"type": "progress", "fraction",
    "message"}``, with ``scenario``, ``metrics`` and ``units`` when it has live metrics."""
    fraction, message, scenario, metrics, units = progress_parts(progress)
    line: dict[str, object] = {"type": "progress", "fraction": fraction, "message": message}
    if metrics is not None:
        line.update(scenario=scenario, metrics=metrics, units=units)
    return line


def progress_of(parts: Sequence[object]) -> Progress | None:
    """The report the pipe's parts (or a progress line's values, in that order) describe;
    ``None`` when they are not a report: a fraction outside 0 to 1, text that is not text,
    or metrics that are not finite numbers with a text unit each."""
    if len(parts) < 2:
        return None
    given, message, *rest = parts
    fraction = real_in(given, 0, 1)
    if fraction is None or not isinstance(message, str):
        return None
    scenario, metrics, units = (*rest, None, None, None)[:3]
    if metrics is None:
        return Progress(fraction, message)
    if not (isinstance(scenario, str) and isinstance(metrics, dict) and isinstance(units, dict)):
        return None
    values = {name: real_in(value, -math.inf, math.inf) for name, value in metrics.items()}
    if not all(isinstance(name, str) and value is not None for name, value in values.items()):
        return None
    if not all(isinstance(units.get(name), str) for name in values):
        return None
    return Progress(
        fraction,
        message,
        metrics={name: float(value) for name, value in values.items() if value is not None},
        scenario=scenario,
        units={name: str(units[name]) for name in values},
    )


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


def child_main(
    adapter_class: Callable[[], EngineAdapter],
    workdir: str,
    cancel: CancelToken,
    workers: int,
    connection: Connection,
) -> None:
    """The spawned worker's body: runs the adapter in ``workdir`` and reports through
    ``connection``, which it closes. It leads a process group of its own, which the
    service stops with it (``ithax.runs.groups``, #316). A SIGINT ends it as SIGTERM does,
    never as an exception that code might swallow (``release_interrupts``, #459)."""
    lead_group()
    release_interrupts()
    try:

        def report(progress: Progress) -> None:
            connection.send(("progress", *progress_parts(progress)))

        try:
            adapter_class().run(Path(workdir), report, WatchedToken(cancel, parent_alive), workers)
        except RunIssue as stopped:  # the model stopped the run: its own issue (#74)
            connection.send(("issue", stopped.issue.as_dict(), traceback.format_exc()))
        except Exception:
            connection.send(("error", traceback.format_exc()))
        else:
            connection.send(("finished",))
    finally:
        connection.close()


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
        print(json_text(progress_line(progress), ascii_only=True), file=out, flush=True)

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
