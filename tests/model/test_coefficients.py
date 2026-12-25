"""W520 (#787): a constraint whose numbers are too large or too far apart for a solver."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).parent / "fixtures/issues/W520_no_limit_written_as_a_large_number.json"
SITES: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))


def warned(linear: dict[str, Any]) -> list[Issue]:
    """The issues of the two-site model with ``linear`` in its constraint ``room``."""
    document = copy.deepcopy(SITES)
    document["constraints"][0]["linear"] = linear
    result = load_document(document)
    assert result.model is not None
    return list(result.issues)


def test_the_warning_names_both_numbers_and_what_to_do() -> None:
    (issue,) = warned({"ship": 1, "open": -100000000})
    assert (issue.code, issue.path, issue.severity) == (
        "W520",
        "/constraints/0/linear",
        "warning",
    )
    assert issue.message == (
        "In the 'linear' of constraint 'room' the coefficient of 'open' is 1e+08 and that of "
        "'ship' is 1, in size: numbers too large or too far apart for a solver, which may find no "
        "plan or miss "
        "a better one."
    )
    assert "such as the total demand" in issue.hint


@pytest.mark.parametrize(
    ("linear", "fires"),
    [
        ({"ship": 1, "open": -(10**7)}, True),
        ({"ship": 1, "open": -(10**7) + 1}, False),
        ({"ship": 1e-9, "open": 1}, True),
        ({"ship": 1e8, "open": 1e8}, False),  # large, and alike
        ({"ship": 1e-9}, False),  # small alone: the row is scaled for the solver
        ({"ship": 1e15}, True),
        ({"ship": 0, "open": 1e8}, False),
        ({"ship": 1e-300, "open": 1e300}, True),
    ],
)
def test_where_the_warning_starts(linear: dict[str, Any], fires: bool) -> None:
    assert [issue.code for issue in warned(linear)] == (["W520"] if fires else [])


def test_one_coefficient_too_large_is_named_alone() -> None:
    (issue,) = warned({"ship": 1e15})
    assert "the coefficient of 'ship' is 1e+15, in size" in issue.message


def test_an_indexed_constraint_names_its_first_member_that_does_so() -> None:
    """Also when a constraint of several members stands before it."""
    cap = {"over": ["plant"], "values": {"a": 10, "b": 100000000, "c": 200000000}}
    room = [
        {"variable": "ship", "coefficient": 1},
        {"variable": "open", "coefficient": {"$table": "cap"}},
    ]
    document = {
        **copy.deepcopy(SITES),
        "format_version": "0.2",
        "sets": {"plant": ["a", "b", "c"]},
        "tables": {"cap": cap},
    }
    document["variables"] = [
        {"id": "open", "type": "binary", "over": ["plant"]},
        {"id": "ship", "type": "continuous", "lower": 0, "over": ["plant"]},
    ]
    document["objective"] = {"sense": "minimize", "linear": {"ship[a]": 1}}
    few = {"for": ["plant"], "terms": [room[0]], "op": ">=", "rhs": 1}
    document["constraints"] = [
        {"id": "least", **few},
        {"id": "room", "for": ["plant"], "terms": room, "op": "<=", "rhs": 0},
    ]
    issues = load_document(document).issues
    assert [(issue.code, issue.path) for issue in issues] == [("W520", "/constraints/1/terms")]
    assert "In the 'terms' of constraint 'room[b]'" in issues[0].message


@pytest.mark.parametrize(
    "path",
    [
        *sorted(ROOT.glob("templates/*/model.json")),
        *sorted(ROOT.glob("examples/*.json")),
        *sorted(ROOT.glob("benchmarks/*/model.json")),
    ],
    ids=lambda path: f"{path.parent.name}-{path.stem}",
)
def test_the_shipped_models_give_no_w520_and_no_w206(path: Path) -> None:
    issues = load_document(json.loads(path.read_text(encoding="utf-8"))).issues
    # A very large limit (#846) and machines a crew that stays cannot use (#809) are what
    # these two benchmarks test.
    stated = {"linked_decision": {"W520"}, "crew_and_breakdowns": {"W206"}}.get(
        path.parent.name, set()
    )
    assert {"W520", "W206"} & {issue.code for issue in issues} == stated
