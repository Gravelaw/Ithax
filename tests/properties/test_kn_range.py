"""Property: KN on any finite observations and any finite zone above 0 either decides or
raises ``ValueError``, which the search reads as KN cut short; no ``OverflowError``,
``ZeroDivisionError`` or other arithmetic error escapes, and it never runs past its limit
(reviews of #362 and #367: values near 1e308 and their sums, ``AGENTS.md``)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.runs.selection import KN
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
