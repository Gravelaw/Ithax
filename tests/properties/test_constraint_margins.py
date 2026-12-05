"""Properties: a search decides a constraint once, and NSGA-II is told that decision in an
order-keeping, overflow-free form (reviews of PR #405: a satisfied ``>=`` whose margin
overflowed to -inf was told as a violation; violations clamped at 1e300, and pymoo's sum of
them, lost their order).

- For any finite constraint value and any mean, the float limits, infinities and NaN
  included, ``pareto.satisfied`` of the margin ``_Judge.margins`` forms equals the
  constraint compared on the mean itself (the oracle, no subtraction).
- For any points' margins, the violation ranks pymoo is told order the points as their
  exact total violations do (a sum of the broken margins, infinite when one is), and are
  small integers, so pymoo's arithmetic on them cannot overflow.
- For any objective vectors, finite values of every size and subnormals included,
  pymoo's non-dominated sorting of the told vectors gives the fronts that exact dominance
  gives, and its crowding (``_ExactCrowding``) raises no warning."""

import math
import warnings
from fractions import Fraction

import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting

from ithax.runs import pareto

VALUES = st.floats(allow_nan=False, allow_infinity=False)
MEANS = st.floats()
OPS = st.sampled_from([">=", "<="])
EXTREME = st.sampled_from([0.0, 5e-324, -5e-324, 1.79e308, -1.79e308, 1e301, 2e301])
FINITE = st.one_of(VALUES, EXTREME)


def holds(op: str, mean: float, value: float) -> bool:
    """The constraint on the mean, as written (a NaN mean meets nothing)."""
    return mean >= value if op == ">=" else mean <= value


def margin(op: str, mean: float, value: float) -> float:
    """As ``_Judge.margins``: ``value - mean`` for ``>=``, ``mean - value`` for ``<=``."""
    return value - mean if op == ">=" else mean - value


@given(op=OPS, mean=MEANS, value=VALUES)
def test_a_margin_is_satisfied_exactly_when_the_constraint_holds(
    op: str, mean: float, value: float
) -> None:
    assert pareto.satisfied(margin(op, mean, value)) == holds(op, mean, value)


def exact_total(margins: list[float]) -> float | Fraction:
    """The oracle: the broken margins' sum, exactly; infinite when one is not finite."""
    broken = [m for m in margins if not m <= 0]
    if any(not math.isfinite(m) for m in broken):
        return math.inf
    return sum((Fraction(m) for m in broken), Fraction(0))


@given(
    points=st.lists(
        st.lists(st.one_of(MEANS, EXTREME), min_size=1, max_size=3), min_size=1, max_size=8
    )
)
def test_violation_ranks_keep_the_exact_totals_order(points: list[list[float]]) -> None:
    ranks = pareto.violation_ranks([pareto.total_violation(m) for m in points])
    totals = [exact_total(m) for m in points]
    for a in range(len(points)):
        assert (ranks[a] == 0) == (totals[a] == 0)
        for b in range(len(points)):
            assert (ranks[a] < ranks[b]) == (totals[a] < totals[b])
    assert all(0 <= rank <= len(points) for rank in ranks)


def exact_fronts(points: list[list[float]]) -> list[set[int]]:
    """The fronts by exact dominance, peeled one at a time."""
    left = dict(enumerate(points))
    fronts = []
    while left:
        front = set(pareto.non_dominated(left))
        fronts.append(front)
        left = {key: point for key, point in left.items() if key not in front}
    return fronts


@given(points=st.lists(st.lists(FINITE, min_size=2, max_size=2), min_size=1, max_size=10))
def test_pymoo_ranks_the_told_objectives_as_exact_dominance_does(
    points: list[list[float]],
) -> None:
    told = np.asarray([pareto.told_objectives(point, 2) for point in points])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        fronts = NonDominatedSorting().do(told)
        for front in fronts:
            pareto._ExactCrowding().do(told[front])
    assert [set(front.tolist()) for front in fronts] == exact_fronts(points)


def test_the_reviews_cases() -> None:
    """Codex's cases: >= -1.1e308 with mean 8e307 holds although its margin is -inf; the
    mirror is broken; [2e301, 0] stays dominated by [1e301, 0]."""
    assert margin(">=", 8e307, -1.1e308) == -math.inf
    assert pareto.satisfied(-math.inf) and pareto.total_violation([-math.inf]) == 0
    assert not pareto.satisfied(math.inf) and pareto.total_violation([math.inf]) is None
    assert pareto.violation_ranks([Fraction(0), Fraction(10) ** 400, None]) == [0, 1, 2]
    assert exact_fronts([[1e301, 0.0], [2e301, 0.0]]) == [{0}, {1}]
    fronts = NonDominatedSorting().do(np.asarray([[1e301, 0.0], [2e301, 0.0]]))
    assert [front.tolist() for front in fronts] == [[0], [1]]
