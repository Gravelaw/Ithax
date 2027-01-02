"""The checks of a repair that needs a person (spec 1 "Validation issues": E122, E124, W213;
#922): a repair waits for ever where the person is with an item that waits for the machine."""

from itertools import pairwise
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

Block = dict[str, Any]


def times(value: str) -> dict[str, str]:
    return {"dist": "constant", "value": value}


def station(name: str, **more: Any) -> Block:
    """A station for one item, whose line is ``more``'s."""
    return {"id": name, "type": "server"} | {
        "params": {"capacity": 1, "service": times("10 min")} | more
    }


def fails(target: str, pool: str = "crew", **more: Any) -> Block:
    """``target`` fails, and a person of ``pool`` repairs it."""
    settings = {"target": target, "time_to_failure": times("5 h"), "time_to_repair": times("1 h")}
    return {"id": f"{target}_jam", "type": "failure"} | {
        "params": settings | {"repair_pool": pool} | more
    }


def found(*blocks: Block, ways: tuple[str, ...], **pools: int) -> list[Issue]:
    """The issues of the blocks, where the items of each way, ``a b``, go to a and then b."""
    parts, links = list(blocks), []
    for number, way in enumerate(ways):
        source = {"interarrival": times("1 h")}
        parts.append({"id": f"in{number}", "type": "source", "params": source})
        parts.append({"id": f"out{number}", "type": "sink", "params": {}})
        path = [f"in{number}", *way.split(), f"out{number}"]
        links += [{"from": f"{a}.out", "to": f"{b}.in"} for a, b in pairwise(path)]
    parts += [
        {"id": name, "type": "resource_pool", "params": {"capacity": units}}
        for name, units in pools.items()
    ]
    return list(
        load_document(
            {
                "format_version": "0.23",
                "meta": {"name": "Shop"},
                "domain": "process",
                "parameters": {},
                "components": parts,
                "connections": links,
                "experiments": [{"id": "e", "length": "24 h", "replications": 2, "seed": 1}],
            }
        ).issues
    )


def locks(*blocks: Block, ways: tuple[str, ...], **pools: int) -> list[str | None]:
    issues = found(*blocks, ways=ways, **pools)
    return [i.component for i in issues if i.code == "W213" and i.path.endswith("repair_pool")]


def test_repairs_cannot_go_first_without_a_pool_to_wait_for() -> None:
    failure = fails("a", repair_first=True)
    del failure["params"]["repair_pool"]
    [issue] = found(station("a"), failure, ways=("a",))
    assert (issue.code, issue.path) == ("E122", "/components/1/params/repair_pool")
    assert "'a_jam' has 'repair_first'" in issue.message


def test_the_pool_of_a_repair_is_a_resource_pool() -> None:
    [issue] = found(station("a"), fails("a", "a"), ways=("a",))
    assert (issue.code, issue.path) == ("E124", "/components/1/params/repair_pool")


def test_a_finished_item_that_has_the_person_waits_for_the_failed_machine() -> None:
    first, last = station("a", pools={"crew": 1}), station("b", queue_capacity=0)
    [issue] = found(first, last, fails("b"), ways=("a b",), crew=1)
    assert (issue.code, issue.path) == ("W213", "/components/2/params/repair_pool")
    assert issue.message == (
        "The repair of 'b' by 'crew' can wait for ever: items with units of 'crew' wait at 'a' "
        "for a place at 'b', and 'b', when it fails, waits for units of 'crew'. "
        "Once all that is waited for is held like this, none of them moves again."
    )
    released = station("a", pools={"crew": 1}, release_at_end=True)
    assert found(released, last, fails("b"), ways=("a b",), crew=1) == []
    assert found(first, station("b"), fails("b"), ways=("a b",), crew=1) == []
    assert found(first, last, fails("b"), ways=("a b",), crew=2) == []


def test_two_machines_whose_items_have_each_other_s_repairer() -> None:
    """a's item has the fitter, whom b waits for, and b's the welder, whom a waits for."""
    a, b = station("a", pools={"fitter": 1}), station("b", pools={"welder": 1})
    ways = ("a", "b")
    both = (fails("a", "welder"), fails("b", "fitter"))
    assert locks(a, b, *both, ways=ways, fitter=1, welder=1) == ["a_jam", "b_jam"]
    assert locks(a, b, *both, ways=ways, fitter=2, welder=1) == []
    told = found(a, b, *both, ways=ways, fitter=1, welder=1)[0].message
    assert "'b', when it fails with units of 'welder', waits for units of 'fitter'" in told
    own = (fails("a", "fitter"), fails("b", "welder"))
    assert locks(a, b, *own, ways=ways, fitter=1, welder=1) == []


@pytest.mark.parametrize(
    ("more", "stuck"),
    [
        ({"speed": 0.5}, False),
        ({"speed": 0}, True),
        ({"speed": 0.5, "preventive": {"age": "2 h", "duration": times("1 h")}}, True),
        ({"speed": 0.5, "stop_at_failed": 1}, True),  # it takes nobody until the repair
    ],
)
def test_a_machine_that_only_slows_goes_on(more: Block, stuck: bool) -> None:
    first, last = station("a", pools={"crew": 1}), station("b", queue_capacity=0)
    found_ = locks(first, last, fails("b", **more), ways=("a b",), crew=1)
    assert found_ == (["b_jam"] if stuck else [])


def test_another_unit_that_works_still_makes_room() -> None:
    """One unit of two fails at a time, unless each fails by itself."""
    first, last = station("a", pools={"crew": 1}), station("b", capacity=2, queue_capacity=0)
    assert locks(first, last, fails("b"), ways=("a b",), crew=1) == []
    assert locks(first, last, fails("b", per_unit=True), ways=("a b",), crew=1) == ["b_jam"]
    assert locks(first, last, fails("b", stop_at_failed=1), ways=("a b",), crew=1) == ["b_jam"]
    asks = station("b", capacity=2, queue_capacity=0, pools={"crew": 1})
    assert locks(first, asks, fails("b"), ways=("a b",), crew=1) == ["b_jam"]


def test_a_shift_whose_crew_stays_has_no_other_unit() -> None:
    """One of two units is on shift: with the other failed nobody is served, if the crew stays."""
    first, last = station("a", pools={"crew": 1}), station("b", capacity=2, queue_capacity=0)
    day = {"start": "0 h", "end": "24 h", "capacity": 1}
    rota = {"id": "rota", "type": "schedule", "params": {"target": "b", "shifts": [day]}}
    for crew, stuck in (("moves", []), ("stays", ["b_jam"])):
        failure = fails("b", crew=crew)
        assert locks(first, last, failure, rota, ways=("a b",), crew=1) == stuck


def test_repairs_need_no_person_each() -> None:
    """A repair ends and its person is free again: one more than the items can have is enough."""
    first, last = station("a", pools={"crew": 1}), station("b", capacity=2, queue_capacity=0)
    assert locks(first, last, fails("b", per_unit=True), ways=("a b",), crew=2) == []
    other = (station("c"), fails("c"))
    assert locks(first, station("b", queue_capacity=0), fails("b"), *other, **PAIR) == []


#: Two ways, and two people.
PAIR: dict[str, Any] = {"ways": ("a b", "c"), "crew": 2}


def test_a_person_that_items_keep_over_the_steps() -> None:
    """The porter stays with the bed to b, in whose line it waits; b waits for the porter."""
    first = station("a", pools={"crew": 1}, keep=["crew"])
    last = station("b", give_back=["crew"])
    assert locks(first, last, fails("b"), ways=("a b",), crew=1) == ["b_jam"]


@pytest.mark.parametrize(("more", "stuck"), [({}, ["b_jam"]), ({"speed": 0.5}, [])])
def test_a_slowed_machine_gives_back_what_its_item_has(more: Block, stuck: list[str]) -> None:
    """An item that keeps the crew waits at c for the van, which b's item has: b stops with it
    until the crew comes, or, slowed, ends and gives it back."""
    first = station("a", pools={"crew": 1}, keep=["crew"])
    second = station("c", pools={"van": 1}, give_back=["crew"])
    other = (station("b", pools={"van": 1}), fails("b", **more))
    assert locks(first, second, *other, ways=("a c", "b"), crew=1, van=1) == stuck
