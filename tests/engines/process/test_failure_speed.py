"""A failure that slows a unit (spec 2 "Failure"; #356, D11; judge decision on #359,
``docs/decisions/2026-12-04-m19-format-shapes.md`` section 5).

With ``speed`` above 0 a failure slows a unit to that fraction of its rate until the
repair instead of stopping it: nothing is suspended, a service in progress keeps its
remaining work at the new rate, a free full-speed unit is taken before a slowed one, and
the slowed time counts as failed for ``availability``.
"""

import math
from fractions import Fraction
from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, constant, metrics_of_model, recorder

from ithax.engines.process.blocks import Item, Server
from ithax.model.exact import reported
from ithax.model.migration import FORMAT_VERSION
from ithax.model.streams import generator_for


def source(every: str, count: int) -> dict[str, Any]:
    params = {"interarrival": constant(every), "max_items": count}
    return {"id": "arrivals", "type": "source", "params": params}


def server(service: str, capacity: int = 1) -> dict[str, Any]:
    params = {"capacity": capacity, "service": constant(service)}
    return {"id": "till", "type": "server", "params": params}


def slowing(up: str, down: str, speed: float, **settings: Any) -> dict[str, Any]:
    params = {
        "target": "till",
        "time_to_failure": constant(up),
        "time_to_repair": constant(down),
        "speed": speed,
        **settings,
    }
    return {"id": "wear", "type": "failure", "params": params}


SINK = {"id": "exit", "type": "sink", "params": {}}
LINE = [("arrivals.out", "till.in"), ("till.out", "exit.in")]


def run(make_model: ModelMaker, *components: dict[str, Any], length: str) -> dict[str, float]:
    model = make_model(list(components), LINE, length=length, format_version=FORMAT_VERSION)
    return metrics_of_model(model)


def test_a_service_in_progress_keeps_its_remaining_work(make_model: ModelMaker) -> None:
    """One item served 10 s from 0 s; the unit slows to 0.5 over [4, 8) s: 4 s of work
    done, 2 s done slowly, 4 s left at full speed, so it leaves at 12 s."""
    metrics = run(
        make_model,
        source("1000 s", 1),
        server("10 s"),
        slowing("4 s", "4 s", 0.5),
        SINK,
        length="100 s",
    )
    assert metrics["exit.cycle_time.mean"] == 12.0


def test_a_free_full_speed_unit_is_taken_first(make_model: ModelMaker) -> None:
    """Capacity 2, both free when one slows to 0.25 at 1 s for 100 s; an item at 2 s takes
    the full-speed unit and leaves at 12 s; a second at 3 s takes the slowed one: 40 s."""
    metrics = run(
        make_model,
        {
            "id": "arrivals",
            "type": "source",
            "params": {
                "interarrival": constant("1 s"),
                "first_arrival": "2 s",
                "max_items": 2,
            },
        },
        server("10 s", capacity=2),
        slowing("1 s", "100 s", 0.25),
        SINK,
        length="60 s",
    )
    assert metrics["exit.cycle_time.mean"] == (10.0 + 40.0) / 2


def test_a_slowed_unit_counts_as_failed_for_availability(make_model: ModelMaker) -> None:
    """Up 30 s, slowed 10 s, over 400 s: available 0.75; nothing is suspended."""
    metrics = run(
        make_model,
        source("5 s", 80),
        server("1 s"),
        slowing("30 s", "10 s", 0.5),
        SINK,
        length="400 s",
    )
    assert metrics["till.availability"] == 0.75
    assert metrics["exit.count"] == 80.0


def test_a_free_slowed_unit_recovers_unused(make_model: ModelMaker) -> None:
    """Slowed over [10, 30) s with no item: the free slowed unit recovers at 30 s, and an
    item at 31 s is served 5 s at full speed."""
    metrics = run(
        make_model,
        {
            "id": "arrivals",
            "type": "source",
            "params": {"interarrival": constant("1 s"), "first_arrival": "31 s", "max_items": 1},
        },
        server("5 s"),
        slowing("10 s", "20 s", 0.5),
        SINK,
        length="100 s",
    )
    assert metrics["exit.cycle_time.mean"] == 5.0


def test_preventive_replacement_still_stops_the_unit(make_model: ModelMaker) -> None:
    """``speed`` applies to repair only: replaced at age 5 s for 5 s, the unit stops, and
    the item served 8 s from 0 s waits out [5, 10) s and leaves at 13 s."""
    metrics = run(
        make_model,
        source("1000 s", 1),
        server("8 s"),
        slowing(
            "100 s",
            "1 s",
            0.5,
            preventive={"age": "5 s", "duration": constant("5 s")},
        ),
        SINK,
        length="100 s",
    )
    assert metrics["exit.cycle_time.mean"] == 13.0


def test_a_speed_too_slow_for_a_float_end_keeps_its_work(make_model: ModelMaker) -> None:
    """Review of PR #390: served 6 s from 0 s, slowed to 5e-324 over [4, 8) s: its end
    at that speed is beyond the floats, yet its 2 s of work left go on at the repair, so
    it leaves at 10 s, before the next slowing at 12 s."""
    metrics = run(
        make_model,
        source("1000 s", 1),
        server("6 s"),
        slowing("4 s", "4 s", 5e-324),
        SINK,
        length="100 s",
    )
    assert metrics["exit.cycle_time.mean"] == 10.0


def test_the_unit_of_an_item_waiting_for_a_pool_slows(make_model: ModelMaker) -> None:
    """Review of PR #390: one pool unit, held by ``other``'s item over [0, 10) s; ``till``'s
    item seizes its only unit at 1 s and waits for the pool; the unit slows to 0.5 at 2 s
    for 100 s, so the 5 s service begun at 10 s ends at 20 s (19 s in the model)."""

    def once(name: str, first: str) -> dict[str, Any]:
        params = {"interarrival": constant("1000 s"), "first_arrival": first, "max_items": 1}
        return {"id": name, "type": "source", "params": params}

    components = [
        once("first", "0 s"),
        once("arrivals", "1 s"),
        {
            "id": "other",
            "type": "server",
            "params": {"capacity": 1, "service": constant("10 s"), "pool": "staff"},
        },
        {
            "id": "till",
            "type": "server",
            "params": {"capacity": 1, "service": constant("5 s"), "pool": "staff"},
        },
        {"id": "staff", "type": "resource_pool", "params": {"capacity": 1}},
        slowing("2 s", "100 s", 0.5),
        SINK,
    ]
    connections = [
        ("first.out", "other.in"),
        ("arrivals.out", "till.in"),
        ("other.out", "exit.in"),
        ("till.out", "exit.in"),
    ]
    model = make_model(components, connections, length="100 s", format_version=FORMAT_VERSION)
    assert metrics_of_model(model)["exit.cycle_time.mean"] == (10.0 + 19.0) / 2


def test_a_subnormal_work_survives_a_rescale(make_model: ModelMaker) -> None:
    """Review of PR #390: served 1e-323 s from 0 s, slowed to 0.5 over [5e-324, 1e-323) s:
    half of the 5e-324 s left is done slowly, an amount below the floats that rounding
    would lose; kept exactly, the item leaves at 1e-323 s, as the exact end rounds."""
    components = [
        source("1000 s", 1),
        server("1e-323 s"),
        slowing("5e-324 s", "5e-324 s", 0.5),
        SINK,
    ]
    model = make_model(
        components,
        LINE,
        length="2e-323 s",
        record_interval="1e-323 s",
        format_version=FORMAT_VERSION,
    )
    assert metrics_of_model(model)["exit.cycle_time.mean"] == 1e-323


def test_a_unit_slowed_then_stopped_counts_once_for_availability(
    make_context: ContextMaker,
) -> None:
    """Review of PR #390: on a capacity-2 server with both units serving, one process slows
    the item that started last, then another stops a unit, which suspends that same
    slowed item. One unit is still up at full speed, so ``availability`` stays 1 over the
    overlap, not 0."""
    context = make_context(0.0, 100.0)
    till = Server(
        "till",
        {"capacity": 2, "service": {"dist": "constant", "value": 50.0}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    till.connect("out", recorder(context))
    for _ in range(2):
        till.receive(Item(0.0, 0.0))
    context.env.run(until=1.0)
    till.degrade(0.5)
    till.fail()
    assert (till.failed, till.degraded) == (1, 1)
    assert till.up.value == 1.0


EXTREME_STARTS = [0.0, 5e-324, 1.0, 8e307, 1.7e308]
EXTREME_WORKS = [5e-324, 1e-300, 1.0, 1e308, math.inf]
EXTREME_SPEEDS = [5e-324, 1e-300, 0.5]


@pytest.mark.parametrize("start", EXTREME_STARTS)
@pytest.mark.parametrize("work", EXTREME_WORKS)
@pytest.mark.parametrize("speed", EXTREME_SPEEDS)
@pytest.mark.parametrize("slowed", ["before", "after"])
def test_a_hold_s_work_stays_finite_at_the_ends_of_the_floats(
    make_context: ContextMaker, start: float, work: float, speed: float, slowed: str
) -> None:
    """The class of review findings on PR #390 ("a hold's time and work lose range or
    precision"): a service of ``work`` begun at ``start``, its unit slowed to ``speed``
    before or after it begins, restored, stopped and repaired at that instant. Nothing
    raises, and the work left is at least 0 at each step, and finite for a finite work."""
    context = make_context(0.0, math.inf)
    if start > 0.0:
        context.env.run(until=start)
    till = Server(
        "till",
        {"capacity": 1, "service": {"dist": "constant", "value": work}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    till.connect("out", recorder(context))
    slow = till.degrade(speed) if slowed == "before" else None
    till.receive(Item(start, start))
    if slow is None:
        slow = till.degrade(speed)
    [hold] = till._serving.values()

    def left() -> float | Fraction:
        remaining = till._work_left(hold)
        assert remaining >= 0 and (math.isfinite(remaining) or work == math.inf)
        return remaining

    assert left() <= work
    till.restore(slow)
    left()
    till.fail()
    till.repair()
    left()


@pytest.mark.parametrize("start", [1.0, 1e10, 1e300])
@pytest.mark.parametrize("work", ["5e-324", "1e-300", "share"])
@pytest.mark.parametrize("speed", [5e-324, 0.5])
@pytest.mark.parametrize("instant", ["start", "mid"])
def test_a_slowed_hold_keeps_its_exact_work_left(
    make_context: ContextMaker, start: float, work: str, speed: float, instant: str
) -> None:
    """Review of PR #390, the class "a hold's time and work lose range or precision": a
    service of ``work`` begun at ``start`` (a work too small to move the end, or a share of
    the start that can), slowed at its start or half-way through. The work left is the
    stored work less the elapsed time, exactly, not read back from a rounded end; and the
    end is that work at the new speed, rounded once (5e-324 s from 1 at 5e-324 ends at 2)."""
    served = start * 2.0**-20 if work == "share" else float(work)
    context = make_context(0.0, math.inf)
    context.env.run(until=start)
    till = Server(
        "till",
        {"capacity": 1, "service": {"dist": "constant", "value": served}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    till.connect("out", recorder(context))
    till.receive(Item(start, start))
    at = float(Fraction(start) + Fraction(served) / 2) if instant == "mid" else start
    if at > start:
        context.env.run(until=at)
    [hold] = till._serving.values()
    till.degrade(speed)
    left = Fraction(served) - (Fraction(at) - Fraction(start))
    assert till._work_left(hold) == left
    ends = reported(Fraction(at) + left / Fraction(speed))
    assert hold.ends == (math.inf if ends is None else ends)
    if (start, served, speed) == (1.0, 5e-324, 5e-324):
        assert hold.ends == 2.0


def test_a_slowed_service_ends_at_its_exact_end_and_counts_before_the_run_end(
    make_context: ContextMaker,
) -> None:
    """Review of PR #390: a 0.01 s service begun at 0.02 on a unit slowed to 0.3 ends at
    0.05333333333333334, the exact end rounded once, which lies after the exact end.
    Scheduled as ``end - now`` from 0.02 it fired one float later, so a run ending there
    lost the item. No delay from 0.02 reaches that float; the service ends at the latest
    time SimPy can reach before it, so the item is in a run that ends there."""
    end = 0.05333333333333334
    context = make_context(0.0, math.inf)
    context.env.run(until=0.02)
    till = Server(
        "till",
        {"capacity": 1, "service": {"dist": "constant", "value": 0.01}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    out = recorder(context)
    till.connect("out", out)
    till.degrade(0.3)
    till.receive(Item(0.02, 0.02))
    assert Fraction(0.02) + Fraction(0.01) / Fraction(0.3) < Fraction(end)
    context.env.run(until=end)
    assert out.times == [math.nextafter(end, 0.0)]


@pytest.mark.parametrize("slowed", ["never", "before", "after"])
@pytest.mark.parametrize("stopped", [False, True])
def test_an_infinite_work_never_ends_through_slowing_stops_and_repairs(
    make_context: ContextMaker, slowed: str, stopped: bool
) -> None:
    """Review of PR #390: a sample can be infinite and has no exact value. The hold of an
    infinite work never ends: its unit slowed before or after it begins, stopped by a
    failure and repaired, and restored; nothing raises, the work left stays infinite, and
    the item never leaves."""
    context = make_context(0.0, math.inf)
    till = Server(
        "till",
        {"capacity": 1, "service": {"dist": "constant", "value": math.inf}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    out = recorder(context)
    till.connect("out", out)
    slow = till.degrade(0.5) if slowed == "before" else None
    till.receive(Item(0.0, 0.0))
    [hold] = till._serving.values()
    context.env.run(until=1.0)
    if slowed == "after":
        slow = till.degrade(0.5)
    assert till._work_left(hold) == math.inf
    if stopped:
        till.fail()
        context.env.run(until=2.0)
        till.repair()
    if slow is not None:
        till.restore(slow)
    context.env.run(until=1e300)
    assert till._work_left(hold) == math.inf
    assert out.items == []


def test_a_service_that_draws_infinity_runs_to_the_end(make_model: ModelMaker) -> None:
    """Review of PR #390: an exponential service of mean 1e308 s draws infinity (seed 14's
    first draw), with no failure at all. The replication runs to its end, as before #356;
    the item in service never leaves."""
    assert generator_for(14, 0, "till").exponential(1e308) == math.inf
    params = {"capacity": 1, "service": {"dist": "exponential", "mean": "1e308 s"}}
    till = {"id": "till", "type": "server", "params": params}
    model = make_model(
        [source("1 s", 5), till, SINK],
        LINE,
        length="100 s",
        seed=14,
        format_version=FORMAT_VERSION,
    )
    assert metrics_of_model(model)["exit.count"] == 0


def test_a_slowed_unit_holding_a_blocked_item_is_down(make_context: ContextMaker) -> None:
    """Review of PR #390: a capacity-1 server whose item has finished but is blocked
    downstream; its unit slows, and no failure stops it. The only unit is slowed, so
    ``availability`` reads 0: it is not inferred from the free capacity, which is 0 here."""
    context = make_context(0.0, 100.0)
    till = Server(
        "till",
        {"capacity": 1, "service": {"dist": "constant", "value": 1.0}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    till.connect("out", recorder(context, open=False))
    till.receive(Item(0.0, 0.0))
    context.env.run(until=2.0)
    till.degrade(0.5)
    assert (till.failed, till.degraded, till.up.value) == (0, 1, 0.0)


def _check_units(till: Server) -> None:
    """Each unit's own state, tallied apart from the availability the server tracks: every
    slowed unit is free, on a hold, or stopped, once; a slowed unit also stopped is one on a
    broken hold or one marked stopped; availability is 1 exactly while some unit is neither
    stopped nor slowed."""
    stopped = [down.slow for down in till._out if down.hold is None and down.slow is not None]
    broken = [down.hold for down in till._out if down.hold is not None]
    slows = [*till._slow_free, *stopped]
    held = [hold.slow for hold in (*till._serving.values(), *broken, *till._done.values())]
    held += [hold.slow for hold in till._reserving.values()]
    attached = [slow for slow in held if slow is not None and slow not in stopped]
    assert len(set(map(id, slows + attached))) == len(slows) + len(attached) == till.degraded
    both = sum(1 for hold in broken if hold.slow is not None) + sum(
        1 for slow in stopped if slow.down is not None
    )
    assert 0 <= both <= min(till.failed, till.degraded)
    # A slowed unit is marked stopped only while free (#786).
    assert all(slow.hold is None for slow in stopped)
    down = till.failed + till.degraded - both
    assert till.up.value == (1.0 if down < till.capacity else 0.0)
    assert len(till._out) == till.failed
    assert all(hold.down is None for hold in till._serving.values())
    assert till.busy == len(till._serving) + len(till._done)
    assert till.held == till.busy + len(till._reserving)
    assert not till.waiting or till.held >= till.available


@pytest.mark.parametrize("seed", range(40))
def test_the_units_match_a_per_unit_tally_through_random_steps(
    make_context: ContextMaker, seed: int
) -> None:
    """The check for the next availability finding (reviews of PR #390): a capacity-3
    server driven through a random interleaving of arrivals, shifts, a blocked or open
    downstream, slowdowns, restorations, stops and repairs; after every step the
    availability it tracks matches the per-unit tally, the units in use and the busy ones
    are those of the items on units that are not failed, and no item waits while an
    available unit is free (#786)."""
    import random

    rng = random.Random(seed)  # a test's own choices, not the product's draws
    context = make_context(0.0, 1e6)
    till = Server(
        "till",
        {"capacity": 3, "service": {"dist": "constant", "value": 3.0}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = till.has_schedule = True
    out = recorder(context)
    till.connect("out", out)
    slows: list[Any] = []
    stops = 0
    for _ in range(60):
        step = rng.choice(["arrive", "shift", "block", "slow", "restore", "stop", "repair", "wait"])
        if step == "arrive":
            till.receive(Item(till.now, till.now))
        elif step == "shift":
            till.set_scheduled(rng.randint(0, 3))
        elif step == "block":
            out.open = not out.open
            if out.open:
                context.transfers.run(out.space_freed)
        elif step == "slow":
            slows.append(till.degrade(rng.choice([0.25, 0.5])))
        elif step == "restore" and slows:
            till.restore(slows.pop(rng.randrange(len(slows))))
        elif step == "stop":
            till.fail()
            stops += 1
        elif step == "repair" and stops:
            till.repair()
            stops -= 1
        context.env.run(until=till.now + rng.choice([0.5, 1.0, 2.5]))
        _check_units(till)
