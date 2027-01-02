"""One replication of one scenario, from the engine input alone.

``run_replication(engine_input, scenario, replication, should_stop)`` builds the blocks of
the scenario on a fresh SimPy environment, gives each component its own stream
``<seed>:<replication>:<component id>`` (spec 1 "Random streams"; the scenario does not
enter the key, so scenarios share streams), starts the sources in component order, and
runs every event due before the end of the run. An event due exactly at the end does not
run (spec 2 "Simultaneous events"): the loop stops when the next event is not before the
end, as ``env.run(until=length)`` does, since nothing scheduled after its call can be due
before its stop event at that instant.

The loop asks ``should_stop`` every ``STOP_CHECK_EVENTS`` steps, a step being an event
run or a sample taken, so that a run sampled densely between events, or after the last one,
also stops quickly; the item transfers inside one event ask it too (``Transfers``), so a
run whose items circle zero-time blocks stops as well. It returns ``None`` when
``should_stop`` says yes. Otherwise it returns
an ``Outcome``: the rows of the ``replications`` table for this replication,
``(metric, value, unit)`` in component order, each type's metrics in spec 2 order, then
``model.wip.mean``; and the samples of the ``timeseries`` table as arrays (``Samples``).

Time series (spec 2 "Statistic definitions"): ``TimeSeries`` records each block's
``levels()`` and ``model.wip`` at k times ``record_interval`` for every k with that time
before the end, from 0 s; a time short of the end by less than ``ROUNDING`` times the interval
counts as the end. The loop records a sample once the next event is due after its time, so
a sample is the value after every event due at its instant; samples left when no event is
due before the end are recorded after the loop. Recording schedules no event and draws no
random number, so it cannot change any other result.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, NamedTuple, TypeAlias

import numpy as np
import simpy

from ithax.engines.adapter import RunIssue
from ithax.engines.pool import Task
from ithax.engines.process.blocks import (
    BLOCK_TYPES,
    INSTANT_STEP_LIMIT,
    Block,
    Context,
    InstantCounter,
    Stopped,
    Transfers,
    ZeroTimeLoop,
)
from ithax.engines.process.item_expressions import NoAnswer
from ithax.engines.process.statistics import TimeWeighted, Window
from ithax.model.catalogue import (
    MEASURE_KINDS,
    MODEL_METRICS,
    PROCESS_TYPES,
    MeasureKind,
    SettingKind,
    SettingSpec,
    component_metrics,
    measure_kind,
)
from ithax.model.issues import Issue, pointer
from ithax.model.streams import generator_for
from ithax.model.units import Dimension

__all__ = [
    "ROUNDING",
    "SERIES_UNIT",
    "STOP_CHECK_EVENTS",
    "UNITS",
    "Outcome",
    "Row",
    "Samples",
    "Task",
    "TimeSeries",
    "build_blocks",
    "run_replication",
]

#: One row of the ``replications`` table without its scenario and replication.
Row: TypeAlias = tuple[str, float, str]


@dataclass(frozen=True, eq=False)
class Samples:
    """One replication's part of the ``timeseries`` table: the value of each of ``metrics``
    (a row of ``values``) at each of ``times_s`` (its columns), in ``SERIES_UNIT``."""

    metrics: tuple[str, ...]
    times_s: np.ndarray
    values: np.ndarray

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, Samples)
            and self.metrics == other.metrics
            and np.array_equal(self.times_s, other.times_s)
            and np.array_equal(self.values, other.values)
        )

    __hash__ = None  # type: ignore[assignment]


class Outcome(NamedTuple):
    """What one replication gives: its ``replications`` rows and ``timeseries`` samples."""

    rows: list[Row]
    series: Samples


#: How many steps (events run and samples taken) between two calls of ``should_stop``.
STOP_CHECK_EVENTS = 1024

#: The ``unit`` of each kind of measure (spec 1 "Tables for the ``process`` domain").
UNITS: Mapping[MeasureKind, str] = MappingProxyType(
    {MeasureKind.TIME: "s", MeasureKind.RATE: "1/s", MeasureKind.NUMBER: "1"}
)


def build_blocks(
    scenario: Mapping[str, Any],
    connections: list[Mapping[str, str]],
    context: Context,
    seed: int,
    replication: int,
) -> list[Block]:
    """The scenario's blocks, connected and bound to the blocks they name, each with its own
    stream."""
    blocks: dict[str, Block] = {}
    for component in scenario["components"]:
        component_id = component["id"]
        block_type = BLOCK_TYPES[component["type"]]
        blocks[component_id] = block_type(
            component_id,
            component["settings"],
            context,
            generator_for(seed, replication, component_id),
        )
    for connection in connections:
        origin, port = connection["from"].split(".", 1)
        destination, inlet = connection["to"].split(".", 1)
        blocks[origin].connect(port, blocks[destination].inlet(inlet))
    for block in blocks.values():
        block.bind(blocks)
    return list(blocks.values())


#: The ``unit`` of every time-series value: each is a number of items or a fraction.
SERIES_UNIT = UNITS[MeasureKind.NUMBER]


#: A sample time short of the end by less than this fraction of ``record_interval`` counts
#: as the end (spec 2 "Statistic definitions"): 200 times (29 s / 200) is just below 29 s.
ROUNDING = 1e-9


class TimeSeries:
    """The samples of one replication's time-persistent statistics."""

    def __init__(self, blocks: Sequence[Block], context: Context, interval: float) -> None:
        self._blocks = blocks
        self._context = context
        self._interval = interval
        self._last = context.window.end - ROUNDING * interval
        self._count = 0
        #: The time of the next sample, k times the interval (multiplied, not summed, so
        #: that no rounding error builds up); infinite when no sample is left. The first,
        #: at 0 s, is always taken.
        self.next_time = 0.0
        # Every sample's time, and its values one sample after another; a block has the same
        # ``levels()``, in the same order, at every one.
        self._times = array("d")
        self._values = array("d")

    def record(self, time: float) -> None:
        """Records every metric's value now, as the sample at ``time``."""
        self._times.append(time)
        for block in self._blocks:
            self._values.extend(block.levels().values())
        self._values.append(self._context.wip.value)

    def advance(self) -> None:
        """Records the next sample and moves on to the one after."""
        self.record(self.next_time)
        self._count += 1
        following = self._count * self._interval
        self.next_time = following if following < self._last else math.inf

    def samples(self) -> Samples:
        """The samples: the blocks' metrics in component order, then the model's work in
        progress."""
        names = [f"{block.id}.{measure}" for block in self._blocks for measure in block.levels()]
        metrics = (*names, "model.wip")
        values = np.array(self._values).reshape(len(self._times), len(metrics))
        return Samples(metrics, np.array(self._times), values.T)


#: The times that a block waits for again and again, beside its distributions of times.
_REPEATED = ("period", "review_period", "shift", "timeout", "age")


def _too_short(settings: Mapping[str, Any], specs: Iterable[SettingSpec], step: float) -> str:
    """The first of a block's repeated times that is above 0 and at most ``step``, as its
    settings name it (``arrival_rate.period``), or nothing."""
    for spec in specs:
        value = settings.get(spec.name)
        if value is None:
            continue
        longest = 0.0
        if spec.kind is SettingKind.DISTRIBUTION and spec.dimension is Dimension.TIME:
            times = (value[name] for name in value if name not in ("dist", "shape", "values"))
            longest = max((*times, *value.get("values", ())))
        elif spec.name in _REPEATED and isinstance(value, int | float):
            longest = value
        elif spec.fields and isinstance(value, Mapping):
            inner = _too_short(value, spec.fields, step)
            if inner:
                return f"{spec.name}.{inner}"
        if 0.0 < longest <= step:
            return spec.name
    return ""


def _shortest_time(components: Sequence[Mapping[str, Any]], end: float) -> tuple[str, str] | None:
    """The first block with a repeated time that the clock of a run to ``end`` cannot tell from
    nothing, and the setting that gives it (#1057)."""
    for component in components:
        specs = PROCESS_TYPES[component["type"]].settings
        setting = _too_short(component["settings"], specs, math.ulp(end))
        if setting:
            return component["id"], setting
    return None


def zero_time_issue(
    at: float, scenario: str, replication: int, short: tuple[str, str] | None = None
) -> Issue:
    """E196 (#74): more than ``INSTANT_STEP_LIMIT`` events and moves happened at the
    instant ``at`` without time passing, so items circle blocks that take no time, or the
    block and setting of ``short`` give a time too short for the clock (#1057)."""
    why = "so items circle blocks that take no time"
    hint = (
        "Give a block on the loop a time above zero (a service, delay or lead time), or "
        "route the items out of the loop."
    )
    if short is not None:  # which of the two it is cannot be told from the steps
        named = f"the '{short[1]}' of '{short[0]}'"
        why += (
            ", or a block waits again and again for a time too short for the clock of this "
            f"run: {named} is"
        )
        hint = f"Make {named} longer. {hint}"
    return Issue(
        code="E196",
        component=None,
        path="",
        message=(
            f"The run was stopped: more than {INSTANT_STEP_LIMIT:,} events happened at "
            f"{at:g} s of replication {replication + 1} of scenario '{scenario}' without "
            f"time passing, {why}."
        ),
        hint=hint,
    )


def no_answer_issue(
    none: NoAnswer, scenario: Mapping[str, Any], replication: int, at: float
) -> Issue:
    """E503 (#1168): an expression has no usable number for an item that came to its block."""
    index = next(i for i, each in enumerate(scenario["components"]) if each["id"] == none.block)
    written = scenario["components"][index]["settings"]
    for key in none.place:
        written = written[key]
    return Issue(
        code="E503",
        component=none.block,
        path=pointer("components", index, "params", *none.place),
        message=(
            f"The run was stopped: at {at:g} s of replication {replication + 1} of scenario "
            f"'{scenario['id']}', the '{'/'.join(none.place)}' of '{none.block}', "
            f"'{written['text']}', has no answer for an item: {none.why}."
        ),
        hint=(
            "Check the item's attributes, which are 0 where nothing gives them, and keep such an "
            "item out, as in if_then_else(size > 0, 1 / size, 0)."
        ),
    )


def run_replication(
    engine_input: Mapping[str, Any],
    scenario: int,
    replication: int,
    should_stop: Callable[[], bool],
) -> Outcome | None:
    """Runs replication ``replication`` of the scenario at index ``scenario``."""
    experiment = engine_input["experiment"]
    window = Window(warmup=float(experiment["warmup"]), end=float(experiment["length"]))
    env = simpy.Environment()
    counter = InstantCounter(env, window.end)
    context = Context(
        env=env,
        window=window,
        wip=TimeWeighted(window),
        transfers=Transfers(should_stop, counter),
    )
    blocks = build_blocks(
        engine_input["scenarios"][scenario],
        engine_input["connections"],
        context,
        int(experiment["seed"]),
        replication,
    )
    series = TimeSeries(blocks, context, float(experiment["record_interval"]))
    for block in blocks:
        block.start()
    steps = 0  # events run and samples taken

    def stopped() -> bool:
        nonlocal steps
        steps += 1
        return (steps - 1) % STOP_CHECK_EVENTS == 0 and should_stop()

    while env.peek() < window.end:
        while series.next_time < env.peek():
            if stopped():
                return None
            series.advance()
        if stopped():
            return None
        try:
            env.step()
            counter.tick()
        except Stopped:  # items circling blocks that take no time; see ``Transfers``
            return None
        except ZeroTimeLoop as loop:
            chosen = engine_input["scenarios"][scenario]
            short = _shortest_time(chosen["components"], window.end)
            raise RunIssue(zero_time_issue(loop.at, chosen["id"], replication, short)) from None
        except NoAnswer as none:
            chosen = engine_input["scenarios"][scenario]
            raise RunIssue(no_answer_issue(none, chosen, replication, env.now)) from None
    while series.next_time < window.end:
        if stopped():
            return None
        series.advance()
    return Outcome(_rows(engine_input["scenarios"][scenario], blocks, context), series.samples())


def _rows(scenario: Mapping[str, Any], blocks: Sequence[Block], context: Context) -> list[Row]:
    """The replication's summary rows: each block's metrics in catalogue order, then the
    model's work in progress."""
    rows: list[Row] = []
    for component, block in zip(scenario["components"], blocks, strict=True):
        measures = block.metrics()
        for measure in component_metrics(PROCESS_TYPES[component["type"]], component["settings"]):
            kind = measure_kind(measure)
            assert kind is not None  # the catalogue names no other (its test)
            unit = UNITS[kind]
            rows.append((f"{block.id}.{measure}", measures[measure], unit))
    wip = context.wip
    inside = {"wip.mean": wip.mean(), "wip.start": wip.start(), "wip.end": wip.value}
    rows += [(f"model.{at}", inside[at], UNITS[MEASURE_KINDS[at]]) for at in MODEL_METRICS]
    return rows
