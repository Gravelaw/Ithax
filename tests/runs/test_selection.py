"""KN (Kim and Nelson 2001), the ranking-and-selection step after a search (#108; judge
decision ``docs/decisions/2026-12-03-ranking-and-selection-rule.md``, condition 9)."""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pytest

from ithax.runs.selection import KN, kn_constants


def test_constants_follow_the_formula() -> None:
    # k = 2, n0 = 3, alpha = 0.05: eta = 0.5 * ((2 * 0.05 / 1) ** -1 - 1) = 4.5, h2 = 18.
    constants = kn_constants(2, 3, 0.05)
    assert constants.eta == pytest.approx(4.5)
    assert constants.h2 == pytest.approx(18.0)
    # Kim and Nelson's (s, S) example: k = 5, n0 = 10, 1 - alpha = 0.95, pinned as literals
    # (judge decision on the KN reading, 2026-12-04, change a).
    five = kn_constants(5, 10, 0.05)
    assert five.eta == pytest.approx(0.63497, abs=1e-5)
    assert five.h2 == pytest.approx(11.4294, abs=1e-4)


@pytest.mark.parametrize("k", [2, 5, 100, 500])
@pytest.mark.parametrize("n0", [3, 10, 20])
@pytest.mark.parametrize("alpha", [0.01, 0.05, 0.1])
def test_eta_solves_the_defining_equation(k: int, n0: int, alpha: float) -> None:
    """Judge decision on the KN reading, change b: with c = 1, eta solves
    1/2 (1 + 2 eta) ** (-(n0 - 1) / 2) = alpha / (k - 1), and h2 = 2 eta (n0 - 1)
    (Kim and Nelson 2001, ACM TOMACS 11(3), section 3; the closed form is printed in Kim
    and Nelson's WSC 2003 tutorial, p. 109, and as Tsai and Nelson's generic procedure with
    m0 = 0; the TOMACS page itself was not readable here, see
    ``docs/decisions/2026-12-04-kn-worked-example.md``)."""
    constants = kn_constants(k, n0, alpha)
    left = 0.5 * (1 + 2 * constants.eta) ** (-(n0 - 1) / 2)
    assert left == pytest.approx(alpha / (k - 1), rel=1e-12)
    assert constants.h2 == pytest.approx(2 * constants.eta * (n0 - 1), rel=1e-15)


def test_a_subnormal_alpha_keeps_its_representable_constant() -> None:
    # Review of #362: 2 alpha / (k - 1) underflowed to 0; h2 is about 7.36146e72.
    assert kn_constants(5, 10, 5e-324).h2 == pytest.approx(7.36146e72, rel=1e-5)
    with pytest.raises(ValueError, match="beyond a float"):
        kn_constants(500, 2, 5e-324)


@pytest.mark.parametrize(("k", "n0", "alpha"), [(1, 10, 0.05), (2, 1, 0.05), (2, 10, 1.0)])
def test_constants_refuse_bad_inputs(k: int, n0: int, alpha: float) -> None:
    with pytest.raises(ValueError):
        kn_constants(k, n0, alpha)


def test_hand_checked_elimination_trace() -> None:
    # Differences 1, 2, 3 have variance 1, so h2 S2 / delta2 = 18: N_12 = 18 and
    # W_12(3) = (1 / 6) (18 - 3) = 2.5; neither system is eliminated at r = 3.
    kn = KN({1: [1.0, 2.0, 3.0], 2: [0.0, 0.0, 0.0]}, delta=1.0, alpha=0.05)
    assert kn.n_il(1, 2) == 18
    assert kn.w_il(1, 2, 3) == pytest.approx(2.5)
    assert kn.survivors == (1, 2)
    assert kn.selected is None
    # r = 4: means 4 and 0, W(4) = (1 / 8) (18 - 4) = 1.75; 0 < 4 - 1.75, so 2 goes.
    kn.observe({1: 10.0, 2: 0.0})
    assert kn.w_il(2, 1, 4) == pytest.approx(1.75)
    assert kn.selected == 1
    assert kn.eliminated == {2: 4}
    with pytest.raises(ValueError):
        kn.observe({1: 0.0})


def test_stops_at_the_largest_n_plus_one() -> None:
    # Differences alternate around 0, so neither system is ever screened out; with
    # h2 S2 / delta2 = 18 * 1 = 18 the procedure stops at r = 19; equal means go to 0.
    kn = KN({0: [1.0, -1.0, 0.0], 1: [0.0, 0.0, 0.0]}, delta=1.0, alpha=0.05)
    assert kn.n_il(0, 1) == 18
    steps = 0
    while kn.selected is None:  # bound: KN stops at r = 19
        kn.observe({0: 0.0, 1: 0.0})
        steps += 1
    assert kn.r == 19
    assert steps == 16
    assert kn.selected == 0


def test_no_variance_selects_the_first_stage_leader() -> None:
    kn = KN({0: [1.0, 1.0], 1: [3.0, 3.0], 2: [3.0, 3.0]}, delta=0.5, alpha=0.05)
    # Equal means go to the earlier system.
    assert kn.selected == 1
    assert kn.r == 2


def test_refuses_unequal_first_stages_and_a_zero_zone() -> None:
    with pytest.raises(ValueError):
        KN({0: [1.0, 2.0], 1: [1.0]}, delta=1.0, alpha=0.05)
    with pytest.raises(ValueError):
        KN({0: [1.0, 2.0], 1: [1.0, 3.0]}, delta=0.0, alpha=0.05)


def _pcs(correlation: float, seed: int, macroreplications: int) -> float:
    """Empirical probability of correct selection in the slippage configuration: system 0
    has mean delta, the other k - 1 have mean 0, unit variance, each pair correlated by
    ``correlation`` through a common component (common random numbers)."""
    k, n0, delta, alpha = 5, 10, 0.5, 0.05
    rng = np.random.default_rng(seed)
    means = np.array([delta] + [0.0] * (k - 1))

    def draw() -> dict[int, float]:
        common = rng.standard_normal()
        own = rng.standard_normal(k)
        values = means + math.sqrt(correlation) * common + math.sqrt(1 - correlation) * own
        return {key: float(value) for key, value in enumerate(values)}

    correct = 0
    for _ in range(macroreplications):
        rows = [draw() for _ in range(n0)]
        kn = KN({key: [row[key] for row in rows] for key in range(k)}, delta, alpha)
        while kn.selected is None:  # bound: KN stops by r = max N_i + 1
            kn.observe(draw())
        correct += kn.selected == 0
    return correct / macroreplications


@pytest.mark.benchmark
@pytest.mark.parametrize("correlation", [0.0, 0.5])
def test_slippage_benchmark_meets_the_guarantee(correlation: float) -> None:
    # Theorem 1: PCS >= 1 - alpha = 0.95. With 2,000 macroreplications the standard error at
    # 0.95 is about 0.0049; the gate allows three of them below (0.935).
    pcs = _pcs(correlation, seed=20261204, macroreplications=2000)
    assert pcs >= 0.95 - 3 * math.sqrt(0.95 * 0.05 / 2000)


def test_stops_when_screening_lowers_the_limit_below_r() -> None:
    # Review of #362: N_23 = 4 h2 = 232 sets the limit while 2 and 3 survive; N_02 = 58.
    # Both are screened out at r = 59, leaving 0 and 1 (tied, N_01 = 0) with a limit of
    # 58 < 59, so KN selects at once instead of observing for ever.
    kn = KN(
        {0: [0.0] * 3, 1: [0.0] * 3, 2: [1.0, -1.0, 0.0], 3: [-1.0, 1.0, 0.0]},
        delta=1.0,
        alpha=0.05,
    )
    assert (kn.n_il(2, 3), kn.n_il(0, 2)) == (232, 58)
    while kn.r < 58:  # bound: r rises by one a step to 58
        kn.observe(dict.fromkeys(kn.survivors, 0.0))
    assert kn.selected is None
    kn.observe({0: 0.0, 1: 0.0, 2: -1e6, 3: -1e6})
    assert kn.r == 59
    assert kn.eliminated == {2: 59, 3: 59}
    assert kn.selected == 0


@pytest.mark.parametrize("delta", [1e-200, 1e200])
def test_a_zone_at_the_float_limits_is_handled(delta: float) -> None:
    # Review of #362: delta**2 under- or overflows a float; KN's arithmetic is exact.
    kn = KN({0: [1.0, 2.0, 3.0], 1: [0.0, 0.0, 0.0]}, delta=delta, alpha=0.05)
    # h2 S2 / delta2 with h2 = 18 and S2 = 1, exactly.
    expected = Fraction(18) / (Fraction(delta) * Fraction(delta))
    assert kn.n_il(0, 1) == math.floor(expected)
    assert (kn.selected is None) == (expected >= 3)


def test_codex_examples_of_lost_range_decide_as_published() -> None:
    # Reviews of #362. A subnormal zone keeps a representable screening width: W(3) is near
    # 9.83e-322, so both systems survive r = 3.
    width = KN({0: [0.0, 1e-322, 0.0], 1: [0.0, 0.0, 0.0]}, delta=1e-323, alpha=0.05)
    assert width.survivors == (0, 1)
    assert width.w_il(0, 1, 3) == pytest.approx(9.83e-322, rel=0.02)
    # Subnormal observations keep their mean: system 1's constant 5e-324 beats 0 at once.
    tiny = KN({0: [0.0, 0.0], 1: [5e-324, 5e-324]}, delta=5e-324, alpha=0.05)
    assert tiny.selected == 1


def test_sums_near_the_float_limit_still_decide() -> None:
    # Review of #362: 1e308 + 1e308 overflows a float sum; KN scales by a power of two
    # first, and the constant paired differences select system 0 at once.
    kn = KN({0: [1e308, 1e308], 1: [0.0, 0.0]}, delta=1.0, alpha=0.05)
    assert kn.selected == 0
    assert kn.mean(0) == 1e308


def test_squares_near_the_float_limit_still_decide() -> None:
    # Review of #367: deviations of 1e155 square beyond a float unscaled.
    kn = KN({0: [0.0, 0.0, 0.0], 1: [0.0, 1e155, 0.0]}, delta=1e155, alpha=0.05)
    assert kn.selected is None or kn.selected in (0, 1)
    # h2 S2 / delta2 = 18 x (1e310 / 3) / 1e310 = 6, less a rounding: N_01 is 5 or 6.
    assert kn.n_il(0, 1) in (5, 6)


def test_a_later_observation_far_beyond_the_first_stage_is_taken() -> None:
    kn = KN({0: [0.0, 1e-300, 0.0], 1: [0.0, 0.0, 1e-300]}, delta=1e-300, alpha=0.05)
    assert kn.selected is None
    kn.observe({0: 1e308, 1: 0.0})
    assert kn.mean(0) == pytest.approx(1e308 / 4)
    assert kn.selected == 0
    with pytest.raises(ValueError, match="finite"):
        KN({0: [0.0, math.inf], 1: [0.0, 0.0]}, delta=1.0, alpha=0.05)


def test_a_small_pair_keeps_its_variance_beside_a_huge_system() -> None:
    # Review of #362: one global scale rounded the small pair's squares to 0. N_01 is
    # h2 S2 / delta2 with S2 = 2 (differences -1 and 1): about 798 for k = 3, n0 = 2.
    kn = KN({0: [0.0, 0.0], 1: [-1.0, 1.0], 2: [-1e200, -1e200]}, delta=1.0, alpha=0.05)
    expected = kn.constants.h2 * 2.0
    assert kn.n_il(0, 1) == math.floor(expected)
    assert 790 < expected < 800
    assert kn.selected is None
