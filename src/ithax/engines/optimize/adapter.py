"""The HiGHS adapter: the ``optimization`` domain on HiGHS through Pyomo (spec 2
"Optimization"; AKS-108).

Registered in ``pyproject.toml`` as entry point ``highs`` in group ``ithax.engines``
(spec 1 "Engine contract"). Its ``capabilities()`` reports the ``optimization`` domain, no
component types (an optimization model has none), no special hardware, no parallel mode
(one solve per run), HiGHS's licence (MIT; Pyomo's BSD-3-Clause is recorded in
``docs/DECISIONS.md``) and ``in-process`` invocation (HiGHS runs inside the worker through
``highspy``; spec 1 "Engine licence rule").

An optimization model has no experiments, so ``translate`` takes no experiment id
(``None``) and writes ``workdir/input.json`` (``ithax.engines.optimize.translate``).
``run`` solves it (``ithax.engines.optimize.solver``) and writes
``workdir/output/solution.json``: the ``summary.json`` layout of spec 2 (``status``,
``objective``, ``variables``, ``constraints``, each constraint with its ``dual``, ``null`` for
a program with an integer or binary variable; #346), with the duals again and the solver's
name and version beside it, and ``alternate``: whether a probe found a
second plan of the same objective (#176). ``collect`` returns the layout as
``Results.solution``, with no tables, and W211 among its warnings when ``alternate``.

Time (#814): with the run's time limit beside the input (``ithax.engines.time_limit``), a solve
of a program with a whole variable stops after ``SHARE`` of it, or at the model's own
``time_limit`` when that is sooner, and all the solves together after ``LAST``, so the plan
found is reported. ``solution.json`` is written before the probes for other plans, and again
after them. Without a plan it is written before the reasons are looked for
(``ithax.engines.optimize.why``, #826), and again with them as ``why``.

Cancel: a HiGHS solve called through Pyomo cannot be interrupted (engine gap, recorded in
``docs/DECISIONS.md``), so ``run`` checks ``cancel`` before and after the solve, and before
each alternate-optimum probe (review of PR #178), and writes nothing when it is set; a
solve longer than the cancel grace is ended by the run target, which terminates the worker.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results
from ithax.engines.features import unsupported
from ithax.engines.optimize.translate import INPUT_FILE, read_input, write_input
from ithax.engines.optimize.values import is_tight
from ithax.engines.time_limit import LAST, SHARE, NoPlanInTime, comes_first, read_time_limit
from ithax.files import atomic_write, remove
from ithax.model.issues import Issue
from ithax.model.model import LinearProgram, Model
from ithax.strict_json import encode_json, read_json_object_file

if TYPE_CHECKING:  # the engine is imported where it runs (#658)
    from ithax.engines.optimize.solver import Outcome

__all__ = ["ALTERNATE_OPTIMA", "INPUT_FILE", "SOLUTION_FILE", "SOLUTION_KEYS", "HighsAdapter"]

#: Where ``run`` writes the solution, relative to ``workdir``.
SOLUTION_FILE = Path("output") / "solution.json"
#: Spec 2: the keys of an optimization ``summary.json`` that come from the adapter.
SOLUTION_KEYS = ("status", "objective", "gap", "settings", "variables", "constraints", "why")

#: Spec 1 W211 (#176; owner option B): the plan shown is one of several optimal plans.
ALTERNATE_OPTIMA = Issue(
    code="W211",
    component=None,
    path="/objective",
    message="Other plans reach the same objective; the plan shown is one of them.",
    hint="To prefer one of them, add a small cost or a constraint that tells them apart.",
)


def _share(program: LinearProgram) -> float:
    """The part of the run's time after which the search for a plan ends. A linear program
    stopped early has no plan to keep, so it gets all that solves may take."""
    whole = any(item.type != "continuous" for item in program.variables)
    return SHARE if whole else LAST


def _timed(
    program: LinearProgram, options: Mapping[str, object], limit_s: float | None
) -> dict[str, object]:
    """``options`` with the time a run of ``limit_s`` seconds leaves its solves."""
    from ithax.engines.optimize.solver import DEADLINE, capped

    if limit_s is None:
        return dict(options)
    timed = capped(options, limit_s * _share(program))
    return {**timed, DEADLINE: time.monotonic() + limit_s * LAST}


def _solution(program: LinearProgram, outcome: Outcome) -> dict[str, Any]:
    """What ``solution.json`` says of ``outcome``, beside the solver and a trade-off."""
    return {
        "status": outcome.status,
        "objective": outcome.objective,
        "gap": outcome.gap,
        "settings": {
            "time_limit": program.settings.time_limit,
            "mip_gap": program.settings.mip_gap,
        },
        "variables": outcome.values,
        "constraints": {
            name: {
                "tight": is_tight(slack),
                "slack": slack,
                "dual": None if outcome.duals is None else outcome.duals[name],
            }
            for name, slack in outcome.slacks.items()
        },
        "duals": outcome.duals,
        "alternate": outcome.alternate,
    }


class HighsAdapter:
    """The HiGHS adapter for the ``optimization`` domain."""

    name: str = "highs"
    # The engine's own version, which decides the results a repeat must reproduce; the
    # product's is the manifest's ``product_version`` (#78, spec 1 "Engine contract").
    version: str = metadata.version("highspy")

    def capabilities(self) -> Capabilities:
        """The ``optimization`` domain, no component types, no special hardware, no
        parallel mode, MIT, imported into the process."""
        return Capabilities(
            domains=("optimization",),
            component_types={},
            hardware=(),
            parallel_modes=(),
            licence="MIT",
            invocation="in-process",
            distribution="highspy",
        )

    def validate(self, model: Model) -> list[Issue]:
        """Checks beyond the common ones: E523 for each feature HiGHS does not solve, a
        nonlinear ``expression`` (#348), which SCIP solves (``ithax.engines.features``)."""
        return unsupported(model, "highs")

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes ``model``'s program to ``workdir/input.json``. An optimization model has
        no experiments: an ``experiment_id`` other than ``None`` raises ``ValueError``."""
        if experiment_id is not None:
            raise ValueError(
                f"an optimization model has no experiments, but {experiment_id!r} was given"
            )
        write_input(model, workdir)

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Solves the program once (``workers`` is not used) and writes
        ``workdir/output/solution.json``; writes nothing when ``cancel`` is set before or
        after the solve. ``NoPlanInTime`` (E192) when a time limit comes before a plan,
        ``SolverStopped`` when HiGHS gives no answer of the three for another reason, and
        ``PlanBroken`` (E524) when its plans break the model's own limits (#787)."""
        # The engine is imported where it runs, not with the adapter at every service start (#658).
        from ithax.engines.optimize.solver import (
            SolverStopped,
            options_for,
            solve,
            solver_version,
        )

        program = read_input(workdir)
        output = workdir / SOLUTION_FILE
        remove(output)
        if cancel.is_set():
            return
        on_progress(Progress(0.0, "Solving with HiGHS"))
        output.parent.mkdir(parents=True, exist_ok=True)
        solver = {"name": "HiGHS", "version": solver_version()}

        def write(outcome: Outcome, **more: object) -> None:
            document = {"solver": solver, **_solution(program, outcome), **more}
            atomic_write(output, encode_json(document))

        limit_s, started = read_time_limit(workdir), time.monotonic()
        options = _timed(program, options_for(program.settings), limit_s)
        try:
            outcome = solve(program, options=options, stop=cancel.is_set, on_plan=write)
        except SolverStopped as stopped:
            if cancel.is_set():  # it asks before the further solves of a broken plan (#787)
                return
            if stopped.condition != "maxTimeLimit":
                raise
            own, spent = program.settings.time_limit, time.monotonic() - started
            raise NoPlanInTime(comes_first(own, limit_s, _share(program), spent)) from stopped
        if cancel.is_set():
            remove(output)
            return
        write(outcome)
        took = time.monotonic() - started
        more = self._more(program, outcome, options, cancel, took)
        if cancel.is_set():
            remove(output)
            return
        if more:
            write(outcome, **more)
        on_progress(Progress(1.0, f"Solved: {outcome.status}"))

    def _more(
        self,
        program: LinearProgram,
        outcome: Outcome,
        options: Mapping[str, object],
        cancel: CancelToken,
        took: float,
    ) -> dict[str, Any]:
        """What stands beside a plan, the trade-off of a model with several goals (#349), or in
        its place, the reasons that there is none (#826)."""
        from ithax.engines.optimize.why import why

        if outcome.status not in ("optimal", "feasible"):
            stop = cancel.is_set
            return {"why": why(program, outcome.status, options=options, stop=stop, took=took)}
        if program.trade_off is None:
            return {}
        return {"trade_off": self._trade_off(program, options, cancel)}

    def _trade_off(
        self, program: LinearProgram, options: Mapping[str, object], cancel: CancelToken
    ) -> dict[str, Any]:
        """The front of ``program``'s trade-off (#349), for ``summary.json``: ``proven`` and
        the limits (#1026) of each point of ``front``, and how many solves it is short of
        (#814)."""
        from ithax.engines.optimize.front import front

        assert program.trade_off is not None
        stopped: list[int] = []
        points = front(program, options, stop=cancel.is_set, on_stopped=stopped.append)
        ids = ["objective", *(goal.id for goal in program.trade_off.goals)]
        return {
            "method": program.trade_off.method,
            "objectives": ids,
            "front": [
                {**{name: point.values[name] for name in ids}, "variables": dict(point.variables)}
                for point in points
            ],
            "proven": [point.proven for point in points],
            "constraints": [
                {
                    item.id: {"tight": is_tight(slack), "slack": slack}
                    for item in program.constraints
                    if (slack := point.slacks.get(item.id)) is not None
                }
                for point in points
            ],
            "stopped": sum(stopped),
        }

    def collect(self, workdir: Path) -> Results:
        """The solution ``run`` wrote, in the spec 2 layout, as ``Results.solution``;
        ``FileNotFoundError`` when ``run`` did not finish."""
        document = read_json_object_file(workdir / SOLUTION_FILE)
        # A solution written before #176 has no "alternate", and one before #347 no "gap"
        # and "settings".
        warnings = [ALTERNATE_OPTIMA] if document.get("alternate") is True else []
        solution = {key: document[key] for key in SOLUTION_KEYS if key in document}
        if "trade_off" in document:  # a model with a trade-off (#349)
            solution["trade_off"] = document["trade_off"]
        return Results(tables={}, warnings=warnings, solution=solution)
