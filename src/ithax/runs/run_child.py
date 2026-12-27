"""A whole run in its worker process (spec 1 "Division of labour"; #565).

``translate`` and ``collect`` call an engine's own parser and read what an engine wrote, so
they never run in the service's process. ``run_main`` is the body of a plain local run's
worker: ``translate``, ``run``, ``collect``, then the summary and the tables, under the run's
limits and in its process group, with no process more than ``run`` alone needs.

The worker writes its results into ``HELD_RESULTS`` in the run folder and says it finished.
The service then moves them into place (``place_results``), unless a cancel came first, in
the finishing order of spec 1: ``tables/``, whole, then ``summary.json``, then the manifest.
"""

from __future__ import annotations

import contextlib
import sys
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from multiprocessing.connection import Connection
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

from ithax.engines.adapter import (
    CancelToken,
    EngineAdapter,
    KeepsFinished,
    Progress,
    Results,
    RunIssue,
)
from ithax.engines.time_limit import write_time_limit
from ithax.files import move, remove, remove_tree, sync_folder
from ithax.model.domain import solved_once
from ithax.model.issues import Issue
from ithax.model.model import Model
from ithax.runs.channel import receive_task, send
from ithax.runs.groups import lead_group
from ithax.runs.reports import Report, progress_report
from ithax.runs.summary import build_summary
from ithax.runs.tables import (
    MAX_SUMMARY_BYTES,
    SUMMARY_FILE,
    TABLES_FOLDER,
    SummaryTooLarge,
    write_summary,
    write_tables,
)
from ithax.runs.worker import WatchedToken, parent_alive, release_interrupts

__all__ = [
    "HELD_PARTIAL",
    "HELD_RESULTS",
    "RECEIVED_ARCHIVE",
    "RECEIVED_FOLDER",
    "RunTask",
    "child_steps",
    "discard_leftovers",
    "discard_results",
    "hold_results",
    "place_results",
    "run_main",
]

#: What a plan's run keeps of its time for loading the solver and writing the results.
ENDING_S = 1.0
#: The folder in the run folder where the worker leaves its results.
HELD_RESULTS = ".results"
#: The folder where it leaves those of a run that was stopped, of the replications that had
#: finished (#813); it is there from the end of the engine's run, when the results are worked
#: out: the finished replications' when it was stopped, else all of them.
HELD_PARTIAL = ".partial"
#: The archive a remote host sends back, and the folder it is unpacked into, both in the run
#: folder until the results are in the workdir (``ithax.runs.remote``).
RECEIVED_ARCHIVE = "received.tar"
RECEIVED_FOLDER = "received"


def _read_only(items: dict[Any, Any]) -> Mapping[Any, Any]:
    return MappingProxyType(items)


def _reduced(view: Mapping[Any, Any]) -> tuple[Callable[..., Any], tuple[dict[Any, Any]]]:
    return _read_only, (dict(view),)


# A model's read-only mappings, on the way to a child only: Python pickles none itself.
ForkingPickler.register(MappingProxyType, _reduced)


@dataclass(frozen=True)
class RunTask:
    """What a run's worker is given: the adapter's class, the model as the run made it (its
    ``data`` columns read), the experiment, the warnings the summary starts with, the run
    folder, the adapter's workdir, its number of processes and when the run's
    time limit is reached (``time.monotonic()``, which this machine's processes share)."""

    adapter_class: Callable[[], EngineAdapter]
    model: Model
    experiment_id: str | None
    warnings: tuple[Issue, ...]
    folder: Path
    workdir: Path
    workers: int
    deadline: float

    def translate(self, adapter: EngineAdapter) -> None:
        """The engine input, and for a model solved once the time it has (#814)."""
        adapter.translate(self.model, self.experiment_id, self.workdir)
        if solved_once(self.model):
            write_time_limit(self.workdir, max(1.0, self.deadline - time.monotonic() - ENDING_S))


#: What a child does with its task: the steps of a run, and the report of how they ended.
Steps = Callable[[RunTask, CancelToken, Connection], Report]


def run_main(cancel: CancelToken, connection: Connection) -> None:
    """The spawned worker's body: every step of the run (``child_steps``)."""
    child_steps(_run, cancel, connection)


def child_steps(steps: Steps, cancel: CancelToken, connection: Connection) -> None:
    """The body of a child that is given a ``RunTask``; it
    leads a process group (#316), a SIGINT ends it (#459), and it closes ``connection``. The
    task comes through ``connection``: starting a process waits until the process has read its
    arguments, which are therefore few and small, and reading the task imports the adapter's
    engine."""
    lead_group()
    release_interrupts()
    try:
        try:
            task: RunTask = receive_task(connection)
        except Exception:
            send(connection, Report("error", text=traceback.format_exc(), step="reading the task"))
            return
        _run_task(steps, task, WatchedToken(cancel, parent_alive), connection)
    finally:
        connection.close()


def _run_task(steps: Steps, task: RunTask, token: CancelToken, connection: Connection) -> None:
    """The run, and its end reported. Results nobody will put in place are removed: after a
    cancel, or when the service has ended, which the token and a failed ``send`` both say. What
    a cancelled run keeps of its finished replications is the service's to place or remove."""
    try:
        send(connection, steps(task, token, connection))
    except OSError:
        discard_results(task.folder)
        raise
    if token.is_set():
        discard_held(task.folder, HELD_RESULTS)
        if not parent_alive():
            discard_held(task.folder, HELD_PARTIAL)


#: What a run ends with whose results could not be opened again (#1104).
_TOO_MANY_RESULTS = Issue(
    code="E192",
    component=None,
    path="",
    message=f"The run's results hold more than {MAX_SUMMARY_BYTES // 2**20} MiB or too many "
    "values, more than can be opened again, so they were not kept.",
    hint="Run fewer scenarios at a time, or make the model smaller.",
)


def _run(task: RunTask, token: CancelToken, connection: Connection) -> Report:
    """Every step in turn, none after a cancel but keeping what had finished; how it ended."""

    def report(progress: Progress) -> None:
        send(connection, progress_report(progress))

    step = "translate"
    try:
        adapter = task.adapter_class()
        task.translate(adapter)
        if not token.is_set():
            step = "run"
            adapter.run(task.workdir, report, token, task.workers)
            if isinstance(adapter, KeepsFinished):
                # From here on a stop leaves the worker the time to keep them
                # (``targets.SAVING_GRACE_S``).
                (task.folder / HELD_PARTIAL).mkdir(exist_ok=True)
        if not token.is_set():
            step = "collect"
            results = adapter.collect(task.workdir)
            summary = build_summary(task.model, task.experiment_id, results, task.warnings)
            step = "writing the results"
            if not token.is_set():
                hold_results(task.folder / HELD_RESULTS, results, summary)
    except Exception:
        return how_it_failed(step)
    return Report("finished", text=_keep_finished(task, adapter) if token.is_set() else "")


def _keep_finished(task: RunTask, adapter: EngineAdapter) -> str:
    """Leaves the results of the replications that had finished in ``HELD_PARTIAL``, when the
    adapter keeps any (#813). A fault here is returned as text for ``log.txt``: the run
    was stopped as asked, whatever could be kept of it."""
    if not isinstance(adapter, KeepsFinished):
        return ""
    held = task.folder / HELD_PARTIAL
    try:
        results = adapter.collect_finished(task.workdir)
        if results is not None:
            held.mkdir(exist_ok=True)
            summary = build_summary(
                task.model, task.experiment_id, results, task.warnings, stopped_early=True
            )
            hold_results(held, results, summary)
    except Exception:
        return "keeping what had finished raised:\n" + traceback.format_exc()
    return ""


def hold_results(held: Path, results: Results, summary: Mapping[str, Any]) -> None:
    """Writes a run's results into ``held``, for the service to put in place; the summary
    last, so that results with one are whole. ``RunIssue`` (E192) for results that could not
    be opened again."""
    write_tables(results.tables, held)
    try:
        write_summary(summary, held)
    except SummaryTooLarge:
        raise RunIssue(_TOO_MANY_RESULTS) from None


def how_it_failed(step: str) -> Report:
    """What a run ends with for the exception being handled, raised in ``step``: the issue of
    a run that its model stopped (#74), or an engine's error."""
    stopped = sys.exception()
    issue = stopped.issue if isinstance(stopped, RunIssue) else None
    kind: Literal["issue", "error"] = "error" if issue is None else "issue"
    return Report(kind, text=traceback.format_exc(), step=step, issue=issue)


def place_results(folder: Path, name: str = HELD_RESULTS) -> None:
    """Moves what the worker left in ``name`` into the run folder: ``tables/`` in one
    rename (a run without tables has none), then ``summary.json``, both flushed to disk."""
    held = folder / name
    if (held / TABLES_FOLDER).is_dir():
        # Moves of files already written and flushed, not writes.
        move(held / TABLES_FOLDER, folder / TABLES_FOLDER)
        sync_folder(folder)
    move(held / SUMMARY_FILE, folder / SUMMARY_FILE)
    sync_folder(folder)
    discard_results(folder)


def discard_results(folder: Path) -> None:
    """Removes what the worker left for the service, if anything; what cannot be removed is
    left there."""
    discard_held(folder, HELD_RESULTS)
    discard_held(folder, HELD_PARTIAL)


def discard_held(folder: Path, name: str) -> None:
    """Removes one of the two."""
    remove_tree(folder / name)


def discard_leftovers(folder: Path) -> None:
    """Removes whatever a run whose service ended had not put in place: ``HELD_RESULTS`` and
    what came from a remote host. Only at a start: a live run may be reading the latter.
    What cannot be removed stays and never stops the start (review of #721)."""
    discard_results(folder)
    remove_tree(folder / RECEIVED_FOLDER)
    with contextlib.suppress(OSError):  # as ``remove_tree`` above
        remove(folder / RECEIVED_ARCHIVE)
