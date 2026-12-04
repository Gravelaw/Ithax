"""Property: KN on any finite observations and any finite zone above 0 either decides or
raises ``ValueError``, which the search reads as KN cut short; no ``OverflowError``,
``ZeroDivisionError`` or other arithmetic error escapes, and it never runs past its limit
(reviews of #362 and #367: values near 1e308 and their sums, ``AGENTS.md``)."""

import sys
from fractions import Fraction

from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.runs.selection import KN, _differences, _ratio
from properties.profiles import examples

#: Finite floats of every size, the float limits and subnormals included.
FINITE = st.floats(allow_nan=False, allow_infinity=False)
ZONES = st.floats(min_value=5e-324, allow_nan=False, allow_infinity=False)


@settings(max_examples=examples(300), deadline=None)
@given(
    k=st.integers(2, 4),
    n0=st.integers(2, 4),
    data=st.data(),
    delta=ZONES,
)
def test_kn_decides_or_says_it_cannot(k: int, n0: int, data: st.DataObject, delta: float) -> None:
    stage = {key: data.draw(st.lists(FINITE, min_size=n0, max_size=n0)) for key in range(k)}
    try:
        kn = KN(stage, delta, 0.05)
    except ValueError:
        return
    for _ in range(50):  # bound: 50 observations, then the test stops looking
        if kn.selected is not None:
            break
        values = {key: data.draw(FINITE) for key in kn.survivors}
        try:
            kn.observe(values)
        except ValueError:
            return
        # KN takes no observation past its limit, max over the survivors of N_i, + 1.
        assert kn.selected is not None or kn.r < kn._limit() + 1
    if kn.selected is not None:
        assert kn.selected in stage


@settings(max_examples=examples(300), deadline=None)
@given(
    first=st.lists(FINITE, min_size=2, max_size=5),
    data=st.data(),
    delta=ZONES,
)
def test_each_ratio_is_the_exact_ratio_rounded(
    first: list[float], data: st.DataObject, delta: float
) -> None:
    """h2 S2 / delta2 matches exact rational arithmetic to rounding wherever the exact value
    is a normal float, and is a ValueError only beyond a float (review of #362: a global
    scale rounded a small pair's squares to 0)."""
    second = data.draw(st.lists(FINITE, min_size=len(first), max_size=len(first)))
    h2 = 6.0
    differences = [Fraction(a) - Fraction(b) for a, b in zip(first, second, strict=True)]
    mean = sum(differences, Fraction(0)) / len(differences)
    variance = sum(((d - mean) ** 2 for d in differences), Fraction(0)) / (len(differences) - 1)
    exact = Fraction(h2) * variance / Fraction(delta) ** 2
    try:
        found = _ratio(_differences(first, second), h2, delta)
    except ValueError:
        assert exact > Fraction(sys.float_info.max)
        return
    # Rounding the inputs' differences is ordinary: its error scales with the sum of squares
    # before cancellation, never with a lost range (review of #362: a pair rounded to 0).
    uncancelled = Fraction(h2) * sum((d * d for d in differences), Fraction(0))
    uncancelled /= (len(differences) - 1) * Fraction(delta) ** 2
    if exact >= Fraction(sys.float_info.min) and exact <= Fraction(sys.float_info.max):
        tolerance = exact * Fraction(1, 10**9) + uncancelled * Fraction(1, 2**44)
        assert abs(Fraction(found) - exact) <= tolerance
    else:
        assert found <= sys.float_info.min * 2
