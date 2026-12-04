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
  the ends of the front are always kept.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

__all__ = [
    "CONFIRM_LIMIT",
    "FRONT_BASIS",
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


def non_dominated(points: Mapping[int, Sequence[float]]) -> list[int]:
    """The keys of the points no other point dominates, in key order."""
    return sorted(
        key
        for key, point in points.items()
        if not any(dominates(other, point) for other in points.values())
    )


def crowding(points: Mapping[int, Sequence[float]]) -> dict[int, float]:
    """Each point's crowding distance among ``points``."""
    distance = dict.fromkeys(points, 0.0)
    count = len(next(iter(points.values()), ()))
    for objective in range(count):
        ordered = sorted(points, key=lambda key: (points[key][objective], key))
        low, high = points[ordered[0]][objective], points[ordered[-1]][objective]
        distance[ordered[0]] = distance[ordered[-1]] = math.inf
        span = high - low
        if not span or not math.isfinite(span):
            continue
        for before, key, after in zip(ordered, ordered[1:], ordered[2:], strict=False):
            gap = (points[after][objective] - points[before][objective]) / span
            distance[key] += gap
    return distance


def to_confirm(points: Mapping[int, Sequence[float]]) -> tuple[list[int], bool]:
    """The keys of the non-dominated ``points`` to confirm, in key order, and whether any
    were left out by ``CONFIRM_LIMIT``."""
    front = {key: points[key] for key in non_dominated(points)}
    if len(front) <= CONFIRM_LIMIT:
        return sorted(front), False
    distance = crowding(front)
    kept = sorted(front, key=lambda key: (-distance[key], key))[:CONFIRM_LIMIT]
    return sorted(kept), True
