"""What the stepped engines share (spec 5 "Statistic definitions"; #440, #441, #808): the
two result tables and the statistics of a series.

A stepped run gives a ``Recorder`` each measure's value at every step from 0 to ``length``.
The recorder keeps the values at every ``record_interval`` for the curve, and takes the
statistics over every step, so a peak or a pulse between two records is counted. A metric is
``<component id>.<measure>.<statistic>``, each statistic over the steps from ``warmup`` (0
when absent) to the end, the end included:

- ``final``: the value at ``length``;
- ``max`` and ``min``: the largest and smallest value at a step;
- ``time_of_max``: the time of the first step at which ``max`` is reached, in seconds from
  the run's start;
- ``mean``: the time average by the trapezoid rule over the steps.

The tables follow spec 1's layout for ``process`` runs, so the manager's statistics across
replications and its summary apply unchanged.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import pyarrow as pa

from ithax.model.catalogue import STEPPED_STATISTICS
from ithax.model.exact import reported

__all__ = [
    "REPLICATIONS_SCHEMA",
    "TAIL",
    "TIMESERIES_SCHEMA",
    "Recorder",
    "Series",
    "exact_sum",
    "replications_table",
    "timeseries_table",
]

#: How many of the last steps a ``Recorder`` keeps for the step check of ``system_dynamics``.
TAIL = 6
#: A value this small a share of the largest its measure has had is rounding, not below zero.
_ROUNDING = 1e-9
#: Spec 1 "Tables for the ``process`` domain", used by the stepped domains too.
REPLICATIONS_SCHEMA = pa.schema(
    [
        ("scenario", pa.string()),
        ("replication", pa.int64()),
        ("metric", pa.string()),
        ("value", pa.float64()),
        ("unit", pa.string()),
    ]
)
TIMESERIES_SCHEMA = pa.schema(
    [
        ("scenario", pa.string()),
        ("replication", pa.int64()),
        ("metric", pa.string()),
        ("time_s", pa.float64()),
        ("value", pa.float64()),
        ("unit", pa.string()),
    ]
)


@dataclass(frozen=True)
class Series:
    """One measure of one replication of one scenario: ``measure`` is
    ``<component id>.<measure>``, ``times_s`` the recorded times in seconds and ``values``
    the values at them, in ``unit``; ``statistics`` are those of every step."""

    scenario: str
    replication: int
    measure: str
    unit: str
    times_s: Sequence[float]
    values: Sequence[float]
    statistics: Mapping[str, float]


def exact_sum(values: np.ndarray) -> Fraction:
    """The sum of finite floats with no rounding. Each is a whole number of 53 bits times a
    power of two, so those of one power are summed as whole numbers, in two halves that no
    sum of fewer than 2**36 values carries past 63 bits."""
    fractions, powers = np.frexp(np.asarray(values, dtype=np.float64))
    wholes = np.ldexp(fractions, 53).astype(np.int64)
    total = Fraction(0)
    for power in np.unique(powers):
        part = wholes[powers == power]
        whole = (int(np.sum(part >> 27)) << 27) + int(np.sum(part & 0x7FFFFFF))
        total += whole * Fraction(2) ** (int(power) - 53)
    return total


class Recorder:
    """The curve and the statistics of a run's measures, from their values at every step.

    ``step_s`` is the step in seconds, ``every`` the steps from one record to the next, and
    ``first`` the step the statistics start at (the first at or after ``warmup``). ``add``
    takes the values of the next steps in turn, one row per step and one column per measure.
    Each value is a finite float."""

    def __init__(self, measures: int, step_s: Fraction, every: int, first: int = 0) -> None:
        self.step_s, self.every, self.first = step_s, every, first
        self.steps = 0  # the rows taken so far
        self.tail = np.empty((0, measures))  # the last ``TAIL`` of them
        self._curve: list[np.ndarray] = []
        self._totals = [Fraction(0)] * measures
        self._highest = np.full(measures, -np.inf)
        self._highest_at = [first] * measures
        self._lowest = np.full(measures, np.inf)
        self._start = self._end = np.zeros(measures)
        self._size = np.zeros(measures)  # the largest absolute value so far
        self._below: list[int | None] = [None] * measures

    def add(self, rows: np.ndarray) -> None:
        """The values at the steps after those already taken."""
        at, self.steps = self.steps, self.steps + len(rows)
        self.tail = np.concatenate([self.tail, rows[-TAIL:]])[-TAIL:]
        self._curve.append(np.array(rows[-at % self.every :: self.every]))
        self._look_below(at, rows)
        kept = rows[max(0, self.first - at) :]
        if len(kept) == 0:
            return
        at = max(at, self.first)
        if at == self.first:
            self._start = np.array(kept[0])
        self._end = np.array(kept[-1])
        tops = np.argmax(kept, axis=0)  # each measure's first row of its largest value
        for column, top in enumerate(tops):
            if kept[top, column] > self._highest[column]:
                self._highest[column] = kept[top, column]
                self._highest_at[column] = at + int(top)
            self._totals[column] += exact_sum(kept[:, column])
        self._lowest = np.minimum(self._lowest, np.min(kept, axis=0))

    def _look_below(self, at: int, rows: np.ndarray) -> None:
        """Notes each measure's first step below zero among ``rows``, which start at ``at``."""
        if len(rows) == 0:
            return
        sizes = np.maximum.accumulate(np.vstack([self._size, np.abs(rows)]), axis=0)[1:]
        self._size = sizes[-1]
        below = rows < -_ROUNDING * sizes
        for column in np.flatnonzero(below.any(axis=0)):
            if self._below[column] is None:
                self._below[column] = at + int(np.argmax(below[:, column]))

    def below_zero_at(self, column: int) -> float | None:
        """The time in seconds of the first step at which a measure is below zero, by more
        than rounding; ``None`` when it never is (#818)."""
        step = self._below[column]
        return None if step is None else _time(self.step_s * step)

    def times_s(self) -> list[float]:
        """The recorded times: 0 and every ``every`` steps."""
        return [_time(self.step_s * k) for k in range(0, self.steps, self.every)]

    def curve(self, column: int) -> list[float]:
        """A measure's values at ``times_s``."""
        return [float(value) for part in self._curve for value in part[:, column]]

    def statistics(self, column: int) -> dict[str, float]:
        """A measure's five statistics (spec 5 "Statistic definitions")."""
        return {
            "final": float(self._end[column]),
            "max": float(self._highest[column]),
            "min": float(self._lowest[column]),
            "time_of_max": _time(self.step_s * self._highest_at[column]),
            "mean": self._mean(column),
        }

    def _mean(self, column: int) -> float:
        """The trapezoid-rule time average: with equal steps, the sum of the values less half
        of the first and the last, over the number of steps between them. It is computed in
        fractions and rounded once, so it is the correctly rounded mean for any finite values:
        no overflow, underflow or cancellation (reviews of PR #460). One step is its value."""
        spans = self.steps - 1 - self.first
        if spans <= 0:
            return float(self._end[column])
        ends = Fraction(float(self._start[column])) + Fraction(float(self._end[column]))
        average = reported((self._totals[column] - ends / 2) / spans)
        assert average is not None  # an average lies within the values, all finite floats
        return average


def _time(seconds: Fraction) -> float:
    time = reported(seconds)
    if time is None:
        raise ValueError(f"{seconds} s is beyond the largest float")
    return time


def _statistic_unit(statistic: str, unit: str) -> str:
    return "s" if statistic == "time_of_max" else unit


def replications_table(series: Iterable[Series]) -> pa.Table:
    """One row per series and statistic, in the series' order and spec 5's statistic order."""
    rows: dict[str, list[object]] = {name: [] for name in REPLICATIONS_SCHEMA.names}
    for item in series:
        for statistic in STEPPED_STATISTICS:
            rows["scenario"].append(item.scenario)
            rows["replication"].append(item.replication)
            rows["metric"].append(f"{item.measure}.{statistic}")
            rows["value"].append(item.statistics[statistic])
            rows["unit"].append(_statistic_unit(statistic, item.unit))
    return pa.table(rows, schema=REPLICATIONS_SCHEMA)


def timeseries_table(series: Iterable[Series]) -> pa.Table:
    """Every recorded sample, series by series, each in time order."""
    rows: dict[str, list[object]] = {name: [] for name in TIMESERIES_SCHEMA.names}
    for item in series:
        count = len(item.times_s)
        rows["scenario"] += [item.scenario] * count
        rows["replication"] += [item.replication] * count
        rows["metric"] += [item.measure] * count
        rows["time_s"] += [float(time) for time in item.times_s]
        rows["value"] += [float(value) for value in item.values]
        rows["unit"] += [item.unit] * count
    return pa.table(rows, schema=TIMESERIES_SCHEMA)
