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
import sys
import time
from array import array
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ithax.engines.adapter import FinishedReplication, Progress
from ithax.runs.statistics import MetricEstimate, estimate
from ithax.strict_json import MAX_WHOLE, real_in, whole_in

__all__ = [
    "EVERY_S",
    "MAX_LIVE_METRICS",
    "Candidate",
    "CandidateProgress",
    "Live",
    "LiveNumbers",
    "Replication",
    "live_of",
    "read_live",
]

#: The least time between two events of one scenario's numbers, but its last.
EVERY_S = 2.0
#: How many of a replication's metrics are sent, the first in the table's order: a model of a
#: thousand blocks has thousands, which no one reads as they change. The event says of how many.
MAX_LIVE_METRICS = 300
#: The most of the service's time these sums may take: after one, this many times as long passes
#: before the next.
_REST = 20

#: A value, ``None`` where it is not defined, and its SI unit.
Measured = tuple[float | None, str]


@dataclass(frozen=True)
class Replication:
    """A finished replication of ``scenario``: its first metrics, of ``measures`` in all."""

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
    metrics = {
        name: (value if math.isfinite(value) else None, unit)
        for name, value, unit in finished.rows[:MAX_LIVE_METRICS]
    }
    return Replication(finished.scenario, metrics, len(finished.rows))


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
        """The ``metrics`` events of spec 3 to send now."""
        for name, scenario in self._scenarios.items():
            started = self._clock()
            last = scenario.finished == self._planned
            if scenario.finished == scenario.told or not (last or started >= scenario.next_at):
                continue
            event = self._event(name, scenario)
            scenario.told = scenario.finished
            scenario.next_at = started + max(EVERY_S, _REST * (self._clock() - started))
            yield event

    def _event(self, name: str, scenario: _Scenario) -> dict[str, Any]:
        return {
            "type": "metrics",
            "scenario": name,
            "values": {
                metric: MetricEstimate(
                    estimate(values, self._confidence), scenario.units[metric]
                ).as_dict()
                for metric, values in scenario.values.items()
            },
            "measures": scenario.measures,
            "finished": scenario.finished,
            "planned": self._planned,
        }
