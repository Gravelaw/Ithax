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


@EACH
@settings(max_examples=examples(150, at_most=2_000))  # twelve calculators, 24,000 in all
@given(data=st.data())
def test_no_input_makes_a_calculator_raise(calculator: Calculator, data: st.DataObject) -> None:
    example = dict(calculator.example)
    at = data.draw(st.sampled_from(sorted(places(example), key=str)))
    done = calculator.calculate_here(replaced(example, at, data.draw(ANY)))
    assert (done.answer is None) == any(issue.severity == "error" for issue in done.issues)
    for issue in done.issues:
        assert issue.path.startswith("/inputs") and issue.message and issue.hint
    if done.answer is not None:
        json.dumps(dataclasses.asdict(done.answer), allow_nan=False)
