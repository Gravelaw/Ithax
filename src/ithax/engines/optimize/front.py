"""A trade-off front by weighted sum or ε-constraint, on HiGHS or SCIP (#349, #1160; B1;
spec 2 "Several objectives").

Nothing here optimizes: each point is a program built from the model's and solved by the
``Solver`` given, HiGHS's ``solver.solve`` unless another is (guide rule 7). With the objectives
f_0 (the model's ``objective``) to f_k, each turned to a minimization by its sign s_i:

- **Payoff table.** For each objective, its best value, then (lexicographically) the best
  sum of the others' scaled values with it held there, so a row whose solves are both
  proven is Pareto optimal; a row whose second solve finds no plan (another goal unbounded
  there) is left out. The
  ideal is each objective's best; the nadir estimate its worst over the rows; the range
  their difference (1 where it is 0).
- **Weighted sum.** For each weight vector of a grid of ``points - 1`` steps over the
  simplex, minimize sum_i w_i s_i f_i / range_i, plus ``AUGMENT`` times every scaled
  objective so a tie goes to a Pareto-optimal plan.
- **ε-constraint** (Haimes, Lasdon and Wismer 1971). For each grid of ``points`` values of
  each other objective from its ideal to its nadir, minimize s_0 f_0 / range_0, plus the
  same small sum, with s_i f_i <= s_i e_i.

- **Whole numbers.** ``AUGMENT`` is below HiGHS's tolerances, so with ``integer`` or
  ``binary`` variables a tie may still go to a plan that another beats. There each point with
  a goal of weight 0 is solved again: the best sum of those goals' scaled values, with what
  the first solve minimized held at the value it found (#1021). SCIP's tolerance is wider, and
  holds for a goal of any kind, so with it every such point is solved again (#1160).

A solve that a limit stops gives the best plan it had found, and none starts once the run's
time for them has passed (#814). The points found are kept when no
other point is at least as good in every objective and better in one, without repeats, ordered by
f_0 from its worst value to its best.
"""

from __future__ import annotations

import contextlib
import itertools
import math
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from types import MappingProxyType
from typing import Any

from ithax.engines.optimize.plan_check import PlanBroken
from ithax.engines.optimize.solver import (
    DEADLINE,
    Outcome,
    SolverStopped,
    capped,
    clean,
    generated_name,
    size,
    solve,
)
from ithax.engines.optimize.values import is_tight
from ithax.model.exact import reported
from ithax.model.model import Expression, Goal, LinearConstraint, LinearObjective, LinearProgram

__all__ = ["AUGMENT", "Point", "Solver", "front", "trade_off"]

#: The weight of the small sum that breaks ties toward Pareto-optimal plans.
AUGMENT = 1e-6
#: The least that SCIP's tolerance lets a goal of size 1 or more differ by between two points.
LEAST = 1e-6
#: Below this size a goal is optimized again in numbers of its own size (``_refined``).
TINY = 1e-3
#: Two points whose values differ by no more than this (relative above 1) are one point.
SAME = 1e-9


@dataclass(frozen=True)
class Solver:
    """What solves the programs of a front (#1160)."""

    #: Solves a program with these options; ``stop`` ends it, and ``PlanBroken`` and
    #: ``SolverStopped`` are as ``optimize.solver.solve`` raises them.
    solve: Callable[[LinearProgram, Mapping[str, object], Callable[[], bool]], Outcome]
    #: The value of a formula at a plan.
    value: Callable[[Expression, Mapping[str, float]], float]
    #: Whether the small sum that breaks ties is below its tolerance whatever the program, so that
    #: each point with a goal of weight 0 is solved again.
    solves_again: bool
    #: Two points no further apart than this part of a goal's spread over the points found are one
    #: point too: what the engine's tolerance moves a plan along a curve.
    merges: float = 0.0


def _no_formula(expression: Expression, values: Mapping[str, float]) -> float:
    raise ValueError("HiGHS solves no formula")


HIGHS = Solver(
    solve=lambda program, options, stop: solve(program, options=options, stop=stop, probe=False),
    value=_no_formula,
    solves_again=False,
)


@dataclass(frozen=True)
class Point:
    """One point of the front: each objective's value by id, and the plan."""

    values: Mapping[str, float]
    variables: Mapping[str, float]
    #: Whether HiGHS proved the solves that gave it; one stopped at a limit is kept (#814).
    proven: bool = True
    #: Each of the model's limits' room left at the plan (#1026).
    slacks: Mapping[str, float] = field(default_factory=dict)


@dataclass
class _Solves:
    """The solves of one front: their options, how many are still to come, which share the
    time that is left, when they stop, and what is told how many a limit ended that the front
    is short of."""

    options: Mapping[str, object]
    stop: Callable[[], bool]
    on_stopped: Callable[[int], None]
    left: int
    solver: Solver = HIGHS
    #: The size of each goal whose values are below 1, which a tolerance is large beside (#1160).
    sizes: dict[str, float] = field(default_factory=dict)

    def weight(self, goal: Goal) -> Fraction:
        """What brings ``goal`` to a size of 1, for a goal below it."""
        return 1 / Fraction(self.sizes.get(goal.id, 1.0))

    def late(self) -> bool:
        """Whether the time for solves has passed. Building a solve takes time too, so a
        thousand of them with none left would outlast the run."""
        deadline = self.options.get(DEADLINE)
        return isinstance(deadline, float) and time.monotonic() >= deadline

    def next_options(self) -> Mapping[str, object]:
        """The next solve's options, its time an equal part of what is left."""
        deadline = self.options.get(DEADLINE)
        share = max(1, self.left)
        self.left -= 1
        if not isinstance(deadline, float):
            return self.options
        return capped(self.options, max(0.0, deadline - time.monotonic()) / share)


def _goals(program: LinearProgram) -> list[Goal]:
    assert program.trade_off is not None
    objective = program.objective
    first = Goal("objective", objective.sense, objective.linear, objective.expression)
    return [first, *program.trade_off.goals]


def _sign(goal: Goal) -> float:
    return 1.0 if goal.sense == "minimize" else -1.0


def _value(goal: Goal, values: Mapping[str, float], solver: Solver) -> float:
    linear = goal.linear.items()
    found = sum(float(coefficient) * values.get(name, 0.0) for name, coefficient in linear)
    return found if goal.expression is None else found + solver.value(goal.expression, values)


def _formulas(parts: Sequence[tuple[Fraction, Goal]]) -> Expression | None:
    """The sum of weight * s_goal * formula, over the goals that have one; ``OverflowError``
    for a weight beyond the largest float."""
    args = []
    for weight, goal in parts:
        if goal.expression is not None and weight:
            number = Expression("number", number=float(weight) * _sign(goal))
            args.append(Expression("product", (number, goal.expression)))
    return Expression("sum", tuple(args)) if args else None


def _combined(parts: Sequence[tuple[Fraction, Goal]]) -> LinearObjective | None:
    """What to minimize for ``parts``; ``None`` when a float cannot hold a number of it."""
    linear = _summed(parts)
    try:
        formula = _formulas(parts)
    except OverflowError:
        return None
    if linear is None:
        return None
    return LinearObjective("minimize", MappingProxyType(linear), formula)


def _summed(parts: Sequence[tuple[Fraction, Goal]]) -> dict[str, float] | None:
    """The coefficients of sum(weight * s_goal * goal), summed exactly; ``None`` when one is
    beyond the largest float (review of PR #377), so that point is not solved. Loading
    refuses a model whose payoff table would be (E521)."""
    total: dict[str, Fraction] = {}
    for weight, goal in parts:
        for name, coefficient in goal.linear.items():
            term = weight * int(_sign(goal)) * Fraction(coefficient)
            total[name] = total.get(name, Fraction(0)) + term
    found = {name: reported(value) for name, value in total.items()}
    kept = {name: value for name, value in found.items() if value is not None}
    return kept if len(kept) == len(found) else None


def _limit(name: str, goal: Goal, bound: float, weight: Fraction = Fraction(1)) -> LinearConstraint:
    """s * goal <= s * bound: no worse than ``bound``; both times ``weight``, where a float can
    hold that."""
    op: Any = "<=" if goal.sense == "minimize" else ">="
    linear: dict[str, int | float] = dict(goal.linear)
    formula = goal.expression
    if weight != 1:
        scaled = {name: reported(Fraction(value) * weight) for name, value in linear.items()}
        kept = {name: value for name, value in scaled.items() if value is not None}
        if len(kept) == len(linear):
            linear, bound, times = dict(kept), bound * float(weight), float(weight)
            if formula is not None:
                formula = Expression("product", (Expression("number", number=times), formula))
    return LinearConstraint(generated_name(name), MappingProxyType(linear), op, bound, formula)


def _solve(
    program: LinearProgram,
    objective: LinearObjective | None,
    extra: Sequence[LinearConstraint],
    solves: _Solves,
    needed: bool = True,
) -> Outcome | None:
    """One solve's outcome with a plan, or ``None``: for an objective a float cannot hold, a
    solve whose plans all break one of the model's limits (#787), one that finds none, and
    when ``stop`` ends it before another. The front is told that it is short of a ``needed``
    solve that a limit ended."""
    options = solves.next_options()
    if objective is None:
        return None
    if solves.late():
        solves.on_stopped(int(needed))
        return None
    built = LinearProgram(
        variables=program.variables,
        objective=objective,
        constraints=(*program.constraints, *extra),
    )
    try:
        found = solves.solver.solve(built, options, solves.stop)
    except PlanBroken:
        return None
    except SolverStopped as stopped:
        if solves.stop():
            return None
        if not stopped.at_a_limit:
            raise
        solves.on_stopped(int(needed))
        return None
    return found if found.status in ("optimal", "feasible") else None


def _point(goals: Sequence[Goal], outcome: Outcome, solver: Solver, proven: bool = True) -> Point:
    # Cleaned beside its own terms, as the solver's objective is (#693).
    found = outcome.values
    values = {g.id: clean(_value(g, found, solver), size(g.linear, found)) for g in goals}
    plan = MappingProxyType(dict(outcome.values))
    proven = proven and outcome.status == "optimal"
    return Point(MappingProxyType(values), plan, proven, MappingProxyType(outcome.slacks))


def _payoff(
    program: LinearProgram,
    goals: Sequence[Goal],
    solves: _Solves,
) -> list[Point]:
    rows: list[Point] = []
    bests: dict[str, Outcome] = {}
    for goal in goals:
        if solves.stop():  # review of PR #377: no solve starts once the run is cancelled
            return []
        found = _solve(program, _combined([(Fraction(1), goal)]), (), solves)
        if found is not None:
            bests[goal.id] = found
    if solves.solver.solves_again:
        _refined(program, goals, bests, solves)
    for goal in goals:
        best = bests.get(goal.id)
        if best is None:
            continue
        ideal = best.status == "optimal"
        if not ideal:  # the front may end before this goal's best value
            solves.on_stopped(1)
        others = [(solves.weight(other), other) for other in goals if other is not goal]
        bound = _value(goal, best.values, solves.solver)
        hold = _limit("trade_off_hold", goal, bound, solves.weight(goal))
        if solves.stop():
            return []
        lexicographic = _solve(program, _combined(others), (hold,), solves)
        # The first solve's plan is one of many when the others can still improve on its
        # optimal face; unless the tie-break settles it, it is no Pareto point (review of
        # PR #377), so the row is left out.
        if lexicographic is not None:
            rows.append(_point(goals, lexicographic, solves.solver, proven=ideal))
    return rows


def _corners(program: LinearProgram) -> Iterator[dict[str, float]]:
    """Every decision at its lower bound, then at its upper; 1 from the other where it has none."""
    for side in (0, 1):
        values = {}
        for item in program.variables:
            lower, upper = item.lower, item.upper
            low = float(lower if lower is not None else (upper or 0) - 1)
            values[item.id] = low if side == 0 else float(upper if upper is not None else low + 1)
        yield values


def _refined(
    program: LinearProgram, goals: Sequence[Goal], bests: dict[str, Outcome], solves: _Solves
) -> None:
    """Finds the size of each goal below 1, from its values at the plans of ``bests`` and at the
    decisions' bounds, and solves for its best again, in numbers of that size, where it is so small
    that a solver's tolerance takes any plan for the best (#1160)."""
    plans: list[Mapping[str, float]] = [best.values for best in bests.values()]
    plans += _corners(program)
    for goal in goals:
        values = []
        for plan in plans:
            with contextlib.suppress(PlanBroken):  # a formula with no value there
                values.append(_value(goal, plan, solves.solver))
        size = max(values, default=0.0) - min(values, default=0.0)
        if not 0 < size < 1:
            continue
        solves.sizes[goal.id] = size
        if size < TINY and goal.id in bests and not solves.stop():
            found = _solve(program, _combined([(solves.weight(goal), goal)]), (), solves, False)
            bests[goal.id] = found or bests[goal.id]


def _weights(count: int, steps: int) -> Iterator[tuple[float, ...]]:
    """Every vector of ``count`` multiples of 1/steps summing to 1."""
    for cut in itertools.combinations(range(steps + count - 1), count - 1):
        bounds = (-1, *cut, steps + count - 1)
        yield tuple((bounds[i + 1] - bounds[i] - 1) / steps for i in range(count))


def _scaled(
    goals: Sequence[Goal], ranges: Mapping[str, Fraction], weights: Sequence[float]
) -> list[tuple[Fraction, Goal]]:
    """Each goal's weight over its range, plus the tie-break, exactly."""
    return [
        ((Fraction(weight) + Fraction(AUGMENT)) / ranges[goal.id], goal)
        for weight, goal in zip(weights, goals, strict=True)
    ]


def _range(best: float, worst: float) -> Fraction:
    """|worst - best| exactly, 1 where it is 0 or a value is not finite."""
    if not (math.isfinite(best) and math.isfinite(worst)) or best == worst:
        return Fraction(1)
    return abs(Fraction(worst) - Fraction(best))


def _count(method: str, goals: int, steps: int) -> int:
    """How many solves a method's grid of ``steps`` steps asks for."""
    if method == "weighted_sum":
        return math.comb(steps + goals - 1, goals - 1)
    return int((steps + 1) ** (goals - 1))


@dataclass(frozen=True)
class _Asked:
    """One solve of the grid: each goal's weight, and the limits on the other goals."""

    weights: tuple[float, ...]
    extra: list[LinearConstraint]


def _whole(program: LinearProgram) -> bool:
    return any(variable.type != "continuous" for variable in program.variables)


def _settled(
    program: LinearProgram,
    goals: Sequence[Goal],
    ranges: Mapping[str, Fraction],
    asked: _Asked,
    outcome: Outcome,
    solves: _Solves,
) -> Point:
    """The point of ``outcome``, or of a plan as good in the goals it weighed and better in
    those it did not (#1021). Without a proof that no plan is, the point is not proven."""
    weighed = [(w, g) for w, g in zip(asked.weights, goals, strict=True) if w]
    rest = [(1 / ranges[g.id], g) for w, g in zip(asked.weights, goals, strict=True) if not w]
    weight = Fraction(1)
    if len(weighed) == 1:
        held = weighed[0][1]
        weight = solves.weight(held)
    else:
        # Part of the first solve's objective: a term may be too large that cancelled in it.
        sum_of = _combined([(Fraction(w) / ranges[g.id], g) for w, g in weighed])
        if sum_of is None:
            return _point(goals, outcome, solves.solver, proven=False)
        held = Goal("weighed", "minimize", sum_of.linear, sum_of.expression)
    hold = _limit("trade_off_hold", held, _value(held, outcome.values, solves.solver), weight)
    second = _solve(program, _combined(rest), (*asked.extra, hold), solves, needed=False)
    found = _point(goals, outcome, solves.solver, proven=False)
    if second is None:
        return found
    better = _point(goals, second, solves.solver, proven=outcome.status == "optimal")
    # A second solve stopped early may hold a plan worse than the first one's.
    return better if better.proven or _dominates(goals, better, found) else found


def _candidates(
    program: LinearProgram,
    goals: Sequence[Goal],
    rows: Sequence[Point],
    solves: _Solves,
) -> Iterator[Point]:
    assert program.trade_off is not None
    trade_off = program.trade_off
    best = {g.id: min(_sign(g) * row.values[g.id] for row in rows) * _sign(g) for g in goals}
    worst = {g.id: max(_sign(g) * row.values[g.id] for row in rows) * _sign(g) for g in goals}
    ranges = {g.id: _range(best[g.id], worst[g.id]) for g in goals}
    steps = trade_off.points - 1
    if trade_off.method == "weighted_sum":
        grid = [_Asked(weights, []) for weights in _weights(len(goals), steps)]
    else:
        values = [
            [best[g.id] + (worst[g.id] - best[g.id]) * i / steps for i in range(steps + 1)]
            for g in goals[1:]
        ]
        first = (1.0,) + (0.0,) * (len(goals) - 1)
        grid = [
            _Asked(
                first,
                [
                    _limit(f"trade_off_{g.id}", g, e, solves.weight(g))
                    for g, e in zip(goals[1:], bounds, strict=True)
                ],
            )
            for bounds in itertools.product(*values)
        ]
    again = solves.solver.solves_again or _whole(program)
    solves.left = len(grid) + sum(again and 0.0 in asked.weights for asked in grid)
    for done, asked in enumerate(grid):
        if solves.stop():
            return
        if solves.late():
            solves.on_stopped(len(grid) - done)
            return
        outcome = _solve(
            program, _combined(_scaled(goals, ranges, asked.weights)), asked.extra, solves
        )
        if outcome is None:
            solves.left -= int(again and 0.0 in asked.weights)
        elif again and 0.0 in asked.weights:
            yield _settled(program, goals, ranges, asked, outcome, solves)
        else:
            yield _point(goals, outcome, solves.solver)


def _same(a: float, b: float, apart: float = 0.0) -> bool:
    return abs(a - b) <= max(SAME * max(1.0, abs(a), abs(b)), apart)


def _apart(goals: Sequence[Goal], points: Sequence[Point], solves: _Solves) -> dict[str, float]:
    """How far apart two points may be in each goal and still be one, beside ``SAME``: a part of
    its spread over the points, or what the tolerance alone can make."""
    found = {}
    for goal in goals if solves.solver.merges else ():
        values = [point.values[goal.id] for point in points]
        least = LEAST * solves.sizes.get(goal.id, 1.0)
        found[goal.id] = max(solves.solver.merges * (max(values) - min(values)), least)
    return found


def _dominates(
    goals: Sequence[Goal], a: Point, b: Point, apart: Mapping[str, float] = MappingProxyType({})
) -> bool:
    """Whether ``a`` is no worse than ``b`` in every objective, exactly, and better by more
    than ``SAME``, and ``apart``, in one. "No worse" takes no tolerance, so dominance is a strict
    partial order and cannot cycle (review of PR #377); near-equal points are merged as repeats."""
    no_worse = all(_sign(g) * a.values[g.id] <= _sign(g) * b.values[g.id] for g in goals)
    better = any(
        _sign(g) * a.values[g.id] < _sign(g) * b.values[g.id]
        and not _same(a.values[g.id], b.values[g.id], apart.get(g.id, 0.0))
        for g in goals
    )
    return no_worse and better


def front(
    program: LinearProgram,
    options: Mapping[str, object] | None = None,
    stop: Callable[[], bool] = lambda: False,
    on_stopped: Callable[[int], None] = lambda count: None,
    solver: Solver = HIGHS,
) -> list[Point]:
    """The trade-off front of ``program`` (which has a ``trade_off``); empty when no solve
    finds a plan, or when ``stop``, asked before each solve, is true during the payoff table.
    With a ``DEADLINE`` in ``options`` the solves share the time left, and none starts after it.
    A solve that a limit ends with a plan gives a point that is not ``proven``. ``on_stopped``
    is given how many solves the front is short of (#814): those with no plan, and those that
    did not prove a goal's best value, where the front ends."""
    assert program.trade_off is not None
    goals = _goals(program)
    grid = _count(program.trade_off.method, len(goals), program.trade_off.points - 1)
    # The time shares of the payoff table's solves.
    each = 2 if solver.solves_again or _whole(program) else 1
    solves = _Solves(dict(options or {}), stop, on_stopped, 2 * len(goals) + each * grid, solver)
    rows = _payoff(program, goals, solves)
    if not rows:
        if solves.late():
            on_stopped(grid)
        return []
    found = [*rows, *_candidates(program, goals, rows, solves)]
    apart = _apart(goals, found, solves)
    kept: list[Point] = []
    for point in sorted(found, key=lambda point: not point.proven):  # a proven one of repeats
        if any(_dominates(goals, other, point, apart) for other in found):
            continue
        if any(
            all(_same(point.values[g.id], k.values[g.id], apart.get(g.id, 0.0)) for g in goals)
            for k in kept
        ):
            continue
        kept.append(point)
    first = goals[0]
    return sorted(kept, key=lambda point: -_sign(first) * point.values[first.id])


def trade_off(
    program: LinearProgram,
    options: Mapping[str, object],
    stop: Callable[[], bool],
    solver: Solver = HIGHS,
) -> dict[str, Any]:
    """The front of ``program``'s trade-off (#349), for ``summary.json``: ``proven`` and the
    limits (#1026) of each point of ``front``, and how many solves it is short of (#814)."""
    assert program.trade_off is not None
    stopped: list[int] = []
    points = front(program, options, stop=stop, on_stopped=stopped.append, solver=solver)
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
