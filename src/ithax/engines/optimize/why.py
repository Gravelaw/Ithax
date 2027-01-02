"""Why a linear or whole-number program has no plan (#826; spec 2 "Mathematical optimization in
the model file", No plan). Nothing here optimizes: each question is another program for
``solver.solve``, and the last one HiGHS's own (guide rule 7).

``why(program, status)`` answers for ``infeasible``:

- ``changes``: the least change of the limits that allows a plan. Every limit may be missed, and
  the misses, each as a share of its limit's number, are made as small as can be together (an
  elastic program; Chinneck 2008, ch. 6). The new numbers are those that the plan found needs,
  in few digits, and are checked again; ``smallest`` says that the sum is proven the least, but
  for that rounding.
- ``conflict``: for a program of continuous variables, limits that cannot all be kept, with the
  bounds that have a part in it. The limits with a price in the elastic program are such a set
  (Farkas), and more solves leave out those that are not needed. HiGHS's own ``getIis`` is not
  asked: it takes no time limit, and 100 limits on 400 decisions kept it for minutes. More than
  ``MOST_CUT`` limits are not cut down or named, since no one could read them. The set is named
  only when a solve of it alone finds no plan. For a program with a whole variable there is
  none, since its prices prove nothing.
- ``no_whole_number``: the whole variables whose own bounds hold no whole number.

For ``unbounded``, ``runs_away``: decisions that can grow, or fall, together without end while
the objective gets better, the smallest such direction (a ray of the recession cone). What could
not be found is ``None``. ``changes`` and ``runs_away`` hold the first ``MOST_NAMED``, with their
number ``in_all``."""

from __future__ import annotations

import math
import sys
import time
from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import replace
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Context
from typing import Any

from ithax.engines.optimize.plan_check import PlanBroken, Term, plan_holds, row_holds
from ithax.engines.optimize.solver import (
    DEADLINE,
    Outcome,
    SolverStopped,
    capped,
    generated_name,
    solve,
)
from ithax.engines.optimize.values import NOISE_ULPS, clean
from ithax.model.model import LinearConstraint, LinearObjective, LinearProgram, Variable
from ithax.model.planning import MADE

__all__ = ["BUILD_S", "MOST_CUT", "MOST_NAMED", "ROUNDED", "SECONDS", "why"]

#: The most time that the reasons take, and what each solve may (proposed; also within the
#: run's own time).
SECONDS = 10.0
#: The seconds that building a program takes at most for each of its numbers, three times what
#: was measured on a busy machine.
BUILD_S = 5e-5
#: The most limits that are cut down, a solve for each.
MOST_CUT = 100
#: The most changes and decisions that are named, and the most bounds.
MOST_NAMED = 100
#: The most of a change that rounding its new number adds.
ROUNDED = 1e-4
#: A price or a step below this share of the largest is a solver's noise.
_NOISE = 1e-7
#: A miss of a limit above this is one to HiGHS, whose tolerance is 1e-7.
_MISSED = 1e-6

_Solve = Callable[[LinearProgram], Outcome | None]


def why(
    program: LinearProgram,
    status: str,
    *,
    options: Mapping[str, object] | None = None,
    stop: Callable[[], bool] = lambda: False,
) -> dict[str, Any] | None:
    """Why ``program``, which ended with ``status``, has no plan (module docstring); ``None``
    for any other status. ``options`` are those of its solve. A solve starts only with the time
    left to build it, which has no limit of its own (``BUILD_S``)."""
    ends = time.monotonic() + SECONDS
    deadline = (options or {}).get(DEADLINE)
    if isinstance(deadline, float):
        ends = min(ends, deadline)

    def ask(asked: LinearProgram) -> Outcome | None:
        left = ends - time.monotonic()
        if stop() or left <= BUILD_S * _numbers(asked):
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


def _numbers(program: LinearProgram) -> int:
    """How many decisions, limits and coefficients ``program`` has."""
    rows = program.constraints
    return len(program.variables) + len(rows) + sum(len(row.linear) for row in rows)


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
        if row.id.startswith(MADE):  # part of a planning word, and no limit of the file
            rows.append(row)
            continue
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
    """The limits that the plan ``values`` misses, each with the number that it needs; ``None``
    when there is no plan with these numbers."""
    plan = {item.id: values[item.id] for item in program.variables}
    whole = {item.id for item in program.variables if item.type != "continuous"}
    rows = tuple(
        row if _keeps(row, plan, whole) else _loosened(row, plan) for row in program.constraints
    )
    pairs = [
        (old, new) for old, new in zip(program.constraints, rows, strict=True) if old is not new
    ]
    loosened = replace(program, constraints=rows)
    if not pairs or not plan_holds(loosened, plan):
        return None
    # A rounded equality is kept within a tolerance only, so a solve has to agree.
    if any(new.op == "==" for _, new in pairs):
        again = ask(replace(loosened, objective=LinearObjective("minimize", {})))
        if again is None or again.status not in ("optimal", "feasible"):
            return None
    return [{"constraint": old.id, "from": old.rhs, "to": new.rhs} for old, new in pairs]


def _loosened(row: LinearConstraint, plan: Mapping[str, float]) -> LinearConstraint:
    """``row`` with the number that ``plan`` needs, in as few digits as change it by no more
    than ``ROUNDED`` of the change; that of ``==`` in as many as a number has."""
    needed = clean(math.fsum(float(c) * plan[name] for name, c in row.linear.items()))
    most = 1e-14 * abs(needed) if row.op == "==" else ROUNDED * abs(needed - float(row.rhs))
    number = needed
    for digits in range(1, 16):
        number = _loose(needed, row.op, digits)
        if abs(number - needed) <= most:
            break
    return replace(row, rhs=number)


def _keeps(row: LinearConstraint, plan: Mapping[str, float], whole: Set[str]) -> bool:
    """Whether ``plan`` keeps ``row``, also as closely as HiGHS asks: a miss of 0.5 of 1,000,000
    is within what a plan may leave for rounding, and still no plan to HiGHS. ``whole`` has the
    variables that are not continuous."""
    if not row.linear:
        return {"<=": 0 <= row.rhs, ">=": 0 >= row.rhs, "==": row.rhs == 0}[row.op]
    terms = [Term(float(c), plan[name], name in whole) for name, c in row.linear.items()]
    parts = [*(term.coefficient * term.value for term in terms), -float(row.rhs)]
    missed = math.fsum(parts)
    over = {"<=": missed, ">=": -missed, "==": abs(missed)}[row.op]
    noise = max(map(abs, parts)) * NOISE_ULPS * sys.float_info.epsilon
    return row_holds(terms, row.op, float(row.rhs)) and over <= _MISSED + noise


def _loose(number: float, op: str, digits: int) -> float:
    """``number`` in ``digits`` digits: the nearest when that is as good as ``number``, or for
    ``==``, else the one that loosens the limit."""
    near = float(Context(prec=digits, rounding=ROUND_HALF_EVEN).create_decimal(number))
    if op == "==" or abs(near - number) <= 1e-12 * abs(number):
        return near
    away = ROUND_CEILING if op == "<=" else ROUND_FLOOR
    return float(Context(prec=digits, rounding=away).create_decimal(number))


# --- the limits in conflict ------------------------------------------------------------------


def _conflict(program: LinearProgram, priced: set[str], ask: _Solve) -> dict[str, Any] | None:
    """The conflict among the ``priced`` limits: each is left out in turn, and stays out when the
    rest still have no plan, until the time is over (a deletion filter; Chinneck 2008, ch. 6)."""
    rows = [row for row in program.constraints if row.id in priced]
    if not 1 <= len(rows) <= MOST_CUT or not _is_conflict(program, rows, ask):
        return None
    for row in tuple(rows):
        fewer = [other for other in rows if other is not row]
        if fewer and _is_conflict(program, fewer, ask):
            rows = fewer
    return {"constraints": [row.id for row in rows], "bounds": _bounds(program, rows, ask)}


def _with(program: LinearProgram, rows: Sequence[LinearConstraint]) -> LinearProgram:
    """``rows`` alone, with the variables in them and nothing to improve."""
    named = {name for row in rows for name in row.linear}
    variables = tuple(item for item in program.variables if item.id in named)
    return LinearProgram(variables, LinearObjective("minimize", {}), tuple(rows))


def _is_conflict(program: LinearProgram, rows: Sequence[LinearConstraint], ask: _Solve) -> bool:
    """Whether a solve finds that no plan keeps ``rows``."""
    found = ask(_with(program, rows))
    return found is not None and found.status == "infeasible"


def _bounds(
    program: LinearProgram, rows: Sequence[LinearConstraint], ask: _Solve
) -> list[dict[str, str]] | None:
    """The bounds with a part in the conflict of ``rows``; ``None`` when they are not known, or
    are more than ``MOST_NAMED``. The sum of the limits, each times its price, is a limit that
    no plan keeps: a bound has a part in that where its decision is in the sum."""
    alone = _with(program, rows)
    loosened = ask(_elastic(alone))
    if loosened is None or loosened.duals is None:
        return None
    terms: dict[str, list[float]] = {item.id: [] for item in alone.variables}
    for row in rows:
        for name, coefficient in row.linear.items():
            terms[name].append(float(coefficient) * loosened.duals[row.id])
    sums = {name: math.fsum(parts) for name, parts in terms.items()}
    least = _NOISE * max((abs(part) for parts in terms.values() for part in parts), default=0.0)
    given = {item.id: {"lower": item.lower, "upper": item.upper} for item in alone.variables}
    sides = {
        name: side
        for name, total in sums.items()
        for side in ("upper" if total > 0 else "lower",)
        if abs(total) > least and given[name][side] is not None
    }
    held = tuple(
        replace(
            item,
            lower=item.lower if sides.get(item.id) == "lower" else None,
            upper=item.upper if sides.get(item.id) == "upper" else None,
        )
        for item in alone.variables
    )
    if len(sides) > MOST_NAMED or not _is_conflict(replace(alone, variables=held), rows, ask):
        return None
    return [{"variable": name, "bound": side} for name, side in sides.items()]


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
        if not item.id.startswith(MADE)
        for step, sign in parts[item.id].items()
        if step in taken
    ] or None
