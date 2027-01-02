"""What a run tells of itself before it ends (spec 3 "Progress events"; #116): the key numbers
of each scenario from its finished replications, and a search's candidates as they finish.

A worker sends a ``Replication`` with the progress report of each one that finished, or a
``Candidate`` with a search's; both cross to the service as plain JSON, checked here, over the
worker's pipe or, for a remote run, on the host's output. ``LiveNumbers`` then works out each
scenario's averages and likely ranges with the code of the summary
(``ithax.runs.statistics.estimate``), so the last numbers sent are the summary's.
"""

from __future__ import annotations

import math
import re
import statistics
import sys
import time
from array import array
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import islice
from typing import Any

from ithax.engines.adapter import FinishedReplication, Progress
from ithax.runs.statistics import Estimate, MetricEstimate, estimate
from ithax.strict_json import MAX_WHOLE, real_in, whole_in

__all__ = [
    "EVERY_S",
    "MAX_LIVE_METRICS",
    "Candidate",
    "CandidateProgress",
    "Live",
    "LiveNumbers",
    "Replication",
    "as_measured",
    "live_of",
    "read_live",
]

#: The least time between two events of one scenario's numbers, but its last.
EVERY_S = 2.0
#: How many of a replication's metrics are sent, the first in the table's order: a model of a
#: thousand blocks has thousands, which no one reads as they change. The event says of how many.
MAX_LIVE_METRICS = 300
#: The metrics left out, which are read together, on Results: the shares of a station's time
#: (#820) and how far a wait or a time in the system spreads (#819).
_DETAIL = re.compile(
    r"^[^.]+\.state\.[^.]+$|\.utilization\.working$|\.(wait|cycle_time|time)\.(p50|p90|p95|max)$|^model\.wip\.start$"
)
#: The most of the service's time these sums may take: after one, this many times as long passes
#: before the next.
_REST = 20
#: How long the sums go on before whatever calls ``due`` gets its turn: it also watches the run's
#: limits. What is left is summed at the next call.
_ROUND_S = 0.1

#: A value, ``None`` where it is not defined, and its SI unit.
Measured = tuple[float | None, str]


@dataclass(frozen=True)
class Replication:
    """A finished replication of ``scenario``: its first metrics, of ``measures`` in all, those
    of ``_DETAIL`` left out."""

    scenario: str
    metrics: Mapping[str, Measured]
    measures: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "scenario": self.scenario,
            "metrics": {name: list(found) for name, found in self.metrics.items()},
            "measures": self.measures,
        }


@dataclass(frozen=True)
class Candidate:
    """A search's candidate ``number`` (0: the model's own values) as its search stage ended:
    each variable's value, each objective's average, and whether every limit is met.
    ``scenario`` is ``None`` for a search that is not made once for each scenario."""

    number: int
    values: Mapping[str, Measured]
    objectives: Mapping[str, Measured]
    feasible: bool
    scenario: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "scenario": self.scenario,
            "candidate": self.number,
            "values": {name: list(found) for name, found in self.values.items()},
            "objectives": {name: list(found) for name, found in self.objectives.items()},
            "feasible": self.feasible,
        }

    def event(self) -> dict[str, Any]:
        """The ``candidate`` event of spec 3."""

        def shown(measured: Mapping[str, Measured]) -> dict[str, Any]:
            return {
                name: {"value": value, "unit": unit} for name, (value, unit) in measured.items()
            }

        return {
            "type": "candidate",
            "scenario": self.scenario,
            "candidate": self.number,
            "values": shown(self.values),
            "objectives": shown(self.objectives),
            "feasible": self.feasible,
        }


@dataclass(frozen=True)
class CandidateProgress(Progress):
    """The progress report that ends a candidate's search stage."""

    candidate: Candidate | None = None


Live = Replication | Candidate


def live_of(progress: Progress) -> Live | None:
    """What ``progress`` tells beside how far the run is."""
    if isinstance(progress, CandidateProgress):
        return progress.candidate
    return None if progress.metrics is None else _replication(progress.metrics)


def _replication(finished: FinishedReplication) -> Replication:
    rows = [row for row in finished.rows if not _DETAIL.search(row[0])]
    return Replication(finished.scenario, as_measured(rows), len(rows))


def as_measured(rows: Iterable[tuple[str, float | None, str]]) -> dict[str, Measured]:
    """The first ``MAX_LIVE_METRICS`` of the names, values and units ``rows``, each value as
    ``read_live`` takes it: ``None`` for one that a float does not hold."""
    return {
        name: (real_in(value, -sys.float_info.max, sys.float_info.max), unit)
        for name, value, unit in islice(rows, MAX_LIVE_METRICS)
    }


def read_live(found: object) -> Live | None:
    """What a worker sent, or ``None`` when it is not of either shape."""
    if not isinstance(found, dict):
        return None
    scenario = found.get("scenario")
    if "candidate" in found:
        number = whole_in(found["candidate"], 0, MAX_WHOLE)
        values, objectives = _measured(found.get("values")), _measured(found.get("objectives"))
        feasible = found.get("feasible")
        if number is None or values is None or objectives is None:
            return None
        if not isinstance(feasible, bool) or not (scenario is None or isinstance(scenario, str)):
            return None
        return Candidate(number, values, objectives, feasible, scenario)
    metrics = _measured(found.get("metrics"))
    measures = whole_in(found.get("measures"), 0, MAX_WHOLE)
    if not isinstance(scenario, str) or metrics is None or measures is None:
        return None
    return Replication(scenario, metrics, measures)


def _measured(found: object) -> dict[str, Measured] | None:
    if not isinstance(found, dict) or len(found) > MAX_LIVE_METRICS:
        return None
    measured: dict[str, Measured] = {}
    for name, item in found.items():
        if not isinstance(item, list) or len(item) != 2 or not isinstance(item[1], str):
            return None
        value = real_in(item[0], -sys.float_info.max, sys.float_info.max)
        if value is None and item[0] is not None:
            return None
        measured[name] = (value, item[1])
    return measured


@dataclass
class _Scenario:
    measures: int = 0
    finished: int = 0
    told: int = 0
    next_at: float = -math.inf
    units: dict[str, str] = field(default_factory=dict)
    values: dict[str, array[float]] = field(default_factory=dict)


def _average(values: Sequence[float]) -> float | None:
    try:
        return statistics.fmean(values)
    except OverflowError:
        return None


@dataclass
class _Sums:
    """An event being worked out: over the first ``left`` values of each metric not yet done, so
    that a replication that finishes meanwhile is not in some of its averages only."""

    name: str
    scenario: _Scenario
    finished: int
    names: tuple[str, ...]
    left: list[tuple[str, int]]
    done: dict[str, dict[str, Any]] = field(default_factory=dict)
    spent: float = 0.0


class LiveNumbers:
    """Each scenario's key numbers so far, over the replications given to ``add``; ``due`` gives
    the events to send now: a scenario's at most every ``EVERY_S``, and at once after the last
    of its ``planned`` replications."""

    def __init__(
        self, planned: int, confidence: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._planned = planned
        self._confidence = confidence
        self._clock = clock
        self._scenarios: dict[str, _Scenario] = {}
        self._sums: _Sums | None = None

    def add(self, one: Replication) -> None:
        scenario = self._scenarios.setdefault(one.scenario, _Scenario())
        scenario.finished += 1
        scenario.measures = one.measures
        for name, (value, unit) in one.metrics.items():
            scenario.units.setdefault(name, unit)
            kept = scenario.values.setdefault(name, array("d"))
            if value is not None:
                kept.append(value)

    def due(self) -> Iterable[dict[str, Any]]:
        """The ``metrics`` events of spec 3 to send now. It ends after about ``_ROUND_S``; the
        next call goes on where it stopped."""
        until = self._clock() + _ROUND_S
        while (sums := self._sums or self._next()) is not None:  # bound: the clock, or none due
            self._sums = sums
            started = self._clock()
            while sums.left and self._clock() < until:  # bound: the metrics
                metric, count = sums.left.pop()
                sums.done[metric] = self._estimate(sums.scenario, metric, count)
            sums.spent += self._clock() - started
            if sums.left:
                return
            self._sums = None
            sums.scenario.next_at = self._clock() + max(EVERY_S, _REST * sums.spent)
            yield self._event(sums)
            if sums.finished == self._planned:
                sums.scenario.values.clear()  # nothing more is told of it

    def _next(self) -> _Sums | None:
        now = self._clock()
        for name, scenario in self._scenarios.items():
            last = scenario.finished == self._planned
            if scenario.finished != scenario.told and (last or now >= scenario.next_at):
                scenario.told = scenario.finished
                left = [(metric, len(values)) for metric, values in scenario.values.items()]
                return _Sums(name, scenario, scenario.finished, tuple(scenario.values), left)
        return None

    def _estimate(self, scenario: _Scenario, metric: str, count: int) -> dict[str, Any]:
        """The summary's estimate of the first ``count`` values, ``None`` for what a float does
        not hold: these numbers only say how the run goes, and never end it."""
        values = scenario.values[metric][:count]
        try:
            found = estimate(values, self._confidence)
        except OverflowError:  # in the deviation, or in the average itself
            found = Estimate(_average(values), None, count)
        mean, half_width = (
            None if value is None or not math.isfinite(value) else value
            for value in (found.mean, found.half_width)
        )
        shown = Estimate(mean, half_width, found.n)
        return MetricEstimate(shown, scenario.units[metric]).as_dict()

    def _event(self, sums: _Sums) -> dict[str, Any]:
        return {
            "type": "metrics",
            "scenario": sums.name,
            "values": {name: sums.done[name] for name in sums.names},
            "measures": sums.scenario.measures,
            "finished": sums.finished,
            "planned": self._planned,
        }
