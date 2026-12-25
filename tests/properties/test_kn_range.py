"""Property: KN decides exactly as the published procedure, over any finite observations and
any finite zone above 0, the float limits and subnormals included (reviews of #362: values
near 1e308, their sums and squares, and subnormals, ``AGENTS.md``).

The oracle is a plain transcription of Kim and Nelson's procedure (2001, section 3, c = 1)
in exact rationals, in its published mean form X̄_i(r) >= X̄_l(r) - W_il(r), written
apart from ``ithax.runs.selection``: the eliminations, the step and the selection must be
equal, and no error may escape."""

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.runs.selection import KN, kn_constants
from properties.profiles import examples

#: Finite floats of every size, the float limits and subnormals included.
FINITE = st.floats(allow_nan=False, allow_infinity=False)
ZONES = st.floats(min_value=5e-324, allow_nan=False, allow_infinity=False)
#: Error probabilities in (0, 1), subnormals included (review of #362).
ALPHAS = st.floats(min_value=5e-324, max_value=1.0, exclude_max=True)
#: Observations after the first stage.
STEPS = 30

Outcome = tuple[dict[int, int], int | None, int]


def oracle(
    stage: Mapping[int, Sequence[float]],
    later: Sequence[Mapping[int, float]],
    delta: float,
    alpha: float = 0.05,
) -> Outcome:
    """(eliminated at r, selected, r) by the published procedure, in exact rationals."""
    keys = sorted(stage)
    k, n0 = len(keys), len(stage[keys[0]])
    h2 = Fraction(kn_constants(k, n0, alpha).h2)
    d = Fraction(delta)
    data = {key: [Fraction(x) for x in stage[key]] for key in keys}

    def s2(i: int, other: int) -> Fraction:
        diffs = [a - b for a, b in zip(data[i][:n0], data[other][:n0], strict=True)]
        mean = sum(diffs, Fraction(0)) / n0
        return sum(((x - mean) ** 2 for x in diffs), Fraction(0)) / (n0 - 1)

    ratio = {(i, o): h2 * s2(i, o) / d**2 for i in keys for o in keys if o != i}
    n_i = {i: max(math.floor(ratio[(i, o)]) for o in keys if o != i) for i in keys}

    def mean(key: int, r: int) -> Fraction:
        return sum(data[key][:r], Fraction(0)) / r

    def best(alive: Sequence[int], r: int) -> int:
        return min(alive, key=lambda key: (-mean(key, r), key))

    alive: list[int] = list(keys)
    out: dict[int, int] = {}
    r = n0
    if n0 > max(n_i.values()):
        return out, best(alive, r), r
    for step in range(len(later) + 1):  # bound: one pass per later observation
        before = list(alive)
        for i in before:
            if any(
                mean(i, r) < mean(o, r) - max(Fraction(0), d / (2 * r) * (ratio[(i, o)] - r))
                for o in before
                if o != i
            ):
                out[i] = r
        alive = [i for i in before if i not in out]
        if len(alive) == 1:
            return out, alive[0], r
        if r >= max(n_i[i] for i in alive) + 1:
            return out, best(alive, r), r
        if step == len(later):
            break
        for key in alive:
            data[key].append(Fraction(later[step][key]))
        r += 1
        if r >= max(n_i[i] for i in alive) + 1:
            return out, best(alive, r), r
    return out, None, r


def run(
    stage: Mapping[int, Sequence[float]],
    later: Sequence[Mapping[int, float]],
    delta: float,
    alpha: float = 0.05,
) -> Outcome:
    kn = KN(stage, delta, alpha)
    for values in later:
        if kn.selected is not None:
            break
        kn.observe(values)
    return kn.eliminated, kn.selected, kn.r


@settings(max_examples=examples(300, at_most=10_000), deadline=None)
@given(k=st.integers(2, 4), n0=st.integers(2, 4), data=st.data(), delta=ZONES, alpha=ALPHAS)
def test_kn_decides_as_the_published_procedure(
    k: int, n0: int, data: st.DataObject, delta: float, alpha: float
) -> None:
    stage = {key: data.draw(st.lists(FINITE, min_size=n0, max_size=n0)) for key in range(k)}
    later = [{key: data.draw(FINITE) for key in range(k)} for _ in range(STEPS)]
    try:
        kn_constants(k, n0, alpha)
    except ValueError:  # a constant beyond a float: KN refuses it the same way
        with pytest.raises(ValueError):
            KN(stage, delta, alpha)
        return
    assert run(stage, later, delta, alpha) == oracle(stage, later, delta, alpha)


def test_codex_cases_decide_as_the_published_procedure() -> None:
    cases: list[tuple[dict[int, list[float]], float]] = [
        ({0: [0.0, 0.0], 1: [-1.0, 1.0], 2: [-1e200, -1e200]}, 1.0),
        ({0: [1e308, 1e308], 1: [0.0, 0.0]}, 1.0),
        ({0: [0.0, 1e-322, 0.0], 1: [0.0, 0.0, 0.0]}, 1e-323),
        ({0: [0.0, 0.0], 1: [5e-324, 5e-324]}, 5e-324),
        ({0: [0.0, 0.0, 0.0], 1: [0.0, 1e155, 0.0]}, 1e155),
    ]
    for stage, delta in cases:
        later = [dict.fromkeys(stage, 0.0)] * STEPS
        assert run(stage, later, delta) == oracle(stage, later, delta)
