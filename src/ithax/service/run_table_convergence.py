"""The ``convergence`` table of a run (#269; ``docs/decisions/2026-12-17-a-convergence-table-
from-the-service.md``): the estimate of each metric over a scenario's first 2 to N replications,
made from the rows of ``replications`` in the child process that reads them. Each estimate is
``ithax.runs.statistics.estimate``, which gives ``summary.json`` its own, so the last is the same.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Mapping
from itertools import islice
from typing import TypeAlias

from ithax.runs.statistics import estimate

__all__ = ["convergence"]

_Cell: TypeAlias = str | int | float | None


def convergence(
    rows: Iterable[Mapping[str, _Cell]],
    confidence: float,
    points: int | None,
    offset: int = 0,
    limit: int | None = None,
) -> Iterator[dict[str, _Cell]]:
    """For each scenario and metric of ``rows``, in the order they come, its estimates: one for
    each number of replications from 2 on, or at most ``points`` of them, evenly spread with the
    first and the last (one point is the last). Of all these rows, ``limit`` from ``offset`` on,
    and only their estimates are worked out: one takes as long as it has replications."""
    series: dict[tuple[_Cell, _Cell], tuple[_Cell, dict[int, float]]] = {}
    for row in rows:
        _, values = series.setdefault((row["scenario"], row["metric"]), (row["unit"], {}))
        replication, value = row["replication"], row["value"]
        assert isinstance(replication, int)
        values[replication] = math.nan if value is None else float(value)
    places = (
        (key, unit, ordered, count)
        for key, (unit, values) in series.items()
        for ordered in ([values[replication] for replication in sorted(values)],)
        for count in _counts(len(ordered), points)
    )
    page = islice(places, offset, None if limit is None else offset + limit)
    for (scenario, metric), unit, ordered, count in page:
        found = estimate(ordered[:count], confidence)
        yield {
            "scenario": scenario,
            "metric": metric,
            "replications": count,
            "n": found.n,
            "mean": found.mean,
            "half_width": found.half_width,
            "unit": unit,
        }


def _counts(last: int, points: int | None) -> list[int]:
    """The numbers of replications from 2 to ``last``, or ``points`` of them."""
    counts = range(2, last + 1)
    if points is None or len(counts) <= points:
        return list(counts)
    if points == 1:
        return [last]
    return [counts[i * (len(counts) - 1) // (points - 1)] for i in range(points)]
