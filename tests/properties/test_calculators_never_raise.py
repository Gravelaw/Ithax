"""No input makes a calculator raise, or give an answer JSON cannot hold (spec 5 "Acceptance
criteria"; ``docs/agents/rules.md`` "Treat as P1"; #779): each calculator's worked example, with
one place in it changed to any JSON value, NaN, infinities and lone surrogates included. A
calculator that runs in a child process is tried here in this one: the child's own exception
would only be an E413."""

import copy
import dataclasses
import json
from collections.abc import Iterator
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Calculator
from properties.profiles import examples

EACH = pytest.mark.parametrize("calculator", CALCULATORS.values(), ids=list(CALCULATORS))
#: Those worked out by a formula here: an engine's own process holds what it raises (E413).
FORMULAS = [one for one in CALCULATORS.values() if one.limits is None]


def places(value: Any, at: tuple[str | int, ...] = ()) -> Iterator[tuple[str | int, ...]]:
    """Every place in ``value``, its own included."""
    yield at
    if isinstance(value, dict | list):
        for key, item in value.items() if isinstance(value, dict) else enumerate(value):
            yield from places(item, (*at, key))


def replaced(value: Any, at: tuple[str | int, ...], new: object) -> Any:
    if not at:
        return new
    changed = copy.deepcopy(value)
    inner = changed
    for key in at[:-1]:
        inner = inner[key]
    inner[at[-1]] = new
    return changed


ANY = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.just(10**400)
    | st.floats()
    | st.sampled_from(["", "nominal", "1 h", "0 1/h", "\ud800", "x" * 500]),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=5), inner),
    max_leaves=6,
)


def ends(schema: dict[str, Any], value: Any, at: tuple[str | int, ...] = ()) -> Iterator[Any]:
    """Each number of ``value`` as its place and an end of its range, or a number next to 0."""
    if isinstance(value, dict):
        for name, item in value.items():
            yield from ends(schema["properties"][name], item, (*at, name))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from ends(schema["items"], item, (*at, index))
    else:
        known = {schema[end] for end in ("minimum", "exclusiveMinimum", "maximum") if end in schema}
        yield from ((at, end) for end in sorted(known | ({5e-324} if 0 in known else set())))


@EACH
@settings(max_examples=examples(150))
@given(data=st.data())
def test_no_input_makes_a_calculator_raise(calculator: Calculator, data: st.DataObject) -> None:
    example = dict(calculator.example)
    at = data.draw(st.sampled_from(sorted(places(example), key=str)))
    answers_or_says_why(calculator, replaced(example, at, data.draw(ANY)))


@pytest.mark.parametrize("calculator", FORMULAS, ids=[one.kind for one in FORMULAS])
@settings(max_examples=examples(300))
@given(data=st.data())
def test_no_numbers_at_the_ends_of_their_ranges_do(
    calculator: Calculator, data: st.DataObject
) -> None:
    """Several at once: a product of two that are each in range may be too small or too large."""
    inputs = dict(calculator.example)
    found = list(ends(calculator.entry()["inputs"], inputs))
    some = st.lists(st.sampled_from(found), max_size=4) if found else st.just([])
    for at, end in data.draw(some):
        inputs = replaced(inputs, at, end)
    answers_or_says_why(calculator, inputs)


def answers_or_says_why(calculator: Calculator, inputs: object) -> None:
    done = calculator.calculate_here(inputs)
    assert (done.answer is None) == any(issue.severity == "error" for issue in done.issues)
    for issue in done.issues:
        assert issue.path.startswith("/inputs") and issue.message and issue.hint
    if done.answer is not None:
        json.dumps(dataclasses.asdict(done.answer), allow_nan=False)
