"""The ``convergence`` table of a run (#269; ``docs/decisions/2026-12-17-a-convergence-table-
from-the-service.md``): the estimate of each metric over a scenario's first 2 to N replications,
made from the rows of ``replications`` in the child process that reads them. Each estimate is
``ithax.runs.statistics.estimate``, which gives ``summary.json`` its own, so the last is the same.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Mapping
from typing import TypeAlias

from ithax.runs.statistics import estimate

__all__ = ["convergence"]

_Cell: TypeAlias = str | int | float | None


def convergence(
    rows: Iterable[Mapping[str, _Cell]], confidence: float, points: int | None
) -> Iterator[list[dict[str, _Cell]]]:
    """For each scenario and metric of ``rows``, in the order they come, its estimates: one for
    each number of replications from 2 on, or at most ``points`` of them, evenly spread with the
    first and the last (one point is the last)."""
    series: dict[tuple[_Cell, _Cell], tuple[_Cell, dict[int, float]]] = {}
    for row in rows:
        _, values = series.setdefault((row["scenario"], row["metric"]), (row["unit"], {}))
        replication, value = row["replication"], row["value"]
        assert isinstance(replication, int)
        values[replication] = math.nan if value is None else float(value)
    for (scenario, metric), (unit, values) in series.items():
        ordered = [values[replication] for replication in sorted(values)]
        yield [
            {
                "scenario": scenario,
                "metric": metric,
                "replications": count,
                "n": found.n,
                "mean": found.mean,
                "half_width": found.half_width,
                "unit": unit,
            }
            for count in _counts(len(ordered), points)
            for found in (estimate(ordered[:count], confidence),)
        ]


def _counts(last: int, points: int | None) -> list[int]:
    """The numbers of replications from 2 to ``last``, or ``points`` of them."""
    counts = range(2, last + 1)
    if points is None or len(counts) <= points:
        return list(counts)
    if points == 1:
        return [last]
    return [counts[i * (len(counts) - 1) // (points - 1)] for i in range(points)]
