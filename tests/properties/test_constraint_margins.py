"""Property: a search decides a constraint once, and NSGA-II is told that decision (review of
PR #405: a satisfied ``>=`` whose margin overflowed to -inf was told to pymoo as a violation).

For any finite constraint value and any mean, the float limits, infinities and NaN included:
``pareto.satisfied`` of the margin ``_Judge.margins`` forms equals the constraint compared on
the mean itself (the oracle, no subtraction), and ``pareto.violation``, pymoo's ``G``, is
finite, at most 0 exactly when satisfied and above 0 otherwise."""

import math

from hypothesis import given
from hypothesis import strategies as st

from ithax.runs import pareto

VALUES = st.floats(allow_nan=False, allow_infinity=False)
MEANS = st.floats()
OPS = st.sampled_from([">=", "<="])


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
    found = margin(op, mean, value)
    assert pareto.satisfied(found) == holds(op, mean, value)
    told = pareto.violation(found)
    assert math.isfinite(told)
    assert (told <= 0) == holds(op, mean, value)


def test_the_reviews_cases() -> None:
    """Codex's case: >= -1.1e308 with mean 8e307 holds, and its margin is -inf."""
    assert margin(">=", 8e307, -1.1e308) == -math.inf
    assert pareto.satisfied(-math.inf) and pareto.violation(-math.inf) == 0
    assert margin("<=", 8e307, -1.1e308) == math.inf  # the mirror: broken
    assert not pareto.satisfied(math.inf) and pareto.violation(math.inf) == pareto.LARGE_MARGIN
    assert not pareto.satisfied(math.nan) and pareto.violation(math.nan) == pareto.LARGE_MARGIN
