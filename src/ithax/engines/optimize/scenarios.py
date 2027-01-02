"""The scenarios of a plan (#835; spec 2 "Mathematical optimization in the model file",
"Parameters and scenarios"): one more solve for each, after that of the model as written.

``PlanAdapter`` is what the HiGHS and the SCIP adapter share. An adapter writes, solves and reads
one program in one folder (``write_plan``, ``solve_plan``, ``read_plan``); this class does so in
``workdir`` for the model as written and in ``workdir/scenarios/<n>`` for each scenario, so a
model without scenarios has the files it always had. ``scenarios.json`` names them, and the
values each sets.

The solves share the run's time: each may take an equal part of what is left for every solve
still to come. A scenario that the time or the numbers leave without a plan has its issue in its
place, and the others keep theirs; the model as written without one fails the run, as ever.
"""

from __future__ import annotations

import time
from abc import abstractmethod
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from ithax.engines.adapter import CancelToken, Progress, Results, RunIssue
from ithax.engines.optimize.words import WORDS_FILE, in_words, words_of
from ithax.engines.time_limit import read_time_limit
from ithax.files import atomic_write, remove
from ithax.model.issues import Issue
from ithax.model.model import LinearProgram, Model
from ithax.model.plan_numbers import scenario_program
from ithax.model.planning import plain
from ithax.strict_json import encode_json, is_number, read_json_file, read_json_object_file

__all__ = ["PLANS", "PROBLEM_FILE", "SCENARIOS_FILE", "SCENARIOS_FOLDER", "PlanAdapter"]

#: The scenarios' ids and values, beside the engine input of the model as written.
SCENARIOS_FILE = Path("scenarios.json")
#: The folder of each scenario's own solve, by its position.
SCENARIOS_FOLDER = Path("scenarios")
#: Why a scenario has no plan, in its folder.
PROBLEM_FILE = Path("problem.json")
#: The key of ``summary.json`` that holds the plan of each scenario.
PLANS = "scenario_plans"
#: The characters of a solver's error that a scenario's issue repeats.
_REASON = 300


class PlanAdapter:
    """An adapter of the ``optimization`` domain, which solves a model once for each scenario."""

    @abstractmethod
    def write_plan(self, program: LinearProgram, folder: Path) -> None:
        """Writes the engine input of ``program`` to ``folder``."""

    @abstractmethod
    def solve_plan(
        self,
        folder: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
        limit_s: float | None,
    ) -> None:
        """Solves the program of ``folder`` within ``limit_s`` and writes the answer there;
        nothing once ``cancel`` is set."""

    @abstractmethod
    def read_plan(self, folder: Path) -> Results:
        """The answer ``solve_plan`` wrote to ``folder``."""

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes the engine input of ``model`` and of each of its scenarios. A plan has no
        experiments: an ``experiment_id`` other than ``None`` raises ``ValueError``, and so does
        a model that is no plan."""
        if experiment_id is not None:
            raise ValueError(
                f"an optimization model has no experiments, but {experiment_id!r} was given"
            )
        if model.program is None:
            raise ValueError(f"model {model.meta.name!r} is not an optimization model")
        workdir.mkdir(parents=True, exist_ok=True)
        self._write(model.program, workdir)
        if not model.scenarios:
            return
        for number, scenario in enumerate(model.scenarios):
            folder = workdir / SCENARIOS_FOLDER / str(number)
            folder.mkdir(parents=True, exist_ok=True)
            self._write(scenario_program(model, scenario), folder)
        listed = [
            {"id": item.id, "set": {k: v for k, v in item.set.items() if is_number(v)}}
            for item in model.scenarios
        ]
        atomic_write(workdir / SCENARIOS_FILE, encode_json(listed))

    def _write(self, program: LinearProgram, folder: Path) -> None:
        """Writes the engine input of ``program``, its planning words written out (#1158), and
        beside it what ``collect`` tells of them."""
        self.write_plan(plain(program), folder)
        words = words_of(program)
        remove(folder / WORDS_FILE)
        if words:
            atomic_write(folder / WORDS_FILE, encode_json(words))

    def _read(self, folder: Path) -> Results:
        """``read_plan`` in the model's own words."""
        found = self.read_plan(folder)
        path = folder / WORDS_FILE
        words = read_json_object_file(path) if path.exists() else {}
        assert found.solution is not None
        return replace(found, solution=in_words(found.solution, words))

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Solves the model as written, then each scenario, on ``workers`` threads at most, each
        as ``solve_plan`` does. A cancel leaves the rest unsolved."""
        scenarios = _scenarios(workdir)
        limit_s, started = read_time_limit(workdir), time.monotonic()
        folders = [workdir, *(workdir / SCENARIOS_FOLDER / str(n) for n in range(len(scenarios)))]
        for done, folder in enumerate(folders):

            def report(progress: Progress, done: int = done) -> None:
                fraction = (done + progress.fraction) / len(folders)
                on_progress(Progress(fraction, progress.message))

            share = limit_s
            if limit_s is not None and len(folders) > 1:
                left = max(0.0, limit_s - (time.monotonic() - started))
                share = left / (len(folders) - done)
            try:
                remove(folder / PROBLEM_FILE)
                self.solve_plan(folder, report, cancel, workers, share)
            except (RunIssue, RuntimeError) as problem:
                if not done:
                    raise
                issue = problem.issue if isinstance(problem, RunIssue) else _no_answer(problem)
                atomic_write(folder / PROBLEM_FILE, encode_json(issue.as_dict()))
            if cancel.is_set():
                return

    def collect(self, workdir: Path) -> Results:
        """The plan of the model as written, in the spec 2 layout, as ``Results.solution``, with
        each scenario's under ``PLANS``; ``FileNotFoundError`` when ``run`` did not finish."""
        found = self._read(workdir)
        scenarios = _scenarios(workdir)
        if not scenarios:
            return found
        assert found.solution is not None
        plans = {
            item["id"]: {"set": item["set"], **self._scenario(workdir, number)}
            for number, item in enumerate(scenarios)
        }
        return Results(
            tables=found.tables, warnings=found.warnings, solution={**found.solution, PLANS: plans}
        )

    def _scenario(self, workdir: Path, number: int) -> dict[str, Any]:
        """A scenario's plan, and whether others are as good; or its ``issue``."""
        folder = workdir / SCENARIOS_FOLDER / str(number)
        if (folder / PROBLEM_FILE).exists():
            return {"status": None, "issue": read_json_file(folder / PROBLEM_FILE)}
        try:
            found = self._read(folder)
        except RuntimeError as problem:  # the solver ended with no status of spec 2
            return {"status": None, "issue": _no_answer(problem).as_dict()}
        assert found.solution is not None
        return {**found.solution, "alternate": any(i.code == "W211" for i in found.warnings)}


def _no_answer(problem: Exception) -> Issue:
    """E190 for a scenario on which the solver stopped with an error, in the solver's words."""
    return Issue(
        code="E190",
        component=None,
        path="",
        message="The solver stopped with an error on this scenario, so it has no plan.",
        hint="Check the values it sets: numbers very large, or very far apart, can do this. The "
        f"solver's reason: {str(problem)[:_REASON]}",
    )


def _scenarios(workdir: Path) -> list[dict[str, Any]]:
    path = workdir / SCENARIOS_FILE
    if not path.exists():
        return []
    listed = read_json_file(path)
    assert isinstance(listed, list)
    return listed
