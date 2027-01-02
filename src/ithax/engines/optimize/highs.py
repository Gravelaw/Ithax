"""One linear or whole-number program for HiGHS, and what HiGHS says of it: the one module that
calls ``highspy`` (spec 2 "Optimization"; #1156, which took Pyomo out from between).

``Program`` holds a program as HiGHS reads it: the costs and bounds of its columns, and its rows
in compressed form. ``Program.solved`` gives it to HiGHS in one call and runs one solve in this
process; no executable and no subprocess are involved. Nothing here decides what an ending means
for a plan: ``ithax.engines.optimize.solver`` does.

``Condition`` names how a solve ended, by the names spec 2 uses. A solve has a bound on its
objective only when HiGHS gives one: for a linear program its own optimum, for a whole-number
program the bound of the search.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import highspy
import numpy as np
from highspy.highs import HighsCallbackEvent

__all__ = ["Condition", "Program", "Results", "version"]


class Condition(Enum):
    """How a solve ended."""

    convergenceCriteriaSatisfied = "optimal"
    provenInfeasible = "infeasible"
    unbounded = "unbounded"
    infeasibleOrUnbounded = "infeasible or unbounded"
    maxTimeLimit = "time limit"
    iterationLimit = "iteration limit"
    interrupted = "interrupted"
    objectiveLimit = "objective limit"
    error = "error"
    unknown = "unknown"


_ENDINGS: Mapping[Any, Condition] = {
    highspy.HighsModelStatus.kOptimal: Condition.convergenceCriteriaSatisfied,
    highspy.HighsModelStatus.kInfeasible: Condition.provenInfeasible,
    highspy.HighsModelStatus.kUnbounded: Condition.unbounded,
    highspy.HighsModelStatus.kUnboundedOrInfeasible: Condition.infeasibleOrUnbounded,
    highspy.HighsModelStatus.kTimeLimit: Condition.maxTimeLimit,
    highspy.HighsModelStatus.kIterationLimit: Condition.iterationLimit,
    highspy.HighsModelStatus.kSolutionLimit: Condition.iterationLimit,
    highspy.HighsModelStatus.kInterrupt: Condition.interrupted,
    highspy.HighsModelStatus.kObjectiveBound: Condition.objectiveLimit,
    highspy.HighsModelStatus.kObjectiveTarget: Condition.objectiveLimit,
    highspy.HighsModelStatus.kLoadError: Condition.error,
    highspy.HighsModelStatus.kModelError: Condition.error,
    highspy.HighsModelStatus.kPresolveError: Condition.error,
    highspy.HighsModelStatus.kSolveError: Condition.error,
    highspy.HighsModelStatus.kPostsolveError: Condition.error,
}
#: ``HighsInfo.primal_solution_status`` of a point that meets the program.
_FEASIBLE = 2
#: The threads HiGHS's one scheduler of this process was last started with.
_threads: list[int] = []


@dataclass
class Results:
    """What one solve gave. ``values`` and ``duals`` are in the order of the program's columns
    and rows; ``duals`` is ``None`` when HiGHS has none, as for a whole-number program."""

    termination_condition: Condition
    incumbent_objective: float | None = None
    objective_bound: float | None = None
    values: Sequence[float] = ()
    duals: Sequence[float] | None = None


@dataclass
class Program:
    """A program as HiGHS reads it, in numbers alone. ``None`` is a bound that is not there."""

    minimize: bool
    costs: list[float]
    lower: list[float]
    upper: list[float]
    whole: list[bool]
    row_lower: list[float] = field(default_factory=list)
    row_upper: list[float] = field(default_factory=list)
    starts: list[int] = field(default_factory=lambda: [0])
    columns: list[int] = field(default_factory=list)
    numbers: list[float] = field(default_factory=list)

    def add_row(self, op: str, rhs: float, terms: Iterable[tuple[int, float]]) -> int:
        """Adds the row ``terms op rhs``, each term a column and its coefficient; its place."""
        for column, number in terms:
            if number != 0:
                self.columns.append(column)
                self.numbers.append(number)
        self.starts.append(len(self.columns))
        self.row_lower.append(-highspy.kHighsInf if op == "<=" else rhs)
        self.row_upper.append(highspy.kHighsInf if op == ">=" else rhs)
        return len(self.row_lower) - 1

    def _lp(self) -> highspy.HighsLp:
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = len(self.costs), len(self.row_lower)
        lp.sense_ = highspy.ObjSense.kMinimize if self.minimize else highspy.ObjSense.kMaximize
        lp.col_cost_ = np.array(self.costs, dtype=np.double)
        lp.col_lower_ = np.array(self.lower, dtype=np.double)
        lp.col_upper_ = np.array(self.upper, dtype=np.double)
        lp.row_lower_ = np.array(self.row_lower, dtype=np.double)
        lp.row_upper_ = np.array(self.row_upper, dtype=np.double)
        lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
        lp.a_matrix_.start_ = np.array(self.starts, dtype=np.int32)
        lp.a_matrix_.index_ = np.array(self.columns, dtype=np.int32)
        lp.a_matrix_.value_ = np.array(self.numbers, dtype=np.double)
        if any(self.whole):
            kinds = highspy.HighsVarType
            lp.integrality_ = [kinds.kInteger if item else kinds.kContinuous for item in self.whole]
        return lp

    def solved(
        self, options: Mapping[str, Any], interrupt: Callable[[], bool] | None = None
    ) -> Results:
        """One solve with HiGHS's ``options``. ``interrupt``, asked while HiGHS searches, ends it
        once it is true; HiGHS does not ask in its presolve, nor in the first linear program of
        a whole-number one. What ``interrupt`` raises is raised here."""
        highs = _started(options)
        raised = [] if interrupt is None else _ask(highs, interrupt)
        if highs.passModel(self._lp()) == highspy.HighsStatus.kError:
            return Results(Condition.error)
        highs.run()
        if raised:
            raise raised[0]
        return self._read(highs)

    def _read(self, highs: highspy.Highs) -> Results:
        ending = _ENDINGS.get(highs.getModelStatus(), Condition.unknown)
        info = highs.getInfo()
        found = info.primal_solution_status == _FEASIBLE
        objective = float(info.objective_function_value) if found else None
        if info.mip_node_count != -1:
            bound: float | None = float(info.mip_dual_bound)
        else:
            bound = objective if ending is Condition.convergenceCriteriaSatisfied else None
        solution = highs.getSolution()
        return Results(
            ending,
            objective,
            bound,
            solution.col_value if solution.value_valid else (),
            solution.row_dual if solution.dual_valid else None,
        )


@dataclass(frozen=True)
class Ranged:
    """A linear plan's goal and, by row, its dual and the numbers of the limit from ``low`` to
    ``high`` over which HiGHS's basis, and so the dual, stays as it is."""

    objective: float
    duals: Sequence[float]
    low: Sequence[float]
    high: Sequence[float]


class Ranging:
    """A linear program that HiGHS holds solved, to ask what its limits are worth, and to solve
    again with one of them moved: each solve starts from the plan before."""

    def __init__(
        self, program: Program, options: Mapping[str, Any], interrupt: Callable[[], bool]
    ) -> None:
        self.program = program
        self._highs = _started(options)
        self._raised = _ask(self._highs, interrupt)
        self._highs.passModel(program._lp())
        #: Whether the last solve left no plan.
        self.is_impossible = False

    def now(self) -> Ranged | None:
        """The plan as the program stands; ``None`` when it has none, or none was found."""
        self._highs.run()
        if self._raised:
            raise self._raised[0]
        ending = self._highs.getModelStatus()
        self.is_impossible = ending == highspy.HighsModelStatus.kInfeasible
        if ending != highspy.HighsModelStatus.kOptimal:
            return None
        status, ranging = self._highs.getRanging()
        if status == highspy.HighsStatus.kError or not ranging.valid:
            return None
        solution = self._highs.getSolution()
        low, high = list(ranging.row_bound_dn.value_), list(ranging.row_bound_up.value_)
        # The plan does not rest on a row in the basis, which HiGHS ranges in another sense: it
        # can move away from what the plan uses without end.
        for row, held in enumerate(self._highs.getBasis().row_status):
            if held == highspy.HighsBasisStatus.kBasic:
                reached = solution.row_value[row]
                low[row] = (
                    -math.inf if self.program.row_upper[row] == highspy.kHighsInf else reached
                )
                high[row] = (
                    math.inf if self.program.row_lower[row] == -highspy.kHighsInf else reached
                )
        objective = float(self._highs.getInfo().objective_function_value)
        return Ranged(objective, list(solution.row_dual), low, high)

    def moved(self, row: int, at: float, to: float) -> Ranged | None:
        """``now`` with the limit ``row``, whose number is ``at``, at ``to``; it is then put
        back."""
        lower, upper = self.program.row_lower[row], self.program.row_upper[row]
        ends = [to if end == at else end for end in (lower, upper)]
        self._highs.changeRowBounds(row, *ends)
        try:
            return self.now()
        finally:
            self._highs.changeRowBounds(row, lower, upper)


def _started(options: Mapping[str, Any]) -> highspy.Highs:
    """HiGHS with ``options``, silent."""
    highs = highspy.Highs()  # type: ignore[no-untyped-call]
    highs.setOptionValue("output_flag", False)
    for name, value in options.items():
        highs.setOptionValue(name, value)
    _share_threads(options.get("threads", 0))
    return highs


def _share_threads(threads: int) -> None:
    """Starts HiGHS's scheduler again when another number of ``threads`` is asked for, 0 for its
    own choice: it has one in a process, which refuses a solve with another number, and which
    would give a solve that names none the number of the solve before."""
    if _threads != [threads]:
        highspy.Highs.resetGlobalScheduler(True)
        _threads[:] = [threads]


def _ask(highs: highspy.Highs, interrupt: Callable[[], bool]) -> list[Exception]:
    """Has ``highs`` ask ``interrupt``; what that raises is put in the list returned, since
    HiGHS would only end with an error of its own."""
    raised: list[Exception] = []

    def asked(event: HighsCallbackEvent) -> None:
        try:
            ended = interrupt()
        except Exception as error:
            raised.append(error)
            ended = True
        if ended:
            event.interrupt()

    highs.cbSimplexInterrupt += asked
    highs.cbIpmInterrupt += asked
    highs.cbMipInterrupt += asked
    return raised


def version() -> str:
    """HiGHS's version, as ``1.16.0``."""
    parts = (
        highspy.HIGHS_VERSION_MAJOR,
        highspy.HIGHS_VERSION_MINOR,
        highspy.HIGHS_VERSION_PATCH,
    )
    return ".".join(str(part) for part in parts)
