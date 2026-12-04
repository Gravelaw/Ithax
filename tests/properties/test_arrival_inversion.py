"""Property: the inverse of an ``arrival_rate``'s cumulative rate is right at any finite
float input (review of PR #373, four findings of one class: arithmetic derived from finite
inputs that underflowed or overflowed). ``RateSchedule.time_of`` must equal the exact
closed form, computed here with fractions, rounded to a float, or infinity when the exact
time is beyond the floats; it never raises and never returns NaN."""

import math
import sys
from fractions import Fraction

from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.engines.process.arrivals import RateSchedule
from properties.profiles import examples

#: Positive finite floats across the whole range, subnormals included.
POSITIVE = st.floats(min_value=5e-324, max_value=sys.float_info.max, allow_nan=False)
CUMULATIVE = st.floats(min_value=1e-6, max_value=1e9, allow_nan=False)


def exact_time(period: float, cover: float, rate: float, cumulative: float) -> float:
    """One piece over [0, cover * period) of each period, at ``rate``: the earliest time
    the cumulative rate reaches ``cumulative`` (spec 2 "Arrival rate")."""
    end = Fraction(period) * Fraction(cover)
    mass = Fraction(rate) * end
    cycles = math.floor(Fraction(cumulative) / mass)
    rest = Fraction(cumulative) - cycles * mass
    if rest == 0:  # the earliest time: the end of the busy piece of the period before
        cycles, rest = cycles - 1, mass
    time = cycles * Fraction(period) + rest / Fraction(rate)
    try:
        return float(time)
    except OverflowError:
        return math.inf


@settings(max_examples=examples(300))
@given(
    period=POSITIVE,
    cover=st.sampled_from([1.0, 0.5, 0.25]),
    rate=POSITIVE,
    cumulative=CUMULATIVE,
)
def test_time_of_is_the_exact_inverse_rounded(
    period: float, cover: float, rate: float, cumulative: float
) -> None:
    end = period * cover
    if end == 0.0 or Fraction(end) != Fraction(period) * Fraction(cover):
        return  # the piece's end is not exactly cover * period in floats
    schedule = RateSchedule(
        {"period": period, "pieces": [{"start": 0.0, "end": end, "rate": rate}]}
    )
    assert not schedule.silent
    found = schedule.time_of(cumulative)
    expected = exact_time(period, cover, rate, cumulative)
    assert not math.isnan(found)
    if math.isinf(expected):
        assert math.isinf(found)
    else:
        assert found == expected or math.isclose(found, expected, rel_tol=1e-9)


def exact_two_pieces(table: dict[str, float], cumulative: float) -> float:
    """Two pieces [0, a) at r1 and [b, c) at r2 of a period p, by exact arithmetic, the
    earliest time (spec 2 "Arrival rate")."""
    p, a, b, c = (Fraction(table[key]) for key in ("p", "a", "b", "c"))
    r1, r2 = Fraction(table["r1"]), Fraction(table["r2"])
    first, mass = r1 * a, r1 * a + r2 * (c - b)
    value = Fraction(cumulative)
    cycles = math.floor(value / mass)
    rest = value - cycles * mass
    if rest == 0:
        cycles, rest = cycles - 1, mass
    inside = rest / r1 if rest <= first else b + (rest - first) / r2
    return float(cycles * p + inside)


SHARES = st.floats(min_value=0.01, max_value=1.0)


@settings(max_examples=examples(300))
@given(
    shares=st.tuples(SHARES, SHARES, SHARES).map(sorted),
    rates=st.tuples(st.floats(1e-6, 1e6), st.floats(1e-6, 1e6)),
    cumulative=st.floats(min_value=1e-3, max_value=1e4),
    at_boundary=st.booleans(),
)
def test_two_pieces_with_a_gap_keep_the_earliest_time(
    shares: list[float], rates: tuple[float, float], cumulative: float, at_boundary: bool
) -> None:
    """Review of PR #373: a value reached at the end of the first piece is reached there,
    not at the start of the second after the gap."""
    p = 10.0
    a, b, c = (round(share * p, 3) for share in shares)
    if not 0 < a < b < c <= p:
        return
    table = {"p": p, "a": a, "b": b, "c": c, "r1": rates[0], "r2": rates[1]}
    if at_boundary:
        cumulative = rates[0] * a  # the first piece's end, as floats compute it
    schedule = RateSchedule(
        {
            "period": p,
            "pieces": [
                {"start": 0.0, "end": a, "rate": rates[0]},
                {"start": b, "end": c, "rate": rates[1]},
            ],
        }
    )
    found = schedule.time_of(cumulative)
    expected = exact_two_pieces(table, cumulative)
    assert found == expected or math.isclose(found, expected, rel_tol=1e-9, abs_tol=1e-12)
