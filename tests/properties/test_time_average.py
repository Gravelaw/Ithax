"""Property: the stepped engines' statistics are spec 5's, over every step, across the float
range ("Statistic definitions"; review of PR #460; #808).

The mean is checked against a separate transcription of the published rule in fractions:
the sum over each step of h (v[i] + v[i+1]) / 2, over the whole time. The mean must be the
correctly rounded value for any finite floats: never infinite, 0 or another float through
overflow, underflow or cancellation (``AGENTS.md``; reviews of PR #460).
"""

from fractions import Fraction

import numpy as np
from hypothesis import example, given
from hypothesis import strategies as st

from ithax.engines.stepped import Recorder, exact_sum

HUGE = 1.7976931348623157e308  # the largest float
TINY = 5e-324  # the smallest, a subnormal
VALUES = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False),
    # Sign-changing values of huge magnitude, whose half-sums cancel (review of PR #460).
    st.sampled_from([HUGE, -HUGE, 1e300, -1e300, 1e100, -1e100, 1.0, -1.0, 0.0, TINY, -TINY]),
)


def trapezoid_exactly(values: list[float]) -> Fraction:
    area = Fraction(0)
    for i in range(len(values) - 1):
        area += (Fraction(values[i]) + Fraction(values[i + 1])) / 2
    return area / (len(values) - 1)


@example([1e200, 1e200], 1, 1, 0)
@example([1.7e308, -1.7e308, 1.7e308], 2, 1, 0)
@example([1e100, 1.0, -1e100], 1, 2, 0)  # the review's cancellation: 0.5
@example([HUGE, -HUGE, HUGE, -HUGE], 1, 1, 0)
@given(
    st.lists(VALUES, min_size=1, max_size=12),
    st.integers(1, 5),
    st.integers(1, 5),
    st.integers(0, 11),
)
def test_the_statistics_are_those_of_every_step(
    values: list[float], every: int, chunk: int, first: int
) -> None:
    first = min(first, len(values) - 1)
    recorder = Recorder(1, Fraction(3, 7), every, first)
    for start in range(0, len(values), chunk):
        recorder.add(np.array(values[start : start + chunk]).reshape(-1, 1))
    kept = values[first:]
    found = recorder.statistics(0)
    top = first + kept.index(max(kept))
    assert (found["final"], found["max"], found["min"]) == (kept[-1], max(kept), min(kept))
    assert found["time_of_max"] == float(Fraction(3, 7) * top)
    assert found["mean"] == (float(trapezoid_exactly(kept)) if len(kept) > 1 else kept[0])
    assert recorder.curve(0) == values[::every] and len(recorder.times_s()) == len(values[::every])
    assert recorder.tail[:, 0].tolist() == values[-6:]


@given(st.lists(VALUES, max_size=40))
def test_the_exact_sum_rounds_nothing(values: list[float]) -> None:
    assert exact_sum(np.array(values)) == sum((Fraction(value) for value in values), Fraction(0))
