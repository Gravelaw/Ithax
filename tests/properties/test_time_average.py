"""Property: the stepped engines' time average is the trapezoid rule, across the float range
(spec 5 "Statistic definitions"; review of PR #460).

The mean is checked against a separate transcription of the published rule in fractions:
the sum over each interval of (t[i+1] - t[i]) (v[i] + v[i+1]) / 2, over t[-1] - t[0]. The mean
must be the correctly rounded value for any finite floats: never infinite, 0 or another
float through overflow, underflow or cancellation (``AGENTS.md``; reviews of PR #460).
"""

import math
from fractions import Fraction

import numpy as np
from hypothesis import example, given
from hypothesis import strategies as st

from ithax.engines.stepped import time_average

HUGE = 1.7976931348623157e308  # the largest float
VALUES = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False),
    # Sign-changing values of huge magnitude, whose half-sums cancel (review of PR #460).
    st.sampled_from([HUGE, -HUGE, 1e300, -1e300, 1e100, -1e100, 1.0, -1.0, 0.0]),
)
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
@example(([1.0, 1.0], [1e100, 1.0, -1e100]))  # the review's cancellation: 0.5
@example(([1.0, 1.0, 1.0], [HUGE, -HUGE, HUGE, -HUGE]))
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
    # The correctly rounded mean: Python rounds a fraction to the nearest float.
    assert found == float(exact)
