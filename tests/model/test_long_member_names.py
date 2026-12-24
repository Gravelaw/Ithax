"""A name that the expansion of an indexed program would write once for each member costs no more
than the file when it is too long (#727): 115 KB with an id of 80,000 characters over 4,000
members took 322 MB. Judged by memory, never by time."""

import json
import tracemalloc
from typing import Any

import pytest

from ithax.model.issues import MAX_NAME_SHOWN
from ithax.model.loading import load_document, load_text
from ithax.model.migration import FORMAT_VERSION

COUNT = 4000
LONG = "i" * 80_000
MANY = [f"m{n}" for n in range(COUNT)]


def program(
    sets: dict[str, list[str]],
    variables: dict[str, list[str]],
    constraints: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Each variable by its ``over`` and each constraint by its ``for``."""
    first = next(iter(variables))
    return {
        "format_version": FORMAT_VERSION,
        "meta": {"name": "m"},
        "domain": "optimization",
        "sets": sets,
        "variables": [
            {"id": ident, "type": "continuous", "lower": 0, "over": over}
            for ident, over in variables.items()
        ],
        "objective": {"sense": "minimize", "terms": [{"variable": first}]},
        "constraints": [
            {"id": ident, "for": over, "op": ">=", "rhs": 1, "terms": [{"variable": first}]}
            for ident, over in (constraints or {}).items()
        ],
    }


SHAPES = {
    "a variable's id": program({"s": MANY}, {LONG: ["s"]}),
    "a constraint's id": program({"s": MANY}, {"x": ["s"]}, {LONG: ["s"]}),
    "a member, beside another set": program({"s": MANY, "t": [LONG]}, {"x": ["s", "t"]}),
    "a member, over many variables": program({"t": [LONG]}, {key: ["t"] for key in MANY}),
}


@pytest.mark.parametrize("shape", SHAPES)
def test_a_long_name_costs_no_more_than_the_file(shape: str) -> None:
    text = json.dumps(SHAPES[shape])
    tracemalloc.start()
    try:
        found = load_text(text)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert found.model is None
    assert [issue.code for issue in found.issues] == ["E111"]
    assert peak < 40 * len(text)


@pytest.mark.parametrize(
    ("ident", "codes"),
    [
        ("i" * MAX_NAME_SHOWN, ["E111", "E175"]),
        ("i" * (MAX_NAME_SHOWN + 1), ["E111"]),
    ],
    ids=["expanded", "not expanded"],
)
def test_only_a_name_too_long_to_show_leaves_the_program_as_declared(
    ident: str, codes: list[str]
) -> None:
    """The checks of the expanded program (E175 for a name in ``linear``) wait for a shorter id."""
    document = program({"s": ["a", "b"]}, {ident: ["s"]})
    document["objective"]["linear"] = {"absent": 1}
    found = load_document(document)
    assert [issue.code for issue in found.issues] == codes


def test_a_long_id_without_sets_is_written_once_so_every_check_runs() -> None:
    document = program({}, {LONG: []})
    document["objective"]["linear"] = {"absent": 1}
    assert [issue.code for issue in load_document(document).issues] == ["E111", "E175"]
