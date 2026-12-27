"""Arrivals at a rate that changes over time: a source's ``arrival_rate`` (spec 2 "Block
reference" and "Time-varying arrivals"; #352, D10; judge decision on #359).

The rate is piecewise constant over a repeating ``period``: each piece gives a rate per
second over ``start`` ≤ t mod ``period`` < ``end``, and the rate is 0 where no piece is
listed. Arrivals are a nonhomogeneous Poisson process sampled by inversion (Leemis and
Park, as Rossetti's Arena textbook, section 6.1, describes it): the cumulative rate
Λ(t) is piecewise linear, so arrival i is at Λ⁻¹(y_i), where y_i is the sum of the first i
exponential(1) draws. This is a closed-form inverse, not an iteration.
"""

from __future__ import annotations

import bisect
import math
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

from ithax.engines.process.clock import exact
from ithax.model.exact import piece_mass, reported

__all__ = ["DEFAULT_PERIOD_S", "OpenClock", "RateSchedule"]

#: Beyond 2**53 periods a float cannot tell one period's start from the next.
_EXACT_CYCLES = 2.0**53

#: How far, as a share of the numbers involved, float rounding can move a remainder.
_ROUNDING = 16 * sys.float_info.epsilon

#: Spec 2: the period of an ``arrival_rate`` without one, as a schedule's.
DEFAULT_PERIOD_S = 86_400.0


def _normal(value: float) -> bool:
    """A finite float with full precision: not subnormal, not zero, not infinite."""
    return sys.float_info.min <= abs(value) <= sys.float_info.max


class RateSchedule:
    """The cumulative rate of an engine-input ``arrival_rate`` and its inverse.

    The inverse is computed in floats when every number it uses keeps full precision, and
    otherwise exactly, with fractions (review of PR #373: a tiny or huge period, rate or
    expected count would underflow, overflow or lose the time within a period in floats).
    Both compute the same closed form; ``tests/properties/test_arrival_inversion.py`` checks
    the float path against the exact one at extreme values."""

    def __init__(self, table: Mapping[str, Any]) -> None:
        self.period = float(table.get("period", DEFAULT_PERIOD_S))
        pieces = sorted(
            (float(piece["start"]), float(piece["end"]), float(piece["rate"]))
            for piece in table["pieces"]
        )
        # (start, rate, the cumulative rate at start) of each piece with a rate above 0,
        # in floats and exactly.
        self._pieces: list[tuple[float, float, float]] = []
        self._exact: list[tuple[Fraction, Fraction, Fraction]] = []
        mass = Fraction(0)
        for start, end, rate in pieces:
            if rate > 0.0:
                self._pieces.append((start, rate, floated(mass)))
                self._exact.append((exact(start), exact(rate), mass))
                mass += piece_mass(start, end, rate)
        self._mass = mass
        #: Whether the source creates nothing: every rate is 0.
        self.silent = mass == 0
        #: Λ over one period, the expected arrivals per period, as a float (0.0 when it
        #: underflows; ``silent`` says whether it is 0).
        self.per_period = floated(mass)
        self._fast = (
            _normal(self.per_period)
            and _normal(self.period)
            and all(_normal(rate) for _, rate, _ in self._pieces)
        )

    def time_of(self, cumulative: float) -> float:
        """Λ⁻¹: the earliest time at which the cumulative rate reaches ``cumulative``, or
        infinity when that time is beyond the floats. Callers check ``silent`` first."""
        if self._fast:
            ratio = cumulative / self.per_period
            if ratio < _EXACT_CYCLES:
                time = self._float_time(cumulative, ratio)
                if time is not None and math.isfinite(time):
                    return time
        return self._exact_time(exact(cumulative))

    def _float_time(self, cumulative: float, ratio: float) -> float | None:
        """The time in floats, or ``None`` when the remainder within a period is within
        rounding of a period's edge or of a boundary between pieces: which side it falls on
        decides between the end of one busy piece and the next after a gap, so the exact
        path decides (property test, review of PR #373)."""
        cycles = math.floor(ratio)
        rest = cumulative - cycles * self.per_period
        slack = _ROUNDING * max(cumulative, self.per_period)
        if rest <= slack or rest >= self.per_period - slack:
            return None
        if any(abs(rest - before) <= slack for _, _, before in self._pieces[1:]):
            return None  # at an internal boundary: the exact path decides the side
        start, rate, before = next(piece for piece in reversed(self._pieces) if piece[2] < rest)
        return cycles * self.period + start + (rest - before) / rate

    def _exact_time(self, cumulative: Fraction) -> float:
        cycles = math.floor(cumulative / self._mass)
        rest = cumulative - cycles * self._mass
        if rest == 0 and cycles > 0:  # the end of the period before (see _float_time)
            cycles, rest = cycles - 1, self._mass
        # The last piece starting below the value: one that it reaches exactly at a piece's
        # end keeps that piece, not the next after a gap (review of PR #373).
        start, rate, before = next(piece for piece in reversed(self._exact) if piece[2] < rest)
        # Beyond the floats is infinity: never reached in a run.
        return floated(cycles * exact(self.period) + start + (rest - before) / rate)


#: How many times smaller than a time the rounding of the times that add up to it is, at most.
_ROUNDING = 2**50


class OpenClock:
    """The time of the run at which a source has been open for a given time, for one that
    ``opening_hours`` open and close (spec 2 "Opening hours"; #823). Exact, so that an item due
    just at closing time comes at the next opening whatever a float would round it to."""

    def __init__(self, hours: Sequence[tuple[float, float]], period: float) -> None:
        self.period = exact(period)
        self.spans: list[tuple[Fraction, Fraction]] = []  # (opens, open time before it)
        self.open = Fraction(0)
        for start, end in sorted(hours):
            self.spans.append((exact(start), self.open))
            self.open += exact(end) - exact(start)

    def item_at(self, passed: Fraction) -> tuple[float, bool]:
        """The run's time once the source has been open for ``passed``, infinity beyond the
        floats, and whether it opens then. Written times are rounded, and so are their sums: a
        time within that rounding of closing is closing time, and so the next opening."""
        cycles, rest = divmod(passed, self.open)
        at = bisect.bisect_right(self.spans, rest, key=lambda span: span[1]) - 1
        opens, before = self.spans[at]
        due = floated(cycles * self.period + opens + (rest - before))
        if due == math.inf:
            return due, False
        slack = exact(due) / _ROUNDING
        is_last = at + 1 == len(self.spans)
        closes = self.open if is_last else self.spans[at + 1][1]
        if closes - rest > slack:
            return due, rest - before <= slack
        following = (cycles + 1) * self.period + self.spans[0][0]
        return floated(following if is_last else cycles * self.period + self.spans[at + 1][0]), True


def floated(exact: Fraction) -> float:
    """``exact`` as a float, or infinity beyond the largest float (``model.exact``)."""
    value = reported(exact)
    return math.inf if value is None else value
