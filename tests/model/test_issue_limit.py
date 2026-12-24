"""The text of one model's issues is bounded where they are made (#702): a file whose issues
repeat a long name gives an answer of a fixed size, and memory grows with the file, not with its
square. Judged by size and memory, never by time."""

import json
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

from ithax.model import issues as issues_module
from ithax.model.issues import (
    MAX_ISSUE_TEXT,
    MAX_NAME_SHOWN,
    MORE_ERRORS,
    MORE_WARNINGS,
    Issue,
    issue_limit,
    quoted,
)
from ithax.model.loading import build_document, load_document, load_text
from ithax.model.migration import FORMAT_VERSION
from ithax.model.schema import schema_pass

Document = dict[str, Any]

COUNT = 2000
LONG = "i" * 40_000
KEYS = {f"k{n}": 0 for n in range(COUNT)}
RUN = [{"id": "x", "length": "1 h"}]
MINUTE = {"dist": "constant", "value": "1 min"}


def model(domain: str, **keys: Any) -> Document:
    return {"format_version": FORMAT_VERSION, "meta": {"name": "m"}, "domain": domain, **keys}


def process(*components: Document, **keys: Any) -> Document:
    listed = {"parameters": {}, "connections": [], "experiments": RUN, **keys}
    return model("process", components=list(components), **listed)


def block(kind: str, ident: str = LONG, /, **params: Any) -> Document:
    return {"id": ident, "type": kind, "params": params}


def program(**keys: Any) -> Document:
    variable = {"id": "v", "type": "continuous", "lower": 0}
    objective = {"sense": "minimize", "linear": {"v": 1}}
    given = {"parameters": {}, "variables": [variable], "constraints": [], **keys}
    return model("optimization", objective=objective, **given)


def constraint(**keys: Any) -> Document:
    return {"id": LONG, "op": "<=", "rhs": 0, **keys}


def shifts(**shift: Any) -> Document:
    return process(block("schedule", target="b", period="8 h", shifts=[shift] * COUNT))


#: Files of 60 to 140 KB, each with one long name that thousands of issues would repeat, or that
#: a check would write into the description of thousands of values.
SHAPES: dict[str, Callable[[], Document]] = {
    "schema, parameter": lambda: process(parameters={LONG: {"type": "number", "value": 1, **KEYS}}),
    "schema, component": lambda: process({**block("sink"), **KEYS}),
    "schema, terms": lambda: program(constraints=[constraint(terms=[{name: 0} for name in KEYS])]),
    "building, settings": lambda: process(block("sink", **KEYS)),
    "building, times": lambda: shifts(start="x", end="y", capacity=0),
    "building, scenario": lambda: process(
        experiments=[{"id": "x", "length": "1 h", "scenarios": [{"id": LONG, "set": KEYS}]}]
    ),
    "building, table": lambda: program(
        sets={"s": ["a"]}, tables={LONG: {"over": ["s"], "values": KEYS}}
    ),
    "building, coefficients": lambda: program(
        constraints=[constraint(linear=dict.fromkeys(KEYS, "z"))]
    ),
    "meaning, ranges": lambda: shifts(start="1 h", end="2 h", capacity=-1),
    "meaning, weights": lambda: process(
        block("branch", rule="probability", routes=["a"], weights=KEYS)
    ),
    "meaning, attributes": lambda: process(
        block(
            "source",
            interarrival=MINUTE,
            attributes={name.upper(): {"dist": "constant", "value": 1} for name in KEYS},
        )
    ),
    "meaning, coefficients": lambda: program(
        constraints=[constraint(linear=dict.fromkeys(KEYS, 1))]
    ),
    "a member of a chain": lambda: model(
        "chain",
        models=[{"id": "a", "experiment": "x", "model": process(block("sink", **KEYS))}],
        links=[],
    ),
}


def text_of(found: tuple[Issue, ...]) -> int:
    return sum(
        len(issue.component or "") + len(issue.path) + len(issue.message) + len(issue.hint)
        for issue in found
    )


@pytest.mark.parametrize("shape", SHAPES)
def test_a_long_name_in_many_issues_costs_no_more_than_the_file(shape: str) -> None:
    text = json.dumps(SHAPES[shape]())
    tracemalloc.start()
    try:
        found = load_text(text, seed_source=lambda: 1).issues
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert found
    # Each took more than 1,200 times the file before #702.
    assert peak < 400 * len(text)
    # A member's issues gain its place, "/models/0/model", after they are counted.
    assert text_of(found) < MAX_ISSUE_TEXT + 100 * len(found)
    # What a client is sent: the text, and six short keys for each issue.
    assert len(json.dumps([issue.as_dict() for issue in found])) < 1.1 * MAX_ISSUE_TEXT + (
        200 * len(found)
    )
    assert not any(issue.left_out for issue in found)


def small_limit(monkeypatch: pytest.MonkeyPatch, characters: int) -> None:
    monkeypatch.setattr(issues_module, "MAX_ISSUE_TEXT", characters)


def broken() -> Document:
    """A file whose schema pass finds unknown keys out of document order."""
    return process({**block("sink", "b"), "z": 0}, parameters={"p": {"q": 0}}, zz=0, aa=0)


def test_the_first_issues_are_kept_in_order_and_the_last_counts_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    every = load_document(broken()).issues
    assert len(every) > 4
    for kept in range(1, len(every)):
        small_limit(monkeypatch, text_of(every[:kept]))
        *listed, rest = load_document(broken()).issues
        assert tuple(listed) == every[:kept]
        left = len(every) - kept
        errors = "1 more error" if left == 1 else f"{left} more errors"
        assert rest.message == (
            f"The model file has {errors}, not listed here: the list would be too long."
        )
        assert (rest.code, rest.path, rest.component) == ("E100", "", None)
    small_limit(monkeypatch, text_of(every))
    assert load_document(broken()).issues == every


def test_no_issue_after_one_that_does_not_fit_is_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The ones listed are the first, with none missing between them."""
    small_limit(monkeypatch, 1000)
    with issue_limit() as listed:
        made = [Issue("E123", None, "/a", text, "h") for text in ("m", "m" * 1000, "n")]
        found = listed(made)
    assert [issue.message for issue in found[:-1]] == ["m"]
    assert "2 more errors" in found[-1].message


@pytest.mark.parametrize(
    ("codes", "last", "words"),
    [
        (["W200", "W201"], MORE_WARNINGS, "2 more warnings, not"),
        (["W200", "E123"], MORE_ERRORS, "2 more problems (1 of them an error), not"),
        (["E123", "W200", "E160"], MORE_ERRORS, "3 more problems (2 of them errors), not"),
        (["E123"], MORE_ERRORS, "1 more error, not"),
        (["W200", "E101"], "E100", "2 more problems (1 of them an error), not"),
    ],
)
def test_the_last_issue_says_whether_an_error_was_left_out(
    monkeypatch: pytest.MonkeyPatch, codes: list[str], last: str, words: str
) -> None:
    small_limit(monkeypatch, 10)
    with issue_limit() as listed:
        kept = Issue("W204", None, "", "short", "h")
        found = listed([kept, *(Issue(code, None, "/a", "m" * 20, "h") for code in codes)])
    assert found[0] == kept
    assert found[1].code == last
    assert words in found[1].message


def test_a_file_whose_errors_are_all_left_out_does_not_load(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for document in (process(block("sink", "s", bad=1)), process(block("sink", "Bad"))):
        with monkeypatch.context() as patch:
            small_limit(patch, 10)
            result = load_document(document)
        assert result.model is None
        (rest,) = result.issues
        assert (rest.code, rest.severity) == (MORE_ERRORS, "error")
        assert "the first is too long to show" in rest.message or "it is too long" in rest.message


def test_a_model_with_only_warnings_left_out_still_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    small_limit(monkeypatch, 10)
    result = load_document(process())  # no blocks: W204
    assert result.model is not None
    assert [issue.code for issue in result.issues] == [MORE_WARNINGS]


def test_each_way_in_gives_a_bounded_list(monkeypatch: pytest.MonkeyPatch) -> None:
    small_limit(monkeypatch, 10)
    for found in (
        schema_pass(broken()),
        build_document(process(block("sink", "s", bad=1))).issues,
        load_text(json.dumps(broken())).issues,
    ):
        assert len(found) == 1
        assert "not listed here" in found[0].message


def test_the_limit_of_one_load_is_not_the_next_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    small_limit(monkeypatch, 10)
    load_document(broken())
    assert Issue("E100", None, "/a", "m" * 50, "h").message == "m" * 50


RATE = {"period": "8 h", "pieces": [{"start": "-2 h", "end": "1 h", "rate": "1 1/h"}] * 2}


@pytest.mark.parametrize(
    "component",
    [
        block("store", "b", initial=0, reorder_point=-1, order_up_to=-2, lead_time=MINUTE),
        block(
            "schedule", "b", target="c", shifts=[{"start": "-2 h", "end": "1 h", "capacity": 1}] * 2
        ),
        block("source", "b", arrival_rate=RATE),
    ],
    ids=["store", "schedule", "source"],
)
def test_the_count_is_the_same_whichever_issues_are_listed(
    monkeypatch: pytest.MonkeyPatch, component: Document
) -> None:
    """Review of PR #723: a check that skips a value with an issue knew it by the issue's path,
    which one that is left out does not have, so the value was counted twice."""
    every = load_document(process(component)).issues
    assert any(issue.code == "E123" for issue in every)
    for kept in range(len(every)):
        small_limit(monkeypatch, text_of(every[:kept]))
        found = load_document(process(component)).issues
        assert found[:-1] == every[:kept]
        assert sum(issue.errors for issue in found) == sum(issue.errors for issue in every)


def test_an_issue_moved_to_its_place_in_the_file_is_not_counted_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    small_limit(monkeypatch, 10)
    with issue_limit() as listed:
        first = Issue("E123", None, "/a", "mmmmm", "h")
        second = Issue("E123", None, "/b", "mmmmm", "h")
        found = listed([first.moved("/models/0/a"), second.moved("/models/0/b")])
    assert [issue.path for issue in found] == ["/models/0/a", ""]
    assert "1 more error" in found[1].message


def test_a_message_cuts_a_name_only_past_the_limit() -> None:
    whole = "n" * MAX_NAME_SHOWN
    assert quoted(whole) == f"'{whole}'"
    assert quoted(whole + "n") == f"'{whole}…'"


def test_the_path_and_component_hold_a_long_name_in_full() -> None:
    name = "N" * (MAX_NAME_SHOWN + 1)
    (issue, *_) = load_document(process(block("sink", name, bad=1))).issues
    assert issue.component == name
    assert name not in issue.message
    (issue, *_) = schema_pass(process(parameters={name: 0}))
    assert issue.path == f"/parameters/{name}"
