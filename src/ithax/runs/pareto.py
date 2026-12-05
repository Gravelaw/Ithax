"""The front of a Pareto search on simulations (#350; spec 2 "Simulation-based
optimization", "Several objectives"; ``docs/research/m20-pareto-search.md``).

Every point is a vector of means, each turned to a minimization (a maximized objective's
mean is negated), so "better" is "smaller" in every place. Nothing here runs a model.

- **Dominance.** ``a`` dominates ``b`` when ``a`` is no worse in every objective, exactly,
  and strictly better in at least one; no tolerance and no test of significance (the
  research note, decision 3; as #349's front).
- **Crowding distance** (Deb, Pratap, Agarwal and Meyarivan 2002, section III-B): for each
  objective, the points sorted by it; the two ends get infinity, every other point the gap
  between its neighbours divided by the objective's range, summed over the objectives.
- **Which are confirmed.** The non-dominated points of the search stage, at most
  ``CONFIRM_LIMIT`` of them by crowding distance, the largest first and ties by key, so
  the ends of the front are always kept. The distances are exact (``Fraction``), so a gap
  near the smallest float is not lost beside a range near the largest (review of PR #385).
- **NSGA-II** (``NsgaII``; #401, owner decision #233): pymoo's ``NSGA2`` driven by ask and
  tell, so the caller evaluates each point (a simulation, or ZDT1's formula in its
  benchmark). Every argument is pymoo's default (SBX crossover, polynomial mutation, binary
  tournament, rank and crowding survival, duplicates eliminated) except the population, a
  first population drawn uniformly within the bounds with the given point as its first
  member, and a repair that clips to the bounds and rounds each integer variable. The seed
  is given (pymoo draws from its own ``numpy`` generator made from it). Each point is told
  as its minimization vector and its constraint margins (pymoo's ``G``, feasible at 0 or
  less). Whether a constraint holds is decided once, by ``satisfied``, and ``violation``
  derives pymoo's ``G`` from it (review of PR #405); a point whose objectives are undefined
  is told as violating one more constraint, and a mean that is not finite is ranked at
  ±``LARGE_MARGIN``.
- **Stopping.** The filtering is quadratic in the candidates, so each function asks
  ``stop`` once per point and raises ``Stopped`` when it is true (review of PR #385: a
  cancel must not wait for it).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import numpy as np
import numpy.typing as npt
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.duplicate import DuplicateElimination
from pymoo.core.evaluator import Evaluator
from pymoo.core.population import Population
from pymoo.core.problem import Problem
from pymoo.core.repair import Repair
from pymoo.core.sampling import Sampling
from pymoo.core.termination import NoTermination
from pymoo.operators.sampling.rnd import FloatRandomSampling
from pymoo.problems.static import StaticProblem

__all__ = [
    "CONFIRM_LIMIT",
    "FRONT_BASIS",
    "LARGE_MARGIN",
    "NsgaII",
    "SameSetting",
    "Space",
    "Stopped",
    "crowding",
    "dominates",
    "front_basis",
    "non_dominated",
    "population_size",
    "satisfied",
    "to_confirm",
    "violation",
]

#: The most front candidates confirmed besides the baseline (the research note, decision 2).
CONFIRM_LIMIT = 20
#: The fixed sentence ``search.front_basis`` holds, with the confirmation's replications.
FRONT_BASIS = (
    "Non-dominated on confirmed means of {n} replications each; means are estimates, so a "
    "point near another may swap places in a rerun with another seed."
)

#: How a margin that is not finite is told to NSGA-II: worse than any finite one a mean
#: gives, while sums of a few of them stay finite.
LARGE_MARGIN = 1e300


def satisfied(margin: float) -> bool:
    """Whether a constraint holds, from its margin (``value - mean`` for ``>=``, ``mean -
    value`` for ``<=``): at 0 or below. The one place a search decides it (review of PR
    #405). A float difference has the sign of the exact one, an overflow included (-inf
    holds, +inf does not), and a NaN margin, from a NaN mean, does not hold."""
    return margin <= 0


def violation(margin: float) -> float:
    """pymoo's ``G`` for a margin, from ``satisfied``: 0 when it holds, otherwise the margin,
    at most ``LARGE_MARGIN`` (an infinite or NaN violation is ``LARGE_MARGIN``)."""
    if satisfied(margin):
        return 0.0
    return margin if margin < LARGE_MARGIN else LARGE_MARGIN


def _ranked(value: float) -> float:
    """A mean as pymoo ranks it: within ±``LARGE_MARGIN``, NaN as the worst."""
    if math.isnan(value):
        return LARGE_MARGIN
    return min(LARGE_MARGIN, max(-LARGE_MARGIN, value))


class Stopped(Exception):
    """``stop`` was true while the front was being found."""


def _never() -> bool:
    return False


def _check(stop: Callable[[], bool]) -> None:
    if stop():
        raise Stopped


def front_basis(replications: int) -> str:
    """``FRONT_BASIS`` for confirmations of ``replications`` replications."""
    return FRONT_BASIS.format(n=replications)


def population_size(budget: int) -> int:
    """NSGA-II's population for ``budget`` candidates: at least five generations, between 2
    (the crossover's two parents) and Optuna's default 50."""
    return max(2, min(50, budget // 5))


def dominates(a: Sequence[float], b: Sequence[float]) -> bool:
    """Whether ``a`` is no worse than ``b`` in every objective and better in one."""
    pairs = list(zip(a, b, strict=True))
    return all(x <= y for x, y in pairs) and any(x < y for x, y in pairs)


def non_dominated(
    points: Mapping[int, Sequence[float]], stop: Callable[[], bool] = _never
) -> list[int]:
    """The keys of the points no other point dominates, in key order."""
    kept = []
    for key, point in points.items():
        _check(stop)
        if not any(dominates(other, point) for other in points.values()):
            kept.append(key)
    return sorted(kept)


def crowding(
    points: Mapping[int, Sequence[float]], stop: Callable[[], bool] = _never
) -> dict[int, Fraction | None]:
    """Each point's crowding distance among ``points``, exactly; ``None`` is infinite (an
    end of the front in some objective, or a mean that is not finite)."""
    distance: dict[int, Fraction | None] = dict.fromkeys(points, Fraction(0))
    count = len(next(iter(points.values()), ()))
    for objective in range(count):
        _check(stop)
        for key in points:
            if not math.isfinite(points[key][objective]):
                distance[key] = None
        finite = [key for key in points if math.isfinite(points[key][objective])]
        if not finite:
            continue
        ordered = sorted(finite, key=lambda key: (points[key][objective], key))
        exact = {key: Fraction(points[key][objective]) for key in ordered}
        distance[ordered[0]] = distance[ordered[-1]] = None
        span = exact[ordered[-1]] - exact[ordered[0]]
        if not span:
            continue
        for before, key, after in zip(ordered, ordered[1:], ordered[2:], strict=False):
            found = distance[key]
            if found is not None:
                distance[key] = found + (exact[after] - exact[before]) / span
    return distance


def to_confirm(
    points: Mapping[int, Sequence[float]], stop: Callable[[], bool] = _never
) -> tuple[list[int], bool]:
    """The keys of the non-dominated ``points`` to confirm, in key order, and whether any
    were left out by ``CONFIRM_LIMIT``. ``Stopped`` when ``stop`` became true."""
    front = {key: points[key] for key in non_dominated(points, stop)}
    if len(front) <= CONFIRM_LIMIT:
        return sorted(front), False
    distance = crowding(front, stop)

    def rank(key: int) -> tuple[bool, Fraction, int]:
        found = distance[key]
        return (found is not None, -(found or Fraction(0)), key)

    kept = sorted(front, key=rank)[:CONFIRM_LIMIT]
    return sorted(kept), True


#: Points as pymoo holds them: one row per point, one column per variable.
Points = npt.NDArray[np.float64]
#: One flag per point, as pymoo's duplicate check marks them.
Flags = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Space:
    """The variables NSGA-II searches: each one's bounds, and whether it is an integer."""

    lows: tuple[float, ...]
    highs: tuple[float, ...]
    integer: tuple[bool, ...]


class _Round(Repair):  # type: ignore[misc]  # pymoo is untyped
    """Clips each point to the bounds and rounds each integer variable."""

    def __init__(self, integer: Sequence[bool]) -> None:
        super().__init__()
        self.integer = np.asarray(integer, dtype=bool)

    def _do(self, problem: Problem, X: Points, **kwargs: object) -> Points:
        found: Points = np.clip(X, problem.xl, problem.xu)
        found[:, self.integer] = np.round(found[:, self.integer])
        return found


class _FirstThenUniform(Sampling):  # type: ignore[misc]  # pymoo is untyped
    """pymoo's uniform first population, each integer variable uniform over its integers
    (a rounded uniform float would give each end half the weight, and a small range might
    never reach one end; review of PR #405), with ``first`` as its first point when
    given."""

    def __init__(
        self, first: Sequence[float] | None, integer: Sequence[bool], space: Space
    ) -> None:
        super().__init__()
        self.first = first
        self.integer = np.asarray(integer, dtype=bool)
        self.space = space

    def _values(self, column: int, at_most: int) -> list[float] | None:
        """An integer variable's values, the first point's last; ``None`` when it has more
        than ``at_most``."""
        low, high = self.space.lows[column], self.space.highs[column]
        if high - low + 1 > at_most:
            return None
        values = [low + step for step in range(int(high - low) + 1)]
        if self.first is not None and self.first[column] in values:
            values.remove(self.first[column])
            values.append(self.first[column])
        return values

    def _do(
        self,
        problem: Problem,
        n_samples: int,
        random_state: np.random.Generator | None = None,
        **kwargs: object,
    ) -> Points:
        found = FloatRandomSampling().do(problem, n_samples, random_state=random_state)
        points: Points = found.get("X")
        low, high = problem.xl[self.integer], problem.xu[self.integer]
        span = high - low
        fraction = (points[:, self.integer] - low) / np.where(span > 0, span, 1.0)
        points[:, self.integer] = np.minimum(low + np.floor(fraction * (span + 1)), high)
        assert random_state is not None  # pymoo's Sampling.do always gives its generator
        for column in np.flatnonzero(self.integer):
            self._deal(points, int(column), random_state)
        if self.first is not None:
            points[0] = self.first
        return points

    def _deal(self, points: Points, column: int, random_state: np.random.Generator) -> None:
        """When an integer variable has no more values than the population, every value is
        dealt in a shuffled cycle to the rows after the first point (the first point's own
        value last), so the population holds each one (review of PR #405)."""
        rows = len(points) - (0 if self.first is None else 1)
        values = self._values(column, at_most=len(points))
        if values is None:
            return
        dealt = [values[index % len(values)] for index in range(rows)]
        points[len(points) - rows :, column] = random_state.permutation(dealt)


class SameSetting(DuplicateElimination):  # type: ignore[misc]  # pymoo is untyped
    """pymoo's duplicate check by the caller's identity of a point (review of PR #405): a
    point is a duplicate when ``same`` gives it the key of a point kept before it, or of one
    in the population it is checked against; keys are compared exactly. pymoo's default
    dropped any point within 1e-16 of another, whatever the variable's scale."""

    def __init__(self, same: Callable[[tuple[float, ...]], Hashable]) -> None:
        super().__init__()
        self.same = same

    def _key(self, point: Sequence[float]) -> Hashable:
        return self.same(tuple(float(value) for value in point))

    def _do(self, pop: Population, other: Population | None, is_duplicate: Flags) -> Flags:
        seen = set() if other is None else {self._key(point) for point in other.get("X")}
        for index, point in enumerate(pop.get("X")):
            key = self._key(point)
            if key in seen:
                is_duplicate[index] = True
            else:
                seen.add(key)
        return is_duplicate


class NsgaII:
    """pymoo's NSGA-II on ``space``, asked for a population of points at a time and told
    their objectives and constraint margins."""

    def __init__(
        self,
        space: Space,
        *,
        objectives: int,
        constraints: int,
        population: int,
        seed: int,
        first: Sequence[float] | None = None,
        same: Callable[[tuple[float, ...]], Hashable] = tuple,
    ) -> None:
        self.problem = Problem(
            n_var=len(space.lows),
            n_obj=objectives,
            n_ieq_constr=constraints + 1,  # the last: the objectives are defined
            xl=np.asarray(space.lows, dtype=float),
            xu=np.asarray(space.highs, dtype=float),
        )
        sampling = _FirstThenUniform(first, space.integer, space)
        self.algorithm = NSGA2(
            pop_size=population,
            sampling=sampling,
            repair=_Round(space.integer),
            eliminate_duplicates=SameSetting(same),
        )
        self.algorithm.setup(self.problem, termination=NoTermination(), seed=seed, verbose=False)
        self.asked: Any = None

    def ask(self) -> list[tuple[float, ...]]:
        """The next population's points, each variable's value as a float; empty when
        NSGA-II can make no point it has not made before (pymoo returns no population once
        duplicate elimination leaves none; review of PR #405), and then nothing is to be
        told."""
        asked = self.algorithm.ask()
        if asked is None or len(asked) == 0:
            self.asked = None
            return []
        self.asked = asked
        return [tuple(float(value) for value in point) for point in asked.get("X")]

    def tell(
        self, points: Sequence[Sequence[float] | None], margins: Sequence[Sequence[float]]
    ) -> None:
        """Each asked point's minimization vector (``None`` when undefined) and constraint
        margins, in the order asked."""
        count = 0 if self.asked is None else len(self.asked)
        if len(points) != count or len(margins) != count:
            raise ValueError(f"told {len(points)} points for {count} points")
        objectives = self.problem.n_obj
        f_rows, g_rows = [], []
        for point, margin in zip(points, margins, strict=True):
            f_rows.append([0.0] * objectives if point is None else [_ranked(v) for v in point])
            g_rows.append([*(violation(value) for value in margin), 1.0 if point is None else 0.0])
        told_problem = StaticProblem(self.problem, F=np.asarray(f_rows), G=np.asarray(g_rows))
        Evaluator().eval(told_problem, self.asked)
        self.algorithm.tell(infills=self.asked)

    def front(self) -> list[list[float]]:
        """The minimization vectors of the feasible non-dominated points of the population."""
        found = self.algorithm.opt
        if found is None:
            return []
        feasible = found.get("CV")[:, 0] <= 0
        return [[float(v) for v in row] for row in found.get("F")[feasible]]
