"""A more urgent item interrupts a less urgent one in service (spec 2 "Discipline"; #1180), with
constant times worked out by hand."""

import math
from typing import Any

import pytest
from conftest import ModelMaker, constant, metrics_of_model


def block(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


def came(name: str, at: float, urgency: int, **more: Any) -> dict[str, Any]:
    """One item at ``at`` minutes; 1 is the most urgent."""
    once = {"interarrival": {"dist": "constant", "value": "99 h"}, "first_arrival": f"{at} min"}
    return block(
        name, "source", attributes={"u": {"dist": "constant", "value": urgency}}, **once | more
    )


def run(
    make_model: ModelMaker, server: dict[str, Any], *sources: dict[str, Any], others: Any = ()
) -> dict[str, float]:
    """The minutes that each item spends until its service has ended, by its source, and the
    server's metrics. Each source's item goes back to a sink of its own."""
    params = {
        "capacity": 1,
        "service": constant("10 min"),
        "discipline": "priority",
        "priority_attribute": "u",
        "interrupts": True,
    }
    names = [source["id"] for source in sources]
    numbers = {name: number for number, name in enumerate(names)}
    named = [
        block(f"{name}_n", "assign", set={"who": str(float(number))})
        for name, number in numbers.items()
    ]
    to_sinks = block("to", "branch", routes=names, rule="attribute", attribute="who")
    to_sinks["params"]["matches"] = {name: number for name, number in numbers.items()}
    model = make_model(
        [
            *sources,
            *named,
            block("s", "server", **params | server),
            to_sinks,
            *(block(f"{name}_out", "sink") for name in names),
            *others,
        ],
        [
            *((f"{name}.out", f"{name}_n.in") for name in names),
            *((f"{name}_n.out", "s.in") for name in names),
            ("s.out", "to.in"),
            *((f"to.{name}", f"{name}_out.in") for name in names),
        ],
        format_version="0.23",
        length="10 h",
    )
    found = metrics_of_model(model)
    times = {name: found[f"{name}_out.cycle_time.mean"] / 60 for name in names}
    times |= {"z": found["z.cycle_time.mean"] / 60} if "z.cycle_time.mean" in found else {}
    return times | {name: value for name, value in found.items() if name.startswith("s.")}


def test_the_interrupted_item_goes_on_with_what_is_left(make_model: ModelMaker) -> None:
    """low is served from 0 to 4 and from 14 to 20; its wait ended when it was first served."""
    found = run(make_model, {}, came("low", 0, 2), came("high", 4, 1))
    assert (found["low"], found["high"]) == pytest.approx((20, 10))
    assert found["s.wait.mean"] == 0.0
    assert found["s.interrupted"] == pytest.approx(1 / 36000)
    assert found["s.utilization"] == found["s.state.working"] == pytest.approx(20 / 600)
    assert found["s.queue_length.max"] == 1.0


def test_one_as_urgent_waits_and_the_interrupted_is_before_it(make_model: ModelMaker) -> None:
    """b is as urgent as a, comes at 1 and is served from 20: a, interrupted at 4, is first."""
    found = run(make_model, {}, came("a", 0, 2), came("b", 1, 2), came("high", 4, 1))
    assert (found["a"], found["b"], found["high"]) == pytest.approx((20, 29, 10))


def test_each_more_urgent_item_interrupts_in_turn(make_model: ModelMaker) -> None:
    """c from 0, b from 2, a from 5 to 15, b to 22, c to 30."""
    found = run(make_model, {}, came("c", 0, 3), came("b", 2, 2), came("a", 5, 1))
    assert (found["a"], found["b"], found["c"]) == pytest.approx((10, 20, 30))
    assert found["s.interrupted"] == pytest.approx(2 / 36000)


def test_of_several_units_the_least_urgent_item_is_interrupted(make_model: ModelMaker) -> None:
    """Of two units, b's is taken at 4, and free again at 10 with a's: b goes on then."""
    found = run(make_model, {"capacity": 2}, came("a", 0, 2), came("b", 1, 3), came("high", 4, 1))
    assert (found["a"], found["b"], found["high"]) == pytest.approx((10, 16, 10))


def test_off_it_only_counts(make_model: ModelMaker) -> None:
    found = run(make_model, {"interrupts": False}, came("low", 0, 2), came("high", 4, 1))
    assert (found["low"], found["high"]) == pytest.approx((10, 16))
    assert found["s.interrupted"] == 0.0


def beside(make_model: ModelMaker, *blocks: dict[str, Any]) -> Any:
    """Makes the model with a pool ``nurse`` of 1 and, beside the server, y: it takes the nurse
    for the 5 min of the item of x, whose times are the ``z`` of the results."""
    more = [
        block("nurse", "resource_pool", capacity=1),
        block("y", "server", capacity=1, service=constant("5 min"), pool="nurse"),
        block("z", "sink"),
    ]
    have = {each["id"] for each in blocks}
    own = [*blocks, *(each for each in more if each["id"] not in have)]

    def made(parts: Any, links: Any, **settings: Any) -> Any:
        return make_model(
            [*parts, *own], [*links, ("x.out", "y.in"), ("y.out", "z.in")], **settings
        )

    return made


NURSE = {"pool": "nurse"}


def test_pool_units_are_handed_over(make_model: ModelMaker) -> None:
    """x waits for the nurse from 2; high has it from 4, with the unit it takes. low asks for
    the nurse again at 4, and is behind x."""
    found = run(beside(make_model, came("x", 2, 1)), NURSE, came("low", 0, 2), came("high", 4, 1))
    assert (found["high"], found["low"]) == pytest.approx((10, 14 + 5 + 6))


@pytest.mark.parametrize("capacity", [1, 2, 3])
def test_who_waits_for_a_pool_lets_the_more_urgent_go_first(
    make_model: ModelMaker, capacity: int
) -> None:
    """x has the nurse from 2 to 7. low, from 3, and late, from 3.5, wait for it with a unit
    each, if there are so many; high comes at 4, and has the nurse at 7, with a unit of its own
    or of another: nobody is interrupted. Then low has it, and then late."""
    types = {"attribute": "u", "setup": constant("0 min"), "each": {"high": {"equals": 1}}}
    found = run(
        beside(make_model, came("x", 2, 1)),
        NURSE | {"capacity": capacity, "types": types},
        *(came("low", 3, 2), came("late", 3.5, 2), came("high", 4, 1)),
    )
    assert (found["high"], found["low"], found["late"]) == pytest.approx((13, 24, 33.5))
    assert found["s.interrupted"] == 0.0
    assert found["s.wait.mean"] == pytest.approx((3 + 14 + 23.5) / 3 * 60)


def test_who_gets_the_pool_unit_of_another_waits_no_more(make_model: ModelMaker) -> None:
    """high has low's unit and the nurse at 7, so the patience it began with at 4 has ended."""
    found = run(
        beside(make_model, came("x", 2, 1)),
        NURSE | {"patience": constant("5 min")},
        *(came("low", 3, 2), came("high", 4, 1)),
    )
    assert (found["high"], found["low"]) == pytest.approx((13, 24))
    assert found["s.reneged"] == 0.0


def test_the_most_urgent_of_all_who_wait_is_the_one_that_interrupts(
    make_model: ModelMaker,
) -> None:
    """Two nurses until 5, then one. x has one from 2 to 7 and low the other. mid has a unit of
    s from 6 and high none, from 6.5: at 7 high takes low's nurse, and nobody else begins."""
    shifts = [
        {"start": "0 min", "end": "5 min", "capacity": 2},
        {"start": "5 min", "end": "24 h", "capacity": 1},
    ]
    made = beside(
        make_model,
        came("x", 2, 1),
        block("nurse", "resource_pool", capacity=2),
        block("day", "schedule", target="nurse", shifts=shifts),
    )
    sources = (came("low", 0, 3), came("mid", 6, 2), came("high", 6.5, 1))
    found = run(made, NURSE | {"capacity": 2}, *sources)
    assert (found["high"], found["mid"]) == pytest.approx((10.5, 21))
    assert found["s.interrupted"] == pytest.approx(1 / 36000)


def test_a_free_unit_does_not_keep_an_urgent_item_from_the_pool(make_model: ModelMaker) -> None:
    """Two units and one nurse: high has a free unit at 1 and takes low's nurse. mid, from 2,
    less urgent than high, has the nurse after it, at 11, and low at 21 for its last 9 min."""
    found = run(
        beside(make_model, came("x", 300, 1)),
        NURSE | {"capacity": 2},
        came("low", 0, 3),
        came("high", 1, 1),
        came("mid", 2, 2),
    )
    assert (found["high"], found["mid"], found["low"]) == pytest.approx((10, 19, 30))
    assert found["s.interrupted"] == pytest.approx(1 / 36000)


def test_nobody_begins_with_a_pool_unit_whose_shift_has_ended(make_model: ModelMaker) -> None:
    """The nurse works until 5 and again from 60: low ends at 10, and high, from 6, waits."""
    shifts = [
        {"start": "0 min", "end": "5 min", "capacity": 1},
        {"start": "60 min", "end": "24 h", "capacity": 1},
    ]
    found = run(
        beside(
            make_model, came("x", 300, 1), block("day", "schedule", target="nurse", shifts=shifts)
        ),
        NURSE,
        came("low", 0, 2),
        came("high", 6, 1),
    )
    assert (found["low"], found["high"]) == pytest.approx((10, 64))


def test_once_a_pool_has_enough_units_again_an_urgent_item_interrupts(
    make_model: ModelMaker,
) -> None:
    """Two nurses until 5, then one. x has one from 2 to 7 and low the other, so high, from 6,
    interrupts low at 7, when one nurse of the two has left."""
    shifts = [
        {"start": "0 min", "end": "5 min", "capacity": 2},
        {"start": "5 min", "end": "24 h", "capacity": 1},
    ]
    made = beside(
        make_model,
        came("x", 2, 1),
        block("nurse", "resource_pool", capacity=2),
        block("day", "schedule", target="nurse", shifts=shifts),
    )
    found = run(made, NURSE, came("low", 0, 2), came("high", 6, 1))
    assert (found["high"], found["low"]) == pytest.approx((11, 20))


def kept(make_model: ModelMaker, units: int, keeper: str, pool: str = "nurse") -> Any:
    """The item of ``keeper`` first passes ``before``, 1 min with a unit of ``pool`` that it
    keeps. y takes one for 5 min, for the item of x."""

    def made(parts: Any, links: Any, **settings: Any) -> Any:
        own = [
            block(pool, "resource_pool", capacity=units),
            block(
                "before",
                "server",
                capacity=1,
                service=constant("1 min"),
                pool=pool,
                keep=[pool],
            ),
            came("x", 6, 1),
            block("y", "server", capacity=1, service=constant("5 min"), pool=pool),
            block("z", "sink"),
        ]
        by_way = [
            link if link != (f"{keeper}_n.out", "s.in") else (f"{keeper}_n.out", "before.in")
            for link in links
        ]
        ways = [*by_way, ("before.out", "s.in"), ("x.out", "y.in"), ("y.out", "z.in")]
        return make_model([*parts, *own], ways, **settings)

    return made


def test_an_item_without_the_pool_units_needed_is_not_interrupted(make_model: ModelMaker) -> None:
    """low came with the nurse it keeps, and would not hand it over: high waits until 11."""
    low, high = came("low", 0, 2), came("high", 4, 1)
    found = run(kept(make_model, 1, "low"), NURSE | {"give_back": ["nurse"]}, low, high)
    # x asked for the nurse at 6, and has it from 11 to 16.
    assert (found["low"], found["high"]) == pytest.approx((11, 22))
    assert found["s.interrupted"] == 0.0


def test_pool_units_that_the_urgent_item_does_not_need_go_back(make_model: ModelMaker) -> None:
    """high comes at 5 with a nurse of its own, so x has low's from 6 to 11. low goes on at
    15, with its last 5 min."""
    low, high = came("low", 0, 2), came("high", 4, 1)
    found = run(kept(make_model, 2, "high"), NURSE | {"give_back": ["nurse"]}, low, high)
    assert (found["high"], found["low"]) == pytest.approx((11, 20))
    assert found["z"] == pytest.approx(5)


def test_from_one_who_waits_for_a_pool_they_go_back_too(make_model: ModelMaker) -> None:
    """Two units of s, two beds and a nurse. high brings its bed, has a free unit at 5 and takes
    the nurse of low, whose bed x then has from 6 to 11; low goes on at 15."""
    nurse = block("nurse", "resource_pool", capacity=1)
    server = {"capacity": 2, "pools": {"nurse": 1, "bed": 1}, "give_back": ["bed"]}
    low, high = came("low", 0, 2), came("high", 4, 1)
    found = run(kept(make_model, 2, "high", "bed"), server, low, high, others=[nurse])
    assert (found["high"], found["low"], found["z"]) == pytest.approx((11, 20, 5))


def test_a_failure_ends_what_kept_an_urgent_item_waiting(make_model: ModelMaker) -> None:
    """One unit on shift from 5, and two in use. high waits from 6 until a unit fails at 7, and
    takes the other, of a; its patience of 3 min has then ended. b's unit is not repaired."""
    shifts = [
        {"start": "0 min", "end": "5 min", "capacity": 2},
        {"start": "5 min", "end": "24 h", "capacity": 1},
    ]
    found = run(
        make_model,
        {"capacity": 2, "patience": constant("3 min")},
        came("a", 0, 2),
        came("b", 2, 2),
        came("high", 6, 1),
        others=[
            block("day", "schedule", target="s", shifts=shifts),
            failing("7 min"),
        ],
    )
    assert (found["high"], found["a"]) == pytest.approx((11, 20))
    assert found["s.reneged"] == 0.0


def test_on_a_repaired_unit_an_urgent_item_takes_the_pool_units(make_model: ModelMaker) -> None:
    """Three units until 8.5, then two, and y has the nurse from 2 to 7. high, from 4, waits for
    it on a unit that is down from 5 to 9, so the nurse goes to low at 7 and to high at 9."""
    shifts = [
        {"start": "0 min", "end": "8.5 min", "capacity": 3},
        {"start": "8.5 min", "end": "24 h", "capacity": 2},
    ]
    times = {"time_to_failure": constant("5 min"), "time_to_repair": constant("4 min")}
    found = run(
        beside(make_model, came("x", 2, 1), block("day", "schedule", target="s", shifts=shifts)),
        NURSE | {"capacity": 3},
        *(came("low", 3, 2), came("late", 3.5, 2), came("high", 4, 1)),
        others=[block("jam", "failure", target="s", **times)],
    )
    assert found["high"] == pytest.approx(9 + 10 - 4)


def failing(after: str, **more: Any) -> dict[str, Any]:
    times = {"time_to_failure": constant(after), "time_to_repair": constant("99 h")}
    return block("jam", "failure", target="s", **times, **more)


def test_on_a_slowed_unit_the_work_left_is_what_was_not_done(make_model: ModelMaker) -> None:
    """At half speed from 2, low has done 4 min of its 10 at 6. high takes 20, and low 12."""
    found = run(
        make_model,
        {},
        came("low", 0, 2),
        came("high", 6, 1),
        others=[failing("2 min", speed=0.5)],
    )
    assert (found["high"], found["low"]) == pytest.approx((20, 38))


def test_an_item_whose_service_ends_now_is_not_interrupted(make_model: ModelMaker) -> None:
    """high is first in the file, so it comes before low's end at the same instant."""
    found = run(make_model, {}, came("high", 10, 1), came("low", 0, 2))
    assert (found["low"], found["high"]) == pytest.approx((10, 10))
    assert found["s.interrupted"] == 0.0


def test_of_equally_urgent_items_the_last_to_begin_is_interrupted(make_model: ModelMaker) -> None:
    found = run(make_model, {"capacity": 2}, came("a", 0, 2), came("b", 1, 2), came("high", 4, 1))
    assert (found["a"], found["b"], found["high"]) == pytest.approx((10, 16, 10))


def test_interrupted_items_go_on_in_the_order_they_first_began(make_model: ModelMaker) -> None:
    """Of two units, p takes b's at 2 and q takes a's at 3, for 2 min each: a goes on first."""
    quick = {"attribute": "u", "each": {"quick": {"equals": 1, "service": constant("2 min")}}}
    found = run(
        make_model,
        {"capacity": 2, "types": quick},
        *(came("a", 0, 2), came("b", 1, 2), came("p", 2, 1), came("q", 3, 1)),
    )
    assert (found["a"], found["b"]) == pytest.approx((11, 13))


def test_an_interruption_in_the_warm_up_is_not_counted(make_model: ModelMaker) -> None:
    def made(parts: Any, links: Any, **settings: Any) -> Any:
        return make_model(parts, links, **settings, warmup="5 min")

    found = run(made, {}, came("low", 0, 2), came("high", 4, 1), came("later", 60, 1))
    assert found["s.interrupted"] == 0.0


def test_a_shift_that_ends_lets_nobody_be_interrupted(make_model: ModelMaker) -> None:
    """Two units until 5 min, then one: both finish what they have, and high, from 6, is served
    at 10 as one of them leaves. b, which the other still serves at 10, is then interrupted."""
    shifts = [
        {"start": "0 min", "end": "5 min", "capacity": 2},
        {"start": "5 min", "end": "24 h", "capacity": 1},
    ]
    day = block("day", "schedule", target="s", shifts=shifts)
    found = run(
        make_model,
        {"capacity": 2},
        came("a", 0, 2),
        came("b", 2, 2),
        came("high", 6, 1),
        others=[day],
    )
    assert (found["a"], found["high"], found["b"]) == pytest.approx((10, 14, 20))


def test_a_set_up_starts_again_and_is_not_kept(make_model: ModelMaker) -> None:
    """a (type 2) until 10; b (type 3) is set up from 10 to 13 and interrupted at 12 by high of
    type 2, for which the unit is still set up: 12 to 22. Then b's set-up again, and its 10."""
    each = {"two": {"equals": 2}, "three": {"equals": 3}}
    types = {"attribute": "kind", "setup": constant("3 min"), "each": each}

    def kind(source: dict[str, Any], number: int) -> dict[str, Any]:
        source["params"]["attributes"]["kind"] = {"dist": "constant", "value": number}
        return source

    found = run(
        make_model,
        {"types": types},
        kind(came("a", 0, 5), 2),
        kind(came("b", 1, 5), 3),
        kind(came("high", 12, 1), 2),
    )
    assert (found["a"], found["high"], found["b"]) == pytest.approx((10, 10, 34))
    assert found["s.state.setup"] == pytest.approx(5 / 600)


def test_a_learning_server_counts_an_interrupted_service_once(make_model: ModelMaker) -> None:
    """The second service takes 8 min, and the third 10 x 3^log2(0.8) = 7.02."""
    found = run(
        make_model,
        {"learning_rate": 0.8},
        came("low", 0, 2),
        came("high", 4, 1),
        came("later", 60, 1),
    )
    assert (found["low"], found["high"]) == pytest.approx((18, 8))
    assert found["later"] == pytest.approx(7.021, abs=1e-3)


def test_without_room_to_wait_nobody_is_interrupted(make_model: ModelMaker) -> None:
    found = run(make_model, {"queue_capacity": 0}, came("low", 0, 2), came("high", 4, 1))
    assert found["low"] == pytest.approx(10)
    assert math.isnan(found["high"])  # refused
    assert found["s.interrupted"] == 0.0
