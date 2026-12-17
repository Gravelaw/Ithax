"""A run's key numbers so far, from its finished replications (#116, judge decision on
#545; spec 3 "Progress events", `metrics`).

The process adapter reports each finished replication's values of the summary's metrics,
with its scenario (``Progress.metrics``). ``LiveNumbers`` keeps them per scenario and gives
the average and likely range of each metric with ``ithax.runs.statistics.estimate``, the
function the summary uses, so the numbers after the last replication equal the summary's.
It paces itself: a scenario's numbers are given at most once every ``interval`` seconds, by
its own clock, and always after that scenario's last replication.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from ithax.engines.adapter import Progress
from ithax.runs.statistics import estimate

__all__ = ["INTERVAL_S", "LiveNumbers", "metrics_event"]

#: The least time between two `metrics` events of one scenario.
INTERVAL_S = 2.0


@dataclass
class _Scenario:
    finished: int = 0
    values: dict[str, list[float]] = field(default_factory=dict)
    units: dict[str, str] = field(default_factory=dict)
    sent_at: float | None = None


def metrics_event(
    scenario: str, finished: int, replications: int, numbers: dict[str, dict[str, object]]
) -> dict[str, object]:
    """``{"type": "metrics", "scenario", "replications", "of", "values"}``: ``values`` maps
    each metric to ``{mean, half_width, n, unit}`` (the summary's metric fields)."""
    return {
        "type": "metrics",
        "scenario": scenario,
        "replications": finished,
        "of": replications,
        "values": numbers,
    }


class LiveNumbers:
    """One run's key numbers so far; not thread-safe (the run target reports in order)."""

    def __init__(
        self,
        confidence: float,
        replications: int,
        clock: Callable[[], float] = time.monotonic,
        interval: float = INTERVAL_S,
    ) -> None:
        self._confidence = confidence
        self._replications = replications
        self._clock = clock
        self._interval = interval
        self._scenarios: dict[str, _Scenario] = {}

    def add(self, progress: Progress) -> dict[str, object] | None:
        """Takes one finished replication's report; the scenario's `metrics` event when one
        is due (its first, ``interval`` after the last, or after its last replication),
        else ``None``. A report without metrics or a scenario is ignored."""
        if progress.metrics is None or progress.scenario is None:
            return None
        scenario = self._scenarios.setdefault(progress.scenario, _Scenario())
        scenario.finished += 1
        for metric, value in progress.metrics.items():
            scenario.values.setdefault(metric, []).append(value)
        scenario.units.update(progress.units or {})
        now = self._clock()
        last = scenario.finished >= self._replications
        if not last and scenario.sent_at is not None and now - scenario.sent_at < self._interval:
            return None
        scenario.sent_at = now
        return metrics_event(
            progress.scenario, scenario.finished, self._replications, self._numbers(scenario)
        )

    def _numbers(self, scenario: _Scenario) -> dict[str, dict[str, object]]:
        numbers: dict[str, dict[str, object]] = {}
        for metric, values in scenario.values.items():
            found = estimate(values, self._confidence)
            numbers[metric] = {
                "mean": found.mean,
                # With one value the range is left out (judge decision on #545).
                "half_width": found.half_width,
                "n": found.n,
                "unit": scenario.units.get(metric, "1"),
            }
        return numbers
