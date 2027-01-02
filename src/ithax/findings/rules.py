"""The finding rules of spec 4 "Finding rules" (AKS-117).

``find(summary, model, thresholds)`` reads a finished run, its ``summary.json`` (spec 1
"Run folder and results") and the model that ran (the run folder's ``model.json``, loaded),
and returns the findings: short statements in plain language, made by fixed rules, so the
same input always gives the same findings, offline, with no model, network, solver or
random number involved. Nothing is recomputed from the replications: every number is the
summary's, and ``unstable`` comes from the check that makes W201 (spec 4: "one computation,
not two").

The rules, in spec 4's order (``RULES``):

- ``bottleneck``: in each scenario, the server that works most of the time (ties: the
  longest mean wait, then the first in the model), when that share is at least
  ``bottleneck_utilization``: its utilization without the time it is blocked (#820).
  Utilization is relative to available capacity (spec 2
  "Statistic definitions"); for a server whose capacity a ``schedule`` (on it or its pool)
  or a ``failure`` changes, the text says "of the time it was available".
- ``unstable``: in each scenario, each server or pool that the check behind W201 finds
  overloaded with the values the scenario ran with (#804), when the run agrees (#1022): more
  items than it holds in service waited at it, its sources had not ended, and as many were left
  unfinished in its part of the model. A W201 of the file
  as written, or of a scenario that did not run, gives none.
- ``lost_items``: in each scenario, the share of the items that arrived and were turned away
  or gave up waiting, when it is at least ``LOST_SHARE`` (#1022).
- ``below_zero``: in each scenario, each stock of a system dynamics model that fell below zero
  without being marked as allowed to (``can_be_negative``), with the time (#818).
- ``idle_capacity``: in each scenario, each server below ``idle_utilization`` that no
  ``schedule`` changes (on the server or on its pool).
- ``pool_use``: in each scenario, each resource pool whose utilization is at least
  ``bottleneck_utilization`` (busy: the servers that name it wait for its units), or below
  ``idle_utilization`` when no ``schedule`` changes it (idle); M19, #257.
- ``not_enough_runs``: in each scenario, one finding listing every key metric whose
  half-width is above ``relative_half_width`` of its mean, a time's mean being at least
  ``min_time_s`` and a rate's at least ``min_rate_per_s``; and for each pair of scenarios,
  one finding listing every key metric whose paired difference is not separated and has a
  half-width above that share of the smaller of the two means (both means passing the same
  floor).
- ``sketch_preview``: a run at ``sketch`` fidelity, always: it ran fewer replications than
  asked, so its numbers are a preview (#253; judge decision on #364).
- ``answer``: in each scenario, the model's key measure and its value (#595): the template's
  ``key_measure`` in its words, else the first objective's metric, else a process model's average
  time in the system at the sink most items leave through, else the first metric that has a value.
  A search's ``optimization_result`` is its answer, and a plan's too unless a template has words
  for its goal, so neither has another.
- ``busiest``: in each scenario where no server or pool is said to be the bottleneck, busy or
  unable to keep up, the busiest of them, from ``idle_utilization`` on (#595).
- ``optimization_result``: a search run's ``search`` block (spec 2 "Simulation-based
  optimization"), a mathematical optimization's solution or a routing model's plan. A search's
  says that its best setting is no answer when ``unstable`` fires with it, and
  names the end of a range that the best is at (#1134).
- ``no_answer``: a run whose numbers depend on the length of its step (W212), and then nothing
  else: every other rule would state those numbers (#1135).

- ``unfinished``: in each scenario, the items still inside at the end are more than the servers
  had in service on average and the batches hold, and at least 5% of those inside after the
  warm-up or created then (#819). It says that their number was still growing, a warning, when
  it grew by more than both, by the lower end of its interval, and was above its average at the
  end by at least a quarter of the growth (half of it where it grows evenly): averages then
  depend on the run's length. With a ``schedule`` or an ``arrival_rate`` it says so only where
  the number grew by more than arrive in one period, or beside an ``unstable``.

Findings come in a fixed order: ``sketch_preview``, then ``optimization_result``, then
``answer`` for each scenario (before a plan's ``optimization_result``), then ``unstable``,
``lost_items``, ``below_zero`` and ``unfinished`` for each scenario, then for each scenario in
the summary's order ``bottleneck``, ``idle_capacity`` (servers in model order), ``pool_use``
(pools in model order), ``busiest`` and ``not_enough_runs``, then the scenario pairs in the
summary's ``differences`` order.

The readings of spec 4 these rules make are proposed defaults, owner to confirm
(``docs/DECISIONS.md``, AKS-117; research note ``docs/research/spec-4-findings-wording.md``).
"""

from __future__ import annotations

import math
import sys
from collections import deque
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from fractions import Fraction
from itertools import zip_longest
from typing import Any, Literal

from ithax.findings.display import (
    figures,
    metric_phrase,
    percent,
    plan_number,
    quantity,
    rate_unit,
    scaled,
    value_text,
)
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.domain import solved_once
from ithax.model.hours import load_periods, ran_value, schedules
from ithax.model.model import (
    Component,
    IndexedProgram,
    JsonValue,
    LinearProgram,
    Model,
    ParameterType,
    ParameterValue,
    TableRef,
)
from ithax.model.pools import pool_units
from ithax.model.units import Quantity
from ithax.model.validation import load_issues, meaning_pass, ran_case, unsure_servers
from ithax.model.zero import goal_noise, noise_among
from ithax.strict_json import is_finite_real, is_number

__all__ = [
    "DEFAULT_THRESHOLDS",
    "RULES",
    "Finding",
    "KeyMeasure",
    "Rule",
    "Severity",
    "Thresholds",
    "find",
    "key_metrics",
    "n_required",
]

Rule = Literal[
    "bottleneck",
    "unstable",
    "lost_items",
    "below_zero",
    "unfinished",
    "idle_capacity",
    "pool_use",
    "not_enough_runs",
    "optimization_result",
    "sketch_preview",
    "answer",
    "busiest",
    "no_answer",
]
Severity = Literal["info", "warning"]

#: Spec 4's rules, in its order.
RULES: tuple[Rule, ...] = (
    "bottleneck",
    "unstable",
    "lost_items",
    "below_zero",
    "unfinished",
    "idle_capacity",
    "pool_use",
    "not_enough_runs",
    "optimization_result",
    "sketch_preview",
    "answer",
    "busiest",
    "no_answer",
)

Metrics = Mapping[str, Mapping[str, Any]]

#: ``unfinished``: the least share of the items there were that is still inside at the end, and
#: that their number grew by where it is said to be growing.
_MANY = 0.05

#: The states that a bottleneck's evidence tells.
_STATES = ("working", "blocked", "down", "off_shift")


@dataclass(frozen=True)
class Thresholds:
    """The thresholds of the rules, spec 4's proposed defaults unless given.

    ``bottleneck_utilization`` and ``idle_utilization`` are fractions from 0 to 1;
    ``relative_half_width`` is the share of the mean above which a half-width is too wide,
    above 0 and at most 1; ``min_time_s`` (seconds) and ``min_rate_per_s`` (per second) are
    the smallest means ``not_enough_runs`` judges, at least 0. A value outside these ranges
    raises ``ValueError``: the settings that make the thresholds adjustable check them first
    and report a problem as an issue (AKS-135).
    """

    bottleneck_utilization: float = 0.85
    idle_utilization: float = 0.30
    relative_half_width: float = 0.10
    min_time_s: float = 60.0
    min_rate_per_s: float = 1 / 3600  # unit factor: a constant, one per hour

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if not is_number(value):
                raise ValueError(f"threshold {item.name} must be a number, not {value!r}")
            if not is_finite_real(value) or value < 0:
                raise ValueError(f"threshold {item.name} must be a finite number at least 0")
        for name in ("bottleneck_utilization", "idle_utilization", "relative_half_width"):
            if getattr(self, name) > 1:
                raise ValueError(f"threshold {name} must be at most 1")
        if self.relative_half_width == 0:
            raise ValueError("threshold relative_half_width must be above 0")


#: Spec 4's defaults: 0.85, 0.30, 10%, 60 s and 1 per hour.
DEFAULT_THRESHOLDS = Thresholds()


@dataclass(frozen=True)
class Finding:
    """One finding, as spec 4 shows it: ``{rule, severity, component, scenario, text,
    evidence}``. ``component`` and ``scenario`` are ``None`` when the finding is not about
    one component or one scenario. ``evidence`` holds the summary's values it rests on, in
    SI units; ``text`` uses display units."""

    rule: Rule
    severity: Severity
    component: str | None
    scenario: str | None
    text: str
    evidence: Mapping[str, JsonValue] = field(default_factory=dict)

    def as_dict(self) -> dict[str, JsonValue]:
        """The finding as the JSON object of spec 4, keys in spec order."""
        return {
            "rule": self.rule,
            "severity": self.severity,
            "component": self.component,
            "scenario": self.scenario,
            "text": self.text,
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class KeyMeasure:
    """What a template's model is about (spec 4 "Template package", ``key_measure``): a metric,
    and the sentence that says its value, with ``BLANK`` where the value goes."""

    metric: str
    words: str


#: Where a key measure's sentence takes the value.
BLANK = "\N{HORIZONTAL ELLIPSIS}"


def _decimal(value: float) -> Fraction:
    """A number as the decimal ``summary.json`` writes it (the shortest text that reads
    back as the same float), exactly."""
    return Fraction(repr(float(value)))


def n_required(n: int, half_width: float, mean: float, share: float = 0.1) -> int:
    """Spec 4: n x (half_width / (share x mean))^2, rounded up to the next multiple of 10;
    the replications that would give an interval of ``share`` of the mean (Kelton et al.'s
    n = n0 h0^2 / h^2, research note). Computed exactly, each number read as the decimal it
    is written as (``summary.json`` writes 0.2 and the threshold 0.1, not their binary
    approximations), so a result on a multiple of 10 stays there."""
    ratio = _decimal(half_width) / (_decimal(share) * abs(_decimal(mean)))
    return math.ceil(n * ratio**2 / 10) * 10


# --- reading the model ---------------------------------------------------------------------


def _servers(model: Model) -> list[str]:
    return [component.id for component in model.components if component.type == "server"]


def _targets(model: Model, kind: str) -> set[str]:
    return {
        target
        for component in model.components
        if component.type == kind and isinstance(target := component.settings.get("target"), str)
    }


def _hours_set(model: Model) -> set[str]:
    """What a ``schedule`` or an ``opening_hours`` opens and closes."""
    return {str(schedule.settings.get("target")) for schedule in schedules(model.components)}


def _scheduled(model: Model) -> set[str]:
    """Servers a ``schedule`` changes: on the server, or on the pool the server names."""
    targets = _hours_set(model)
    return {
        component.id
        for component in model.components
        if component.type == "server"
        and (component.id in targets or not targets.isdisjoint(pool_units(component.settings)))
    }


def _without_a_queue(model: Model) -> set[str]:
    """Servers with ``queue_capacity`` 0: their items wait in the block before them, so their
    own wait says nothing (spec 4 "Finding rules", AKS-125)."""
    return {
        component.id
        for component in model.components
        if component.type == "server" and component.settings.get("queue_capacity") == 0
    }


def _available_time(model: Model) -> set[str]:
    """Servers whose available capacity varies: scheduled, or the target of a ``failure``."""
    return _scheduled(model) | (_targets(model, "failure") & set(_servers(model)))


def _of_the_time(component: str, varying: set[str]) -> str:
    return "of the time it was available" if component in varying else "of the time"


# --- reading the summary -------------------------------------------------------------------


#: From this share of its available time a station counts as always busy, as one whose queue
#: keeps growing is. It is asked only where what reaches a station is not known (``_guessed``).
ALWAYS_BUSY = 0.95
#: The share of the items lost from which a run says so (#1022).
LOST_SHARE = 0.05
#: The measures of items that leave without being served.
LOSSES = ("discarded", "reneged")


def _mean(metrics: Metrics, metric: str) -> float | None:
    entry = metrics.get(metric)
    if entry is None:
        return None
    mean = entry["mean"]
    return None if mean is None else float(mean)


def _working(metrics: Metrics, server: str) -> float | None:
    """The share of its available time that a server works: its ``utilization`` without the
    time its units hold a finished item that the next block refuses (#820). A run from before
    this was measured has only its ``utilization``."""
    measured = f"{server}.utilization.working"
    return _mean(metrics, measured if measured in metrics else f"{server}.utilization")


def _busiest(metrics: Metrics, model: Model) -> tuple[str, float] | None:
    """The server that works most of its available time (``_working``; ties: the longest mean
    wait, an undefined wait counting as the shortest, then the first in the model), with that
    share."""
    best: tuple[str, float, float] | None = None
    for server in _servers(model):
        utilization = _working(metrics, server)
        if utilization is None:
            continue
        wait = _mean(metrics, f"{server}.wait.mean")
        rank = -math.inf if wait is None else wait
        if best is None or (utilization, rank) > (best[1], best[2]):
            best = (server, utilization, rank)
    return None if best is None else (best[0], best[1])


def key_metrics(metrics: Metrics, model: Model) -> list[str]:
    """Spec 4's key metrics of one scenario, each once, in this order: every metric named in
    an objective, then in a constraint, then each sink's ``throughput`` and
    ``cycle_time.mean`` (sinks in model order), then the ``wait.mean`` of the server that
    works most (``_busiest``); only those the summary has."""
    names = [objective.metric for objective in model.objectives]
    names += [constraint.metric for constraint in model.constraints]
    for component in model.components:
        if component.type == "sink":
            names += [f"{component.id}.throughput", f"{component.id}.cycle_time.mean"]
    busiest = _busiest(metrics, model)
    if busiest is not None:
        names.append(f"{busiest[0]}.wait.mean")
    return [name for name in dict.fromkeys(names) if name in metrics]


def _big_enough(mean: float, unit: str, thresholds: Thresholds) -> bool:
    """A mean ``not_enough_runs`` judges: a time at least ``min_time_s``, a rate at least
    ``min_rate_per_s``, anything else not zero."""
    if unit == "s":
        return abs(mean) >= thresholds.min_time_s
    if unit == "1/s":
        return abs(mean) >= thresholds.min_rate_per_s
    return mean != 0


def _listed(names: Sequence[str]) -> str:
    """``a``, ``a and b``, ``a, b and c``; callers never pass an empty list."""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _share_text(share: float) -> str:
    return f"{scaled(share, 100, 6)}%"


# --- the rules -----------------------------------------------------------------------------


#: The least that an average may read in its unit; below it the unit is a smaller one.
_READABLE = 0.01


@dataclass(frozen=True)
class _Units:
    """How a run's averages are written (#593): those of one metric all in one unit, the largest
    that any of them reaches and in which none reads below 0.01 (``likesOf`` of the interface)."""

    likes: Mapping[str, float]
    rate: str

    @classmethod
    def of(cls, summary: Mapping[str, Any]) -> _Units:
        """From the averages of the scenarios, and of a search's settings in its objectives."""
        ends: dict[str, tuple[float, float]] = {}
        for metric, entry in _averages(summary):
            if entry["mean"]:  # neither undefined nor 0
                family, is_spread = _family(metric)
                size = abs(entry["mean"])
                least, most = ends.get(family, (size, 0.0))
                ends[family] = (min(least, size), most if is_spread else max(most, size))
        likes = {
            family: min(most or least, least / _READABLE) for family, (least, most) in ends.items()
        }
        return cls(likes, rate_unit(summary))

    def text(self, metric: str, value: float | None, unit: str) -> str:
        if value is None:
            return "not defined"
        return value_text(
            metric, value, unit, like=self.likes.get(_family(metric)[0]), rate=self.rate
        )


def _family(metric: str) -> tuple[str, bool]:
    """What has one unit: a wait's or a time in the system's average with its percentiles and
    longest, else the metric alone; and whether ``metric`` is not the average (``familyOf``)."""
    family, _, statistic = metric.rpartition(".")
    spreads = family.endswith((".wait", ".cycle_time", ".time"))
    if spreads and statistic in ("p50", "p90", "p95", "max"):
        return f"{family}.mean", True
    return metric, False


def _averages(summary: Mapping[str, Any]) -> Iterator[tuple[str, Mapping[str, Any]]]:
    for results in summary.get("scenarios", {}).values():
        yield from results["metrics"].items()
    for search in [summary.get("search"), *summary.get("searches", {}).values()]:
        if search:
            goals = [search["objective"], *search.get("objectives", ())]
            names = dict.fromkeys(goal["metric"] for goal in goals)
            for candidate in search["candidates"]:
                metrics = candidate.get("metrics", {})
                yield from ((name, metrics[name]) for name in names if name in metrics)


def _bottleneck(
    scenario: str,
    metrics: Metrics,
    model: Model,
    thresholds: Thresholds,
    units: _Units,
) -> list[Finding]:
    busiest = _busiest(metrics, model)
    if busiest is None or busiest[1] < thresholds.bottleneck_utilization:
        return []
    server, working = busiest
    wait = _mean(metrics, f"{server}.wait.mean")
    busy = f"{percent(working)} {_of_the_time(server, _available_time(model))}"
    text = f"{server} is the bottleneck: busy {busy}"
    if wait is None or server in _without_a_queue(model):
        text += "."
    else:
        text += f", with an average wait of {units.text(f'{server}.wait.mean', wait, 's')}."
    evidence: dict[str, JsonValue] = {
        f"{server}.utilization": _mean(metrics, f"{server}.utilization"),
        f"{server}.wait.mean": wait,
    }
    if _mean(metrics, f"{server}.state.blocked"):
        evidence[f"{server}.utilization.working"] = working
        evidence |= {
            f"{server}.state.{name}": _mean(metrics, f"{server}.state.{name}") for name in _STATES
        }
    return [Finding("bottleneck", "info", server, scenario, text, evidence)]


def _values_ran(results: Mapping[str, Any], model: Model) -> dict[str, ParameterValue]:
    """The parameters a scenario's results say it set, read back from their SI numbers."""
    values: dict[str, ParameterValue] = {}
    for name, value in results.get("set", {}).items():
        parameter = model.parameters.get(name)
        if parameter is None or not is_number(value):
            continue
        written = parameter.value
        values[name] = (
            Quantity(value, written.dimension) if isinstance(written, Quantity) else value
        )
    return values


#: Blocks after which one item is no longer one item, so arrivals and exits cannot be compared.
_REPACKED = frozenset({"batch", "unbatch", "assemble"})


def _part_of(component: str | None, model: Model) -> list[Component]:
    """The blocks joined to a server, or to the servers of a pool, in model order: what happens
    in another part of the model says nothing about them."""
    joined: dict[str, set[str]] = {item.id: set() for item in model.components}
    for link in model.connections:
        ends = link.origin.component, link.destination.component
        joined[ends[0]].add(ends[1])
        joined[ends[1]].add(ends[0])
    left = [
        item.id for item in model.components if component in (item.id, *pool_units(item.settings))
    ]
    found: set[str] = set()
    while left:  # bound: each block is added once
        block = left.pop()
        if block not in found:
            found.add(block)
            left += joined[block]
    return [item for item in model.components if item.id in found]


def _arrived_and_finished(
    metrics: Metrics, blocks: Sequence[Component]
) -> tuple[float, float] | None:
    """How many items each repeat run created and finished in ``blocks``, on average; ``None``
    when they cannot be compared."""
    if any(item.type in _REPACKED for item in blocks):
        return None
    totals = []
    for type_name, measure in (("source", "created"), ("sink", "count")):
        counts = [
            _mean(metrics, f"{item.id}.{measure}") for item in blocks if item.type == type_name
        ]
        known = [count for count in counts if count is not None]
        if not known or len(known) < len(counts):
            return None
        totals.append(math.fsum(known))
    return totals[0], totals[1]


def _lost(metrics: Metrics, blocks: Sequence[Component]) -> list[tuple[str, str, float]]:
    """Each block that lost items: its id, the measure and how many a second."""
    found = []
    for item in blocks:
        for measure in LOSSES:
            if measure not in PROCESS_TYPES[item.type].metrics:
                continue
            rate = _mean(metrics, f"{item.id}.{measure}")
            if rate:
                found.append((item.id, measure, rate))
    return found


def _units(component: str | None, model: Model, values: Mapping[str, ParameterValue]) -> float:
    """The units of a server or a pool with the values that ran: what it can hold in service."""
    capacity: object = next(
        (item.settings.get("capacity") for item in model.components if item.id == component), 1
    )
    return ran_value(capacity, model, values, 1.0)


def _period(summary: Mapping[str, Any]) -> float | None:
    """The seconds a run was observed, after its warm-up."""
    length, warmup = summary.get("length"), summary.get("warmup", 0)
    if not is_number(length) or not is_number(warmup) or length <= warmup:
        return None
    return float(length - warmup)


def _unfinished(
    metrics: Metrics, blocks: Sequence[Component], period: float | None
) -> float | None:
    """How many of the items ``blocks`` created in the observed time were neither finished nor
    lost at its end, less those that were there at its start; ``None`` when it cannot be told."""
    counts = _arrived_and_finished(metrics, blocks)
    lost = math.fsum(rate for *_, rate in _lost(metrics, blocks))
    if counts is None or (lost and period is None):
        return None
    return counts[0] - counts[1] - lost * (period or 0.0)


def _lost_items(
    scenario: str, results: Mapping[str, Any], period: float | None, model: Model
) -> list[Finding]:
    if model.domain != "process" or period is None:
        return []
    metrics: Metrics = results["metrics"]
    counts = _arrived_and_finished(metrics, model.components)
    lost = _lost(metrics, model.components)
    if counts is None or not lost:
        return []
    gone = math.fsum(rate for *_, rate in lost) * period
    # After a warm-up more can leave than arrive: what was lost is a share of all that left.
    share = gone / max(counts[0], counts[1] + gone)
    if share < LOST_SHARE:
        return []
    turned = [block for block, measure, _ in lost if measure == "discarded"]
    left = [block for block, measure, _ in lost if measure == "reneged"]
    how = [f"turned away at {_listed(turned)}"] if turned else []
    how += [f"gave up waiting at {_listed(left)}"] if left else []
    text = (
        f"{percent(share)} of the items were lost: {' or '.join(how)}. An average wait "
        "counts only the items that were served."
    )
    evidence: dict[str, JsonValue] = {
        f"{block}.{measure}": _mean(metrics, f"{block}.{measure}") for block, measure, _ in lost
    }
    evidence["share"] = share
    block = lost[0][0] if len(lost) == 1 else None
    return [Finding("lost_items", "warning", block, scenario, text, evidence)]


def _guessed(component: str | None, model: Model, unsure: set[str]) -> bool:
    """Whether what reaches a server, or a server of a pool, is not known, since one of
    ``unsure`` stands before it."""
    before: dict[str, set[str]] = {item.id: set() for item in model.components}
    for link in model.connections:
        before[link.destination.component].add(link.origin.component)
    left = [
        item.id for item in model.components if component in (item.id, *pool_units(item.settings))
    ]
    found: set[str] = set()
    while left:  # bound: each block is added once
        new = before[left.pop()] - found
        found |= new
        left += new
    return not found.isdisjoint(unsure)


def _kept_up(
    component: str | None,
    metrics: Metrics,
    period: float | None,
    model: Model,
    values: Mapping[str, ParameterValue],
    unsure: set[str],
) -> bool:
    """Whether the run shows that a server or pool kept up, whatever its load says (#1022). No
    more ever waited at it than it holds in service, as behind a slower station; or no more was
    left unfinished in its part of the model, as when a job ends after its shift."""
    blocks, units = _part_of(component, model), _units(component, model, values)
    utilization = _mean(metrics, f"{component}.utilization")
    if utilization is not None and utilization < ALWAYS_BUSY and _guessed(component, model, unsure):
        return True
    waited = _mean(metrics, f"{component}.queue_length.max")
    unfinished = _unfinished(metrics, blocks, period)
    return any(count is not None and count <= units for count in (waited, unfinished))


def _unstable(
    scenario: str, results: Mapping[str, Any], summary: Mapping[str, Any], model: Model
) -> list[Finding]:
    """Each server or pool that W201's check finds overloaded with the values this scenario
    ran with (#804) for ``length`` seconds, whatever the values as written, another scenario
    or a longer experiment of the file would give, when the run agrees (``_kept_up``)."""
    if model.domain != "process":
        return []
    found: list[Finding] = []
    length = summary.get("length")
    seconds = Fraction(length) if is_number(length) and length > 0 else None
    values = _values_ran(results, model)
    case = ran_case(values, seconds)
    unsure = unsure_servers(model, case)
    for issue in load_issues(model, case):
        if _kept_up(issue.component, results["metrics"], _period(summary), model, values, unsure):
            continue
        text = (
            f"{issue.component} cannot keep up. Work arrives faster than it can be done, so "
            "the queue will keep growing."
        )
        evidence: dict[str, JsonValue] = {
            "warning": issue.code,
            "path": issue.path,
            "message": issue.message,
        }
        found.append(Finding("unstable", "warning", issue.component, scenario, text, evidence))
    return found


def _below_zero(scenario: str, results: Mapping[str, Any], model: Model) -> list[Finding]:
    """Each stock the run saw below zero that may not be, in model order (#818)."""
    times: Mapping[str, float] = results.get("below_zero", {})
    found: list[Finding] = []
    for stock in (item.id for item in model.components if item.id in times):
        time, lowest = times[stock], _mean(results["metrics"], f"{stock}.value.min")
        text = (
            f"{stock} is below zero from the start"
            if time == 0
            else f"{stock} falls below zero after {quantity(time, 's')}"
        )
        text += "." if lowest is None else f" and goes as low as {figures(lowest)}."
        text += (
            " If that cannot happen, limit what flows out of it; if it can, set 'Can be "
            "negative' on it."
        )
        evidence: dict[str, JsonValue] = {
            f"{stock}.below_zero_at": time,
            f"{stock}.value.min": lowest,
        }
        found.append(Finding("below_zero", "warning", stock, scenario, text, evidence))
    return found


def _repeats(model: Model, values: Mapping[str, ParameterValue]) -> float:
    """The seconds after which the load repeats, the longest of its periods; 0 for a load that is
    always the same."""
    return max(load_periods(model, values), default=0.0)


#: The most items a unit holds, then the most once it is taken apart, and so on: a pallet of 4
#: trays of 10 is (40, 10, 1), and a single item (1,).
_Most = tuple[float, ...]
_ITEM: _Most = (1.0,)
#: How often each block may be looked at again for a larger unit: a model without loops and with
#: its blocks in any order settles in far fewer.
_LOOKS = 50


def _made_of(item: Component, comes: _Most, model: Model, values: Mapping[str, Any]) -> _Most:
    """What leaves ``item`` when ``comes`` is what reaches it."""
    if item.type == "unbatch":
        return comes[1:] or _ITEM
    sizes: Iterable[object] = ()
    if item.type == "batch":
        sizes = (item.settings.get("size"),)
    parts = item.settings.get("parts") if item.type == "assemble" else None
    if isinstance(parts, Mapping):
        sizes = parts.values()
    size = sum(ran_value(each, model, values, 1.0) for each in sizes)
    return (size * comes[0], *comes) if size else comes


def _reaching(model: Model, values: Mapping[str, ParameterValue]) -> dict[str, _Most] | None:
    """The most items in a unit that reaches each block; ``None`` where that is not found, as
    where a loop puts batches into batches again and again (#1061)."""
    blocks = {item.id: item for item in model.components}
    after: dict[str, list[str]] = {ident: [] for ident in blocks}
    for link in model.connections:
        after[link.origin.component].append(link.destination.component)
    found: dict[str, _Most] = dict.fromkeys(blocks, _ITEM)
    joining = [item.id for item in model.components if item.type in ("batch", "assemble")]
    left, looks = deque(joining), _LOOKS * len(blocks)
    while left:  # bound: ``looks``
        looks -= 1
        ident = left.popleft()
        leaves = _made_of(blocks[ident], found[ident], model, values)
        if looks < 0 or len(leaves) > len(joining) + 1:
            return None
        for target in after[ident]:
            known = found[target]
            most = tuple(map(max, zip_longest(known, leaves, fillvalue=0.0)))
            if most != known:
                found[target] = most
                left.append(target)
    return found


def _held_on_purpose(metrics: Metrics, model: Model, values: Mapping[str, ParameterValue]) -> float:
    """The items that a line which keeps up may hold: in service on average, each server's
    rounded up, and those that wait for their batch to be full, each unit counted by the items
    in it (#1061). Infinite where that cannot be told."""
    reaching = _reaching(model, values)
    if reaching is None:
        return math.inf
    busy = {
        server: _units(server, model, values) * (_mean(metrics, f"{server}.state.working") or 0)
        for server in _servers(model)
    }
    serving = (math.ceil(units) * reaching[server][0] for server, units in busy.items() if units)
    batches = (
        _made_of(item, reaching[item.id], model, values)[0]
        for item in model.components
        if item.type == "batch"
    )
    return sum((*serving, *batches))  # not fsum, which raises where sizes add up to infinity


def _left_inside(
    scenario: str,
    results: Mapping[str, Any],
    summary: Mapping[str, Any],
    model: Model,
    is_overloaded: bool,
) -> list[Finding]:
    """The items still inside at the end, where they are many: more than a line that keeps up
    may hold, and 5% of all there were in the observed period (#819). Where the load comes and
    goes, a run may end as a day's queue is long: the number grows from day to day where more
    are left than come in a day, or where a station is overloaded."""
    metrics: Metrics = results["metrics"]
    names = [f"{item.id}.created" for item in model.components if item.type == "source"]
    created = {name: _mean(metrics, name) or 0.0 for name in names}
    start, mean, end = (_mean(metrics, f"model.wip.{at}") for at in ("start", "mean", "end"))
    if start is None or mean is None or end is None or not any(created.values()):
        return []
    values = _values_ran(results, model)
    held = _held_on_purpose(metrics, model, values)
    there = start + math.fsum(created.values())
    many = max(_MANY * there, held)
    if end < _MANY * there or end <= held:
        return []
    # What the growth is at least, by the interval of its end; one replication has none.
    spread = metrics["model.wip.end"]["half_width"]
    growth = -math.inf if spread is None else end - start - float(spread)
    is_growing = growth >= many and end - mean >= (end - start) / 4
    period, observed = _repeats(model, values), _period(summary)
    a_day = 0.0 if observed is None else math.fsum(created.values()) * period / observed
    is_growing = is_growing and (is_overloaded or growth > a_day)
    verb = "was" if figures(end) == "1" else "were"
    warm_up = "were inside after the warm-up or " if summary.get("warmup") else ""
    text = (
        f"{figures(end)} of the {figures(there)} items that {warm_up}arrived {verb} still inside "
        "at the end of the run"
    )
    if is_growing:
        text += (
            ", and their number was still growing. Average waits and times then depend on how "
            "long the run is."
        )
    else:
        text += ". The averages leave out the waits and times that they had not finished."
    evidence: dict[str, JsonValue] = {
        **created,
        "model.wip.start": start,
        "model.wip.mean": mean,
        "model.wip.end": end,
    }
    severity: Severity = "warning" if is_growing else "info"
    return [Finding("unfinished", severity, None, scenario, text, evidence)]


def _idle_capacity(
    scenario: str, metrics: Metrics, model: Model, thresholds: Thresholds
) -> list[Finding]:
    scheduled = _scheduled(model)
    varying = _available_time(model)
    found: list[Finding] = []
    for server in _servers(model):
        utilization = _mean(metrics, f"{server}.utilization")
        if utilization is None or server in scheduled:
            continue
        if utilization < thresholds.idle_utilization:
            text = f"{server} is idle {percent(1 - utilization)} {_of_the_time(server, varying)}."
            evidence: dict[str, JsonValue] = {f"{server}.utilization": utilization}
            found.append(Finding("idle_capacity", "info", server, scenario, text, evidence))
    return found


def _varying_pools(model: Model) -> set[str]:
    """Pools whose available units vary: scheduled, or with an ``absenteeism``."""
    pools = [item for item in model.components if item.type == "resource_pool"]
    return _hours_set(model) | {i.id for i in pools if "absenteeism" in i.settings}


def _pool_use(
    scenario: str, metrics: Metrics, model: Model, thresholds: Thresholds
) -> list[Finding]:
    """Each pool at least ``bottleneck_utilization`` busy, or below ``idle_utilization``
    with no ``schedule`` on it (spec 4 "Finding rules"; M8-5, M10-67, #257). A pool with
    ``absenteeism`` is judged, over the units that came (#782)."""
    scheduled = _hours_set(model)
    pools = [item for item in model.components if item.type == "resource_pool"]
    varying = _varying_pools(model)
    found: list[Finding] = []
    for pool in (item.id for item in pools):
        utilization = _mean(metrics, f"{pool}.utilization")
        if utilization is None:
            continue
        if utilization >= thresholds.bottleneck_utilization:
            users = [
                item.id
                for item in model.components
                if (item.type == "server" and pool in pool_units(item.settings))
                or (item.type == "failure" and item.settings.get("repair_pool") == pool)
            ]
            text = f"{pool} is busy {percent(utilization)} {_of_the_time(pool, varying)}"
            verb = "waits" if len(users) == 1 else "wait"  # one server waits (#425)
            text += f": {_listed(users)} {verb} for its units." if users else "."
        elif utilization < thresholds.idle_utilization and pool not in scheduled:
            text = f"{pool} is idle {percent(1 - utilization)} {_of_the_time(pool, varying)}."
        else:
            continue
        evidence: dict[str, JsonValue] = {f"{pool}.utilization": utilization}
        if utilization < thresholds.bottleneck_utilization:
            evidence[f"{pool}.idle"] = 1 - utilization
        found.append(Finding("pool_use", "info", pool, scenario, text, evidence))
    return found


def _not_enough_runs(
    scenario: str,
    metrics: Metrics,
    model: Model,
    thresholds: Thresholds,
    units: _Units,
) -> list[Finding]:
    share = thresholds.relative_half_width
    listed: list[str] = []
    for metric in key_metrics(metrics, model):
        entry = metrics[metric]
        mean, half_width = entry["mean"], entry["half_width"]
        if mean is None or half_width is None or not _big_enough(mean, entry["unit"], thresholds):
            continue
        if half_width > share * abs(mean):
            listed.append(metric)
    if not listed:
        return []
    widest = max(listed, key=lambda name: metrics[name]["half_width"] / abs(metrics[name]["mean"]))
    entry = metrics[widest]
    required = max(
        n_required(metrics[name]["n"], metrics[name]["half_width"], metrics[name]["mean"], share)
        for name in listed
    )
    mean_text = units.text(widest, entry["mean"], entry["unit"])
    half_text = units.text(widest, entry["half_width"], entry["unit"])
    others = len(listed) - 1
    text = (
        f"The estimate of {metric_phrase(widest)} is still uncertain: {mean_text} plus or minus "
        f"{half_text}. About {required:,} repeat runs would be needed for a {_share_text(share)} "
        "interval"
    )
    if others:
        text += (
            f"; {others:,} other {'measure is' if others == 1 else 'measures are'} uncertain too"
        )
    text += "."
    evidence: dict[str, JsonValue] = {name: dict(metrics[name]) for name in listed}
    evidence["n_required"] = required
    return [Finding("not_enough_runs", "warning", None, scenario, text, evidence)]


def _option_name(summary: Mapping[str, Any], scenario: str) -> str:
    """A scenario as a sentence names it (#824): one whose search ended at other values than it
    started from is what the search found, not the option as it was written, and says so
    (``optionName`` of the interface)."""
    search = summary.get("searches", {}).get(scenario)
    if search is None or search["best"]["set"] == search["candidates"][0]["set"]:
        return scenario
    return f"{scenario} (best found)"


def _cannot_tell_apart(
    summary: Mapping[str, Any],
    pair: Mapping[str, Any],
    scenarios: Mapping[str, Mapping[str, Any]],
    model: Model,
    thresholds: Thresholds,
) -> list[Finding]:
    later, earlier = pair["scenario"], pair["against"]
    first, second = scenarios[earlier]["metrics"], scenarios[later]["metrics"]
    names = dict.fromkeys([*key_metrics(first, model), *key_metrics(second, model)])
    listed: list[str] = []
    for metric in names:
        difference = pair["metrics"].get(metric)
        if difference is None or difference["separated"] or difference["half_width"] is None:
            continue
        means = [_mean(first, metric), _mean(second, metric)]
        if None in means:
            continue
        smaller = min(abs(value) for value in means if value is not None)
        if not _big_enough(smaller, difference["unit"], thresholds):
            continue
        if difference["half_width"] > thresholds.relative_half_width * smaller:
            listed.append(metric)
    if not listed:
        return []
    phrases = _listed([metric_phrase(name) for name in listed])
    one, other = (_option_name(summary, name) for name in (earlier, later))
    text = f"{one} and {other} cannot be told apart on {phrases} yet."
    evidence: dict[str, JsonValue] = {"scenarios": [earlier, later]}
    evidence.update({name: dict(pair["metrics"][name]) for name in listed})
    return [Finding("not_enough_runs", "warning", None, later, text, evidence)]


def _name(component: str, model: Model) -> str:
    """The label of a component, else its id."""
    return next((c.label for c in model.components if c.id == component and c.label), component)


def _exit_answer(metrics: Metrics, model: Model, units: _Units) -> tuple[str, str] | None:
    """The average time in the system at the sink most items leave through, with its metric."""
    rates = {
        item.id: _mean(metrics, f"{item.id}.throughput") or 0.0
        for item in model.components
        if item.type == "sink" and f"{item.id}.throughput" in metrics
    }
    if not rates:
        return None
    sink = max(rates, key=lambda name: rates[name])
    metric = f"{sink}.cycle_time.mean"
    mean = _mean(metrics, metric)
    if mean is None:
        return f"{sink}.throughput", "No item was finished in the time measured."
    who = "An item" if len(rates) == 1 else f"An item that leaves at {_name(sink, model)}"
    return metric, f"{who} spends {units.text(metric, mean, 's')} in the system on average."


def _plain_answer(metric: str, shown: str, model: Model) -> str:
    """A measure and its value where nothing has better words for it."""
    component, _, statistic = metric.partition(".")
    name = _name(component, model)
    if statistic.endswith(".final"):  # a stock's value, or how many are in a population's state
        state = statistic.removesuffix(".final")
        return (
            f"{name} ends at {shown}." if state == "value" else f"{name} ends with {shown} {state}."
        )
    phrase = metric_phrase(metric, name).removeprefix("the ")
    return f"{phrase[0].upper()}{phrase[1:]}: {shown}."


def _answer(
    scenario: str, metrics: Metrics, model: Model, units: _Units, key: KeyMeasure | None
) -> list[Finding]:
    """What the scenario answers: its key measure, with its value (#595)."""

    def shown(metric: str) -> str | None:
        mean = _mean(metrics, metric)
        return None if mean is None else units.text(metric, mean, metrics[metric]["unit"])

    said: tuple[str, str] | None = None
    if key is not None and (value := shown(key.metric)) is not None:
        said = key.metric, key.words.replace(BLANK, value)
    if said is None:
        goals = [objective.metric for objective in model.objectives[:1]]
        said = next(
            ((name, _plain_answer(name, v, model)) for name in goals if (v := shown(name))), None
        )
    said = said or _exit_answer(metrics, model, units)
    said = said or next(
        ((name, _plain_answer(name, v, model)) for name in metrics if (v := shown(name))), None
    )
    if said is None:
        return []
    metric, text = said
    component = metric.partition(".")[0]
    is_one = any(item.id == component for item in model.components)
    evidence: dict[str, JsonValue] = {metric: _mean(metrics, metric)}
    return [Finding("answer", "info", component if is_one else None, scenario, text, evidence)]


#: What a proven plan is (#596): the solver can only judge the rules that were entered.
PROVEN = "no other plan within these limits does better, for the rules as entered."
#: Above this gap, as a share of the goal, its number says nothing of how good the plan is (#596).
WIDE_GAP = 0.5


def _has_goals(model: Model) -> bool:
    """Whether the plan has other goals beside the one that its result is of (#596): the
    status and the goal's value are of the first goal alone, and its trade-off has the rest."""
    return model.program is not None and model.program.trade_off is not None


def _plan_answer(summary: Mapping[str, Any], model: Model, key: KeyMeasure | None) -> list[Finding]:
    """What a plan answers, in its template's words; without them its result says it."""
    if key is None or summary["status"] not in ("optimal", "feasible"):
        return []
    variables = summary["variables"]
    if key.metric == "objective":
        value, noise = summary["objective"], goal_noise(variables.values())
    else:
        value = variables.get(key.metric.removeprefix("variables."))
        noise = noise_among(variables.values())
    if value is None or value < -noise:  # "earns £-50": the words are for a gain or a cost
        return []
    said = f" N{PROVEN[1:]}"
    if summary["status"] != "optimal":
        said = " It is not proven the best."
    elif _has_goals(model):
        said = " It is the best for the first goal alone."
    text = key.words.replace(BLANK, plan_number(value, noise)) + said
    return [Finding("answer", "info", None, None, text, {key.metric: value})]


def _the_busiest(
    scenario: str, metrics: Metrics, model: Model, thresholds: Thresholds
) -> list[Finding]:
    """The busiest server or pool, where no stronger rule names one (#595): what holds the
    work up is worth a word below the bottleneck's threshold too."""
    shares = {server: _working(metrics, server) for server in _servers(model)}
    pools = [item.id for item in model.components if item.type == "resource_pool"]
    shares |= {pool: _mean(metrics, f"{pool}.utilization") for pool in pools}
    judged = {name: share for name, share in shares.items() if share is not None}
    if not judged:
        return []
    most = _busiest(metrics, model)
    name = max(judged, key=lambda one: (judged[one], most is not None and one == most[0]))
    share = judged[name]
    if not thresholds.idle_utilization <= share < thresholds.bottleneck_utilization:
        return []
    time = _of_the_time(name, _available_time(model) | _varying_pools(model))
    alike = [one for one in judged if judged[one] == share and (one in pools) == (name in pools)]
    names = _listed([_name(one, model) for one in alike])
    what = "is" if len(judged) == 1 else "is the busiest:"
    if len(alike) > 1:
        what = "are the busiest: each"
    text = f"{names} {what} busy {percent(share)} {time}."
    evidence: dict[str, JsonValue] = {}
    for one in alike:
        utilization = _mean(metrics, f"{one}.utilization")
        evidence[f"{one}.utilization"] = utilization
        if utilization != share:  # blocked time counts in the one, not in the other
            evidence[f"{one}.utilization.working"] = share
    return [Finding("busiest", "info", name, scenario, text, evidence)]


def _setting_text(name: str, value: float, model: Model) -> str:
    parameter = model.parameters.get(name)
    kind: ParameterType | None = None if parameter is None else parameter.type
    shown = quantity(value, "s") if kind == "quantity" else figures(value, 4)
    return f"{name} = {shown}"


def _settings_text(values: Mapping[str, float], model: Model) -> str:
    return ", ".join(_setting_text(name, value, model) for name, value in values.items())


#: The most settings a search's trade-off front names (#350).
NAMED = 10


def _search_sense(summary: Mapping[str, Any], model: Model) -> str:
    """The sense of the objective the run's search optimized: the experiment the summary
    names, its ``search.objective`` id, then that objective (as ``search_summary`` finds the
    metric), never an objective found by its metric, which two objectives may share."""
    experiment = next(item for item in model.experiments if item.id == summary["experiment"])
    assert experiment.search is not None
    objective_id = experiment.search.objective
    return next(item.sense for item in model.objectives if item.id == objective_id)


def _search_results(
    summary: Mapping[str, Any],
    model: Model,
    units: _Units,
    unstable: Mapping[str, Sequence[Finding]],
) -> list[Finding]:
    """The search result: of the one search, or of each scenario's search (#254); ``unstable``
    is what each scenario's best setting leaves overloaded."""
    if "search" in summary:
        scenario = next(iter(summary["scenarios"]), None)
        grows = _overloaded(unstable, scenario)
        return _search_result(summary["search"], scenario, summary, model, units, grows)
    return [
        finding
        for scenario, search in summary.get("searches", {}).items()
        for finding in _search_result(
            search, scenario, summary, model, units, _overloaded(unstable, scenario)
        )
    ]


def _overloaded(unstable: Mapping[str, Sequence[Finding]], scenario: str | None) -> list[str]:
    """The servers and pools that cannot keep up in ``scenario``."""
    found = [] if scenario is None else unstable.get(scenario, ())
    return list(dict.fromkeys(item.component for item in found if item.component is not None))


def _si(value: ParameterValue) -> float:
    return value.magnitude if isinstance(value, Quantity) else value


#: How near the end of its range a value that is no whole number counts as at it, a share of
#: the range: a search that samples hardly ever tries the end itself.
_AT_END = 0.01

#: The largest bound that has one beyond it: twice a whole number stays one that a float holds.
_LARGEST = sys.float_info.max / 4


#: The most ends checked one by one: each takes a check of the whole model.
_MOST_ENDS = 10


def _allowed(ends: list[dict[str, JsonValue]], model: Model) -> list[dict[str, JsonValue]]:
    """Those of ``ends`` whose ``next`` bounds the model may have, all of them together: with no
    error that it does not have already, as a chance above 1 gives."""

    def errors(wider: Sequence[Mapping[str, Any]]) -> int:
        parameters = dict(model.parameters)
        for each in wider:
            parameter = parameters[each["parameter"]]
            bound, beyond = getattr(parameter, each["end"]), each["next"]
            moved = replace(bound, magnitude=beyond) if isinstance(bound, Quantity) else beyond
            changed: dict[str, Any] = {each["end"]: moved}
            parameters[each["parameter"]] = replace(parameter, **changed)
        found = meaning_pass(replace(model, parameters=parameters), None)
        return sum(issue.severity == "error" for issue in found)

    if not ends:
        return []
    had = errors([])
    if errors(ends) <= had:
        return ends
    kept: list[dict[str, JsonValue]] = []
    for each in ends[:_MOST_ENDS]:
        if errors([*kept, each]) <= had:
            kept.append(each)
    return kept


def _ends(best: Mapping[str, float], model: Model) -> list[dict[str, JsonValue]]:
    """Each searched parameter whose best value is at an end of the range tried, where the model
    allows one beyond it (#1134), with that range and the bound to try ``next``, in SI units. Not
    one machine or fewer, nor 0 of what is no whole number, nor a share at 1."""
    found: list[dict[str, JsonValue]] = []
    for name, value in best.items():
        parameter = model.parameters.get(name)
        if parameter is None or parameter.min is None or parameter.max is None:
            continue
        low, high = _si(parameter.min), _si(parameter.max)
        if not all(abs(bound) <= _LARGEST for bound in (low, high)):
            continue
        is_whole = parameter.type == "integer"
        near = 0 if is_whole else _AT_END * (high - low)
        is_share = parameter.type == "number" and high == 1
        if low < high and value >= high - near and not is_share:
            end, beyond = "max", high + max(high - low, high if is_whole else 0)
        elif low < high and value <= low + near and not 0 <= low <= (1 if is_whole else 0):
            end, beyond = "min", (low - (high - low) if low < 0 else low / 2)
            beyond = math.floor(beyond) if is_whole else beyond
        else:
            continue
        found.append({"parameter": name, "end": end, "min": low, "max": high, "next": beyond})
    return _allowed(found, model)


def _ends_text(ends: Sequence[Mapping[str, Any]], model: Model) -> str:
    """That the best is at an end of what was tried, so that one beyond it may be better."""
    said = ""
    for item in ends:
        name, is_high = item["parameter"], item["end"] == "max"
        said += (
            f" {_setting_text(name, item[item['end']], model)} is the "
            f"{'highest' if is_high else 'lowest'} allowed in this search "
            f"({_range_text(name, item['min'], item['max'], model)}), and a "
            f"{'higher' if is_high else 'lower'} one may be better."
        )
    return said


def _range_text(name: str, low: float, high: float, model: Model) -> str:
    first, last = (_setting_text(name, each, model).split(" = ", 1)[1] for each in (low, high))
    return f"{first} to {last}"


def _tried_text(names: Iterable[str], model: Model) -> str:
    """The range of each searched parameter: "The search allowed tills from 1 to 5."."""
    ranges = [
        f"{name} from {_range_text(name, _si(item.min), _si(item.max), model)}"
        for name in names
        if (item := model.parameters.get(name)) is not None
        and item.min is not None
        and item.max is not None
    ]
    return f" The search allowed {_listed(ranges)}." if ranges else ""


def _grows_text(settings: str, grows: Sequence[str], ends: Sequence[Mapping[str, Any]]) -> str:
    """What a search says whose best setting leaves a queue that keeps growing: no answer. Of the
    other settings tried it says nothing: one may keep up and do worse by the objective."""
    queues = "its queue keeps" if len(grows) == 1 else "their queues keep"
    more = (
        ""
        if ends
        else " Change something else, let the search change more, or set a limit that rules such "
        "settings out."
    )
    return (
        f"The best setting tried, {settings}, is no answer: "
        f"{_listed(grows)} cannot keep up and {queues} growing, so the numbers depend on how "
        f"long the run is.{more}"
    )


def _search_result(
    search: Mapping[str, Any],
    scenario: str | None,
    summary: Mapping[str, Any],
    model: Model,
    units: _Units,
    grows: Sequence[str],
) -> list[Finding]:
    metric = search["objective"]["metric"]  # in words as Results names it (#419)
    before, after = search["objective"]["before"], search["objective"]["after"]
    candidates = search["candidates"]
    unit = candidates[0]["metrics"][metric]["unit"]
    best = search["best"]["set"]
    settings = _settings_text(best, model)
    evidence: dict[str, JsonValue] = {
        "status": search["status"],
        "best": dict(best),
        "metric": metric,
        "before": before,
        "after": after,
        "separated": search["separated"],
    }
    baseline = candidates[0]
    if search["status"] == "infeasible":
        text = (
            f"No setting tried keeps every limit. With the starting values, {settings}, "
            f"{metric_phrase(metric)} is {units.text(metric, before, unit)}."
            f"{_broken_text(baseline, model, units)}"
            f"{_tried_text(best, model)}{_sampled_text(search, infeasible=True)}"
        )
        return [Finding("optimization_result", "warning", None, scenario, text, evidence)]
    is_front = "front" in search
    ends = [] if is_front else _ends(best, model)  # a front holds the ends by its nature
    if ends:
        evidence["at_end"] = [*ends]
    if grows and not is_front:
        evidence["cannot_keep_up"] = list(grows)
        text = _grows_text(settings, grows, ends) + _ends_text(ends, model)
        return [Finding("optimization_result", "warning", None, scenario, text, evidence)]
    ruled_out = "" if is_front else _ruled_out_text(search, summary, model, units)
    text = _found_text(search, summary, model, units, is_limited=ruled_out != "")
    if is_front:
        text += _front_text(search, model)
        if grows:
            text += (
                f" With {settings} {_listed(grows)} cannot keep up, so the numbers "
                "of that setting depend on how long the run is."
            )
        evidence["front"] = [dict(point["set"]) for point in search["front"]]
    else:
        runner_up = _runner_up_text(search, best, summary, model)
        if ruled_out:  # better ones were tried, and broke a limit
            runner_up = runner_up.replace("setting tried", "setting that keeps the limits")
        text += runner_up + ruled_out + _ends_text(ends, model)
    text += _sampled_text(search, infeasible=False)
    return [Finding("optimization_result", "info", None, scenario, text, evidence)]


def _found_text(
    search: Mapping[str, Any],
    summary: Mapping[str, Any],
    model: Model,
    units: _Units,
    *,
    is_limited: bool,
) -> str:
    """The best setting found and what it did to the objective, from the starting values.
    ``is_limited``: a better one was tried that breaks a limit."""
    metric = search["objective"]["metric"]
    phrase = metric_phrase(metric)
    before, after = search["objective"]["before"], search["objective"]["after"]
    baseline = search["candidates"][0]
    unit = baseline["metrics"][metric]["unit"]
    start, end = (units.text(metric, value, unit) for value in (before, after))
    settings = _settings_text(search["best"]["set"], model)
    if "searches" in summary and search["best"]["set"] != baseline["set"]:
        settings += f", from the option's {_settings_text(baseline['set'], model)}"
    if search["best"]["set"] == baseline["set"]:
        tried = "No setting tried that keeps the limits" if is_limited else "No setting tried"
        return (
            f"Best found: the starting values, {settings}. {tried} improved {phrase}, "
            f"which is {start}."
        )
    if not baseline["feasible"]:
        return (
            f"Best found: {settings}. The starting values break a limit; {phrase} went "
            f"from {start} to {end}.{_broken_text(baseline, model, units)}"
        )
    is_less = _search_sense(summary, model) == "minimize"
    better = (
        before is not None and after is not None and (after < before if is_less else after > before)
    )
    verb = "improved" if better else "went"
    return f"Best found: {settings}. {phrase[0].upper()}{phrase[1:]} {verb} from {start} to {end}."


def _front_text(search: Mapping[str, Any], model: Model) -> str:
    """A Pareto search's front (#350): how many settings it holds, which, at most
    ``NAMED``, and the fixed sentence of how it was decided."""
    sets = [_settings_text(point["set"], model) for point in search["front"]]
    count = len(sets)
    named = sets if count <= NAMED else [*sets[: NAMED - 1], f"{count - NAMED + 1:,} others"]
    held = "1 setting" if count == 1 else f"{count:,} settings"
    return (
        f" The trade-off front holds {held} that no other setting tried beats in every "
        f"objective: {_listed(named)}; this one is its best in "
        f"{metric_phrase(search['objective']['metric'])}. {search['front_basis']}"
    )


def _broken_limits(
    candidate: Mapping[str, Any], model: Model, units: _Units
) -> list[tuple[str, str]]:
    """Each limit a setting breaks, with its value, and what the setting reached (#824)."""
    metrics = candidate["metrics"]
    found = []
    for limit in model.constraints:
        entry = metrics.get(limit.metric, {})
        reached, unit = entry.get("mean"), entry.get("unit", "")
        value = limit.limit
        is_least = limit.op == ">="
        if reached is not None and (reached >= value if is_least else reached <= value):
            continue
        asked = units.text(limit.metric, value, unit)
        if math.isinf(value):
            asked = f"a number too {'large' if value > 0 else 'far below 0'} to show"
        given = "no value" if reached is None else units.text(limit.metric, reached, unit)
        if asked == given:  # the same once rounded
            given = f"just {'under' if is_least else 'over'} that"
        side = "at least" if is_least else "at most"
        found.append((f"{metric_phrase(limit.metric)} must be {side} {asked}", given))
    return found


def _broken_text(baseline: Mapping[str, Any], model: Model, units: _Units) -> str:
    """The limits the starting values break: which, their values and what was reached."""
    return "".join(
        f" {rule[0].upper()}{rule[1:]}, and the starting values gave {reached}."
        for rule, reached in _broken_limits(baseline, model, units)
    )


def _ruled_out_text(
    search: Mapping[str, Any], summary: Mapping[str, Any], model: Model, units: _Units
) -> str:
    """The setting with the best objective of those tried, where a limit alone kept it from
    being the answer (#824): without this sentence the answer reads as the best there is."""
    metric, after = search["objective"]["metric"], search["objective"]["after"]
    sign = 1 if _search_sense(summary, model) == "minimize" else -1
    if after is None:
        return ""
    chosen = sum(
        item["metrics"][metric]["half_width"] or 0.0
        for item in search["candidates"]
        if item["set"] == search["best"]["set"]
    )
    better = []
    for at, candidate in enumerate(search["candidates"]):
        found = candidate["metrics"].get(metric, {})
        if at == 0 or candidate["feasible"] or found.get("mean") is None:
            continue
        # Better by more than chance alone may make it.
        if sign * found["mean"] + chosen + (found["half_width"] or 0.0) < sign * after:
            better.append((sign * found["mean"], at))
    if not better:
        return ""
    candidate = search["candidates"][min(better)[1]]
    found = candidate["metrics"][metric]
    broken = _broken_limits(candidate, model, units)
    if not broken:
        return ""
    rules = "; ".join(f"{rule}, and there it was {reached}" for rule, reached in broken)
    shown = units.text(metric, found["mean"], found["unit"])
    return (
        f" A better value of {metric_phrase(metric)}, {shown}, came from "
        f"{_settings_text(candidate['set'], model)}, which breaks a limit: {rules}."
    )


def _runner_up_text(
    search: Mapping[str, Any], best: Mapping[str, Any], summary: Mapping[str, Any], model: Model
) -> str:
    """Whether the best is separated from the next confirmed feasible setting, when there
    is one (spec 2: the result states whether the best is separated). A KN selection whose
    confirmed average is worse than another confirmed setting's says so (review of #367)."""
    others = [
        candidate
        for candidate in search["candidates"]
        if candidate["confirmed"] and candidate["feasible"] and candidate["set"] != best
    ]
    if not others:
        return ""
    if search["separated"]:
        return " It is clearly better than the next best setting tried."
    if search.get("selection", {}).get("procedure") == "kn" and _confirms_worse(
        search, best, others, _search_sense(summary, model)
    ):
        return (
            " Its confirmed average is worse than another setting's: KN chose it on its own "
            "replications, which its guarantee covers, and the confirmation did not agree."
        )
    return " The next best setting tried cannot be told apart from it yet."


def _confirms_worse(
    search: Mapping[str, Any],
    best: Mapping[str, Any],
    others: Sequence[Mapping[str, Any]],
    sense: str,
) -> bool:
    """Whether another confirmed setting's mean objective beats the best's."""
    metric = search["objective"]["metric"]
    after = search["objective"]["after"]
    means = [candidate["metrics"].get(metric, {}).get("mean") for candidate in others]
    if after is None:
        return False
    better = [
        m for m in means if m is not None and (m < after if sense == "minimize" else m > after)
    ]
    return bool(better) and best is not None


def _sampled_text(search: Mapping[str, Any], *, infeasible: bool) -> str:
    """For a search that samples settings (``optuna``, or ``pymoo`` for several objectives,
    #401), that its result is of those tried, not proven (#85, M5-23); nothing for an
    exhaustive one, or a summary without ``method`` (written before #85)."""
    if search.get("method") not in ("optuna", "pymoo"):
        return ""
    tried = int(search["tried"])
    settings = "setting" if tried == 1 else "settings"
    if infeasible:
        were = "was" if tried == 1 else "were"
        return f" {tried} {settings} {were} tried, not every one."
    return f" It is the best of {tried} {settings} tried, not a proven optimum."


def _count_text(part: int, total: int, noun: str, state: str) -> str:
    """ "7 of 816 decisions are not at 0"."""
    nouns = noun if total == 1 else f"{noun}s"
    return f"{part:,} of {total:,} {nouns} {'is' if part == 1 else 'are'} {state}"


def _stopped_text(gap: object) -> str:
    """The sentence a ``feasible`` answer adds (#347): the solve stopped at its limit, and
    the gap, as a percentage to three significant figures, when it is known. It says how much
    better a plan may be, since "within 86.9% of the best" sounds near (#692), and gives no
    number above ``WIDE_GAP``: "2,420% better" is no measure of a plan (#596)."""
    if not isinstance(gap, int | float):
        return (
            " The solve stopped at its limit; how much better the best possible plan is, is "
            "not known."
        )
    if gap > WIDE_GAP:
        return " The solve stopped at its limit, too early to say how near the best plan is."
    return (
        " The solve stopped at its limit; the best possible goal may be better than this one "
        f"by up to {scaled(gap, 100, 3)}%."
    )


def _plan_text(summary: Mapping[str, Any], noise: float, *, has_goals: bool) -> str:
    """The headline: the goal's value and whether it is proven, in one sentence with no ids
    (#693). The interface shows it alone, and the sentences after it under Findings."""
    goal, gap = plan_number(summary["objective"], noise), summary.get("gap")
    alone = " for the first goal alone" if has_goals else ""
    if summary["status"] != "feasible" and has_goals:
        shows = "the trade-off shows what the other goals cost"
        return f"The best plan{alone} reaches a goal of {goal}; {shows}."
    if summary["status"] != "feasible":
        return f"The best plan reaches a goal of {goal}; {PROVEN}"
    if isinstance(gap, int | float) and gap > WIDE_GAP:
        return f"Good plan found{alone}, not proven: it reaches a goal of {goal}."
    return f"The plan found{alone} reaches a goal of {goal}, not proven the best."


#: The most decisions a plan's result gives the values of (#595); more are in its table.
FEW_DECISIONS = 5
#: The most parts of a goal that its words name.
PARTS = 4


def _goal_text(program: IndexedProgram) -> str:
    """What the plan is the best at (#593): "the most 45 chairs + 80 tables", "the least
    total of cost times ship". A long or nonlinear goal is told by its number of parts."""
    objective = program.objective
    word = "most" if objective.sense == "maximize" else "least"
    summed = {item.id for item in program.variables if item.over}
    parts = [_part_text(name, value) for name, value in objective.linear.items() if value != 0]
    for term in objective.terms:
        factor = term.coefficient
        if factor == 0:
            continue
        part = _part_text(term.variable, factor.table if isinstance(factor, TableRef) else factor)
        parts.append(f"total of {part}" if term.variable in summed else part)
    priced = any(item.penalty is not None for item in program.constraints)
    sign = "less" if word == "most" else "plus"
    missed = f", {sign} the cost of what is missed" if priced else ""
    if objective.expression is not None or not 0 < len(parts) <= PARTS:
        return f"the {word} of the objective in the model{missed}"
    return f"the {word} {' + '.join(parts).replace('+ -', '- ')}{missed}"


def _part_text(variable: str, factor: float | str) -> str:
    """``factor`` times ``variable``; the factor 1 is not said."""
    if isinstance(factor, str):
        return f"{factor} times {variable}"
    if factor == 1:
        return variable
    return f"-{variable}" if factor == -1 else f"{plan_number(factor)} {variable}"


def _missed_text(
    constraints: Mapping[str, Mapping[str, Any]], evidence: dict[str, JsonValue]
) -> str:
    """By how much the soft limits are missed, and what that costs the goal (#1158)."""
    soft = {name: item for name, item in constraints.items() if "missed" in item}
    missed = {name: item["missed"] for name, item in soft.items() if item["missed"] > 0}
    if not soft:
        return ""
    evidence["missed"] = dict(missed)
    if not missed:
        return " No soft limit is missed."
    cost = math.fsum(soft[name]["cost"] for name in missed)
    evidence["missed_cost"] = cost
    named = [f"{name} by {plan_number(value)}" for name, value in missed.items()]
    which = (
        _listed(named)
        if len(named) <= FEW_DECISIONS
        else _count_text(len(named), len(soft), "soft limit", "missed")
    )
    start = f" It misses {which}" if len(named) <= FEW_DECISIONS else f" {which}"
    return f"{start}, which counts for {plan_number(cost)} in the goal."


def _program_result(summary: Mapping[str, Any], model: Model) -> list[Finding]:
    status = summary["status"]
    if status == "infeasible":
        return [_no_plan(model, summary.get("why"))]
    if status == "unbounded":
        return [_no_limit(model, summary.get("why"))]
    assert model.program is not None and model.declared is not None
    variables = summary["variables"]
    ordered = {
        item.id: variables[item.id] for item in model.program.variables if item.id in variables
    }
    constraints = summary["constraints"]
    tight = [
        item.id for item in model.program.constraints if constraints.get(item.id, {}).get("tight")
    ]
    noise = noise_among(ordered.values())
    used = sum(1 for value in ordered.values() if abs(value) > noise)
    shares = []
    listed = ""
    if 0 < len(ordered) <= FEW_DECISIONS:
        values = [f"{name} to {plan_number(value, noise)}" for name, value in ordered.items()]
        listed = f" It sets {_listed(values)}."
    elif ordered:
        shares.append(_count_text(used, len(ordered), "decision", "not at 0"))
    if constraints:
        shares.append(_count_text(len(tight), len(constraints), "limit", "fully used"))
    noise_of_goal = goal_noise(ordered.values())
    text = _plan_text(summary, noise_of_goal, has_goals=_has_goals(model)) + listed
    if shares:
        text += f" {', and '.join(shares)}."
    evidence: dict[str, JsonValue] = {
        "status": status,
        "objective": summary["objective"],
        "variables": dict(variables),
        "tight": list(tight),
        "goal": _goal_text(model.declared),
    }
    text += _missed_text(constraints, evidence)
    if status == "feasible":
        text += _stopped_text(summary.get("gap"))
        evidence["gap"] = summary.get("gap")
    # The adapter's W211 (#176; owner option B): other plans reach the same objective.
    if any(issue.get("code") == "W211" for issue in summary["warnings"]):
        text += " Other plans reach the same goal; this is one of them."
        evidence["alternate"] = True
    below = _below_unset(model.program, ordered, noise)
    if below:
        have = "it has" if len(below) == 1 else "they have"
        text += f" The plan puts {_some(below)} below 0: {have} no lower bound."
        evidence["below_zero"] = len(below)
    return [Finding("optimization_result", "info", None, None, text, evidence)]


def _plan_scenarios(summary: Mapping[str, Any]) -> list[Finding]:
    """What each scenario of a plan changes (#835): its goal beside that of the model as
    written, and the decisions that are not the same."""
    plans = summary.get("scenario_plans", {})
    return [_plan_scenario(name, plan, summary) for name, plan in plans.items()]


def _plan_scenario(name: str, plan: Mapping[str, Any], base: Mapping[str, Any]) -> Finding:
    status = plan["status"]
    evidence: dict[str, JsonValue] = {"status": status, "set": dict(plan["set"])}
    if status not in ("optimal", "feasible"):
        why = {
            "infeasible": "no plan keeps every limit.",
            "unbounded": "the goal can be improved without limit.",
        }.get(status) or f"no plan was found. {plan['issue']['message']}"
        text = f"In the scenario {name}, {why}"
        return Finding("optimization_result", "warning", None, name, text, evidence)
    goal, noise = plan["objective"], goal_noise(plan["variables"].values())
    best = "the best plan" if status == "optimal" else "the plan found, not proven the best,"
    text = f"In the scenario {name}, {best} reaches a goal of {plan_number(goal, noise)}"
    evidence["objective"] = goal
    if base["status"] not in ("optimal", "feasible"):
        return Finding("optimization_result", "info", None, name, f"{text}.", evidence)
    beside = plan_number(base["objective"], goal_noise(base["variables"].values()))
    text += f", against {beside} for the model as written."
    changed = _changed_decisions(base["variables"], plan["variables"])
    evidence |= {"variables": {one: plan["variables"][one] for one in changed}}
    evidence["changed"] = len(changed)
    if not changed:
        text += " Every decision stays the same."
    elif len(changed) <= FEW_DECISIONS:
        text += f" It changes {_listed(list(changed.values()))}."
    else:
        text += f" It changes {len(changed):,} of {len(plan['variables']):,} decisions."
    others = any(issue.get("code") == "W211" for issue in base["warnings"])
    if changed and (plan["alternate"] or others):
        text += " Other plans are as good, so a decision may differ for that reason alone."
        evidence["alternate"] = True
    return Finding("optimization_result", "info", None, name, text, evidence)


def _changed_decisions(before: Mapping[str, float], after: Mapping[str, float]) -> dict[str, str]:
    """The decisions that differ by more than a solver's noise and read differently, each in
    words: "chairs from 24 to 30"."""
    noise = noise_among([*before.values(), *after.values()])
    words = {
        name: (plan_number(before[name], noise), plan_number(value, noise))
        for name, value in after.items()
        if name in before and abs(value - before[name]) > noise
    }
    return {name: f"{name} from {was} to {now}" for name, (was, now) in words.items() if was != now}


def _no_plan(model: Model, why: Mapping[str, Any] | None) -> Finding:
    """That no plan keeps every limit, with the limits in conflict and the least change that
    allows one, as far as the engine found them (#826; ``ithax.engines.optimize.why``). ``None``
    for a run from before, and for SCIP, which does not look."""
    assert model.declared is not None
    text = "No plan keeps every limit."
    if why is None:
        return Finding("optimization_result", "warning", None, None, text, {"status": "infeasible"})
    hollow, conflict, changes = why["no_whole_number"], why["conflict"], why["changes"]
    if hollow:
        what = "its own bounds" if len(hollow) == 1 else "their own bounds"
        text += f" No whole number is within {what}: {_some(hollow)}."
    elif conflict is not None:
        text += _conflict_text(conflict)
    elif all(item.type == "continuous" for item in model.declared.variables):
        text += " No small set of limits that rule each other out was found."
    if changes:
        least = (
            "The least change that allows a plan"
            if why["smallest"]
            else "A change that allows a plan"
        )
        raised = [
            f"{'raise' if item['to'] > item['from'] else 'lower'} {item['constraint']} from "
            f"{_exact(item['from'])} to {_exact(item['to'])}"
            for item in changes[:FEW_DECISIONS]
        ]
        more = why["in_all"] - len(raised)
        if more:
            raised.append(f"change {_count_words(more, 'more limit')}")
        text += f" {least}: {_listed(raised)}."
    evidence: dict[str, JsonValue] = {"status": "infeasible", "why": dict(why)}
    return Finding("optimization_result", "warning", None, None, text, evidence)


def _exact(value: float) -> str:
    """``value`` as ``plan_number`` has it when that is all of it, else in 15 digits: it is
    there to be typed into the model."""
    text = plan_number(value)
    return text if float(text.replace(",", "")) == value else f"{value:,.15g}"


def _conflict_text(conflict: Mapping[str, Any]) -> str:
    """The limits that rule each other out, with the decisions whose bounds have a part in it."""
    names = conflict["constraints"]
    within = " within the bounds of the decisions"
    if conflict["bounds"] is not None:
        bounds = list(dict.fromkeys(item["variable"] for item in conflict["bounds"]))
        within = f" within the bounds of {_some(bounds)}" if bounds else ""
    if len(names) == 1:
        return f" The limit {names[0]} cannot be kept{within}."
    return f" These cannot all be kept{within}: {_some(names)}."


def _runs_away(why: Mapping[str, Any]) -> Finding:
    """An unbounded plan whose ``why`` names the decisions that run away together (#826)."""
    away = why["runs_away"]
    ways = [
        f"{item['variable']} can {'grow' if item['direction'] == 'up' else 'fall'}"
        for item in away[:FEW_DECISIONS]
    ]
    more = why["in_all"] - len(ways)
    if more:
        ways.append(f"{_count_words(more, 'more decision')} can change")
    together = " together" if len(away) > 1 else ""
    text = (
        f"The goal can be improved without limit: {_listed(ways)} without end{together}. "
        "A bound or a limit is missing."
    )
    evidence: dict[str, JsonValue] = {"status": "unbounded", "why": dict(why)}
    return Finding("optimization_result", "warning", None, None, text, evidence)


def _no_limit(model: Model, why: Mapping[str, Any] | None) -> Finding:
    """An unbounded plan, with the decisions that run away together (#826), or, when they are
    not known, those that have no upper or no lower bound (#597). The bounds of a ``binary``
    decision are 0 and 1, whatever the file holds."""
    if why is not None and why["runs_away"]:
        return _runs_away(why)
    assert model.declared is not None
    text = "The goal can be improved without limit: a bound or a limit is missing."
    evidence: dict[str, JsonValue] = {"status": "unbounded"}
    counted = [item for item in model.declared.variables if item.type != "binary"]
    for bound in ("upper", "lower"):
        names = [item.id for item in counted if getattr(item, bound) is None]
        if names:
            have = "has" if len(names) == 1 else "have"
            text += f" {_some(names)} {have} no {bound} bound."
            evidence[f"no_{bound}"] = list(names)
    return Finding("optimization_result", "warning", None, None, text, evidence)


def _below_unset(program: LinearProgram, values: Mapping[str, float], noise: float) -> list[str]:
    """The decisions a plan puts below 0 that no lower bound was given for (#597)."""
    unset = [item.id for item in program.variables if item.lower is None]
    return [name for name in unset if values.get(name, 0.0) < -noise]


def _some(names: Sequence[str]) -> str:
    """The names, or the first few and how many others."""
    if len(names) <= FEW_DECISIONS:
        return _listed(names)
    return f"{', '.join(names[:FEW_DECISIONS])} and {len(names) - FEW_DECISIONS:,} more"


def _routes_answer(summary: Mapping[str, Any], key: KeyMeasure | None) -> list[Finding]:
    """What a routing run answers, in its template's words; without them its result says it."""
    if key is None or summary["status"] == "no_plan":
        return []
    routes = summary["routes"]
    value = len(routes) if key.metric == "routes" else summary[key.metric]
    text = f"{key.words.replace(BLANK, plan_number(value))} It is not proven the best."
    return [Finding("answer", "info", None, None, text, {key.metric: value})]


def _routes_result(summary: Mapping[str, Any]) -> list[Finding]:
    """What a ``routing`` run found (``docs/specs/domains/routing.md`` "The answer"): never
    that a plan is the best there is, nor that there is none."""
    evidence: dict[str, JsonValue] = {
        key: summary[key] for key in ("status", "objective", "distance", "time_s", "stops")
    }
    evidence |= {"routes": len(summary["routes"]), "stopped": summary["stopped"]}
    timed = summary["stopped"] == "time_limit"
    if summary["status"] == "no_plan":
        text = "No plan was found that visits every stop within the limits. There may still be one."
        if timed:
            text += " The search ended by its time limit."
        return [Finding("optimization_result", "warning", None, None, text, evidence)]
    routes = _count_words(len(summary["routes"]), "route")
    text = (
        f"The best plan found visits {_count_words(summary['stops'], 'stop')} in {routes}, at a "
        f"cost of {plan_number(summary['objective'])}. It is not proven the best."
    )
    if timed:
        text += " The search ended by its time limit, so another run may find another plan."
    return [Finding("optimization_result", "info", None, None, text, evidence)]


def _count_words(count: int, noun: str) -> str:
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def _sketch_preview(summary: Mapping[str, Any]) -> list[Finding]:
    """A sketch run's preview finding (#253), whatever its numbers."""
    if summary.get("fidelity") != "sketch":
        return []
    ran = summary["replications"]
    asked = summary.get("replications_requested", ran)
    if "partial" in summary:  # stopped early (#813): what the furthest option finished
        ran = max(summary["partial"]["finished"].values())
    text = (
        f"A sketch preview: {ran:,} replications of the {asked:,} asked for, so these numbers "
        "are rough. Run at Standard fidelity for the answer."
    )
    evidence: dict[str, JsonValue] = {"replications": ran, "replications_requested": asked}
    return [Finding("sketch_preview", "info", None, None, text, evidence)]


def _no_answer(summary: Mapping[str, Any]) -> list[Finding]:
    """That the run gives no answer, when its numbers depend on the length of its step."""
    for warning in summary.get("warnings", ()):
        if warning["code"] == "W212":
            text = (
                "The numbers depend on the length of the step, so this run gives no answer yet. "
                "Its warning says what to change."
            )
            evidence = {"warning": "W212", "path": warning["path"], "message": warning["message"]}
            return [Finding("no_answer", "warning", None, None, text, evidence)]
    return []


def find(
    summary: Mapping[str, Any],
    model: Model,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    key_measure: KeyMeasure | None = None,
) -> list[Finding]:
    """The findings of a finished run, from its ``summary.json`` and the model that ran, in
    the fixed order of the module docstring. ``key_measure`` is that of the template the model
    was made from. ``summary`` is read, never changed."""
    found: list[Finding] = []
    if model.program is not None:
        return [
            *_plan_answer(summary, model, key_measure),
            *_program_result(summary, model),
            *_plan_scenarios(summary),
        ]
    if model.domain == "routing":
        return _routes_answer(summary, key_measure) + _routes_result(summary)
    if solved_once(model):  # what its answer holds is its domain's
        return []
    if no_answer := _no_answer(summary):
        return no_answer
    found += _sketch_preview(summary)
    units = _Units.of(summary)
    scenarios: Mapping[str, Mapping[str, Any]] = summary["scenarios"]
    unstable = {
        scenario: _unstable(scenario, results, summary, model)
        for scenario, results in scenarios.items()
    }
    searched = _search_results(summary, model, units, unstable)
    found += searched
    if not searched:
        for scenario, results in scenarios.items():
            found += _answer(scenario, results["metrics"], model, units, key_measure)
    for scenario, results in scenarios.items():
        found += unstable[scenario]
        found += _lost_items(scenario, results, _period(summary), model)
        found += _below_zero(scenario, results, model)
        found += _left_inside(scenario, results, summary, model, bool(unstable[scenario]))
    for scenario, results in scenarios.items():
        metrics: Metrics = results["metrics"]
        found += _bottleneck(scenario, metrics, model, thresholds, units)
        found += _idle_capacity(scenario, metrics, model, thresholds)
        found += _pool_use(scenario, metrics, model, thresholds)
        if not unstable[scenario]:
            found += _the_busiest(scenario, metrics, model, thresholds)
        found += _not_enough_runs(scenario, metrics, model, thresholds, units)
    for pair in summary["differences"]:
        found += _cannot_tell_apart(summary, pair, scenarios, model, thresholds)
    return found
