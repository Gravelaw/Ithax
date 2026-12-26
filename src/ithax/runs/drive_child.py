"""The driver of a search or of a remote run, a child process of the service (spec 1
"Division of labour"; #565).

Neither can do every step in the worker that runs the engine (``ithax.runs.run_child``): a
search runs each candidate in a worker of its own, and a remote run runs on the host. So one
driver lives as long as the run and does the rest: the search itself, every ``translate`` and
``collect``, the summary and the tables. For each ``run`` it asks the service, which starts
the worker, or ``ssh``, under the run's limits as before, passes its progress on, and answers
when it has ended. The service's messages are pickled tuples; the driver's are ``Report``s.

- ``("progress", fraction, message)``: from the ``run`` asked for;
- ``("done",)``: it finished, and its folder holds what the engine wrote;
- ``("stopped",)``: it failed or was cancelled; the service knows why, and the driver ends.
"""

from __future__ import annotations

import traceback
from collections.abc import Callable
from multiprocessing.connection import Connection
from pathlib import Path

from ithax.engines.adapter import CancelToken, Progress, Results
from ithax.model.model import Model
from ithax.runs.channel import ChildLink, receive_task, send
from ithax.runs.reports import Report, UnreadableReport
from ithax.runs.run_child import HELD_RESULTS, RunTask, child_steps, hold_results
from ithax.runs.scenario_search import run_experiment_search
from ithax.runs.summary import build_summary

__all__ = ["DONE", "PROGRESS", "STOPPED", "Relay", "drive_main"]

PROGRESS = "progress"
DONE = "done"
STOPPED = "stopped"
#: How many progress reports a driver may be behind before it is given no more.
MAX_UNANSWERED = 100


class Relay:
    """The service's end of a ``run`` a driver asked for: gives its progress to the driver,
    which places it in the whole run and sends one report back for each, and gives those to
    ``record``. A driver ``MAX_UNANSWERED`` behind is given no more until it has caught up."""

    def __init__(self, driver: ChildLink, record: Callable[[float, str], None]) -> None:
        self._driver = driver
        self._record = record
        self._unanswered = 0

    def forward(self, fraction: float, message: str) -> None:
        if self._unanswered < MAX_UNANSWERED:
            self._driver.give((PROGRESS, fraction, message))
            self._unanswered += 1

    def read(self) -> None:
        """Records every report that has come back; ``UnreadableReport`` when the driver has
        ended or sent anything else."""
        while self._unanswered:  # bound: one report for each given
            try:
                mapped = self._driver.take(0.0)
            except EOFError:
                raise UnreadableReport("the driver ended while a run it asked for ran") from None
            if mapped is None:
                return
            if mapped.kind != "progress":
                raise UnreadableReport("a driver did not wait for the run it asked for")
            self._unanswered -= 1
            self._record(mapped.fraction, mapped.text)


class _Stopped(Exception):
    """A ``run`` the driver asked for failed or was cancelled."""


class _StepFailed(Exception):
    """A candidate's ``translate`` or ``collect`` raised; the report of it."""

    def __init__(self, step: str, place: str) -> None:
        super().__init__(step)
        self.report = Report("error", text=traceback.format_exc(), step=step, place=place)


def drive_main(search: bool, cancel: CancelToken, connection: Connection) -> None:
    """The spawned driver's body, as ``run_main`` is a worker's."""

    def steps(task: RunTask, token: CancelToken, connection: Connection) -> Report:
        return _Driver(task, token, connection).whole(search)

    child_steps(steps, cancel, connection)


class _Driver:
    def __init__(self, task: RunTask, token: CancelToken, connection: Connection) -> None:
        self.task = task
        self.token = token
        self.connection = connection

    def whole(self, search: bool) -> Report:
        """The whole run; how it ended."""
        try:
            self.adapter = self.task.adapter_class()
        except Exception:
            return Report("error", text=traceback.format_exc(), step="creating the adapter")
        return self.search() if search else self.single()

    def report(self, progress: Progress) -> None:
        send(self.connection, Report("progress", progress.fraction, progress.message))

    def ask_run(self, folder: str, report: Callable[[Progress], None]) -> None:
        """Has the service run ``engine/<folder>`` (``""``: ``engine/``) and waits for it."""
        send(self.connection, Report("run", text=folder))
        while True:  # bound: the service answers when the run, which has limits, ends
            answer = receive_task(self.connection)
            if answer[0] != PROGRESS:
                break
            report(Progress(answer[1], answer[2]))
        if answer[0] != DONE:
            raise _Stopped

    def single(self) -> Report:
        """A remote run: ``translate``, the host's ``run``, ``collect``."""
        task, step = self.task, "translate"
        try:
            task.translate(self.adapter)
            if self.token.is_set():
                return Report("finished")
            step = "run"
            self.ask_run("", self.report)
            step = "collect"
            results = self.adapter.collect(task.workdir)
            summary = build_summary(task.model, task.experiment_id, results, task.warnings)
            step = "writing the results"
            if not self.token.is_set():
                hold_results(task.folder / HELD_RESULTS, results, summary)
        except _Stopped:
            pass
        except Exception:
            return Report("error", text=traceback.format_exc(), step=step)
        return Report("finished")

    def search(self) -> Report:
        """A search: every candidate's evaluation, and the results of the best."""
        task, step = self.task, "the search"
        assert task.experiment_id is not None  # a search belongs to an experiment
        try:
            found = run_experiment_search(
                task.model,
                task.experiment_id,
                task.workdir,
                self.evaluate,
                self.report,
                task.warnings,
                self.token.is_set,
            )
            step = "writing the results"
            if found is not None and not self.token.is_set():
                hold_results(task.folder / HELD_RESULTS, found.results, found.summary)
        except _Stopped:
            pass
        except _StepFailed as failed:
            return failed.report
        except Exception:
            return Report("error", text=traceback.format_exc(), step=step)
        return Report("finished")

    def evaluate(
        self, model: Model, experiment_id: str, folder: Path, report: Callable[[Progress], None]
    ) -> Results | None:
        """One candidate in its own folder; ``None`` when the run is cancelled."""
        if self.token.is_set():
            return None
        folder.mkdir()
        try:
            self.adapter.translate(model, experiment_id, folder)
        except Exception:
            raise _StepFailed("translate", folder.name) from None
        if self.token.is_set():
            return None
        self.ask_run(folder.name, report)
        try:
            return self.adapter.collect(folder)
        except Exception:
            raise _StepFailed("collect", folder.name) from None
