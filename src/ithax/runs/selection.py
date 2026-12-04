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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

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
    eta = 0.5 * ((2 * alpha / (k - 1)) ** (-2 / (n0 - 1)) - 1)
    return KnConstants(eta, 2 * eta * (n0 - 1))


def _variance(values: Sequence[float]) -> float:
    mean = sum(values) / len(values)
    return sum((value - mean) ** 2 for value in values) / (len(values) - 1)


def _exponent(values: Sequence[float]) -> int:
    """The power of two e with every |value| below 2**e: dividing by it is exact (an
    exponent shift, ``math.ldexp``) and brings each to below 1 in magnitude."""
    return math.frexp(max(abs(value) for value in values))[1]


class KN:
    """One run of KN over the systems of ``first_stage``: a mapping from each system's key
    to its n₀ first-stage observations, in replication order, the same replication numbers
    for every system (common random numbers). ``delta`` is the indifference zone δ > 0 and
    ``alpha`` the error alpha. Every observation must be a finite number.

    KN's decisions do not change when every observation and δ are divided by one positive
    number, so the arithmetic runs on them divided by a power of two that brings the first
    stage and δ below 1 (an exact exponent shift): a sum, square or quotient cannot overflow
    where KN's answer is representable (review of #362, values near 1e308 and their sums).
    Where it still is not, because δ is too small for the data or a later observation too
    large for the first stage's scale, KN raises ``ValueError`` and its caller treats KN as
    cut short; no other arithmetic error escapes (``tests/properties/test_kn_range.py``)."""

    def __init__(
        self, first_stage: Mapping[int, Sequence[float]], delta: float, alpha: float
    ) -> None:
        keys = sorted(first_stage)
        n0 = len(first_stage[keys[0]])
        if any(len(first_stage[key]) != n0 for key in keys):
            raise ValueError("every system needs the same number of first-stage observations")
        if not (delta > 0 and math.isfinite(delta)):
            raise ValueError("delta must be a finite number above 0")
        values = [value for key in keys for value in first_stage[key]]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("every observation must be a finite number")
        self.constants = kn_constants(len(keys), n0, alpha)
        self.delta = delta
        self._exp = _exponent([*values, delta])
        self._delta = self._shift(delta)
        if not self._delta > 0:
            raise ValueError("delta is too small for the scale of the observations")
        scaled = {key: [self._shift(value) for value in first_stage[key]] for key in keys}
        self._sums = {key: math.fsum(scaled[key]) for key in keys}
        self._scaled: dict[tuple[int, int], float] = {}
        for i in keys:
            for other in keys:
                if other != i:
                    pairs = [a - b for a, b in zip(scaled[i], scaled[other], strict=True)]
                    # Divided by delta twice, not by delta**2 (review of #362).
                    ratio = self.constants.h2 * _variance(pairs) / self._delta / self._delta
                    if not math.isfinite(ratio):
                        raise ValueError("h2 S2 / delta2 is too large for a float")
                    self._scaled[(i, other)] = ratio
        self.r = n0
        self.survivors: tuple[int, ...] = tuple(keys)
        self.eliminated: dict[int, int] = {}
        self.selected: int | None = None
        if n0 > self._limit():
            self.selected = self._leader()
        else:
            self._screen_and_stop()

    def _shift(self, value: float) -> float:
        """``value`` / 2**e; ``ValueError`` when that is beyond a float."""
        try:
            return math.ldexp(value, -self._exp)
        except OverflowError:
            raise ValueError("an observation is too large for the first stage's scale") from None

    def n_il(self, i: int, other: int) -> int:
        """N_il = ⌊h²S²_il/δ²⌋."""
        return math.floor(self._scaled[(i, other)])

    def _w(self, i: int, other: int, r: int) -> float:
        """W_il(r) in the scaled units."""
        return max(0.0, self._delta / (2 * r) * (self._scaled[(i, other)] - r))

    def w_il(self, i: int, other: int, r: int) -> float:
        """W_il(r) = max{0, (δ/2r)(h²S²_il/δ² - r)}."""
        return math.ldexp(self._w(i, other, r), self._exp)

    def _mean(self, key: int) -> float:
        return self._sums[key] / self.r

    def mean(self, key: int) -> float:
        """X̄_key(r)."""
        return math.ldexp(self._mean(key), self._exp)

    def _limit(self) -> int:
        """max over the survivors i of N_i, N_i = max over every other system l of N_il."""
        return max(self.n_il(i, other) for i, other in self._scaled if i in self.survivors)

    def _leader(self) -> int:
        return min(self.survivors, key=lambda key: (-self._mean(key), key))

    def _screen(self) -> None:
        previous = self.survivors
        kept = tuple(
            i
            for i in previous
            if all(
                self._mean(i) >= self._mean(other) - self._w(i, other, self.r)
                for other in previous
                if other != i
            )
        )
        for key in previous:
            if key not in kept:
                self.eliminated[key] = self.r
        self.survivors = kept
        if len(kept) == 1:
            self.selected = kept[0]

    def observe(self, values: Mapping[int, float]) -> None:
        """Adds observation r + 1 of every survivor (``values`` holds at least the
        survivors), then screens or stops. ``ValueError`` once a system is selected, or when
        an observation is not finite or beyond the first stage's scale."""
        if self.selected is not None:
            raise ValueError("KN has already selected a system")
        added = {key: self._sums[key] + self._shift(values[key]) for key in self.survivors}
        if not all(math.isfinite(total) for total in added.values()):
            raise ValueError("an observation is not finite, or too large for a float sum")
        self._sums.update(added)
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
