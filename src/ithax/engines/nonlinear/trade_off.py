"""SCIP as the solver of a trade-off front (#1160; ``ithax.engines.optimize.front``).

Each program of the front goes to the driver as a model's own does, in the folder ``trade-off``
of the run, and its plan is judged the same way (``adapter.sound``). It is solved with the
feasibility tolerance ``STRICT`` first: a goal held at its best value to within SCIP's own 1e-6
leaves a plan on a curve a thousandth to move, since there the move is the root of the miss. Where
SCIP has no sound answer so strictly, or not soon (``STRICT_S``), it is asked again with its own
tolerance.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeAlias

from ithax.engines.adapter import CancelToken
from ithax.engines.nonlinear.adapter import (
    INPUT_FILE,
    OUTPUT_FILE,
    STRICT,
    driver_input,
    out_of_time,
    planned,
    reported,
    slacks_of,
    sound,
    status_of,
    worth,
)
from ithax.engines.optimize.front import Solver
from ithax.engines.optimize.nodes import node_of
from ithax.engines.optimize.plan_check import PlanBroken
from ithax.engines.optimize.solver import Outcome, SolverStopped
from ithax.files import atomic_write
from ithax.model.model import Expression, LinearProgram
from ithax.strict_json import encode_json

__all__ = ["FOLDER", "MERGES", "solver_in"]

#: Where the files of the front's solves are, each in the place of the one before.
FOLDER = Path("trade-off")
#: The part of a goal's spread over the front below which two points are one
#: (``front.Solver.merges``): what the root of ``STRICT`` moves a plan by can be a few times that
#: root, and the steps of a front are a hundredth or more apart.
MERGES = 1e-3

#: The most seconds that a solve takes so strictly, and the most of its time: some never end.
STRICT_S = 10.0
STRICT_SHARE = 0.4

#: Runs the driver on an input file of a folder: its answer, ``None`` on a cancel.
Solve: TypeAlias = Callable[[Path, Path, CancelToken], dict[str, Any] | None]


def _value(expression: Expression, values: Mapping[str, float]) -> float:
    node: Any = node_of(expression)
    found = worth(node, values)
    if found is None:
        raise PlanBroken("SCIP", endless=True)
    return found


def solver_in(folder: Path, model: LinearProgram, solved: Solve, cancel: CancelToken) -> Solver:
    """SCIP for the front of ``model``, run in ``folder``, each solve by ``solved`` and with the
    model's own ``mip_gap``. A plan at which a goal has no value counts as none."""
    assert model.trade_off is not None
    formulas = [model.objective.expression, *(goal.expression for goal in model.trade_off.goals)]
    asked = _Asked(
        place=folder / FOLDER,
        limits={} if model.settings.mip_gap is None else {"mip_gap": model.settings.mip_gap},
        formulas=[formula for formula in formulas if formula is not None],
        solved=solved,
        cancel=cancel,
    )
    return Solver(solve=asked.solve, value=_value, solves_again=True, merges=MERGES)


@dataclass(frozen=True)
class _Asked:
    """What each solve of a front needs."""

    place: Path
    limits: Mapping[str, float]
    formulas: Sequence[Expression]
    solved: Solve
    cancel: CancelToken

    def solve(
        self, program: LinearProgram, options: Mapping[str, object], stop: Callable[[], bool]
    ) -> Outcome:
        """The plan of ``program``, as ``front.Solver.solve``: strictly, then as SCIP would."""
        given = driver_input(program)
        seconds = options.get("time_limit")
        ends = time.monotonic() + seconds if isinstance(seconds, float) else None
        found = self._strictly(given, seconds if isinstance(seconds, float) else None)
        if found is None or found["status"] == "timelimit":
            limits = dict(self.limits)
            if ends is not None:
                limits["time_limit"] = max(0.0, ends - time.monotonic())
            found = self._as_ever(given, limits, found)
        if not planned(found):
            return Outcome("infeasible", None, {}, {}, None)
        outcome = _outcome(given, found)
        for formula in self.formulas:  # each goal has a value there
            _value(formula, outcome.values)
        return outcome

    def _strictly(self, given: Mapping[str, Any], seconds: float | None) -> dict[str, Any] | None:
        """A sound plan at the tolerance ``STRICT``; ``None`` where SCIP gives none soon."""
        limit = STRICT_S if seconds is None else min(STRICT_S, seconds * STRICT_SHARE)
        try:
            found = self._answer(given, {**self.limits, "feasibility": STRICT, "time_limit": limit})
        except RuntimeError:  # SCIP can end in an error so strictly, or find no plan in time
            if self.cancel.is_set():
                raise
            return None
        return found if planned(found) and sound(given, found) else None

    def _as_ever(
        self, given: Mapping[str, Any], limits: Mapping[str, float], kept: dict[str, Any] | None
    ) -> dict[str, Any]:
        """The answer with SCIP's own tolerance; ``kept``, a plan found before, where that one is
        not proved better."""
        try:
            found = self._answer(given, limits)
        except RuntimeError as error:
            if kept is not None and not self.cancel.is_set():
                return kept
            if isinstance(error, SolverStopped):
                raise
            raise PlanBroken("SCIP") from error
        good = not planned(found) or sound(given, found)
        if kept is not None and not (good and found["status"] == "optimal"):
            return kept
        if not good:
            raise PlanBroken("SCIP")
        return found

    def _answer(self, given: Mapping[str, Any], limits: Mapping[str, float]) -> dict[str, Any]:
        """The driver's answer to ``given``; ``SolverStopped`` where a limit or a cancel ended it
        before it had a plan."""
        (self.place / OUTPUT_FILE).parent.mkdir(parents=True, exist_ok=True)
        atomic_write(self.place / INPUT_FILE, encode_json({**given, "limits": dict(limits)}))
        found = self.solved(self.place, INPUT_FILE, self.cancel)
        if found is None:
            raise SolverStopped("userInterrupt")
        if out_of_time(found):
            raise SolverStopped("maxTimeLimit")
        return found


def _outcome(given: Mapping[str, Any], found: Mapping[str, Any]) -> Outcome:
    """The plan of ``found``; ``PlanBroken`` for one with an infinite value."""
    values = reported(given["types"], found["values"])
    known = {name: value for name, value in values.items() if value is not None}
    status = status_of(found["status"], found["solutions"])
    if len(known) != len(values):
        raise PlanBroken("SCIP", endless=True)
    return Outcome(
        status="optimal" if status == "optimal" else "feasible",
        objective=found["objective"],
        values=known,
        slacks={name: room for name, room in slacks_of(given, found).items() if room is not None},
        duals=None,
        gap=found["gap"],
    )
