"""A pool's ``absenteeism`` in the model layer (spec 2 "Absenteeism"; #782): a
``probability`` of at least 0 and below 1 and an optional ``shift`` above 0 s, added in format
0.20; ``shift`` is refused beside a schedule; W201 counts the units absent."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
#: The pools of the two lines, the second under the schedule ``rota``.
STAFF_A, STAFF_B = "/components/2/params/absenteeism", "/components/6/params/absenteeism"


def case() -> dict[str, Any]:
    path = ROOT / "benchmarks" / "absenteeism" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    assert isinstance(document, dict)
    document["experiments"][0]["length"] = "202 h"  # whole days after the warm-up: no W214
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def test_the_setting_in_a_file_of_format_0_19_is_e100() -> None:
    document = case()
    document["format_version"] = "0.19"
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E100", STAFF_A), ("E100", STAFF_B)]
    assert found[0].hint == "Set 'format_version' to \"0.20\", or remove 'absenteeism'."


@pytest.mark.parametrize(
    ("setting", "value", "range_"),
    [
        ("probability", 1, "at least 0 and below 1"),
        ("probability", -0.1, "at least 0 and below 1"),
        ("shift", "0 h", "above 0 s"),
    ],
)
def test_each_part_is_in_its_range(setting: str, value: Any, range_: str) -> None:
    document = case()
    document["components"][2]["params"]["absenteeism"][setting] = value
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E123", f"{STAFF_A}/{setting}")
    assert range_ in issue.message


def test_the_probability_is_required_and_the_shift_is_not() -> None:
    document = case()
    document["components"][2]["params"]["absenteeism"] = {}
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E122", f"{STAFF_A}/probability")
    document["components"][2]["params"]["absenteeism"] = {"probability": 0.1}
    assert issues(document) == []


def test_a_shift_beside_a_schedule_is_e123() -> None:
    """The schedule's shifts are the pool's: a length would be read by nothing."""
    document = case()
    document["components"][6]["params"]["absenteeism"]["shift"] = "8 h"
    [issue] = issues(document)
    assert (issue.code, issue.path, issue.component) == ("E123", f"{STAFF_B}/shift", "staff_b")
    assert "'rota'" in issue.message
    assert issue.hint == "Remove 'shift', or remove the schedule 'rota'."


def loaded(every: str) -> dict[str, Any]:
    """An item ``every`` so often, each needing a unit of the 5 of staff a for 1 h."""
    document = case()
    document["components"][0]["params"] = {"interarrival": {"dist": "constant", "value": every}}
    return document


def test_w201_counts_the_units_absent() -> None:
    """4.5 units there on average: a load of 60/13 = 4.6 is too much for them, one of
    60/14 = 4.3 is not, and 4.6 is within the 5 of nobody absent."""
    assert issues(loaded("14 min")) == []
    [issue] = issues(loaded("13 min"))
    assert (issue.code, issue.component) == ("W201", "staff_a")
    assert "mean available capacity of 4.5 (under its 'absenteeism')" in issue.message
    document = loaded("13 min")
    document["components"][2]["params"]["absenteeism"]["probability"] = 0
    assert issues(document) == []


def test_w201_is_not_judged_for_a_probability_that_cannot_be_read() -> None:
    document = loaded("13 min")
    document["components"][2]["params"]["absenteeism"]["probability"] = {"$param": "gone"}
    assert [issue.code for issue in issues(document)] == ["E150"]


def test_w201_takes_a_schedule_and_absences_together() -> None:
    """Staff b: (8 h x 4 + 8 h x 2)/24 h = 2 units on shift, 1.5 there."""
    document = case()
    document["components"][4]["params"] = {"interarrival": {"dist": "constant", "value": "35 min"}}
    [issue] = issues(document)
    assert "capacity of 1.5 (under schedule 'rota', its 'absenteeism')" in issue.message


def test_setting_it_on_an_older_file_raises_the_file_to_0_20() -> None:
    document = case()
    document["format_version"] = "0.1"
    for index in (2, 6):
        del document["components"][index]["params"]["absenteeism"]
    edit = {
        "edit": "set_setting",
        "id": "staff_a",
        "path": "/absenteeism",
        "value": {"probability": 0.1},
    }
    outcome = apply_edits(document, [edit], PROCESS_TYPES)
    assert outcome.model is not None and outcome.model["format_version"] == "0.20"
