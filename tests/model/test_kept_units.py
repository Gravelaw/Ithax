"""The checks of a server's pools and of the units that items keep (spec 1 "Validation issues":
E121, E123, E124, W213, W215, W216; #924)."""

from itertools import pairwise
from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.validation.warnings import ran_case, unsure_servers


def block(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


TEN = {"dist": "constant", "value": "10 min"}


def step(ident: str, **more: Any) -> dict[str, Any]:
    return block(ident, "server", capacity=9, service=TEN, **more)


def model(*steps: dict[str, Any], scenario: float | None = None, **capacity: Any) -> dict[str, Any]:
    """The steps in line, an item an hour; ``scenario`` gives the parameter ``n``, 1, a value."""
    hourly = {"dist": "constant", "value": "1 h"}
    line = [block("in", "source", interarrival=hourly), *steps, block("out", "sink")]
    sets = [] if scenario is None else [{"id": "more", "set": {"n": scenario}}]
    return {
        "format_version": "0.23",
        "meta": {"name": "Ward"},
        "domain": "process",
        "parameters": {} if scenario is None else {"n": {"value": 1, "type": "integer"}},
        "components": [
            *line,
            *(block(name, "resource_pool", capacity=units) for name, units in capacity.items()),
        ],
        "connections": [
            {"from": f"{a['id']}.out", "to": f"{b['id']}.in"} for a, b in pairwise(line)
        ],
        "experiments": [
            {"id": "e", "length": "24 h", "replications": 2, "seed": 1, "scenarios": sets}
        ],
    }


def found(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in found(document)]


KEEP_BED = step("admit", pools={"bed": 1}, keep=["bed"])


@pytest.mark.parametrize(
    ("steps", "code", "path", "said"),
    [
        ([step("a", pool="bed", pools={"bed": 1})], "E123", "1/params/pools/bed", "both the"),
        ([step("a", keep=["bed"])], "E121", "1/params/keep/0", "takes none of them"),
        ([step("a", pools={"out": 1})], "E124", "1/params/pools/out", "'out'"),
        ([step("a", give_back=["none"])], "E124", "1/params/give_back/0", "'none'"),
        ([step("a", pools={"bed": 0})], "E123", "1/params/pools/bed", "at least 1"),
        ([step("a", pools={"bed": 9})], "W216", "1/params/pools/bed", "needs 9 units of 'bed', "),
        ([KEEP_BED], "W215", "1/params/keep/0", "can reach 'out' without"),
        ([step("a", give_back=["bed"])], "W215", "1/params/give_back/0", "no item that comes"),
        (
            [KEEP_BED, step("treat", pools={"bed": 2}, give_back=["bed"])],
            "W213",
            "1/params/keep/0",
            "items with units of 'bed' wait at 'treat' for units of 'bed'",
        ),
    ],
)
def test_each_is_reported_where_it_is(
    steps: list[dict[str, Any]], code: str, path: str, said: str
) -> None:
    [issue] = found(model(*steps, bed=3, nurse=2))
    assert (issue.code, issue.path) == (code, f"/components/{path}")
    assert said in issue.message


def test_a_unit_given_back_is_not_reported() -> None:
    walk = block("walk", "delay", time=TEN, give_back=["bed"])
    nurse = step("treat", pools={"bed": 1, "nurse": 1})
    for last in (step("treat", give_back=["bed"]), walk):
        assert codes(model(KEEP_BED, nurse | {"id": "first"}, last, bed=3, nurse=2)) == []


def test_two_orders_of_taking_can_lock() -> None:
    """One way takes a bed and then a nurse, the other a nurse and then a bed."""
    other = [
        step("call", pools={"nurse": 1}, keep=["nurse"]),
        step("lay", pools={"bed": 1}, give_back=["nurse"]),
    ]
    first = [KEEP_BED, step("treat", pools={"nurse": 1}, give_back=["bed"])]
    document = model(*first, bed=3, nurse=2)
    document["components"] += [block("in_2", "source", interarrival=TEN), *other]
    document["connections"] += [
        {"from": a, "to": b}
        for a, b in (("in_2.out", "call.in"), ("call.out", "lay.in"), ("lay.out", "out.in"))
    ]
    issues = found(document)
    assert [issue.code for issue in issues] == ["W213", "W213"]
    assert "wait at 'treat' for units of 'nurse'" in issues[0].message
    assert "wait at 'lay' for units of 'bed'" in issues[0].message


def test_coming_back_with_a_unit_to_where_others_ask_for_it_can_lock() -> None:
    document = model(KEEP_BED, step("treat"), bed=3)
    document["connections"][-1] = {"from": "treat.out", "to": "admit.in"}
    issues = [issue for issue in found(document) if issue.code != "W200"]  # the sink
    assert [issue.code for issue in issues] == ["W213"]
    assert "a place at 'admit' wait at 'admit' for units of 'bed'" in issues[0].message


def test_a_batch_has_what_its_items_keep() -> None:
    pair = [block("pair", "batch", size=2), step("carry", pools={"bed": 2}, give_back=["bed"])]
    assert codes(model(KEEP_BED, *pair, bed=3)) == []


def test_the_scenario_that_asks_for_too_many_is_named() -> None:
    need = {"$param": "n"}
    [issue] = found(model(step("a", pools={"bed": need}), bed=3, scenario=4))
    assert issue.code == "W216" and "scenario 'more'" in issue.message
    assert codes(model(step("a", pools={"bed": need}), bed=3, scenario=3)) == []


def test_units_count_in_the_load_of_a_pool() -> None:
    """An item every 10 min that has both units for 10 min takes all their time."""
    assert codes(model(step("a", pools={"bed": 2}), bed=2)) == []
    busy = model(step("a", pools={"bed": 2}), bed=2)
    busy["components"][0]["params"]["interarrival"] = TEN
    [issue] = found(busy)
    assert issue.code == "W201" and "times its units for an item" in issue.message


def test_a_full_next_step_locks_only_while_units_are_kept_for_it() -> None:
    def line(**more: Any) -> list[tuple[str, str]]:
        after = step("b", pools={"bed": 2}, queue_capacity=0) | {}
        after["params"]["capacity"] = 1
        return codes(model(step("a", pools={"bed": 1}, **more), after, bed=3))

    assert line() == [("W213", "/components/1/params/pools/bed")]
    assert line(release_at_end=True) == []


def test_renaming_a_pool_reaches_every_place() -> None:
    document = model(
        KEEP_BED,
        step("treat", pools={"bed": 1, "nurse": 2}, give_back=["bed"]),
        bed=3,
        nurse=2,
    )
    edit = {"edit": "rename_component", "id": "bed", "new_id": "ward"}
    renamed = apply_edits(document, [edit], PROCESS_TYPES).model
    assert renamed is not None
    assert codes(renamed) == []
    assert renamed["components"][1]["params"]["pools"] == {"ward": 1}
    assert renamed["components"][2]["params"]["pools"] == {"ward": 1, "nurse": 2}
    assert renamed["components"][2]["params"]["give_back"] == ["ward"]


def test_removing_a_pool_does_not_remove_the_need_for_it() -> None:
    document = model(step("admit", pools={"bed": 2, "nurse": 1}, keep=["bed"]), bed=3, nurse=2)
    edited = apply_edits(document, [{"edit": "remove_component", "id": "bed"}], PROCESS_TYPES)
    assert edited.model is not None
    assert codes(edited.model) == [
        ("E124", "/components/1/params/pools/bed"),
        ("E124", "/components/1/params/keep/0"),
    ]


SMALL = {"capacity": 1, "queue_capacity": 0}


def lock(document: dict[str, Any]) -> list[str]:
    return [issue.path for issue in found(document) if issue.code == "W213"]


@pytest.mark.parametrize("kind", ["delay", "server"])
def test_a_step_that_gives_back_can_be_held_up_itself(kind: str) -> None:
    """The bed comes back as the item moves on, into a ward whose items wait for that bed."""
    walk = block("walk", "delay", time=TEN, give_back=["bed"])
    between = walk if kind == "delay" else step("walk", give_back=["bed"])
    last = step("treat", pools={"bed": 1})
    last["params"] |= SMALL
    document = model(KEEP_BED, between, last, bed=1)
    assert lock(document) == ["/components/1/params/keep/0"]
    assert "'bed' wait at 'walk' for a place at 'treat'" in found(document)[0].message


def test_no_warning_where_the_pool_has_enough_for_every_place() -> None:
    first, last = step("a", pools={"bed": 1}, keep=["bed"]), step("b", pools={"bed": 2})
    first["params"]["capacity"] = 1
    last["params"] |= SMALL | {"give_back": ["bed"]}
    assert lock(model(first, last, bed=2)) == ["/components/1/params/keep/0"]
    assert lock(model(first, last, bed=3)) == []


def test_only_the_server_whose_items_are_concerned_is_named() -> None:
    """a's items give their bed back; z's, on a way of their own, do not, and ask for two."""
    document = model(
        step("a", pools={"bed": 1}, keep=["bed"]), step("t", give_back=["bed"]), bed=30
    )
    other = model(step("z", pools={"bed": 1}, keep=["bed"]), step("y", pools={"bed": 2}), bed=30)
    renamed = [part | {"id": f"{part['id']}2"} for part in other["components"][:-1]]
    document["components"] += renamed
    document["connections"] += [
        {"from": f"{a['id']}.out", "to": f"{b['id']}.in"} for a, b in pairwise(renamed)
    ]
    assert sorted(codes(document)) == [
        ("W213", "/components/6/params/keep/0"),
        ("W215", "/components/6/params/keep/0"),
    ]


def test_an_item_that_needs_several_units_counts_in_the_lock_of_810() -> None:
    first, last = step("a", pools={"bed": 1}), step("b", pools={"bed": 2})
    first["params"]["capacity"] = 3
    last["params"] |= SMALL
    assert lock(model(first, last, bed=3)) == ["/components/1/params/pools/bed"]
    assert lock(model(first, last, bed=4)) == []


def test_a_shift_with_too_few_units_serves_nobody() -> None:
    document = model(step("a", pools={"bed": 3}), bed=4)
    day = {"start": "0 h", "end": "24 h", "capacity": 2}
    document["components"].append(block("day", "schedule", target="bed", shifts=[day]))
    [issue] = [issue for issue in found(document) if issue.code == "W216"]
    assert "'bed', of which at most 2 are at work at once, so" in issue.message


def test_a_pool_named_twice_is_reported_once() -> None:
    twice = step("a", pools={"bed": 1}, keep=["bed", "bed"])
    assert codes(model(twice, bed=3)) == [("W215", "/components/1/params/keep/0")]


def test_what_passes_a_server_that_lets_items_keep_units_is_not_known() -> None:
    """Its items wait for a bed until others have given theirs back, so nothing can be said of
    the load of the steps after it from its own pace."""
    loaded = load_document(model(KEEP_BED, step("treat", give_back=["bed"]), bed=3)).model
    assert loaded is not None
    assert unsure_servers(loaded, ran_case({}, None)) == {"admit"}


def test_a_larger_need_elsewhere_counts_in_the_lock_of_810() -> None:
    """a's finished item has one of two beds and waits for room at b, whose item waits for a bed
    behind one that needs both."""
    first, last = step("a", pool="bed"), step("b", pool="bed")
    first["params"]["capacity"] = 1
    last["params"] |= SMALL
    document = model(first, last, bed=2)
    assert lock(document) == []
    other = model(step("z", pools={"bed": 2}), bed=2)["components"][:-1]
    renamed = [part | {"id": f"{part['id']}2"} for part in other]
    document["components"] += renamed
    document["connections"] += [
        {"from": f"{a['id']}.out", "to": f"{b['id']}.in"} for a, b in pairwise(renamed)
    ]
    assert lock(document) == ["/components/1/params/pool"]


def test_more_issues_than_are_told_in_full_are_read() -> None:
    """200 servers, each of which keeps one pool and gives back the one before, in a ring."""
    steps = [
        step(f"s{n}", pools={f"p{n % 50}": 1}, keep=[f"p{n % 50}"], give_back=[f"p{(n - 1) % 50}"])
        for n in range(200)
    ]
    capacity = {f"p{n}": 1 for n in range(50)}
    assert len(lock(model(*steps, **capacity))) > 100


def test_a_step_that_needs_another_pool_too_lets_others_take_its_unit() -> None:
    """While b's item waits for the doctor, a's next has the nurse and then waits for b's room."""
    first, last = step("a", pool="nurse"), step("b", pools={"nurse": 1, "doctor": 1})
    first["params"]["capacity"] = 1
    last["params"] |= SMALL
    assert lock(model(first, last, nurse=1, doctor=1)) == ["/components/1/params/pool"]
    assert lock(model(first, last, nurse=2, doctor=1)) == []
