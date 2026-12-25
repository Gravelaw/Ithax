"""A pool's absenteeism (spec 2 "Absenteeism"; #782; spec 5 "People in models" (a)).

At the start of each shift the pool draws, from its own stream, how many of the shift's
units are absent for all of it. The shifts are those of the schedule that targets the pool,
or, without one, shifts of length ``shift`` one after another from time 0. A unit in use when
a shift starts with fewer units finishes its item, as when a schedule's capacity falls.
"""

from collections.abc import Callable
from typing import Any

import numpy
import pytest
from conftest import (
    ContextMaker,
    ModelMaker,
    constant,
    metrics_of_model,
    series_of_model,
)

from ithax.engines.process import replication
from ithax.engines.process.blocks import MOST_DRAWN, Block, Context, ResourcePool, Schedule
from ithax.model.migration import FORMAT_VERSION
from ithax.model.streams import generator_for

HOUR = 3600.0
Rolled = Callable[..., None]
LINE = [("arrivals.out", "till.in"), ("till.out", "exit.in")]


class Rolls(numpy.random.Generator):
    """A stream whose binomial draws are given, and which records what was asked."""

    def __init__(self, *absent: int) -> None:
        super().__init__(numpy.random.PCG64(0))
        self.absent = list(absent)
        self.asked: list[tuple[int, float]] = []

    def binomial(self, n: Any, p: Any, size: Any = None) -> Any:
        self.asked.append((n, p))
        return self.absent.pop(0)


@pytest.fixture
def rolled(monkeypatch: pytest.MonkeyPatch) -> Rolled:
    """Gives the pool ``staff`` of a whole replication the draws named."""

    def give(*absent: int) -> None:
        def stream(seed: int, number: int, name: str) -> numpy.random.Generator:
            return Rolls(*absent) if name == "staff" else generator_for(seed, number, name)

        monkeypatch.setattr(replication, "generator_for", stream)

    return give


def levels(
    context: Context, capacity: int, rng: numpy.random.Generator, **setting: Any
) -> tuple[ResourcePool, list[tuple[float, int]]]:
    """A pool with ``absenteeism``, and every (time, available units) it is set to."""
    seen: list[tuple[float, int]] = []

    class Watched(ResourcePool):
        def set_scheduled(self, capacity: int) -> None:
            super().set_scheduled(capacity)
            seen.append((self.now, self.available))

    settings = {"capacity": capacity, "absenteeism": setting}
    return Watched("staff", settings, context, rng), seen


def schedule(context: Context, *shifts: tuple[float, float, int]) -> Schedule:
    listed = [
        {"start": start * HOUR, "end": end * HOUR, "capacity": units}
        for start, end, units in shifts
    ]
    settings = {"target": "staff", "period": 24 * HOUR, "shifts": listed}
    return Schedule("rota", settings, context, generator_for(0, 0, "rota"))


def run(context: Context, *blocks: Block, hours: float) -> None:
    named = {block.id: block for block in blocks}
    for block in blocks:
        block.bind(named)
    for block in blocks:
        block.start()
    context.env.run(until=hours * HOUR)


def test_without_a_schedule_each_shift_of_the_set_length_is_drawn(
    make_context: ContextMaker,
) -> None:
    context = make_context(0.0, 24 * HOUR)
    rolls = Rolls(1, 0, 3)
    pool, seen = levels(context, 3, rolls, probability=0.2, shift=8 * HOUR)
    run(context, pool, hours=24)
    assert seen == [(0.0, 2), (8 * HOUR, 3), (16 * HOUR, 0)]
    assert rolls.asked == [(3, 0.2)] * 3
    assert pool.available_units.mean() == pytest.approx(5 / 3)


def test_a_shift_is_a_day_when_no_length_is_given(make_context: ContextMaker) -> None:
    context = make_context(0.0, 72 * HOUR)
    pool, seen = levels(context, 3, Rolls(0, 1, 2), probability=0.2)
    run(context, pool, hours=72)
    assert [time / HOUR for time, _ in seen] == [0, 24, 48]


def test_a_schedule_s_shifts_are_the_shifts(make_context: ContextMaker) -> None:
    """Two shifts of 3 that touch are two draws, of the units on shift, not of the pool's 5;
    a shift of more than the pool's units is one of 5; the gap draws nothing."""
    context = make_context(0.0, 32 * HOUR)
    rolls = Rolls(1, 0, 2, 3)
    pool, seen = levels(context, 5, rolls, probability=0.5)
    rota = schedule(context, (0, 8, 3), (8, 16, 3), (18, 24, 9))
    run(context, pool, rota, hours=32)
    hours = [(time / HOUR, units) for time, units in seen]
    assert hours == [(0, 2), (8, 3), (16, 0), (18, 3), (24, 0)]
    assert rolls.asked == [(3, 0.5), (3, 0.5), (5, 0.5), (3, 0.5)]


def test_a_shift_as_long_as_the_period_is_drawn_every_period(make_context: ContextMaker) -> None:
    context = make_context(0.0, 72 * HOUR)
    pool, seen = levels(context, 4, Rolls(1, 0, 2), probability=0.5)
    run(context, pool, schedule(context, (0, 24, 4)), hours=72)
    assert [(time / HOUR, units) for time, units in seen] == [(0, 3), (24, 4), (48, 2)]


def test_the_mean_available_capacity_is_capacity_times_one_less_p(
    make_context: ContextMaker,
) -> None:
    """20,000 shifts of 6 units at p = 0.15: mean 5.1, one shift's sd sqrt(6 x 0.15 x 0.85)."""
    shifts = 20_000
    context = make_context(0.0, shifts * HOUR)
    pool, _ = levels(context, 6, generator_for(3, 0, "staff"), probability=0.15, shift=HOUR)
    run(context, pool, hours=shifts)
    error = (6 * 0.15 * 0.85 / shifts) ** 0.5
    assert abs(pool.available_units.mean() - 6 * 0.85) <= 3 * error


def line(absenteeism: dict[str, Any] | None, exponential: bool = False) -> list[dict[str, Any]]:
    """Four items at 0 s into a server of 2 units and a pool of 2, 5 h an item."""
    pool: dict[str, Any] = {"capacity": 2}
    if absenteeism is not None:
        pool["absenteeism"] = absenteeism
    service: dict[str, Any] = constant("5 h")
    source: dict[str, Any] = {"interarrival": constant("0 s"), "max_items": 4}
    if exponential:
        service = {"dist": "exponential", "mean": "50 s"}
        source = {"interarrival": {"dist": "exponential", "mean": "40 s"}}
    return [
        {"id": "arrivals", "type": "source", "params": source},
        {
            "id": "till",
            "type": "server",
            "params": {"capacity": 2, "service": service, "pool": "staff"},
        },
        {"id": "staff", "type": "resource_pool", "params": pool},
        {"id": "exit", "type": "sink", "params": {}},
    ]


def test_a_unit_in_use_finishes_its_item_when_the_shift_changes(
    make_model: ModelMaker, rolled: Rolled
) -> None:
    """Both units there from 0 h, one from 8 h, both from 16 h. Items 1 and 2 run 0 to 5 h, 3
    and 4 from 5 to 10 h, across the change at 8 h, which stops neither: all leave by 10 h.
    Of the 2 + 1 units in [0, 16) h, 24 unit-hours, busy ones count up to those there:
    2 x 8 h + 1 x 2 h."""
    rolled(0, 1, 0)
    model = make_model(
        line({"probability": 0.5, "shift": "8 h"}),
        LINE,
        length="16 h",
        format_version=FORMAT_VERSION,
    )
    metrics = metrics_of_model(model)
    assert metrics["exit.count"] == 4
    assert metrics["exit.cycle_time.mean"] == 7.5 * HOUR
    assert metrics["staff.utilization"] == pytest.approx(18 / 24)


def test_an_item_waits_for_the_shift_that_brings_a_unit(
    make_model: ModelMaker, rolled: Rolled
) -> None:
    """Nobody there from 0 h; both from 8 h, when two items start at that instant."""
    rolled(2, 0)
    model = make_model(
        line({"probability": 0.5, "shift": "8 h"}),
        LINE,
        length="14 h",
        format_version=FORMAT_VERSION,
        record_interval="1 h",
    )
    metrics = metrics_of_model(model)
    assert metrics["exit.count"] == 2
    assert metrics["exit.cycle_time.mean"] == 13 * HOUR
    assert dict(series_of_model(model)["staff.utilization"])[4 * HOUR] == 0.0


def test_a_pool_without_the_setting_draws_nothing(make_context: ContextMaker) -> None:
    context = make_context(0.0, 100 * HOUR)
    rng = generator_for(7, 0, "staff")
    pool = ResourcePool("staff", {"capacity": 2}, context, rng)
    run(context, pool, schedule(context, (0, 8, 2), (8, 16, 1)), hours=100)
    assert rng.bit_generator.state == generator_for(7, 0, "staff").bit_generator.state


def test_the_setting_changes_no_other_block_s_draws(make_model: ModelMaker) -> None:
    """With nobody ever absent the run is the one without the setting: the pool's draws come
    from its own stream."""
    absent = {"probability": 0, "shift": "1 h"}
    settings = {"length": "50 h", "format_version": FORMAT_VERSION}
    without = metrics_of_model(make_model(line(None, True), LINE, **settings))
    given = metrics_of_model(make_model(line(absent, True), LINE, **settings))
    assert given == pytest.approx(without, rel=1e-12)


@pytest.mark.parametrize("units", [MOST_DRAWN, MOST_DRAWN + 1, 10**30])
def test_a_pool_beyond_one_draw_s_units_is_drawn_too(
    make_context: ContextMaker, units: int
) -> None:
    """numpy draws at most 2^63 - 1 units, and a model's capacity has no such limit."""
    context = make_context(0.0, HOUR)
    pool, seen = levels(context, units, generator_for(1, 0, "staff"), probability=0.25)
    run(context, pool, hours=1)
    [(_, there)] = seen
    assert there / units == pytest.approx(0.75, abs=1e-6)
