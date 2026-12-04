"""Kim and Nelson's fully sequential procedure KN, the ranking-and-selection step after a
simulation search (owner decision D1; judge decision on #300,
``docs/decisions/2026-12-03-ranking-and-selection-rule.md``).

KN as published (Kim and Nelson 2001, ACM TOMACS 11(3): 251-273, section 3), with c = 1, in
the form Kim and Nelson's WSC 2003 tutorial prints on p. 109 ("Selecting the best system:
theory and methods", pp. 101-112, <https://www.informs-sim.org/wsc03papers/013.pdf>),
applied to engine output: a calculator, not a solver (guide rule 7). It selects the
**largest** mean; a minimised objective is negated by the caller.

- **Setup.** η = ½[(2alpha/(k - 1))^(-2/(n₀ - 1)) - 1] and h² = 2η(n₀ - 1). Under common random
  numbers this constant is the valid one (the judge's correction, Remark 2).
- **Initialization.** n₀ observations of each of the k systems, paired by replication number.
  S²_il is the sample variance of the paired differences X_ij - X_lj over the first stage;
  N_il = ⌊h²S²_il/δ²⌋ and N_i = max over l ≠ i of N_il. If n₀ > max_i N_i, the system with
  the largest first-stage mean is selected.
- **Screening** at r observations: system i survives when X̄_i(r) ≥ X̄_l(r) - W_il(r) for
  every other survivor l of the previous step, W_il(r) = max{0, (δ/2r)(h²S²_il/δ² - r)}.
- **Stopping.** One survivor is selected. Otherwise, once r reaches max_{i survives} N_i + 1
  (also when screening has just lowered that limit to r or below), the survivor with the
  largest mean is selected; before, each survivor takes one more observation.

Ties between equal means go to the earlier system (the lower key), as in the search's rank.
The procedure only decides; the caller runs the replications and may run them ahead in
batches, since each decision uses only the observations up to r, in replication order.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

__all__ = ["KN", "KnConstants", "kn_constants"]


@dataclass(frozen=True)
class KnConstants:
    """KN's η and h² for k systems, n₀ first-stage observations and error alpha."""

    eta: float
    h2: float


def kn_constants(k: int, n0: int, alpha: float) -> KnConstants:
    """η and h² of Kim and Nelson (2001) with c = 1; ``ValueError`` unless k ≥ 2, n₀ ≥ 2
    and 0 < alpha < 1."""
    if k < 2 or n0 < 2 or not 0 < alpha < 1:
        raise ValueError("KN needs k >= 2, n0 >= 2 and 0 < alpha < 1")
    # (2 alpha / (k - 1)) ** (-2 / (n0 - 1)) through logarithms: the quotient underflows for
    # a subnormal alpha where the power is representable (review of #362).
    ratio = 2 * alpha / (k - 1)
    try:
        if ratio >= sys.float_info.min:
            power = ratio ** (-2 / (n0 - 1))
        else:
            power = math.exp(-2 / (n0 - 1) * (math.log(2 * alpha) - math.log(k - 1)))
    except OverflowError:
        raise ValueError("KN's constant is beyond a float for this alpha") from None
    eta = 0.5 * (power - 1)
    h2 = 2 * eta * (n0 - 1)
    if not math.isfinite(h2):
        raise ValueError("KN's constant is beyond a float for this alpha")
    return KnConstants(eta, h2)


class KN:
    """One run of KN over the systems of ``first_stage``: a mapping from each system's key
    to its n₀ first-stage observations, in replication order, the same replication numbers
    for every system (common random numbers). ``delta`` is the indifference zone δ > 0 and
    ``alpha`` the error alpha.

    Every decision is made in exact rational arithmetic (``fractions.Fraction``): each
    observation, δ and h² (a float, from ``kn_constants``) is converted exactly, and the sums,
    S²_il, h²S²_il/δ², W_il(r) and the screening comparison are exact. KN needs no square
    root, so no overflow, underflow or rounding can change a decision (reviews of #362:
    values near 1e308, their sums and squares, and subnormals; ``AGENTS.md``). The screening
    test X̄_i(r) ≥ X̄_l(r) - W_il(r) is used as r·X̄_i ≥ r·X̄_l - r·W_il, with
    r·W_il = max{0, (δ/2)(h²S²_il/δ² - r)}. ``ValueError`` for a non-finite observation or δ.
    ``tests/properties/test_kn_range.py`` checks the decisions against a plain transcription
    of the published procedure."""

    def __init__(
        self, first_stage: Mapping[int, Sequence[float]], delta: float, alpha: float
    ) -> None:
        keys = sorted(first_stage)
        n0 = len(first_stage[keys[0]])
        if any(len(first_stage[key]) != n0 for key in keys):
            raise ValueError("every system needs the same number of first-stage observations")
        if not (delta > 0 and math.isfinite(delta)):
            raise ValueError("delta must be a finite number above 0")
        exact = {key: [_exact(value) for value in first_stage[key]] for key in keys}
        self.constants = kn_constants(len(keys), n0, alpha)
        self.delta = delta
        self._delta = Fraction(delta)
        h2 = Fraction(self.constants.h2)
        self._sums = {key: sum(exact[key], Fraction(0)) for key in keys}
        self._ratios: dict[tuple[int, int], Fraction] = {}
        for index, i in enumerate(keys):
            for other in keys[index + 1 :]:
                pairs = [a - b for a, b in zip(exact[i], exact[other], strict=True)]
                ratio = h2 * _variance(pairs) / (self._delta * self._delta)
                self._ratios[(i, other)] = self._ratios[(other, i)] = ratio
        self._n = {pair: math.floor(ratio) for pair, ratio in self._ratios.items()}
        self.r = n0
        self.survivors: tuple[int, ...] = tuple(keys)
        self.eliminated: dict[int, int] = {}
        self.selected: int | None = None
        if n0 > self._limit():
            self.selected = self._leader()
        else:
            self._screen_and_stop()

    def n_il(self, i: int, other: int) -> int:
        """N_il = ⌊h²S²_il/δ²⌋."""
        return self._n[(i, other)]

    def _rw(self, i: int, other: int, r: int) -> Fraction:
        """r·W_il(r) = max{0, (δ/2)(h²S²_il/δ² - r)}, exact."""
        return max(Fraction(0), self._delta / 2 * (self._ratios[(i, other)] - r))

    def w_il(self, i: int, other: int, r: int) -> float:
        """W_il(r) = max{0, (δ/2r)(h²S²_il/δ² - r)}, rounded to a float for display."""
        return float(self._rw(i, other, r) / r)

    def mean(self, key: int) -> float:
        """X̄_key(r), rounded to a float for display."""
        return float(self._sums[key] / self.r)

    def _limit(self) -> int:
        """max over the survivors i of N_i, N_i = max over every other system l of N_il."""
        return max(n for (i, _), n in self._n.items() if i in self.survivors)

    def _leader(self) -> int:
        return min(self.survivors, key=lambda key: (-self._sums[key], key))

    def _screen(self) -> None:
        previous = self.survivors
        r = self.r
        kept = tuple(
            i
            for i in previous
            if all(
                self._sums[i] >= self._sums[other] - self._rw(i, other, r)
                for other in previous
                if other != i
            )
        )
        for key in previous:
            if key not in kept:
                self.eliminated[key] = r
        self.survivors = kept
        if len(kept) == 1:
            self.selected = kept[0]

    def observe(self, values: Mapping[int, float]) -> None:
        """Adds observation r + 1 of every survivor (``values`` holds at least the
        survivors), then screens or stops. ``ValueError`` once a system is selected, or when
        an observation is not finite."""
        if self.selected is not None:
            raise ValueError("KN has already selected a system")
        added = {key: _exact(values[key]) for key in self.survivors}
        for key, value in added.items():
            self._sums[key] += value
        self.r += 1
        if self.r >= self._limit() + 1:
            self.selected = self._leader()
        else:
            self._screen_and_stop()

    def _screen_and_stop(self) -> None:
        """Screens, then stops at once when the survivors' limit max N_i + 1 is already
        reached: eliminating the systems with the largest N_i can lower it below r, and KN
        takes no observation past it (review of #362)."""
        self._screen()
        if self.selected is None and self.r >= self._limit() + 1:
            self.selected = self._leader()


def _exact(value: float) -> Fraction:
    """A finite float as an exact fraction; ``ValueError`` for NaN or infinity."""
    if not math.isfinite(value):
        raise ValueError("every observation must be a finite number")
    return Fraction(value)


def _variance(values: Sequence[Fraction]) -> Fraction:
    """The sample variance, exact."""
    n = len(values)
    mean = sum(values, Fraction(0)) / n
    return sum(((value - mean) ** 2 for value in values), Fraction(0)) / (n - 1)
