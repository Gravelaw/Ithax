"""Why a linear or whole-number program has no plan (#826; spec 2 "Mathematical optimization in
the model file", No plan). Nothing here optimizes: each question is another program for
``solver.solve``, and the last one HiGHS's own (guide rule 7).

``why(program, status)`` answers for ``infeasible``:

- ``changes``: the least change of the limits that allows a plan. Every limit may be missed, and
  the misses, each as a share of its limit's number, are made as small as can be together (an
  elastic program; Chinneck 2008, ch. 6). The new numbers are those that the plan found needs,
  rounded to few digits and checked again; ``smallest`` says that the sum is proven the least.
- ``conflict``: for a program of continuous variables, limits that cannot all be kept, with the
  bounds that have a part in it. The limits with a price in the elastic program are such a set
  (Farkas); HiGHS's ``getIis`` cuts it to one where every member is needed. HiGHS cannot be
  stopped there, so it is not asked of more than ``MOST_CUT`` limits, a set that no one could
  read either. The set is named only when a solve of those limits alone finds no plan. For a
  program with a whole variable there is none, since neither step holds for it.
- ``no_whole_number``: the whole variables whose own bounds hold no whole number.

For ``unbounded``, ``runs_away``: decisions that can grow, or fall, together without end while
the objective gets better, the smallest such direction (a ray of the recession cone). What could
not be found is ``None``. ``changes`` and ``runs_away`` hold the first ``MOST_NAMED``, with their
number ``in_all``."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import replace
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Context
from typing import Any

import highspy

from ithax.engines.optimize.plan_check import PlanBroken, Term, plan_holds, row_holds, row_scale
from ithax.engines.optimize.solver import Outcome, SolverStopped, capped, generated_name, solve
from ithax.engines.optimize.values import clean
from ithax.model.model import LinearConstraint, LinearObjective, LinearProgram, Variable

__all__ = ["MOST_CUT", "MOST_NAMED", "SECONDS", "why"]

#: The most time that the reasons take, and what each solve may (proposed; also within the
#: run's own time).
SECONDS = 10.0
#: The most limits that ``getIis`` is asked to cut down, and decisions in them: it takes no
#: time limit, and 3,000 of each took over a minute.
MOST_CUT = 100
#: The most changes and decisions that are named, and the most bounds.
MOST_NAMED = 100
_MOST_DECISIONS = 1_000
#: A price or a step below this share of the largest is a solver's noise.
_NOISE = 1e-7

_Solve = Callable[[LinearProgram], Outcome | None]


def why(
    program: LinearProgram,
    status: str,
    *,
    options: Mapping[str, object] | None = None,
    stop: Callable[[], bool] = lambda: False,
) -> dict[str, Any] | None:
    """Why ``program``, which ended with ``status``, has no plan (module docstring); ``None``
    for any other status. ``options`` are those of its solve."""
    ends = time.monotonic() + SECONDS

    def ask(asked: LinearProgram) -> Outcome | None:
        left = ends - time.monotonic()
        if stop() or left <= 0:
            return None
        try:
            return solve(asked, options=capped(options or {}, left), stop=stop, probe=False)
        except (SolverStopped, PlanBroken):
            return None

    if status == "infeasible":
        return _infeasible(program, ask)
    if status != "unbounded":
        return None
    away = _runs_away(program, ask)
    return {"runs_away": away and away[:MOST_NAMED], "in_all": len(away or ())}


def _infeasible(program: LinearProgram, ask: _Solve) -> dict[str, Any]:
    found: dict[str, Any] = {"conflict": None, "changes": None, "in_all": 0, "smallest": False}
    found["no_whole_number"] = [
        item.id for item in program.variables if item.type == "integer" and _is_hollow(item)
    ]
    if found["no_whole_number"]:
        return found
    loosened = ask(_elastic(program))
    if loosened is None or loosened.status not in ("optimal", "feasible"):
        return found
    changes = _changes(program, loosened.values, ask)
    if changes is not None:
        found["changes"], found["in_all"] = changes[:MOST_NAMED], len(changes)
        found["smallest"] = loosened.status == "optimal"
    if loosened.duals is not None:
        found["conflict"] = _conflict(program, _large(loosened.duals), ask)
    return found


def _is_hollow(variable: Variable) -> bool:
    """Whether no whole number is within the bounds of ``variable``."""
    if variable.lower is None or variable.upper is None:
        return False
    return math.ceil(variable.lower) > math.floor(variable.upper)


def _large(numbers: Mapping[str, float]) -> set[str]:
    """The names whose number is not noise beside the largest."""
    least = _NOISE * max(map(abs, numbers.values()), default=0.0)
    return {name for name, value in numbers.items() if abs(value) > least}


# --- the least change ------------------------------------------------------------------------


def _elastic(program: LinearProgram) -> LinearProgram:
    """``program`` with a miss for each limit, over and under it for ``==``, and the sum of
    the misses, each as a share of its limit's number, to minimize."""
    variables = list(program.variables)
    rows: list[LinearConstraint] = []
    cost: dict[str, int | float] = {}
    for row in program.constraints:
        size = _size(row)
        linear = dict(row.linear)
        for op, sign in (("<=", -1.0), (">=", 1.0)):
            if row.op not in (op, "=="):
                continue
            missed = generated_name(f"{op} {row.id}")
            variables.append(Variable(missed, "continuous", 0, None))
            linear[missed] = sign * size  # so a miss of 1 is all of the limit's number
            cost[missed] = 1
        rows.append(replace(row, linear=linear))
    return LinearProgram(tuple(variables), LinearObjective("minimize", cost), tuple(rows))


def _size(row: LinearConstraint) -> float:
    """The number that a miss of the limit is a share of: its own, or for 0 its largest
    coefficient."""
    return abs(float(row.rhs)) or max(map(abs, map(float, row.linear.values())), default=0.0) or 1.0


def _changes(
    program: LinearProgram, values: Mapping[str, float], ask: _Solve
) -> list[dict[str, Any]] | None:
    """The limits that the plan ``values`` misses, each with the number that it needs in as few
    digits as still allow a plan; ``None`` when no such numbers were found."""
    plan = {item.id: values[item.id] for item in program.variables}
    whole = {item.id for item in program.variables if item.type != "continuous"}
    needed = {
        row.id: clean(math.fsum(float(c) * plan[name] for name, c in row.linear.items()))
        for row in program.constraints
        if not _keeps(row, plan, whole)
    }
    for digits in (6, 9, 15):
        changed = tuple(
            replace(row, rhs=_loose(needed[row.id], row.op, digits)) if row.id in needed else row
            for row in program.constraints
        )
        pairs = [
            (old, new) for old, new in zip(program.constraints, changed, strict=True) if old != new
        ]
        loosened = replace(program, constraints=changed)
        if len(pairs) < max(1, len(needed)) or not plan_holds(loosened, plan):
            continue
        # A rounded equality is kept within a tolerance only, so a solve has to agree.
        if any(new.op == "==" for _, new in pairs):
            again = ask(replace(loosened, objective=LinearObjective("minimize", {})))
            if again is None or again.status not in ("optimal", "feasible"):
                continue
        return [{"constraint": old.id, "from": old.rhs, "to": new.rhs} for old, new in pairs]
    return None


def _keeps(row: LinearConstraint, plan: Mapping[str, float], whole: Set[str]) -> bool:
    """Whether ``plan`` keeps ``row``; ``whole`` has the variables that are not continuous."""
    if not row.linear:
        return {"<=": 0 <= row.rhs, ">=": 0 >= row.rhs, "==": row.rhs == 0}[row.op]
    terms = [Term(float(c), plan[name], name in whole) for name, c in row.linear.items()]
    return row_holds(terms, row.op, float(row.rhs))


def _loose(number: float, op: str, digits: int) -> float:
    """``number`` in ``digits`` digits: the nearest when that is as good as ``number``, or for
    ``==``, else the one that loosens the limit."""
    near = float(Context(prec=digits, rounding=ROUND_HALF_EVEN).create_decimal(number))
    if op == "==" or abs(near - number) <= 1e-9 * abs(number):
        return near
    away = ROUND_CEILING if op == "<=" else ROUND_FLOOR
    return float(Context(prec=digits, rounding=away).create_decimal(number))


# --- the limits in conflict ------------------------------------------------------------------


def _conflict(program: LinearProgram, priced: set[str], ask: _Solve) -> dict[str, Any] | None:
    """The conflict among the ``priced`` limits, once a solve of it alone has no plan."""
    rows = [row for row in program.constraints if row.id in priced]
    if not 1 <= len(rows) <= MOST_CUT:
        return None
    bounds: list[dict[str, str]] | None = None
    cut = _cut(program, rows)
    if cut is not None and _is_conflict(program, *cut, ask):
        rows, bounds = cut
    elif not _is_conflict(program, rows, None, ask):
        return None
    if bounds is not None and len(bounds) > MOST_NAMED:
        bounds = None
    return {"constraints": [row.id for row in rows], "bounds": bounds}


def _is_conflict(
    program: LinearProgram,
    rows: Sequence[LinearConstraint],
    bounds: list[dict[str, str]] | None,
    ask: _Solve,
) -> bool:
    """Whether no plan keeps ``rows`` with only ``bounds``, or with every bound for ``None``."""
    named = {name for row in rows for name in row.linear}
    variables = [item for item in program.variables if item.id in named]
    if bounds is not None:
        kept = {(item["variable"], item["bound"]) for item in bounds}
        variables = [
            replace(
                item,
                lower=item.lower if (item.id, "lower") in kept else None,
                upper=item.upper if (item.id, "upper") in kept else None,
            )
            for item in variables
        ]
    goal = LinearObjective("minimize", {})
    found = ask(LinearProgram(tuple(variables), goal, tuple(rows)))
    return found is not None and found.status == "infeasible"


def _cut(
    program: LinearProgram, rows: Sequence[LinearConstraint]
) -> tuple[list[LinearConstraint], list[dict[str, str]]] | None:
    """The limits and the bounds of HiGHS's irreducible infeasible subset of ``rows``."""
    named = {name for row in rows for name in row.linear}
    variables = [item for item in program.variables if item.id in named]
    if not variables:
        return [rows[0]], []  # a limit on nothing, which does not hold
    if len(variables) > _MOST_DECISIONS:
        return None
    highs = highspy.Highs()  # type: ignore[no-untyped-call]
    highs.setOptionValue("output_flag", False)
    strategy = highspy.IisStrategy
    chosen = int(strategy.kIisStrategyFromLp) | int(strategy.kIisStrategyIrreducible)
    highs.setOptionValue("iis_strategy", chosen)
    infinite = highspy.kHighsInf
    for item in variables:
        lower = -infinite if item.lower is None else float(item.lower)
        highs.addVar(lower, infinite if item.upper is None else float(item.upper))
    at = {item.id: index for index, item in enumerate(variables)}
    for row in rows:
        scale = row_scale(map(float, row.linear.values()), float(row.rhs))
        rhs = float(row.rhs) * scale
        columns = [at[name] for name in row.linear]
        numbers = [float(value) * scale for value in row.linear.values()]
        lower, upper = (-infinite if row.op == "<=" else rhs), (infinite if row.op == ">=" else rhs)
        highs.addRow(lower, upper, len(columns), columns, numbers)
    _, found = highs.getIis()
    if not found.valid_ or not len(found.row_index_):
        return None
    status = highspy.IisBoundStatus
    sides = {
        int(status.kIisBoundStatusLower): ("lower",),
        int(status.kIisBoundStatusUpper): ("upper",),
        int(status.kIisBoundStatusBoxed): ("lower", "upper"),
    }
    bounds = [
        {"variable": variables[index].id, "bound": side}
        for index, held in zip(found.col_index_, found.col_bound_, strict=True)
        for side in sides.get(int(held), ())
    ]
    return [rows[index] for index in sorted(found.row_index_)], bounds


# --- the decisions that run away -------------------------------------------------------------


def _runs_away(program: LinearProgram, ask: _Solve) -> list[dict[str, str]] | None:
    """The decisions of the shortest step, in the sum of its parts, that can be taken again
    and again: it keeps every limit and bound, and each time the objective gains the same."""
    parts: dict[str, dict[str, float]] = {}  # the steps up and down of each decision
    steps: list[Variable] = []
    for item in program.variables:
        parts[item.id] = {}
        if item.type == "binary":
            continue
        for bound, word, sign in ((item.upper, "up", 1.0), (item.lower, "down", -1.0)):
            if bound is None:
                step = generated_name(f"{word} {item.id}")
                steps.append(Variable(step, "continuous", 0, None))
                parts[item.id][step] = sign

    def of_steps(linear: Mapping[str, int | float], by: float = 1.0) -> dict[str, int | float]:
        return {
            step: sign * float(c) * by
            for name, c in linear.items()
            for step, sign in parts[name].items()
        }

    goal = program.objective
    largest = max(map(abs, map(float, goal.linear.values())), default=0.0)
    if not largest:
        return None
    better = (1.0 if goal.sense == "maximize" else -1.0) / largest
    rows = [replace(row, linear=of_steps(row.linear), rhs=0) for row in program.constraints]
    gain = LinearConstraint(generated_name("gain"), of_steps(goal.linear, better), "==", 1)
    total = LinearObjective("minimize", {step.id: 1 for step in steps})
    found = ask(LinearProgram(tuple(steps), total, (*rows, gain)))
    if found is None or found.status != "optimal":
        return None
    taken = _large(found.values)
    first = sorted(program.variables, key=lambda item: not goal.linear.get(item.id, 0))
    return [
        {"variable": item.id, "direction": "up" if sign > 0 else "down"}
        for item in first
        for step, sign in parts[item.id].items()
        if step in taken
    ] or None
