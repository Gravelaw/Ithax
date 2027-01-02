"""A repair that needs a person of a pool (spec 2 "Repair by a person"; #922), and the order in
which failed units are repaired (#1167), with constant times worked out by hand."""

import math
from itertools import pairwise
from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, Recorder, constant, metrics_of_model, recorder

from ithax.engines.process.blocks import Context, Item, Server
from ithax.model.streams import generator_for


def block(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


def once(way: str, at: float) -> dict[str, Any]:
    """One item at ``at`` minutes, for the blocks of ``way``: ``a_b`` is a and then b."""
    return block(f"to_{way}", "source", interarrival=constant("99 h"), first_arrival=f"{at} min")


def station(name: str, service: str = "10 min", **more: Any) -> dict[str, Any]:
    return block(name, "server", **{"capacity": 1, "service": constant(service)} | more)


def fails(target: str, after: float, repair: float, **more: Any) -> dict[str, Any]:
    """``target`` fails ``after`` minutes from the start and from each repair, of ``repair``."""
    times = {
        "time_to_failure": constant(f"{after} min"),
        "time_to_repair": constant(f"{repair} min"),
    }
    return block(f"{target}_jam", "failure", target=target, **times, repair_pool="mechanic", **more)


def run(make_model: ModelMaker, *blocks: dict[str, Any], **settings: Any) -> dict[str, float]:
    """The metrics, with the mechanic and the lines and sinks of each way added."""
    links = []
    sinks = []
    for each in blocks:
        if each["type"] == "source":
            way = each["id"].removeprefix("to_")
            path = [each["id"], *way.split("_"), f"{way}_out"]
            links += [(f"{a}.out", f"{b}.in") for a, b in pairwise(path)]
            sinks.append(block(path[-1], "sink"))
    have = {each["id"] for each in blocks}
    staff = [] if "mechanic" in have else [block("mechanic", "resource_pool", capacity=1)]
    model = make_model(
        [*blocks, *staff, *sinks], links, format_version="0.23", **{"length": "60 min"} | settings
    )
    return metrics_of_model(model)


def minutes(found: dict[str, float], name: str) -> float:
    return found[f"{name}_out.cycle_time.mean"] / 60


def test_a_second_machine_waits_for_the_mechanic(make_model: ModelMaker) -> None:
    """a is down from 2 to 12 and b from 5: the mechanic comes at 12, and b works from 22."""
    found = run(
        make_model,
        *(once("a", 0), station("a"), fails("a", 2, 10)),
        *(once("b", 0), station("b"), fails("b", 5, 10)),
        length="24 min",
    )
    assert found["a.state.down"] == pytest.approx((10 + 10) / 24)  # again from 14
    assert found["b.state.down"] == pytest.approx(17 / 24)
    assert found["b_jam.wait.mean"] == pytest.approx(7 * 60)
    # a fails again at 14 and waits for b's repair, until 22.
    assert found["a_jam.wait.mean"] == pytest.approx((0 + 8) / 2 * 60)
    assert found["a_jam.queue_length.mean"] == pytest.approx(8 / 24)
    assert found["b_jam.queue_length.max"] == 1.0
    assert found["mechanic.utilization"] == pytest.approx(22 / 24)


def test_without_a_pool_the_failure_reports_nothing(make_model: ModelMaker) -> None:
    jam = fails("a", 2, 10)
    del jam["params"]["repair_pool"]
    found = run(make_model, once("a", 0), station("a"), jam)
    assert not [name for name in found if name.startswith("a_jam.")]


@pytest.mark.parametrize(("first", "works_from"), [(False, 25), (True, 15)])
def test_repairs_can_go_before_the_other_work(
    make_model: ModelMaker, first: bool, works_from: float
) -> None:
    """The mechanic tunes one item at a time for 10 min, in t: from 0, and the next waits from
    1. a fails at 2, and is repaired in 5 min from 20 or, first, from 10."""
    found = run(
        make_model,
        *(once("t", 0), once("u", 1), once("a", 0)),
        *(station("t", pool="mechanic"), station("u", pool="mechanic"), station("a")),
        fails("a", 2, 5, **({"repair_first": True} if first else {})),
    )
    assert found["a_jam.wait.max"] == pytest.approx((works_from - 7) * 60)
    assert minutes(found, "u") == pytest.approx(24 if first else 19)


def test_repairs_that_go_first_keep_their_own_order(make_model: ModelMaker) -> None:
    """All wait for the mechanic, who tunes until 10: a's repair, b's, and then u."""
    found = run(
        make_model,
        *(once("t", 0), once("u", 1), once("a", 50), once("b", 50)),
        *(station("t", pool="mechanic"), station("u", pool="mechanic")),
        *(station("a"), fails("a", 2, 5, repair_first=True)),
        *(station("b"), fails("b", 3, 5, repair_first=True)),
        length="26 min",
    )
    assert found["a_jam.wait.max"] == pytest.approx(8 * 60)
    assert found["b_jam.wait.max"] == pytest.approx(12 * 60)


def test_the_operator_at_the_machine_repairs_it(make_model: ModelMaker) -> None:
    """a's item has the one mechanic, who does the repair from 4 to 9 and then goes on: nobody
    else could come. Meanwhile the mechanic works."""
    found = run(
        make_model, once("a", 0), station("a", pool="mechanic"), fails("a", 4, 5), length="12 min"
    )
    assert found["a_jam.wait.mean"] == 0.0
    assert found["mechanic.state.working"] == 1.0
    found = run(make_model, once("a", 0), station("a", pool="mechanic"), fails("a", 9.5, 5))
    assert minutes(found, "a") == pytest.approx(15)


def test_a_person_that_the_item_keeps_from_before_repairs_it(make_model: ModelMaker) -> None:
    """The item brings the mechanic from a to b at 1. b works until 4, from 9 to 13 and from 18."""
    found = run(
        make_model,
        *(once("a_b", 0), station("a", "1 min", pool="mechanic", keep=["mechanic"])),
        *(station("b", give_back=["mechanic"]), fails("b", 4, 5)),
    )
    assert minutes(found, "a_b") == pytest.approx(21)
    assert found["b_jam.wait.max"] == 0.0


def test_an_item_that_gets_the_person_on_a_failed_unit_lends_it(make_model: ModelMaker) -> None:
    """t has the mechanic until 10. The item of a waits for it from 1, and a fails at 2; at 10 it
    comes for the item, and does the repair until 15 and then the service, until 25."""
    found = run(
        make_model,
        *(once("t", 0), station("t", pool="mechanic")),
        *(once("a", 1), station("a", pool="mechanic"), fails("a", 2, 5)),
        length="17 min",
    )
    assert found["a_jam.wait.mean"] == pytest.approx(8 * 60)
    assert found["a.wait.mean"] == pytest.approx(14 * 60)
    assert found["mechanic.utilization"] == 1.0


def test_a_slowed_machine_waits_for_its_repair_too(make_model: ModelMaker) -> None:
    """t has the mechanic until 10. a works at half speed from 2 to 13 and again from 15,
    so 7.5 min of its 10 are done at 13, 9.5 at 15 and all at 16."""
    found = run(
        make_model,
        *(once("t", 0), station("t", pool="mechanic")),
        *(once("a", 0), station("a"), fails("a", 2, 3, speed=0.5)),
        length="17 min",
    )
    assert minutes(found, "a") == pytest.approx(16)


def test_a_planned_stop_needs_a_person_too(make_model: ModelMaker) -> None:
    """The stop of 4 waits for the mechanic until 6, and lasts to 9; the next is at 13."""
    found = run(
        make_model,
        *(once("a", 0), station("a")),
        fails("a", 50, 5, preventive={"age": "4 min", "duration": constant("3 min")}),
        *(once("t", 0), station("t", "6 min", pool="mechanic")),
        length="15 min",
    )
    assert found["a_jam.wait.max"] == pytest.approx(2 * 60)
    assert found["a.state.down"] == pytest.approx((5 + 2) / 15)


def test_the_mechanics_shift_keeps_a_repair_waiting(make_model: ModelMaker) -> None:
    shifts = [{"start": "20 min", "end": "24 h", "capacity": 1}]
    found = run(
        make_model,
        *(once("a", 0), station("a"), fails("a", 2, 5)),
        block("day", "schedule", target="mechanic", shifts=shifts),
        length="30 min",
    )
    assert found["a_jam.wait.max"] == pytest.approx(18 * 60)


def station_of_two(make_context: ContextMaker) -> tuple[Server, Context, Recorder]:
    """A server of 2 units with a service of 10 s, and the items that leave it."""
    context = make_context(0.0, 100.0)
    till = Server(
        "till",
        {"capacity": 2, "service": {"dist": "constant", "value": 10.0}},
        context,
        generator_for(7, 0, "till"),
    )
    till.has_failure = True
    left = recorder(context)
    till.connect("out", left)
    return till, context, left


def test_a_repair_of_one_unit_is_of_that_unit(make_context: ContextMaker) -> None:
    """The unit of the item that came last fails first; the repair of the other ends first."""
    till, context, left = station_of_two(make_context)
    till.receive(Item(0.0, 0.0))
    context.env.run(until=1.0)
    till.receive(Item(1.0, 1.0))
    context.env.run(until=2.0)
    last, first = till.fail(), till.fail()
    context.env.run(until=5.0)
    till.repair(first)
    context.env.run(until=9.0)
    till.repair(last)
    context.env.run(until=30.0)
    assert [(at, item.created) for at, item in zip(left.times, left.items, strict=True)] == [
        (13.0, 0.0),
        (18.0, 1.0),
    ]


def test_of_free_units_the_one_that_failed_first_is_repaired(make_context: ContextMaker) -> None:
    """One is slowed to half; the one at full speed fails at 26 and the slowed one at 27. After
    a repair at 30 an item of 31 has the unit at full speed (#1167)."""
    till, context, left = station_of_two(make_context)
    till.degrade(0.5)
    context.env.run(until=26.0)
    till.fail()
    context.env.run(until=27.0)
    till.fail()
    context.env.run(until=30.0)
    till.repair()
    context.env.run(until=31.0)
    till.receive(Item(31.0, 31.0))
    context.env.run(until=60.0)
    assert left.times == [41.0]


def test_without_a_person_a_unit_with_an_item_is_repaired_first(
    make_context: ContextMaker,
) -> None:
    """The free unit fails at 1 and the item's at 2; a repair at 5 lets it go on for 8 s."""
    till, context, left = station_of_two(make_context)
    till.receive(Item(0.0, 0.0))
    context.env.run(until=1.0)
    till.fail()
    context.env.run(until=2.0)
    till.fail()
    context.env.run(until=5.0)
    till.repair()
    context.env.run(until=30.0)
    assert left.times == [13.0]


def test_the_mechanic_returns_the_unit_repaired(make_model: ModelMaker) -> None:
    """Both units of a fail at 12, the free one first: it is repaired by 17, and the item's by
    22, for the 6 min it has left."""
    found = run(
        make_model,
        *(once("a", 8), station("a", capacity=2)),
        fails("a", 12, 5, per_unit=True),
        length="30 min",
    )
    assert minutes(found, "a") == pytest.approx(28 - 8)


def test_a_finished_item_does_not_lend_its_person(make_model: ModelMaker) -> None:
    """The second item of a is done at 20 and leaves with its mechanic at 30, when b has room.
    a fails at 25, and is repaired only from 30."""
    two = {"interarrival": constant("10 min"), "first_arrival": "0 min", "max_items": 2}
    found = run(
        make_model,
        *(block("to_a_b", "source", **two), station("a", pool="mechanic")),
        *(station("b", "20 min", queue_capacity=0), fails("a", 25, 5)),
        length="40 min",
    )
    assert found["a_jam.wait.max"] == pytest.approx(5 * 60)


@pytest.mark.parametrize(("warmup", "counted"), [("5 min", 8 * 60.0), ("12 min", math.nan)])
def test_a_wait_counts_when_the_person_comes_after_warm_up(
    make_model: ModelMaker, warmup: str, counted: float
) -> None:
    """a fails at 2 and the mechanic comes at 10."""
    found = run(
        make_model,
        *(once("t", 0), station("t", pool="mechanic")),
        *(once("a", 0), station("a"), fails("a", 2, 5)),
        warmup=warmup,
        length="16 min",
    )
    assert found["a_jam.wait.mean"] == pytest.approx(counted, nan_ok=True)


def test_an_item_that_gets_a_person_of_its_own_during_the_repair(make_model: ModelMaker) -> None:
    """t has both mechanics until 10. a's item waits for one from 1, and the repair of a, from
    2, goes first. Both come at 10: the repair ends at 15, and the service has 2 min until the
    next failure, which its mechanic repairs, and 1 min from 22."""
    found = run(
        make_model,
        block("mechanic", "resource_pool", capacity=2),
        *(once("t", 0), station("t", pools={"mechanic": 2})),
        *(once("a", 1), station("a", "3 min", pool="mechanic")),
        fails("a", 2, 5, repair_first=True),
        length="24 min",
    )
    assert minutes(found, "a") == pytest.approx(23 - 1)


@pytest.mark.parametrize("more", [{}, {"van": 1}])
@pytest.mark.parametrize(("first", "wait"), [(True, 0.0), (False, 18.0)])
def test_a_repair_that_goes_first_passes_an_item_that_needs_more(
    make_model: ModelMaker, more: dict[str, int], first: bool, wait: float
) -> None:
    """t has one of two mechanics until 10; u's item, from 1, needs both, and has them to 20.
    a fails at 2, when one is free."""
    found = run(
        make_model,
        *(
            block("mechanic", "resource_pool", capacity=2),
            block("van", "resource_pool", capacity=1),
        ),
        *(once("t", 0), station("t", pool="mechanic")),
        *(once("u", 1), station("u", pools={"mechanic": 2} | more)),
        *(once("a", 50), station("a"), fails("a", 2, 50, repair_first=first)),
        length="40 min",
    )
    assert found["a_jam.wait.max"] == pytest.approx(wait * 60)
