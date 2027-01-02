"""Item types on a server and a sink: service times, set-ups and results of their own (spec 2
"Item types"; #1164). Every case is worked out by hand with constant times."""

import math
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, constant, metrics_of_model, recorder

from ithax.engines.process.blocks import Context, Item, ResourcePool, Server, Sink
from ithax.model.streams import generator_for

BREAD, CAKE, OTHER = 1.0, 2.0, 9.0


def every(seconds: float) -> dict[str, Any]:
    return {"dist": "constant", "value": seconds}


def made(product: float, arrived: float = 0.0) -> Item:
    return Item(arrived, arrived, attributes={"product": product})


def oven(context: Context, types: dict[str, Any], **settings: Any) -> Server:
    """10 s a service; bread is 1 and cake is 2 by the attribute ``product``."""
    each = {"bread": {"equals": 1}, "cake": {"equals": 2}}
    for name, own in types.pop("each", {}).items():
        each[name] |= own
    params = {
        "capacity": 1,
        "service": every(10.0),
        "types": {"attribute": "product", "each": each, **types},
        **settings,
    }
    return Server("oven", params, context, generator_for(1, 0, "oven"))


def _done(_result: object) -> None:
    """What a callback gives back, which SimPy has no use for."""


def at(context: Context, time: float, act: Callable[[], object]) -> None:
    context.env.timeout(time).callbacks.append(lambda _event: _done(act()))


def comes(context: Context, server: Server, *items: tuple[float, float]) -> None:
    """Each item, as the time it comes at and its type."""
    for time, product in items:
        at(context, time, partial(server.receive, made(product, time)))


def ends(
    context: Context, server: Server, products: list[float], until: float = 1000.0
) -> list[float]:
    """When items that all come at time 0 leave, in that order."""
    out = recorder(context)
    server.connect("out", out)
    for product in products:
        server.receive(made(product))
    context.env.run(until=until)
    return out.times


def test_each_type_has_its_own_service_time(make_context: ContextMaker) -> None:
    """Bread takes 4 s; cake has none of its own and an item of neither type neither: 10 s."""
    context = make_context(0.0, 1000.0)
    server = oven(context, {"each": {"bread": {"service": every(4.0)}}})
    assert ends(context, server, [BREAD, CAKE, OTHER, BREAD]) == [4.0, 14.0, 24.0, 28.0]


def test_a_unit_is_set_up_when_the_type_changes(make_context: ContextMaker) -> None:
    """3 s before each change; none for the first item, nor between two of one type."""
    context = make_context(0.0, 1000.0)
    server = oven(context, {"setup": every(3.0)})
    assert ends(context, server, [BREAD, BREAD, CAKE, BREAD]) == [10.0, 20.0, 33.0, 46.0]


def test_the_nearest_setup_time_counts(make_context: ContextMaker) -> None:
    """To cake 1 s after bread and 5 s after anything else; to bread the 3 s of every type; to
    an item of no type the same 3 s."""
    context = make_context(0.0, 1000.0)
    cake = {"setup": every(5.0), "setup_after": {"bread": every(1.0)}}
    server = oven(context, {"setup": every(3.0), "each": {"cake": cake}})
    assert ends(context, server, [BREAD, CAKE, OTHER, CAKE, BREAD]) == [
        10.0,
        10.0 + 1.0 + 10.0,
        21.0 + 3.0 + 10.0,
        34.0 + 5.0 + 10.0,
        49.0 + 3.0 + 10.0,
    ]


def test_without_a_setup_time_there_is_none(make_context: ContextMaker) -> None:
    context = make_context(0.0, 1000.0)
    server = oven(context, {"each": {"cake": {"setup_after": {"bread": every(1.0)}}}})
    assert ends(context, server, [BREAD, CAKE, BREAD]) == [10.0, 21.0, 31.0]


def test_an_item_takes_a_unit_set_up_for_it(make_context: ContextMaker) -> None:
    """Two units. Bread and cake come at 0 and are done at 10 and 10; the cake that comes at 20
    goes to the unit that baked cake, and the bread to the other: no set-up. Two more cakes at
    40: one unit has a set-up of 100 s."""
    context = make_context(0.0, 1000.0)
    server = oven(context, {"setup": every(100.0)}, capacity=2)
    out = recorder(context)
    server.connect("out", out)
    comes(context, server, (0, BREAD), (0, CAKE), (20, CAKE), (20, BREAD), (40, CAKE), (40, CAKE))
    context.env.run(until=1000.0)
    assert out.times == [10.0, 10.0, 30.0, 30.0, 50.0, 150.0]


def test_an_item_takes_a_unit_that_has_done_nothing_before_one_to_set_up(
    make_context: ContextMaker,
) -> None:
    context = make_context(0.0, 1000.0)
    server = oven(context, {"setup": every(100.0)}, capacity=3)
    out = recorder(context)
    server.connect("out", out)
    comes(context, server, (0, BREAD), (20, CAKE), (40, OTHER), (60, BREAD))
    context.env.run(until=1000.0)
    assert out.times == [10.0, 30.0, 50.0, 70.0]


def test_the_unit_free_the_longest_is_set_up(make_context: ContextMaker) -> None:
    """Both units have baked: bread is done at 10 and cake at 20. An item of neither type at 30
    takes the bread unit, so the bread at 31 needs a set-up of the cake unit."""
    context = make_context(0.0, 1000.0)
    server = oven(
        context, {"setup": every(5.0), "each": {"cake": {"service": every(20.0)}}}, capacity=2
    )
    out = recorder(context)
    server.connect("out", out)
    comes(context, server, (0, BREAD), (0, CAKE), (30, OTHER), (31, BREAD))
    context.env.run(until=1000.0)
    assert out.times == [10.0, 20.0, 45.0, 46.0]


def test_the_results_of_each_type_and_the_time_of_setups(make_context: ContextMaker) -> None:
    """Bread, cake, bread at 0 in 100 s: services 0 to 10, 13 to 23 and 26 to 36. A wait ends as
    the unit turns to the item, before its set-up: 0, 10 and 23 s."""
    context = make_context(0.0, 100.0)
    server = oven(context, {"setup": every(3.0)}, wait_target=15.0)
    ends(context, server, [BREAD, CAKE, BREAD], until=100.0)
    found = server.metrics()
    assert found["wait.mean"] == pytest.approx(11.0)
    assert found["bread.wait.mean"] == pytest.approx(11.5)
    assert found["bread.wait.max"] == pytest.approx(23.0)
    assert found["cake.wait.mean"] == pytest.approx(10.0)
    assert (found["bread.wait.within_target"], found["cake.wait.within_target"]) == (0.5, 1.0)
    assert found["state.setup"] == pytest.approx(0.06)
    assert found["state.working"] == pytest.approx(0.30)
    assert found["utilization"] == pytest.approx(0.36)
    assert found["utilization.working"] == pytest.approx(0.36)
    states = [value for name, value in found.items() if name.startswith("state.")]
    assert math.fsum(states) == pytest.approx(1.0)


def test_a_server_without_types_has_no_state_of_setups(make_context: ContextMaker) -> None:
    context = make_context(0.0, 100.0)
    plain = Server(
        "oven", {"capacity": 1, "service": every(1.0)}, context, generator_for(1, 0, "oven")
    )
    assert "state.setup" not in plain.metrics()


def test_a_sink_reports_each_type(make_context: ContextMaker) -> None:
    """Two breads 10 and 30 s old and one cake 50 s old reach it in 100 s."""
    context = make_context(0.0, 100.0)
    types = {"attribute": "product", "each": {"bread": {"equals": 1}, "cake": {"equals": 2}}}
    sink = Sink("exit", {"types": types, "time_target": 20.0}, context, generator_for(1, 0, "x"))
    context.env.run(until=60.0)
    for product, born in ((BREAD, 50.0), (BREAD, 30.0), (CAKE, 10.0), (OTHER, 0.0)):
        sink.receive(made(product, born))
    found = sink.metrics()
    assert found["count"] == 4.0
    assert (found["bread.count"], found["cake.count"]) == (2.0, 1.0)
    assert found["bread.throughput"] == pytest.approx(0.02)
    assert found["bread.cycle_time.mean"] == pytest.approx(20.0)
    assert found["cake.cycle_time.mean"] == pytest.approx(50.0)
    assert found["bread.cycle_time.within_target"] == pytest.approx(0.5)


# --- set-ups beside failures and pools ------------------------------------------------------


def test_a_failure_suspends_a_setup(make_context: ContextMaker) -> None:
    """The set-up for cake runs from 10 to 20; the unit fails at 15 for 7 s, so the set-up ends
    at 27 and the cake at 37. The unit is down for 7 s, not in set-up."""
    context = make_context(0.0, 100.0)
    server = oven(context, {"setup": every(10.0)})
    server.has_failure = True
    at(context, 15.0, server.fail)
    at(context, 22.0, server.repair)
    assert ends(context, server, [BREAD, CAKE], until=100.0) == [10.0, 37.0]
    found = server.metrics()
    assert found["state.setup"] == pytest.approx(0.10)
    assert found["state.working"] == pytest.approx(0.20)
    assert found["state.down"] == pytest.approx(0.07)


def test_a_repaired_unit_is_set_up_as_it_was(make_context: ContextMaker) -> None:
    """A free unit fails after its bread and comes back: the next bread needs no set-up, and the
    cake after it does."""
    context = make_context(0.0, 100.0)
    server = oven(context, {"setup": every(3.0)})
    server.has_failure = True
    out = recorder(context)
    server.connect("out", out)
    server.receive(made(BREAD))
    at(context, 12.0, server.fail)
    at(context, 20.0, server.repair)
    comes(context, server, (30.0, BREAD), (50.0, CAKE))
    context.env.run(until=100.0)
    assert out.times == [10.0, 40.0, 63.0]


def test_a_unit_that_failed_under_a_finished_item_keeps_its_setup(
    make_context: ContextMaker,
) -> None:
    """The next block refuses the bread at 10; the unit fails at 12, the bread moves on at 20,
    and the unit is repaired at 30: the bread that waits has no set-up."""
    context = make_context(0.0, 100.0)
    server = oven(context, {"setup": every(3.0)})
    server.has_failure = True
    out = recorder(context)
    out.open = False
    server.connect("out", out)
    server.receive(made(BREAD))
    server.receive(made(BREAD))

    def opened() -> None:
        out.open = True
        out.space_freed()

    at(context, 12.0, server.fail)
    at(context, 20.0, opened)
    at(context, 30.0, server.repair)
    context.env.run(until=100.0)
    assert out.times == [20.0, 40.0]


def test_a_setup_holds_the_pool_unit(make_context: ContextMaker) -> None:
    """One baker for two ovens: the second oven's bread waits until the first has been set up
    and has baked its cake."""
    context = make_context(0.0, 100.0)
    baker = ResourcePool("baker", {"capacity": 1}, context, generator_for(1, 0, "baker"))
    first = oven(context, {"setup": every(3.0)}, pool="baker")
    second = oven(context, {"setup": every(3.0)}, pool="baker")
    first.bind({"baker": baker})
    second.bind({"baker": baker})
    out = recorder(context)
    first.connect("out", out)
    second.connect("out", out)
    first.receive(made(BREAD))
    first.receive(made(CAKE))
    second.receive(made(BREAD))
    context.env.run(until=100.0)
    # The second oven asked before the first's cake did.
    assert out.times == [10.0, 20.0, 33.0]


def test_a_model_with_types_runs_through_the_adapter(make_model: ModelMaker) -> None:
    """Bread each 20 s from 0 and cake each 20 s from 10 s, 4 s each and 3 s to set up: every
    item waits 0 s, and the oven works 8 s and is set up 6 s of every 20."""
    each = {"bread": {"equals": 1}, "cake": {"equals": {"$param": "cake"}}}
    types = {"attribute": "product", "each": each}
    source = {"interarrival": constant("20 s")}
    model = make_model(
        [
            {
                "id": "breads",
                "type": "source",
                "params": {**source, "attributes": {"product": every(1)}},
            },
            {
                "id": "cakes",
                "type": "source",
                "params": {
                    **source,
                    "first_arrival": "10 s",
                    "attributes": {"product": every(2)},
                },
            },
            {
                "id": "oven",
                "type": "server",
                "params": {
                    "capacity": 1,
                    "service": constant("4 s"),
                    "types": {**types, "setup": constant("3 s")},
                },
            },
            {"id": "exit", "type": "sink", "params": {"types": types}},
        ],
        [("breads.out", "oven.in"), ("cakes.out", "oven.in"), ("oven.out", "exit.in")],
        warmup="200 s",
        length="1200 s",
        parameters={"cake": {"type": "integer", "value": 2}},
        format_version="0.23",
    )
    found = metrics_of_model(model)
    assert found["oven.state.working"] == pytest.approx(0.4)
    assert found["oven.state.setup"] == pytest.approx(0.3)
    assert found["oven.cake.wait.mean"] == pytest.approx(0.0)
    assert found["exit.cake.cycle_time.mean"] == pytest.approx(7.0)
    assert found["exit.bread.throughput"] == pytest.approx(0.05)


def two_ovens(context: Context) -> tuple[Server, list[float]]:
    """Two ovens, a set-up of 5 s: bread from 0 s is on one and cake from 1 s on the other, done
    at 10 s and, with the second at half speed from 2 s, at 20 s."""
    server = oven(context, {"setup": every(5.0)}, capacity=2)
    server.has_failure = True
    out = recorder(context)
    server.connect("out", out)
    comes(context, server, (0.0, BREAD), (1.0, CAKE))
    return server, out.times


def test_a_free_unit_at_full_speed_comes_before_a_slowed_one_of_the_type(
    make_context: ContextMaker,
) -> None:
    """Cake at 25 s takes the oven at full speed, which is set up first: 5 s and 10 s. The cake
    beside it takes the slowed one, with no set-up: 20 s (review of pull request 1166)."""
    context = make_context(0.0, 1000.0)
    server, times = two_ovens(context)
    at(context, 2.0, lambda: void(server.degrade(0.5)))
    comes(context, server, (25.0, CAKE), (25.0, CAKE))
    context.env.run(until=1000.0)
    assert times == [10.0, 20.0, 40.0, 45.0]


def void(_result: object) -> None:
    """Takes what a call gives, where nothing is wanted of it."""


def test_a_slowed_unit_keeps_its_type(make_context: ContextMaker) -> None:
    """The oven that made bread slows while it is free, as it is free the longest; repaired, it
    takes bread again without a set-up."""
    context = make_context(0.0, 1000.0)
    server, times = two_ovens(context)

    def slows() -> None:
        slow = server.degrade(0.5)
        at(context, 5.0, lambda: server.restore(slow))

    at(context, 25.0, slows)
    comes(context, server, (40.0, BREAD), (40.0, CAKE))
    context.env.run(until=1000.0)
    assert times == [10.0, 11.0, 50.0, 50.0]


@pytest.mark.parametrize("restored_first", [True, False])
def test_a_slowed_unit_that_also_fails_keeps_its_type(
    make_context: ContextMaker, restored_first: bool
) -> None:
    """Both ovens are down from 27 s, the one that made cake slowed first; once all is repaired,
    each takes its own type again."""
    context = make_context(0.0, 1000.0)
    server, times = two_ovens(context)
    slow = []
    at(context, 2.0, lambda: slow.append(server.degrade(0.5)))
    at(context, 26.0, server.fail)  # the one at full speed
    at(context, 27.0, server.fail)
    at(context, 28.0 if restored_first else 32.0, lambda: server.restore(slow[0]))
    at(context, 30.0, server.repair)
    at(context, 31.0, server.repair)
    comes(context, server, (40.0, BREAD), (40.0, CAKE))
    context.env.run(until=1000.0)
    assert times == [10.0, 20.0, 50.0, 50.0]


def test_a_unit_that_slows_under_a_finished_item_keeps_its_type(make_context: ContextMaker) -> None:
    """One oven, blocked with its bread from 10 s to 25 s, slows at 20 s: the bread after it has
    no set-up and takes 20 s, the cake 10 s and then 20 s."""
    context = make_context(0.0, 1000.0)
    server = oven(context, {"setup": every(5.0)})
    server.has_failure = True
    out = recorder(context)
    full = oven(context, {}, service=every(25.0), queue_capacity=0)
    server.connect("out", full)
    full.connect("out", out)
    full.receive(made(BREAD))
    comes(context, server, (0.0, BREAD), (1.0, BREAD), (2.0, CAKE))
    at(context, 20.0, lambda: void(server.degrade(0.5)))
    context.env.run(until=1000.0)
    # 25 s in the second oven each, in at 0, 25, 50 (made at 45) and 80 (made from 50 on).
    assert out.times == [25.0, 50.0, 75.0, 105.0]


def test_a_repaired_unit_is_free_from_its_repair(make_context: ContextMaker) -> None:
    """The oven that made bread, free from 10 s, is down from 21 s to 29 s. The item of neither
    type at 30 s takes the one that made cake, free from 11 s; so the bread has no set-up."""
    context = make_context(0.0, 1000.0)
    server, times = two_ovens(context)
    comes(context, server, (30.0, OTHER), (31.0, BREAD))
    at(context, 21.0, server.fail)
    at(context, 29.0, server.repair)
    context.env.run(until=1000.0)
    assert times == [10.0, 11.0, 41.0, 45.0]
