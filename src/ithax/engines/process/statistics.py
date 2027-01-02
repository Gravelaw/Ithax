"""Per-replication bookkeeping for spec 2 "Statistic definitions".

Nothing here depends on SimPy: a block reports its changes with the simulation time, and
these classes keep the sums. A time-weighted mean is a sum of value times duration over the
observed period divided by its length; that is bookkeeping, not a numerical method
(guide rule 7).

- The observed period runs from the end of warm-up to the end of the run. An event at
  exactly the warm-up time belongs to it; an event at the end time never runs (spec 2
  "Simultaneous events").
- A time-weighted value integrates only over the period, so a value held across the end of
  warm-up adds only its part after warm-up. Its maximum is the largest of the value held
  at the end of warm-up and every value taken during the period, including one held for
  no time.
- A mean or a percentile over no observations is NaN (spec 1 "Tables for the ``process``
  domain").
"""

from __future__ import annotations

import math
from array import array
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

__all__ = ["KEPT", "PERCENTILES", "Tally", "TimeWeighted", "Window"]


#: The share of the run's length that a time may be off by rounding: where a server never rests, its
#: clock and the source's each add up their own roundings, up to 6e-12 of a run of 10 days.
_ROUNDING = 1e-10


@dataclass(frozen=True)
class Window:
    """The observed period, from ``warmup`` to ``end``, in seconds from the run start."""

    warmup: float
    end: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.warmup < self.end:
            raise ValueError(
                f"warm-up {self.warmup!r} s is not from 0 s to below the end {self.end!r} s"
            )

    @property
    def period(self) -> float:
        """The length of the observed period."""
        return self.end - self.warmup

    def observes(self, time: float) -> bool:
        """Whether an event at ``time`` falls in the observed period."""
        return time >= self.warmup

    def reached(self, target: float | None) -> float | None:
        """The most that a time of just ``target`` may read: it is a difference of two readings
        of the clock, each a sum of rounded times."""
        return None if target is None else target + _ROUNDING * self.end


class TimeWeighted:
    """A value that holds between changes, such as a queue length or a busy count."""

    def __init__(self, window: Window, value: float = 0.0) -> None:
        self._window = window
        self._value = value
        self._time = 0.0
        self._area = 0.0
        self._max: float | None = None
        self._start = value

    @property
    def value(self) -> float:
        """The value now."""
        return self._value

    def set(self, time: float, value: float) -> None:
        """The value becomes ``value`` at ``time``. Several changes at one instant, as in a
        loop of zero-time blocks, add no area, so the clock is advanced only when it moved
        (the per-step cost of E196's bound, review of PR #398)."""
        if time != self._time:
            self._advance(time)
        self._value = value
        if time >= self._window.warmup:  # ``Window.observes``, inline on this hot path
            highest = self._max
            if highest is None or value > highest:
                self._max = value

    def add(self, time: float, change: float) -> None:
        """The value changes by ``change`` at ``time``."""
        self.set(time, self._value + change)

    def mean(self) -> float:
        """The time-weighted mean over the observed period."""
        return self.integral() / self._window.period

    def integral(self) -> float:
        """The integral of the value over the observed period."""
        self._advance(self._window.end)
        return self._area

    def maximum(self) -> float:
        """The largest value in the observed period."""
        self._advance(self._window.end)
        assert self._max is not None  # the end is after warm-up
        return self._max

    def start(self) -> float:
        """The value held as the observed period began."""
        self._advance(self._window.end)
        return self._start

    def _advance(self, time: float) -> None:
        if time < self._time:
            raise ValueError(f"time {time!r} s is before the last change at {self._time!r} s")
        start = max(self._time, self._window.warmup)
        stop = min(time, self._window.end)
        if self._time < self._window.warmup <= time:
            self._start = self._value
        if stop > start:
            self._area += self._value * (stop - start)
        if self._max is None and time > self._window.warmup:
            # The value held since before warm-up is still held after it.
            self._max = self._value
        self._time = time


#: How many observations a ``Tally`` keeps as they are, for its percentiles; beyond that it
#: counts them in classes, each 0.1% wide, so that a long run's memory stays bounded.
KEPT = 65_536
_WIDTH = math.log(1.001)

#: The percentiles that are reported, by metric name (spec 2 "Percentiles").
PERCENTILES: Mapping[str, float] = MappingProxyType({"p50": 0.5, "p90": 0.9, "p95": 0.95})


class Tally:
    """Observations of one kind, such as waits, each at least 0: their plain mean, their
    percentiles and the largest, and the share of them within ``target`` where it is given."""

    def __init__(self, target: float | None = None) -> None:
        self._target = target
        self._within = 0
        self.count = 0
        self._total = 0.0
        self._latest = array("d")
        #: How many of the earlier observations each class holds, once there are too many.
        self._classes: Counter[int] = Counter()
        self._zeros = 0
        self._largest = 0.0

    def observe(self, value: float) -> None:
        """Adds one observation."""
        self.count += 1
        self._total += value
        if self._target is not None and value <= self._target:
            self._within += 1
        self._latest.append(value)
        if len(self._latest) > KEPT:
            self._classify()

    def mean(self) -> float:
        """The mean of the observations, NaN when there are none."""
        return self._total / self.count if self.count else math.nan

    def metrics(self, name: str) -> dict[str, float]:
        """``<name>.mean``, ``.p50``, ``.p90``, ``.p95`` and ``.max``, and with a
        target ``.within_target``; NaN when there are no observations."""
        if not self.count:
            found = dict.fromkeys((*PERCENTILES, "max"), math.nan)
        elif self._classes or self._zeros:
            self._classify()
            found = {key: self._among_classes(share) for key, share in PERCENTILES.items()}
            found["max"] = self._largest
        else:
            values = np.frombuffer(self._latest)
            at = np.quantile(values, [*PERCENTILES.values(), 1.0])
            found = dict(zip((*PERCENTILES, "max"), map(float, at), strict=True))
        if self._target is not None:
            found["within_target"] = self._within / self.count if self.count else math.nan
        return {f"{name}.mean": self.mean()} | {f"{name}.{key}": at for key, at in found.items()}

    def _classify(self) -> None:
        """Counts the latest observations in their classes and forgets them."""
        values = np.array(self._latest)
        above = values[values > 0]
        self._zeros += len(values) - len(above)
        classes, counts = np.unique(np.ceil(np.log(above) / _WIDTH), return_counts=True)
        for place, count in zip(classes, counts, strict=True):
            self._classes[int(place)] += int(count)
        self._largest = max(self._largest, float(values.max(initial=0.0)))
        self._latest = array("d")

    def _among_classes(self, share: float) -> float:
        """The percentile, each observation read as the middle of its class."""
        place = (self.count - 1) * share
        below = math.floor(place)
        low, high = (self._ranked(rank) for rank in (below, min(below + 1, self.count - 1)))
        return low + (high - low) * (place - below)

    def _ranked(self, rank: int) -> float:
        """The observation of ``rank``, the smallest being 0."""
        passed = self._zeros
        if rank < passed:
            return 0.0
        for place in sorted(self._classes):
            passed += self._classes[place]
            if rank < passed:
                return min(self._largest, math.exp((place - 0.5) * _WIDTH))
        return self._largest


class Values:
    """Observed numbers of either sign: their mean, smallest, largest and sum. The sum is kept
    exactly, as a whole number of the smallest floats, and rounded once: values that cancel, or
    whose sum no float holds, have their true mean (#460)."""

    #: A float is a whole number of 2**-1074.
    _SCALE = 1074

    def __init__(self) -> None:
        self._count = 0
        self._total = 0
        self._least, self._most = math.inf, -math.inf

    def observe(self, value: float) -> None:
        """Adds one observation."""
        self._count += 1
        numerator, denominator = value.as_integer_ratio()  # the denominator is a power of 2
        self._total += numerator << (self._SCALE + 1 - denominator.bit_length())
        self._least, self._most = min(self._least, value), max(self._most, value)

    def metrics(self, name: str) -> dict[str, float]:
        """``<name>.mean``, ``.min`` and ``.max``, NaN when there are no observations, and
        ``.total``, NaN when it is beyond the largest float."""
        if not self._count:
            return {f"{name}.{key}": math.nan for key in ("mean", "min", "max")} | {
                f"{name}.total": 0.0
            }
        try:
            total = self._total / (1 << self._SCALE)
        except OverflowError:
            total = math.nan
        return {
            f"{name}.mean": self._total / (self._count << self._SCALE),
            f"{name}.min": self._least,
            f"{name}.max": self._most,
            f"{name}.total": total,
        }
