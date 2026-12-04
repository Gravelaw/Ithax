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


def _differences(first: Sequence[float], second: Sequence[float]) -> tuple[list[float], int]:
    """The paired differences a - b as ``(values, k)`` with each difference values[j] x 2**k:
    as they are when every one is finite (k = 0), otherwise halved first (k = 1), which keeps
    them finite for any finite a and b. Halving rounds only differences below 2**-1073,
    which then sit beside one beyond a float and do not count."""
    plain = [a - b for a, b in zip(first, second, strict=True)]
    if all(math.isfinite(value) for value in plain):
        return plain, 0
    return [a / 2 - b / 2 for a, b in zip(first, second, strict=True)], 1


def _unit(values: Sequence[float]) -> tuple[list[float], int]:
    """``values`` as ``(scaled, e)`` with each value scaled[j] x 2**e and the largest |scaled|
    in [0.5, 1): an exact exponent shift (``math.ldexp``) unless a value is 2**1074 times
    smaller than the largest."""
    e = math.frexp(max(abs(value) for value in values))[1]
    return [math.ldexp(value, -e) for value in values], e


def _ratio(differences: tuple[list[float], int], h2: float, delta: float) -> float:
    """h²S²/δ², S² the sample variance of the paired differences (from ``_differences``).

    Every intermediate stays in range (review of #362: values near 1e308, their sums and
    squares): the differences, then their deviations, are scaled to below 1 by powers of two;
    S² is the corrected two-pass sum (Chan, Golub and LeVeque 1983, "Algorithms for computing
    the sample variance", The American Statistician 37(3), eq. 1.7) with exactly rounded
    sums (``math.fsum``); δ's mantissa and exponent are taken apart (``math.frexp``); and the
    powers of two are put back once, at the end. ``ValueError`` when the ratio is beyond a
    float; a ratio below the smallest float may round to 0."""
    values, k = differences
    if not any(values):
        return 0.0
    scaled, e = _unit(values)
    mean = math.fsum(scaled) / len(scaled)
    deviations = [value - mean for value in scaled]
    if not any(deviations):
        return 0.0
    unit, f = _unit(deviations)
    n = len(unit)
    variance = (math.fsum(u * u for u in unit) - math.fsum(unit) ** 2 / n) / (n - 1)
    mantissa, p = math.frexp(delta)
    base = h2 * max(variance, 0.0) / mantissa / mantissa
    try:
        return math.ldexp(base, 2 * (k + e + f - p))
    except OverflowError:
        raise ValueError("h2 S2 / delta2 is too large for a float") from None


class KN:
    """One run of KN over the systems of ``first_stage``: a mapping from each system's key
    to its n₀ first-stage observations, in replication order, the same replication numbers
    for every system (common random numbers). ``delta`` is the indifference zone δ > 0 and
    ``alpha`` the error alpha.

    Range (reviews of #362 and #367): each h²S²_il/δ² is computed without overflow or
    underflow where it is representable (``_ratio``), and the means are running means of
    halved differences, which stay between the smallest and largest observation; a W_il(r)
    beyond a float is infinite, which only keeps both systems. ``ValueError`` when an
    observation or δ is not finite or a ratio is beyond a float; the caller treats that as
    KN cut short, and no other arithmetic error escapes
    (``tests/properties/test_kn_range.py``)."""

    def __init__(
        self, first_stage: Mapping[int, Sequence[float]], delta: float, alpha: float
    ) -> None:
        keys = sorted(first_stage)
        n0 = len(first_stage[keys[0]])
        if any(len(first_stage[key]) != n0 for key in keys):
            raise ValueError("every system needs the same number of first-stage observations")
        if not (delta > 0 and math.isfinite(delta)):
            raise ValueError("delta must be a finite number above 0")
        if not all(math.isfinite(value) for key in keys for value in first_stage[key]):
            raise ValueError("every observation must be a finite number")
        self.constants = kn_constants(len(keys), n0, alpha)
        self.delta = delta
        self._means = {key: 0.0 for key in keys}
        for r, values in enumerate(zip(*(first_stage[key] for key in keys), strict=True), 1):
            self._update(dict(zip(keys, values, strict=True)), r)
        self._scaled = {
            (i, other): _ratio(
                _differences(first_stage[i], first_stage[other]),
                self.constants.h2,
                delta,
            )
            for i in keys
            for other in keys
            if other != i
        }
        self.r = n0
        self.survivors: tuple[int, ...] = tuple(keys)
        self.eliminated: dict[int, int] = {}
        self.selected: int | None = None
        if n0 > self._limit():
            self.selected = self._leader()
        else:
            self._screen_and_stop()

    def _update(self, values: Mapping[int, float], r: int) -> None:
        """Running means after observation r: m + 2((x/2 - m/2)/r), every step finite."""
        for key, value in values.items():
            mean = self._means[key]
            self._means[key] = mean + 2 * ((value / 2 - mean / 2) / r)

    def n_il(self, i: int, other: int) -> int:
        """N_il = ⌊h²S²_il/δ²⌋."""
        return math.floor(self._scaled[(i, other)])

    def w_il(self, i: int, other: int, r: int) -> float:
        """W_il(r) = max{0, (δ/2r)(h²S²_il/δ² - r)}; infinite beyond a float."""
        return max(0.0, self.delta / (2 * r) * (self._scaled[(i, other)] - r))

    def mean(self, key: int) -> float:
        """X̄_key(r)."""
        return self._means[key]

    def _limit(self) -> int:
        """max over the survivors i of N_i, N_i = max over every other system l of N_il."""
        return max(self.n_il(i, other) for i, other in self._scaled if i in self.survivors)

    def _leader(self) -> int:
        return min(self.survivors, key=lambda key: (-self.mean(key), key))

    def _screen(self) -> None:
        previous = self.survivors
        kept = tuple(
            i
            for i in previous
            if all(
                self.mean(i) >= self.mean(other) - self.w_il(i, other, self.r)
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
        an observation is not finite."""
        if self.selected is not None:
            raise ValueError("KN has already selected a system")
        added = {key: values[key] for key in self.survivors}
        if not all(math.isfinite(value) for value in added.values()):
            raise ValueError("every observation must be a finite number")
        self._update(added, self.r + 1)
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
