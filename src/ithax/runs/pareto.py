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
- **Stopping.** The filtering is quadratic in the candidates, so each function asks
  ``stop`` once per point and raises ``Stopped`` when it is true (review of PR #385: a
  cancel must not wait for it).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction

__all__ = [
    "CONFIRM_LIMIT",
    "FRONT_BASIS",
    "Stopped",
    "crowding",
    "dominates",
    "front_basis",
    "non_dominated",
    "population_size",
    "to_confirm",
]

#: The most front candidates confirmed besides the baseline (the research note, decision 2).
CONFIRM_LIMIT = 20
#: The fixed sentence ``search.front_basis`` holds, with the confirmation's replications.
FRONT_BASIS = (
    "Non-dominated on confirmed means of {n} replications each; means are estimates, so a "
    "point near another may swap places in a rerun with another seed."
)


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
