"""W213 (#810): a pool whose units can all be kept by finished items that wait for a block that
needs the same pool. Spec 2 "Pool" and "Blocking" say why the model then stands still, and
``tests/engines/process/test_resource_pool.py`` runs it."""

import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_document
from ithax.model.validation import locking_pool_issues

FIXTURE = Path(__file__).parent / "fixtures" / "issues" / "W213_one_nurse_for_two_rooms.json"
TRIAGE, EXAM, HOME, NURSE = 1, 2, 3, 4


def clinic(**exam: Any) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    document["components"][EXAM]["params"].update(exam)
    return document


def params(document: dict[str, Any], index: int) -> dict[str, Any]:
    held: dict[str, Any] = document["components"][index]["params"]
    return held


def between(document: dict[str, Any], *blocks: dict[str, Any]) -> dict[str, Any]:
    """The clinic with ``blocks`` in a line between triage and the exam room."""
    names = ["triage", *(block["id"] for block in blocks), "exam"]
    document["components"] += blocks
    document["connections"][1:2] = [
        {"from": f"{origin}.out", "to": f"{after}.in"}
        for origin, after in itertools.pairwise(names)
    ]
    return document


def warned(document: dict[str, Any]) -> list[str]:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return [issue.path for issue in locking_pool_issues(result.model)]


AT_TRIAGE = ["/components/1/params/pool"]
HALL: dict[str, Any] = {"id": "hall", "type": "queue", "params": {"capacity": 3}}
DESK: dict[str, Any] = {
    "id": "desk",
    "type": "server",
    "params": {"capacity": 1, "service": {"dist": "constant", "value": "1 min"}},
}


def test_it_names_both_blocks_the_pool_and_a_cure() -> None:
    result = load_document(clinic())
    [issue] = result.issues
    assert (issue.code, issue.severity, issue.component) == ("W213", "warning", "triage")
    assert issue.message == (
        "A finished item at 'triage' keeps its unit of 'nurse', its 'pool', until there is room at "
        "the next block, and 'exam', which can be full, needs a unit of the same pool: once the "
        "pool's one unit is kept like this, no item moves again."
    )
    assert issue.hint == (
        "Remove the 'queue_capacity' of 'exam', so that items can always wait there, or give "
        "'nurse' a 'capacity' of 2 or more."
    )


def test_the_cure_under_opening_hours_names_no_shifts() -> None:
    """They have none with a capacity (#823), as a schedule's have."""
    document = clinic()
    document["format_version"] = "0.23"
    day = {"targets": ["nurse"], "hours": [{"start": "0 h", "end": "23 h"}]}
    document["components"].append({"id": "day", "type": "opening_hours", "params": day})
    [hint] = [i.hint for i in load_document(document).issues if i.code == "W213"]
    assert hint.endswith("or give 'nurse' a 'capacity' of 2 or more.")


def test_places_to_wait_do_not_help_unless_they_are_without_limit() -> None:
    assert warned(clinic(queue_capacity=5)) == AT_TRIAGE
    document = clinic()
    del params(document, EXAM)["queue_capacity"]
    assert warned(document) == []


@pytest.mark.parametrize(
    ("triage", "exam", "enough"), [(1, 1, 1), (2, 1, 2), (2, 2, 1), (3, 1, 3), (4, 2, 3)]
)
def test_enough_units_are_what_triage_has_beyond_the_exam_room_and_one(
    triage: int, exam: int, enough: int
) -> None:
    document = clinic(capacity=exam)
    params(document, TRIAGE)["capacity"] = triage
    for units in range(1, 6):
        params(document, NURSE)["capacity"] = units
        assert warned(document) == ([] if units >= enough else AT_TRIAGE), units


def test_it_looks_past_blocks_that_can_be_full() -> None:
    assert warned(between(clinic(), HALL)) == AT_TRIAGE
    full = {**DESK, "params": {**DESK["params"], "queue_capacity": 2}}
    assert warned(between(clinic(), full, HALL)) == AT_TRIAGE


@pytest.mark.parametrize("kind", ["assign", "measure"])
def test_it_looks_through_blocks_that_items_only_pass(kind: str) -> None:
    """#1172: such a block holds no item, so it makes no room."""
    given = {"set": {"seen": "1"}} if kind == "assign" else {}
    passed = {"id": "passed", "type": kind, "params": given}
    document = {**between(clinic(), passed), "format_version": "0.23"}
    assert warned(document) == AT_TRIAGE


@pytest.mark.parametrize(
    "block",
    [
        DESK,
        {**HALL, "params": {"capacity": 3, "on_full": "discard"}},
        {**HALL, "params": {"capacity": 3, "patience": {"dist": "constant", "value": "5 min"}}},
        {
            "id": "walk",
            "type": "delay",
            "params": {"time": {"dist": "constant", "value": "1 min"}},
        },
        {"id": "group", "type": "batch", "params": {"size": 2}},
    ],
    ids=["no_limit", "discards", "patience", "delay", "batch"],
)
def test_a_block_that_always_takes_the_item_ends_the_wait(block: dict[str, Any]) -> None:
    assert warned(between(clinic(), block)) == []


def test_patience_at_the_next_server_frees_a_place_only_where_there_is_one() -> None:
    patience = {"dist": "constant", "value": "5 min"}
    assert warned(clinic(queue_capacity=2, patience=patience)) == []
    assert warned(clinic(patience=patience)) == AT_TRIAGE


def test_another_pool_or_none_is_not_warned_of() -> None:
    document = clinic(pool="doctor")
    document["components"].append(
        {"id": "doctor", "type": "resource_pool", "params": {"capacity": 1}}
    )
    assert warned(document) == []


def test_a_loop_is_looked_through_once() -> None:
    document = clinic(queue_capacity=1)
    document["connections"][2] = {"from": "exam.out", "to": "triage.in"}
    params(document, TRIAGE)["queue_capacity"] = 1
    assert warned(document) == AT_TRIAGE
    # The items go round between the exam room and a desk, and no block there has the pool.
    del params(document, EXAM)["pool"]
    desk = {**DESK, "params": {**DESK["params"], "queue_capacity": 1}}
    document["components"].append(desk)
    document["connections"][2:] = [
        {"from": "exam.out", "to": "desk.in"},
        {"from": "desk.out", "to": "exam.in"},
    ]
    assert warned(document) == []


def test_a_scenario_that_locks_it_is_named() -> None:
    document = clinic()
    document["parameters"] = {"nurses": {"value": 3, "type": "integer"}}
    params(document, NURSE)["capacity"] = {"$param": "nurses"}
    params(document, TRIAGE)["capacity"] = 3
    assert warned(document) == []
    document["experiments"][0]["scenarios"] = [{"id": "fewer", "set": {"nurses": 2}}]
    result = load_document(document)
    assert result.model is not None
    [issue] = locking_pool_issues(result.model)
    assert "once all 2 units are kept like this in scenario 'fewer'" in issue.message


def test_each_pool_is_named_once() -> None:
    document = clinic(queue_capacity=1)
    last = {**DESK, "params": {**DESK["params"], "queue_capacity": 1, "pool": "nurse"}}
    document["components"].append(last)
    document["connections"][2:] = [
        {"from": "exam.out", "to": "desk.in"},
        {"from": "desk.out", "to": "home.in"},
    ]
    assert warned(document) == AT_TRIAGE
