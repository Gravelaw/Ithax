"""A plan's planning words as a file has them (#1158; spec 1 "Planning words"): what is wrong
with one, with its code, its place and a message that says what to do."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.nonlinear.adapter import driver_input
from ithax.engines.optimize.translate import write_input
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.planning import plain
from ithax.model.validation import meaning_pass

Document = dict[str, Any]
FILE = Path(__file__).parents[1] / "compat/models/0.23/plan-with-planning-words.json"


def document() -> Document:
    """Two plants over three months: ``balance`` has the filter and the lag, ``shut`` the
    ``when``, ``store`` the ``soft``, and ``make`` the ``or_zero``."""
    found: Document = json.loads(FILE.read_text(encoding="utf-8"))
    return found


def found_in(given: Document) -> list[tuple[str, str, str]]:
    result = load_document(given)
    issues = [*result.issues, *(meaning_pass(result.model) if result.model else ())]
    return [(item.code, item.path, item.message) for item in issues]


def change(at: str, value: object) -> Callable[[Document], None]:
    """Puts ``value`` at the JSON pointer ``at``; an object there is added to."""

    def apply(given: Any) -> None:
        *before, last = at.split("/")[1:]
        for part in before:
            given = given[int(part) if isinstance(given, list) else part]
        given[int(last) if isinstance(given, list) else last] = value

    return apply


WRONG = [
    # A filter.
    ("/sets/working/over", ["plants", "weeks"], "E176", "/sets/working/over/1", "weeks"),
    ("/sets/working/members/2", ["north"], "E177", "/sets/working/members/2", "has 1 names for 2"),
    ("/sets/working/members/0/1", "may", "E177", "/sets/working/members/0", "'may'"),
    ("/sets/working/members", [], "E177", "/sets/working/members", "has no members"),
    ("/sets/all", {"alias": "working"}, "E176", "/sets/all/alias", "which is a filter"),
    ("/variables/1/over", ["working"], "E176", "/variables/1/over/0", "which is a filter"),
    # Where it is named.
    ("/constraints/0/terms/0/where", "idle", "E176", "/constraints/0/terms/0/where", "'idle'"),
    ("/constraints/0/terms/0/where", "plants", "E176", "/constraints/0/terms/0/where", "filter"),
    ("/constraints/2/where", "working", "E178", "/constraints/2/where", "'plants'"),
    # A lag.
    (
        "/constraints/0/terms/1/index/0/lag",
        0.5,
        "E123",
        "/constraints/0/terms/1/index/0/lag",
        "0.5",
    ),
    (
        "/constraints/0/terms/1/index/0/set",
        "weeks",
        "E176",
        "/constraints/0/terms/1/index/0",
        "weeks",
    ),
    ("/constraints/0/terms/1/outside", "ten", "E123", "/constraints/0/terms/1/outside", "'ten'"),
    (
        "/constraints/0/terms/1/outside",
        {"$table": "cost"},
        "E178",
        "/constraints/0/terms/1/outside",
        "no member there",
    ),
    # A soft limit.
    ("/constraints/2/soft/penalty", 0, "E123", "/constraints/2/soft/penalty", "costs nothing"),
    ("/constraints/2/soft/penalty", "x", "E123", "/constraints/2/soft/penalty", "'x'"),
    (
        "/constraints/2/soft/penalty",
        {"$table": "cost"},
        "E178",
        "/constraints/2/soft/penalty",
        "'for' does not name",
    ),
    # A limit that depends on a yes/no decision.
    ("/constraints/1/when/is", 2, "E123", "/constraints/1/when/is", "not 0 or 1"),
    ("/constraints/1/when/variable", "shut", "E175", "/constraints/1/when/variable", "'shut'"),
    (
        "/constraints/1/when/variable",
        "stock[jan]",
        "E175",
        "/constraints/1/when/variable",
        "yes/no",
    ),
    (
        "/constraints/2/when",
        {"variable": "open", "is": 1},
        "E178",
        "/constraints/2/when/variable",
        "plants",
    ),
    # The bounds that are needed.
    (
        "/constraints/2/when",
        {"variable": "open[north]", "is": 1},
        "E525",
        "/constraints/2/when",
        "'stock[jan]' has no 'upper'",
    ),
    ("/constraints/1/expression", {"variable": "make"}, "E525", "/constraints/1/when", "formula"),
    ("/variables/0/upper", None, "E525", "/variables/0/or_zero", "has no 'upper'"),
    # What only a scenario makes so.
    (
        "/scenarios",
        [{"id": "free", "set": {"overflow_cost": 0}}],
        "E123",
        "/scenarios/0/set",
        "costs nothing",
    ),
]


@pytest.mark.parametrize(("at", "value", "code", "path", "says"), WRONG)
def test_what_is_wrong_with_a_planning_word(
    at: str, value: object, code: str, path: str, says: str
) -> None:
    given = document()
    change(at, value)(given)
    if value is None:
        del given["variables"][0]["upper"], given["constraints"][1]
    told = found_in(given)
    assert [item[:2] for item in told if item[0][0] == "E"] == [(code, path)], told
    assert says in next(message for each, _, message in told if each == code)


def test_the_file_is_right() -> None:
    assert found_in(document()) == []


def test_a_limit_that_gives_way_by_too_much_warns() -> None:
    given = document()
    given["variables"][0]["upper"] = 2e7
    assert ("W520", "/constraints/1/when") in [item[:2] for item in found_in(given)]
    given["variables"][0]["upper"] = 1e4
    assert found_in(given) == []


def test_a_limit_that_would_give_way_by_more_than_a_float_is_told() -> None:
    given = document()
    given["parameters"]["size"] = {"type": "number", "value": 1}
    given["constraints"][1] |= {"linear": {"open[north]": 1}}
    given["constraints"][1]["terms"][0]["coefficient"] = {"$param": "size"}
    given["variables"][0]["upper"] = 1e200
    given["scenarios"] = [{"id": "huge", "set": {"size": 1e200}}]
    told = [item for item in found_in(given) if item[0] != "W520"]
    assert [item[:2] for item in told] == [("E123", "/scenarios/0/set")]
    assert "a number too large" in told[0][2]
    given["parameters"]["size"]["value"] = 1e200
    del given["scenarios"]
    assert ("E525", "/constraints/1/when") in [item[:2] for item in found_in(given)]


def test_outside_beside_no_lag_is_told() -> None:
    given = document()
    given["constraints"][0]["terms"][0]["outside"] = 5
    assert [item[:2] for item in found_in(given)] == [("E178", "/constraints/0/terms/0/outside")]
    given = lagged(["months"], outside=3)
    assert ("E178", "/constraints/0/expression/outside") in [i[:2] for i in found_in(given)]


def test_a_filter_chooses_in_the_order_of_what_names_it() -> None:
    """The filter's sets are not in the order of the limit's, which has one more."""
    given = document()
    given["sets"]["weeks"] = ["one", "two"]
    shut = given["constraints"][1] | {"for": ["months", "weeks", "plants"], "where": "working"}
    given["constraints"] = [shut]
    model = load_document(given).model
    assert model is not None and model.program is not None
    kept = {tuple(pair) for pair in given["sets"]["working"]["members"]}
    assert [item.id for item in model.program.constraints] == [
        f"shut[{month},{week},{plant}]"
        for month in given["sets"]["months"]
        for week in given["sets"]["weeks"]
        for plant in given["sets"]["plants"]
        if (plant, month) in kept
    ]


def test_an_older_file_has_none_of_them() -> None:
    given = document() | {"format_version": "0.22"}
    told = [item[:2] for item in found_in(given)]
    for path in (
        "/sets/working",
        "/variables/0/or_zero",
        "/constraints/0/terms/0/where",
        "/constraints/0/terms/1/index/0",
        "/constraints/0/terms/1/outside",
        "/constraints/1/when",
        "/constraints/2/soft",
    ):
        assert ("E100", path) in told


def lagged(index: object, **more: object) -> Document:
    """``document`` with its stock carried on in a formula."""
    given = document()
    balance = given["constraints"][0]
    del balance["terms"][1]
    balance["expression"] = {"variable": "stock", "index": index, **more}
    return given


def test_a_formula_reads_the_month_before_and_a_filter() -> None:
    given = lagged([{"set": "months", "lag": 1}], outside={"$table": "opening"})
    given["constraints"][0]["terms"] = given["constraints"][0]["terms"][1:]
    of = {"variable": "make"}
    given["constraints"][0]["expression"] = {
        "sum": [
            given["constraints"][0]["expression"],
            {"sum_over": {"sets": ["plants"], "where": "working", "of": of}},
        ]
    }
    given["run"]["engine"] = "scip"
    model = load_document(given).model
    assert isinstance(model, Model) and model.program is not None
    first, second, _ = (str(item.expression) for item in model.program.constraints[:3])
    assert "20" in first and "make[south,jan]" not in first
    assert "stock[jan]" in second and "make[south,feb]" in second


@pytest.mark.parametrize(
    ("index", "outside", "code", "path"),
    [
        ([{"set": "months", "lag": "1"}], 0, "E123", "/constraints/0/expression/index/0/lag"),
        (
            [{"set": "months", "lag": 1}],
            {"variable": "x"},
            "E520",
            "/constraints/0/expression/outside",
        ),
        (
            [{"set": "months", "lag": 1}],
            {"$table": "no"},
            "E176",
            "/constraints/0/expression/outside",
        ),
        ([{"set": "months"}], 0, "E520", "/constraints/0/expression"),
    ],
)
def test_a_lag_in_a_formula_that_cannot_be_read(
    index: object, outside: object, code: str, path: str
) -> None:
    told = [item[:2] for item in found_in(lagged(index, outside=outside))]
    assert [item for item in told if item[0] != "E523"] == [(code, path)]


def test_a_filter_in_a_formula_that_is_none() -> None:
    given = lagged(["months"])
    summed = {"sum_over": {"sets": ["plants"], "where": "idle", "of": {"variable": "make"}}}
    given["constraints"][0]["expression"] = summed
    told = [item[:2] for item in found_in(given) if item[0] != "E523"]
    assert told == [("E176", "/constraints/0/expression/sum_over/where")]


def test_no_planning_word_reaches_an_engine_unwritten(tmp_path: Path) -> None:
    model = load_document(document()).model
    assert model is not None and model.program is not None
    with pytest.raises(ValueError, match="planning words"):
        write_input(model.program, tmp_path)
    with pytest.raises(ValueError, match="planning words"):
        driver_input(model.program)
    written = plain(model.program)
    assert plain(written) is written
    write_input(written, tmp_path)
