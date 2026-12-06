"""Property: the stepped engines' time average is the trapezoid rule, across the float range
(spec 5 "Statistic definitions"; review of PR #460).

The mean is checked against a separate transcription of the published rule in fractions:
the sum over each interval of (t[i+1] - t[i]) (v[i] + v[i+1]) / 2, over t[-1] - t[0]. A
finite mean must never come out infinite or lose its digits (``AGENTS.md``: arithmetic
that overflows or underflows while the answer itself is a finite float).
"""

import math
from fractions import Fraction

import numpy as np
from hypothesis import example, given
from hypothesis import strategies as st

from ithax.engines.stepped import time_average

VALUES = st.floats(allow_nan=False, allow_infinity=False)
WIDTHS = st.floats(min_value=0.0, max_value=1e300, allow_nan=False, exclude_min=True)


def trapezoid_exactly(times: list[float], values: list[float]) -> Fraction:
    area = Fraction(0)
    for i in range(len(times) - 1):
        width = Fraction(times[i + 1]) - Fraction(times[i])
        area += width * (Fraction(values[i]) + Fraction(values[i + 1])) / 2
    return area / (Fraction(times[-1]) - Fraction(times[0]))


SERIES = st.integers(1, 8).flatmap(
    lambda n: st.tuples(
        st.lists(WIDTHS, min_size=n, max_size=n), st.lists(VALUES, min_size=n + 1, max_size=n + 1)
    )
)


@example(([1e200], [1e200, 1e200]))  # the review's overflow
@example(([1e-200], [1e-200, 1e-200]))  # and its underflow
@example(([1.0, 1.0], [1.7e308, -1.7e308, 1.7e308]))
@given(SERIES)
def test_the_time_average_is_the_trapezoid_rule(series: tuple[list[float], list[float]]) -> None:
    widths, values = series
    times = [0.0]
    for width in widths:
        times.append(times[-1] + width)
    if not all(math.isfinite(time) for time in times) or len(set(times)) != len(times):
        return  # a time beyond the floats, or two equal times: no grid gives these
    found = time_average(np.array(times), np.array(values))
    exact = trapezoid_exactly(times, values)
    assert math.isfinite(found)
    assert abs(Fraction(found) - exact) <= abs(exact) * Fraction(1, 10**12) + Fraction(5e-324)
