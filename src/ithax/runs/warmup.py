"""The warm-up check and its W210 warning (spec 2 "Statistic definitions", warm-up check;
decided by ``docs/research/spec-2-output-analysis.md``, AKS-129).

For each scenario and each metric of the ``timeseries`` table, each replication's observed
samples are those with ``time_s`` at or after the warm-up, in time order: J of them, the
same in every replication. With h = ⌊J/2⌋, the first half is the first h samples and the
second half the last h. Per replication r: d_r = mean(second half) - mean(first half) and
m_r = mean of all J. Across the n replications: d̄ and m̄ are the means of the d_r and the
m_r, and the half-width is t(0.995, n - 1) x s / √n, s being the sample standard deviation
of the d_r (n - 1 denominator), with t from ``scipy.stats.t.ppf``: a paired t interval at
99%, whatever the experiment's ``confidence``. The metric has changed when |d̄| > half-width
and |d̄| > 0.05 x |m̄|; a metric with m̄ = 0 is not reported as changed (AKS-102). A metric
with J < 2, or with fewer than 2 replications, is not checked.

Where the load comes and goes, by a schedule, opening hours or an arrival rate, the two halves
are the first and the last floor(k/2) of the k whole periods observed, each a window over whole
periods: halves that cut a day apart differ by the clock and not because the run is still
settling (#1142). A run with fewer than two whole periods is then not checked. Each
sample of the first half is compared with the second half's just before and just after it in the
period, and only what lies beyond both, on the average of the replications, is a change: a step
close to a day samples the nights in one half and the days in the other (#1141).

These are closed-form calculators (guide rule 7): sample means, a sample standard
deviation and a t quantile.
"""

from __future__ import annotations

import math
import statistics
from bisect import bisect_left
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np
import numpy.typing as npt

from ithax.engines.adapter import Table
from ithax.model.issues import Issue, pointer
from ithax.runs.statistics import t_quantile

FloatArray = npt.NDArray[np.float64]

__all__ = ["WARMUP_LEVEL", "WARMUP_THRESHOLD", "Drift", "warmup_check", "warmup_warning"]

#: The level of the paired interval: t(0.995, n - 1).
WARMUP_LEVEL = 0.99
#: The change, as a fraction of the mean, below which a metric has not changed.
WARMUP_THRESHOLD = 0.05

_MESSAGE = "Results were still changing after warm-up: "
_ITEM = (
    "{metric} in scenario {scenario} changed by {percent}% of its mean between the first and "
    "second halves of the observed period"
)
_HINT = (
    "If work starts out empty and settles, lengthen 'warmup' and run again. If a queue keeps "
    "growing, a longer warm-up does not help: add capacity or reduce the arrivals."
)


@dataclass(frozen=True)
class Drift:
    """The warm-up check of one metric in one scenario.

    ``replications`` is n, ``samples`` is J, ``change`` is d̄, ``half_width`` the 99%
    half-width of d̄, ``mean`` is m̄, and ``changed`` the verdict.
    """

    scenario: str
    metric: str
    replications: int
    samples: int
    change: float
    half_width: float
    mean: float
    changed: bool

    @property
    def percent(self) -> int | None:
        """100 x |d̄| / |m̄| to the nearest whole number, a half rounding up; ``None`` when
        m̄ is 0."""
        if self.mean == 0:
            return None
        return math.floor(100 * abs(self.change) / abs(self.mean) + 0.5)


@dataclass(frozen=True)
class _Span:
    """What was observed of a scenario, from ``start`` to ``end`` in seconds, and the ``period``
    after which its load begins again, 0 for one that is always the same."""

    start: float
    end: float
    period: float

    @property
    def half(self) -> float:
        """Half of the whole periods observed, in seconds."""
        whole = math.floor((self.end - self.start) / self.period * (1 + 1e-9))
        return whole // 2 * self.period


@dataclass(frozen=True)
class _Observed:
    """One replication's observed samples of one metric: how many there are, the mean of all
    and the second half's mean less the first's (0 for fewer than 2)."""

    samples: int
    mean: float
    change: float


#: How far apart in the period, as a share of it, two samples may be for one between to be
#: compared with them: 48 minutes of a day, so that no longer break or opening lies unseen
#: between them. Nearer, and more lengths of run would have too few samples to compare.
_NEAR = 1 / 30


@dataclass
class _Kept:
    """What is kept of one metric: each replication's observed samples, and the sum over them of
    the samples ``_beside`` each other."""

    replications: dict[int, _Observed] = field(default_factory=dict)
    beside: FloatArray | None = None

    def add(self, number: int, observed: _Observed, beside: FloatArray | None) -> None:
        self.replications[number] = observed
        if self.beside is None or beside is None:
            self.beside = beside
        elif self.beside.shape == beside.shape:  # else ``_drift`` says what is wrong
            self.beside = self.beside + beside


def _beside(
    times: tuple[Sequence[float], Sequence[float]],
    values: tuple[Sequence[float], Sequence[float]],
    period: float,
) -> FloatArray:
    """The first half's samples, each with the second half's just before and just after it in the
    period, in three rows; both are the one of the same moment where there is one. A sample whose
    two are far apart is left out: what lies between them was not sampled."""
    first, last = (np.round(np.asarray(each) / period % 1, 6) % 1 for each in times)
    moments, which = np.unique(last, return_inverse=True)
    means = np.bincount(which, weights=np.asarray(values[1])) / np.bincount(which)
    after = np.searchsorted(moments, first) % len(moments)
    before = (np.searchsorted(moments, first, side="right") - 1) % len(moments)
    apart = (moments[after] - moments[before]) % 1
    # Two that are one sample are the same moment of the day, or a whole period apart.
    apart[(after == before) & (moments[before] != first)] = 1
    near = apart <= _NEAR
    return np.stack([np.asarray(values[0]), means[before], means[after]])[:, near]


def _by_the_clock(beside: FloatArray) -> float:
    """How much of the change between the halves of ``beside`` may only be that they were sampled
    at unlike moments of the period, as with a step close to a day: a sample between two others
    in value has not changed (#1141)."""
    first, before, after = beside
    nearest = np.clip(first, np.minimum(before, after), np.maximum(before, after))
    return float(np.mean((before + after) / 2 - nearest))


def _observed(
    times: Sequence[float], values: Sequence[float], span: _Span
) -> tuple[_Observed, FloatArray | None]:
    """The samples of one replication, and those that ``_by_the_clock`` reads where the load
    comes and goes."""
    samples = len(values)
    half = samples // 2
    first, last = values[:half], values[samples - half :]
    beside = None
    if span.period > 0:
        middle = bisect_left(times, span.start + span.half)
        after, end = bisect_left(times, span.end - span.half), bisect_left(times, span.end)
        first, last = values[:middle], values[after:end]
        if first and last:
            beside = _beside((times[:middle], times[after:end]), (first, last), span.period)
    if not first or not last:
        return _Observed(samples, statistics.fmean(values) if values else 0.0, 0.0), None
    change = statistics.fmean(last) - statistics.fmean(first)
    if beside is not None and beside.size == 0:
        return _Observed(samples, statistics.fmean(values), 0.0), None
    if beside is not None:
        change = float(np.mean((beside[1] + beside[2]) / 2 - beside[0]))
    return _Observed(samples, statistics.fmean(values), change), beside


def _drift(scenario: str, metric: str, kept: _Kept) -> Drift | None:
    """The check of one metric from each replication's observed samples, or ``None`` when
    it is not checked."""
    found = [kept.replications[number] for number in sorted(kept.replications)]
    samples = found[0].samples
    if any(item.samples != samples for item in found):
        raise ValueError(
            f"{metric} in scenario {scenario}: replications do not have the same number of "
            "observed samples"
        )
    n = len(found)
    if samples < 2 or n < 2:
        return None
    changes = [item.change for item in found]
    change = statistics.fmean(changes)
    if kept.beside is not None:  # of the replications' averages, where chance hides least
        change -= _by_the_clock(kept.beside / n)
    mean = statistics.fmean(item.mean for item in found)
    half_width = t_quantile(WARMUP_LEVEL, n) * statistics.stdev(changes) / math.sqrt(n)
    changed = mean != 0 and abs(change) > half_width and abs(change) > WARMUP_THRESHOLD * abs(mean)
    return Drift(scenario, metric, n, samples, change, half_width, mean, changed)


#: scenario -> metric -> what is kept of it, in the order of the rows.
_Found = dict[str, dict[str, _Kept]]


def _read_part(part: Table, spans: Mapping[str, _Span], found: _Found) -> None:
    """Adds the replications of ``part`` to ``found``."""
    scenario, metric = (
        part.column(name).combine_chunks().dictionary_encode() for name in ("scenario", "metric")
    )
    scenarios, metrics = scenario.dictionary.to_pylist(), metric.dictionary.to_pylist()
    of_scenario, of_metric = scenario.indices.to_numpy(), metric.indices.to_numpy()
    replication, times, values = (
        part.column(name).to_numpy() for name in ("replication", "time_s", "value")
    )
    # Equal keys together, those in time order; each key's rows then lie between two marks.
    order = np.lexsort((times, replication, of_metric, of_scenario))
    keys = np.stack([of_scenario[order], of_metric[order], replication[order]])
    marks = np.flatnonzero(np.any(keys[:, 1:] != keys[:, :-1], axis=0)) + 1
    starts = [0, *marks.tolist()]
    times, values = times[order], values[order]
    for start, end in zip(starts, [*starts[1:], len(order)], strict=True):
        scenario_id = scenarios[keys[0, start]]
        if scenario_id not in spans:
            continue
        span = spans[scenario_id]
        first = start + int(np.searchsorted(times[start:end], span.start))
        by_metric = found.setdefault(scenario_id, {})
        kept = by_metric.setdefault(metrics[keys[1, start]], _Kept())
        observed = _observed(times[first:end].tolist(), values[first:end].tolist(), span)
        kept.add(int(keys[2, start]), *observed)


def warmup_check(
    timeseries: Iterable[Table],
    warmup: float,
    scenario_ids: Sequence[str],
    *,
    length: float = math.inf,
    periods: Mapping[str, float] = MappingProxyType({}),
) -> list[Drift]:
    """The check of every metric of ``timeseries`` that is checked, in ``scenario_ids``
    order and then the table's row order. ``warmup`` is in seconds, as is ``length``, the run's.
    ``periods`` says of each scenario whose load comes and goes after how long it begins again.
    The table comes in parts, each holding whole replications
    (``ithax.engines.run_tables.table_parts``), so that no more than one of them is held (#813).

    Replications whose observed sample counts differ raise ``ValueError``: spec 1 has an
    adapter sample every replication at the same times.
    """
    found: _Found = {}
    spans = {each: _Span(warmup, length, periods.get(each, 0.0)) for each in scenario_ids}
    for part in timeseries:
        if part.num_rows > 0:
            _read_part(part, spans, found)
    drifts: list[Drift] = []
    for scenario in scenario_ids:
        for metric, kept in found.get(scenario, {}).items():
            drift = _drift(scenario, metric, kept)
            if drift is not None:
                drifts.append(drift)
    return drifts


def warmup_warning(drifts: Sequence[Drift], experiment_index: int) -> Issue | None:
    """The one W210 issue for the run when any metric changed, listing each changed metric
    in the order of ``drifts``; ``None`` when none changed. ``experiment_index`` is the
    experiment's position in the model file's ``experiments`` array."""
    changed = [drift for drift in drifts if drift.changed]
    if not changed:
        return None
    items = [
        _ITEM.format(metric=drift.metric, scenario=drift.scenario, percent=drift.percent)
        for drift in changed
    ]
    return Issue(
        code="W210",
        component=None,
        path=pointer("experiments", experiment_index, "warmup"),
        message=_MESSAGE + "; ".join(items) + ".",
        hint=_HINT,
    )
