"""What the stepped engines share (spec 5 "Statistic definitions"; #440, #441): the two
result tables and the statistics of a recorded series.

A stepped run records each measure at every ``record_interval`` from 0 to ``length``. A
metric is ``<component id>.<measure>.<statistic>``, each statistic over the samples from
``warmup`` (0 when absent) to the end, the end included:

- ``final``: the value at ``length``;
- ``max`` and ``min``: the largest and smallest recorded value;
- ``time_of_max``: the first recorded time at which ``max`` is reached, in seconds from
  the run's start;
- ``mean``: the time average by the trapezoid rule over the recorded samples.

The tables follow spec 1's layout for ``process`` runs, so the manager's statistics across
replications and its summary apply unchanged.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pyarrow as pa

from ithax.model.catalogue import STEPPED_STATISTICS

__all__ = [
    "REPLICATIONS_SCHEMA",
    "TIMESERIES_SCHEMA",
    "Series",
    "replications_table",
    "statistics",
    "timeseries_table",
]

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
    the values at them, in ``unit``."""

    scenario: str
    replication: int
    measure: str
    unit: str
    times_s: Sequence[float]
    values: Sequence[float]


def statistics(
    times_s: Sequence[float], values: Sequence[float], warmup_s: float
) -> dict[str, float]:
    """``final``, ``max``, ``min``, ``time_of_max`` and ``mean`` of the samples at or after
    ``warmup_s``, as spec 5 defines them. The mean of a single sample is that sample."""
    times = np.asarray(times_s, dtype=np.float64)
    series = np.asarray(values, dtype=np.float64)
    kept = times >= warmup_s
    times, series = times[kept], series[kept]
    top = int(np.argmax(series))  # the first index of the largest value
    span = float(times[-1] - times[0])
    mean = float(np.trapezoid(series, times)) / span if span > 0 else float(series[0])
    return {
        "final": float(series[-1]),
        "max": float(series[top]),
        "min": float(np.min(series)),
        "time_of_max": float(times[top]),
        "mean": mean,
    }


def _statistic_unit(statistic: str, unit: str) -> str:
    return "s" if statistic == "time_of_max" else unit


def replications_table(series: Iterable[Series], warmup_s: Mapping[str, float]) -> pa.Table:
    """One row per series and statistic, in the series' order and spec 5's statistic order;
    ``warmup_s`` is each scenario's warm-up in seconds."""
    rows: dict[str, list[object]] = {name: [] for name in REPLICATIONS_SCHEMA.names}
    for item in series:
        found = statistics(item.times_s, item.values, warmup_s[item.scenario])
        for statistic in STEPPED_STATISTICS:
            rows["scenario"].append(item.scenario)
            rows["replication"].append(item.replication)
            rows["metric"].append(f"{item.measure}.{statistic}")
            rows["value"].append(found[statistic])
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
