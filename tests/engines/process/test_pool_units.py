"""Several pools for one step, and units that an item keeps to a later step (spec 2 "Pool";
#924), with constant times worked out by hand."""

from itertools import pairwise
from typing import Any

import pytest
from conftest import ModelMaker, constant, metrics_of_model


def block(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


def every(time: str, **more: Any) -> dict[str, Any]:
    return {"interarrival": {"dist": "constant", "value": time}, **more}


def step(ident: str, minutes: float, **more: Any) -> dict[str, Any]:
    return block(ident, "server", service=constant(f"{minutes} min"), **({"capacity": 9} | more))


def pools(**capacity: int) -> list[dict[str, Any]]:
    return [block(name, "resource_pool", capacity=units) for name, units in capacity.items()]


def run(make_model: ModelMaker, *ways: list[dict[str, Any]], others: Any = (), **more: Any) -> Any:
    """The metrics of a model whose ``ways`` are each a row of blocks in line."""
    links = [(f"{a['id']}.out", f"{b['id']}.in") for way in ways for a, b in pairwise(way)]
    blocks = [each for way in ways for each in way]
    model = make_model(
        [*blocks, *others], links, format_version="0.23", **({"length": "10 h"} | more)
    )
    return metrics_of_model(model)


def source(name: str = "in", time: str = "1 h", **more: Any) -> dict[str, Any]:
    return block(name, "source", **every(time, **more))


def test_a_step_takes_all_its_units_at_once(make_model: ModelMaker) -> None:
    """At 0 min a takes one of two nurses for 30; at 5 b needs two nurses and the doctor, and
    waits holding none. At 10 c needs one nurse, which is free, and waits behind b, who waits for
    nurses alone. At 15 d takes the doctor for 10: nurses would not help b now, so c is served."""
    ways = [
        [source(name, "99 h", first_arrival=f"{at} min"), each, block(f"{name}_out", "sink")]
        for name, at, each in (
            ("a_in", 0, step("a", 30, pool="nurse")),
            ("b_in", 5, step("b", 20, pools={"nurse": 2, "doctor": 1})),
            ("c_in", 10, step("c", 10, pools={"nurse": 1})),
            ("d_in", 15, step("d", 10, pool="doctor")),
        )
    ]
    found = run(make_model, *ways, others=pools(nurse=2, doctor=1))
    assert found["a.wait.mean"] == 0.0
    assert found["b.wait.mean"] == pytest.approx(25 * 60)  # until a ends, at 30
    assert found["c.wait.mean"] == pytest.approx(5 * 60)  # until d has the doctor
    assert found["d.wait.mean"] == 0.0
    # Nurses: 30 + 2 x 20 + 10 min of 2 x 600; the doctor 20 + 10 of 600.
    assert found["nurse.utilization"] == pytest.approx(80 / 1200)
    assert found["doctor.utilization"] == pytest.approx(30 / 600)


def test_one_who_waits_for_another_pool_holds_nobody_up(make_model: ModelMaker) -> None:
    """b waits for a nurse, so c, behind it in the doctors' line, has a doctor at once."""
    ways = [
        [source(name, "99 h", first_arrival=f"{at} min"), each, block(f"{name}_out", "sink")]
        for name, at, each in (
            ("a_in", 0, step("a", 30, pool="nurse")),
            ("b_in", 5, step("b", 20, pools={"nurse": 1, "doctor": 1})),
            ("c_in", 10, step("c", 10, pool="doctor")),
        )
    ]
    found = run(make_model, *ways, others=pools(nurse=1, doctor=2))
    assert found["b.wait.mean"] == pytest.approx(25 * 60)
    assert found["c.wait.mean"] == 0.0


def bed_line(*between: dict[str, Any], items: int = 3, **last: Any) -> list[dict[str, Any]]:
    return [
        source(time="20 min", max_items=items),
        step("admit", 10, pools={"bed": 1}, keep=["bed"]),
        *between,
        step("treat", 20, **({"give_back": ["bed"]} | last)),
        block("out", "sink"),
    ]


def test_an_item_keeps_a_unit_until_a_later_step_gives_it_back(make_model: ModelMaker) -> None:
    """Three patients come 20 min apart, and each has the bed for 30: they wait 0, 10, 20."""
    found = run(make_model, bed_line(), others=pools(bed=1))
    assert found["admit.wait.mean"] == pytest.approx(10 * 60)
    assert found["bed.utilization"] == pytest.approx(90 / 600)


def test_a_step_that_needs_a_unit_the_item_keeps_asks_for_no_other(make_model: ModelMaker) -> None:
    plain = run(make_model, bed_line(), others=pools(bed=1))
    again = run(make_model, bed_line(pool="bed"), others=pools(bed=1))
    assert again == plain
    # Needing a second one beside it, the only patient has both for 20 min and gives both back.
    two = run(make_model, bed_line(items=1, pools={"bed": 2}), others=pools(bed=2))
    assert two["treat.wait.mean"] == 0.0
    assert two["bed.utilization"] == pytest.approx((10 + 2 * 20) / 1200)


def test_items_that_keep_units_can_lock_as_validation_says(make_model: ModelMaker) -> None:
    """Three patients come 20 min apart. The second waits for the first's second bed until 30,
    has one at 40 when the third takes the other, and both wait for a second for ever."""
    found = run(make_model, bed_line(pools={"bed": 2}), others=pools(bed=2))
    assert found["bed.utilization"] > 0.9 and found["out.count"] == 1.0


def test_a_delay_gives_back_when_the_item_moves_on(make_model: ModelMaker) -> None:
    walk = block("walk", "delay", time=constant("5 min"), give_back=["bed"])
    found = run(make_model, bed_line(walk, give_back=[]), others=pools(bed=1))
    assert found["bed.utilization"] == pytest.approx(3 * 15 / 600)
    # The next step is full for 20 min: the second waits for it, in bed, from 35 to 45.
    walk = block("walk", "delay", time=constant("5 min"), give_back=["bed"])
    full = bed_line(walk, give_back=[], capacity=1, queue_capacity=0)
    full[3]["params"]["service"] = constant("30 min")
    found = run(make_model, full, others=pools(bed=1))
    # In bed 0 to 15, 20 to 45 and 45 to 75.
    assert found["bed.utilization"] == pytest.approx(70 / 600)
    assert found["bed.state.blocked"] == pytest.approx(25 / 600)


def test_units_come_back_at_the_end_of_service_or_when_the_item_moves_on(
    make_model: ModelMaker,
) -> None:
    """Items at 0 and 10 min; the second's 10 min of service end at 20, and the next block is
    full until 40."""

    def line(**more: Any) -> Any:
        return run(
            make_model,
            [
                source(time="10 min", max_items=2),
                step("saw", 10, pool="crane", **more),
                step("pack", 30, capacity=1, queue_capacity=0),
                block("out", "sink"),
            ],
            others=pools(crane=1),
        )

    assert line()["crane.utilization"] == pytest.approx(40 / 600)
    assert line()["crane.state.blocked"] == pytest.approx(20 / 600)
    early = line(release_at_end=True)
    assert early["crane.utilization"] == pytest.approx(20 / 600)
    assert early["crane.state.blocked"] == 0.0
    assert early["saw.state.blocked"] == line()["saw.state.blocked"] > 0.0


def leaves(kind: str) -> list[dict[str, Any]]:
    """How an item can leave the model without giving back what it keeps."""
    if kind == "discarded":
        return [
            step("slow", 600, capacity=1, queue_capacity=0),
            block("line", "queue", capacity=1, on_full="discard"),
        ][::-1]
    if kind == "reneged":
        return [step("slow", 600, capacity=1, patience={"dist": "constant", "value": "1 min"})]
    return []


@pytest.mark.parametrize("kind", ["finished", "discarded", "reneged"])
def test_what_an_item_keeps_comes_back_as_it_leaves(make_model: ModelMaker, kind: str) -> None:
    line = [
        source(time="20 min"),
        step("admit", 10, pools={"bed": 1}, keep=["bed"]),
        *leaves(kind),
        block("out", "sink"),
    ]
    beds = {"finished": 1, "discarded": 3, "reneged": 2}[kind]
    found = run(make_model, line, others=pools(bed=beds))
    # Those in the slow server and its line keep theirs; one bed serves all the others.
    assert found["admit.wait.max"] <= 60.0
    assert found["bed.utilization"] < 1.0


def test_a_batch_gives_back_what_each_of_its_items_kept(make_model: ModelMaker) -> None:
    line = [
        source(time="20 min", max_items=4),
        step("admit", 10, pools={"bed": 1}, keep=["bed"]),
        block("pair", "batch", size=2),
        step("carry", 5, pools={"bed": 2, "van": 1}, give_back=["bed"], keep=["van"]),
        block("apart", "unbatch"),
        step("home", 5, give_back=["van"]),
        block("out", "sink"),
    ]
    found = run(make_model, line, others=pools(bed=2, van=1))
    # Beds: 0 to 35 and 20 to 35, twice; the pair needs no more than its items keep.
    assert found["carry.wait.mean"] == 0.0
    assert found["bed.utilization"] == pytest.approx(2 * (35 + 15) / 1200)
    assert found["van.utilization"] == pytest.approx(2 * 10 / 600)


def test_a_failed_server_holds_up_every_unit_its_item_has(make_model: ModelMaker) -> None:
    line = [
        source(time="99 h"),
        step("saw", 30, capacity=1, pools={"crane": 2, "crew": 1}),
        block("out", "sink"),
    ]
    stop = block(
        "stop",
        "failure",
        target="saw",
        time_to_failure=constant("10 min"),
        time_to_repair=constant("60 min"),
    )
    found = run(make_model, line, others=[*pools(crane=4, crew=1), stop], length="80 min")
    # Served 0 to 10 and 70 to 80, down from 10 to 70 with all it has.
    assert found["crane.state.blocked"] == pytest.approx(2 * 60 / (4 * 80))
    assert found["crew.state.blocked"] == pytest.approx(60 / 80)
    assert found["crane.utilization"] == pytest.approx(0.5)


def ward(*treat: dict[str, Any], **admit: Any) -> list[dict[str, Any]]:
    return [
        source(time="10 min", max_items=4),
        step("admit", 10, **({"pools": {"bed": 1, "nurse": 1}, "keep": ["bed"]} | admit)),
        *treat,
        step("treat", 20, pools={"nurse": 1}, give_back=["bed"]),
        block("out", "sink"),
    ]


def test_an_item_that_keeps_a_bed_passes_those_who_wait_for_one(make_model: ModelMaker) -> None:
    """One bed and 5 nurses: the second patient waits for the bed from 10 min and is first in
    the nurses' line too, with the patient in the bed behind. That patient is treated at once all
    the same, or nobody ever would be: each patient has the bed for 30 min."""
    found = run(make_model, ward(), others=pools(bed=1, nurse=5))
    assert found["out.count"] == 4.0
    assert found["treat.wait.max"] == 0.0
    assert found["admit.wait.max"] == pytest.approx((90 - 30) * 60)
    assert found["bed.utilization"] == pytest.approx(120 / 600)


OUT = block("c_out", "sink")


def test_an_item_that_keeps_a_unit_waits_behind_one_that_only_needs_the_same_pool(
    make_model: ModelMaker,
) -> None:
    """c asks for both nurses at 5 min, one of whom admits a until 10. Nothing that a keeps
    holds c up, so a, who asks for a nurse at 10, is behind."""
    ways = [
        [source(max_items=1), *ward()[1:]],
        [source("c_in", "99 h", first_arrival="5 min"), step("c", 9, pools={"nurse": 2}), OUT],
    ]
    found = run(make_model, *ways, others=pools(bed=1, nurse=2))
    assert found["c.wait.mean"] == pytest.approx(5 * 60)
    assert found["treat.wait.mean"] == pytest.approx(9 * 60)


def test_a_full_room_waits_for_nobody_who_waits_for_a_bed(make_model: ModelMaker) -> None:
    """One bed, one nurse and one room. Outpatients, at 15 and 35 min, go straight to the room.
    The second finds the nurse free and a patient ahead who waits for the bed, which comes free
    only after the patient in it has had the room; before, all stopped here for ever."""
    room = step("treat", 20, pools={"nurse": 1}, give_back=["bed"], capacity=1)
    first = ward()[:2]
    others = [*pools(bed=1, nurse=1), block("walk", "delay", time=constant("2 min"))]
    outside = source("walkers", "20 min", first_arrival="15 min", max_items=2)
    links = [("in", "admit"), ("admit", "treat"), ("walkers", "walk"), ("walk", "treat")]
    model = make_model(
        [*first, room, block("out", "sink"), *others, outside],
        [(f"{a}.out", f"{b}.in") for a, b in [*links, ("treat", "out")]],
        format_version="0.23",
        length="10 h",
    )
    found = metrics_of_model(model)
    assert found["out.count"] == 6.0
    # Four times 10 and 20 min in bed, and the outpatients' 40 min, one thing at a time.
    assert found["nurse.utilization"] == pytest.approx(160 / 600)


def test_an_item_has_all_its_units_before_others_look(make_model: ModelMaker) -> None:
    """a has one of two scanners until 30 min; b waits from 5 for both, so c waits behind it from
    6 for one, and for the doctor. At 7 d takes the porter, without whom b holds up nobody, and
    the doctor: c must not get that doctor in between. At 17 both are back, and b is before c."""
    ways = [
        [source(name, "99 h", first_arrival=f"{at} min"), each, block(f"{name}_out", "sink")]
        for name, at, each in (
            ("a_in", 0, step("a", 30, pools={"scanner": 1})),
            ("b_in", 5, step("b", 10, pools={"scanner": 2, "porter": 1})),
            ("c_in", 6, step("c", 10, pools={"doctor": 1, "scanner": 1})),
            ("d_in", 7, step("d", 10, pools={"porter": 1, "doctor": 1})),
        )
    ]
    found = run(make_model, *ways, others=pools(scanner=2, doctor=1, porter=1))
    assert [found[f"{name}.wait.mean"] / 60 for name in "abcd"] == pytest.approx([0, 25, 34, 0])


def both_and_one(make_model: ModelMaker, *others: dict[str, Any], **held: Any) -> list[float]:
    """The minutes that a, who asks for both pools at 5 min, and b, who asks for one at 10, wait
    for each other's 10 min; ``held`` is a step that has both at 0 min."""
    ways = [
        [source(name, "99 h", first_arrival=f"{at} min"), each, block(f"{name}_out", "sink")]
        for name, at, each in (
            ("z_in", 0, step("z", 3, pools={"p": 1}) | {"params": step("z", 3)["params"] | held}),
            ("a_in", 5, step("a", 10, pools={"p": 1, "q": 1})),
            ("b_in", 10, step("b", 10, pool="p")),
        )
    ]
    found = run(make_model, *ways, others=[*pools(p=1, q=1), *others])
    return [found["a.wait.mean"] / 60, found["b.wait.mean"] / 60]


@pytest.mark.parametrize("names", [("p", "q"), ("q", "p")])
def test_pools_that_come_free_at_one_instant_go_to_the_first_who_asked(
    make_model: ModelMaker, names: tuple[str, str]
) -> None:
    """Whichever pool the file names first: as a service ends, and as the day begins."""
    half_hour = {"dist": "constant", "value": "30 min"}
    both = dict.fromkeys(names, 1)
    waits = both_and_one(make_model, service=half_hour, pools=both, release_at_end=True)
    assert waits == pytest.approx([25, 30])
    hours = block(
        "day", "opening_hours", targets=list(names), hours=[{"start": "1 h", "end": "9 h"}]
    )
    assert both_and_one(make_model, hours) == pytest.approx([55, 60])
    shifts = [{"start": "1 h", "end": "9 h", "capacity": 1}]
    each = [block(f"day_{name}", "schedule", target=name, shifts=shifts) for name in names]
    assert both_and_one(make_model, *each) == pytest.approx([55, 60])


def test_a_long_chain_of_waits_is_looked_through(make_model: ModelMaker) -> None:
    """Each of 1,200 items needs the same scanner, and its own pool and the next one's."""
    many = 1200
    names = [f"p{number}" for number in range(many + 1)]
    steps = [
        step(f"s{n}", 1, pools={names[n]: 1, names[n + 1]: 1, "scanner": 1}) for n in range(many)
    ]
    ways = [
        [source(f"in{n}", "99 h", first_arrival=f"{n} s"), each, block(f"out{n}", "sink")]
        for n, each in enumerate(steps)
    ]
    found = run(make_model, *ways, others=pools(scanner=1, **dict.fromkeys(names, 1)), length="1 h")
    assert sum(found[f"out{n}.count"] for n in range(many)) == 59.0
