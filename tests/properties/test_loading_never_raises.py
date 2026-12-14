"""Property: no document makes the model loader raise; it returns a model or an issue.

Covers the input-robustness findings of Phase 1 (docs/retrospective/
phase-1-engineering-review.md, W2; proposed-agent-setup.md, P6; #99).
"""

import copy
import json
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.model.loading import load_document, load_text
from ithax.model.validation import InstalledEngine
from properties.profiles import examples
from properties.strategies import JSON_VALUES

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = json.loads((ROOT / "examples" / "coffee_shop.json").read_text(encoding="utf-8"))


def _leaf_paths(value: object, path: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _leaf_paths(v, (*path, k))] or [path]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in _leaf_paths(v, (*path, i))] or [path]
    return [path]


LEAVES = _leaf_paths(EXAMPLE)


@given(JSON_VALUES)
def test_any_document_gives_a_model_or_an_issue(document: object) -> None:
    result = load_document(document)
    assert result.model is not None or result.issues


# No deadline: a valid model reaches the engine discovery and the meaning pass, and the first
# such call took 920 ms when this test was tried on 2026-11-09.
@settings(max_examples=examples(300), deadline=None)
@given(st.sampled_from(LEAVES), JSON_VALUES)
def test_the_example_with_one_hostile_leaf_gives_a_model_or_an_issue(
    path: tuple[object, ...], value: object
) -> None:
    document = copy.deepcopy(EXAMPLE)
    target: object = document
    for key in path[:-1]:
        target = target[key]  # type: ignore[index]
    if path:
        target[path[-1]] = value  # type: ignore[index]
    result = load_document(document)
    assert result.model is not None or result.issues


@given(st.binary(max_size=200) | st.text(max_size=200))
def test_any_bytes_or_text_gives_a_model_or_an_issue(text: bytes | str) -> None:
    result = load_text(text)
    assert result.model is not None or result.issues


PRODUCT_MIX = json.loads(
    (Path(__file__).resolve().parents[2] / "benchmarks" / "product_mix" / "model.json").read_text(
        "utf-8"
    )
)


@settings(max_examples=examples(300), deadline=None)
@given(
    st.integers(min_value=-(10**400), max_value=10**400)
    | st.integers(min_value=2**52, max_value=2**64),
    st.sampled_from([("constraints", 0, "rhs"), ("objective", "linear", "chairs")]),
)
def test_a_whole_number_in_an_optimization_model_is_e197_exactly_when_inexact(
    number: int, path: tuple[object, ...]
) -> None:
    # #259: a whole number loads when a float holds it exactly, and is E197 otherwise.
    document = copy.deepcopy(PRODUCT_MIX)
    holder = document
    for key in path[:-1]:
        holder = holder[key]
    holder[path[-1]] = number
    codes = [issue.code for issue in load_document(document).issues if issue.code == "E197"]
    try:
        exact = int(float(number)) == number
    except OverflowError:
        exact = False
    assert codes == ([] if exact else ["E197"])


CHAIN = json.loads(
    (ROOT / "tests" / "compat" / "models" / "0.18" / "chain_of_two_cafes.json").read_text("utf-8")
)
CHAIN["links"][0]["unit"] = "min"  # so the link's ``unit`` is a leaf too
CHAIN_LEAVES = _leaf_paths(CHAIN)


# Review of PR #495: a link ``unit`` of [] raised TypeError, and a link to an unknown member
# raised IndexError when no member loaded (two leaves at once). Up to three hostile leaves.
@settings(max_examples=examples(300), deadline=None)
@given(st.lists(st.tuples(st.sampled_from(CHAIN_LEAVES), JSON_VALUES), min_size=1, max_size=3))
def test_a_chain_with_hostile_leaves_gives_a_model_or_an_issue(
    changes: list[tuple[tuple[object, ...], object]],
) -> None:
    document = copy.deepcopy(CHAIN)
    for path, value in changes:
        target: object = document
        try:
            for key in path[:-1]:
                target = target[key]  # type: ignore[index]
            target[path[-1]] = value  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            continue  # an earlier change replaced this leaf's parent
    result = load_document(document)
    assert result.model is not None or result.issues


ENDS = ["first", "second", "zz"]


# Second review of PR #495: the case of no member loaded and a link to an unknown member
# needs whole member models replaced at once, past three hostile leaves; here each member
# model is kept or replaced, and each link end is drawn from the members and one unknown.
@settings(max_examples=examples(300), deadline=None)
@given(
    st.lists(st.one_of(st.none(), JSON_VALUES), min_size=2, max_size=2),
    st.lists(
        st.tuples(st.sampled_from(ENDS), st.sampled_from(ENDS)),
        max_size=3,
    ),
)
def test_a_chain_with_hostile_members_and_links_gives_a_model_or_an_issue(
    models: list[object], ends: list[tuple[str, str]]
) -> None:
    document = copy.deepcopy(CHAIN)
    for member, replacement in zip(document["models"], models, strict=True):
        if replacement is not None:
            member["model"] = replacement
    template = document["links"][0]
    document["links"] = [
        {
            **copy.deepcopy(template),
            "from": {**template["from"], "model": source},
            "to": {**template["to"], "model": target},
        }
        for source, target in ends
    ]
    result = load_document(document)
    assert result.model is not None or result.issues


#: An agent model (spec 5 "Agent-based models"; #439), loaded with an agent engine so the
#: meaning pass's agent checks run (review of PR #500: ``states: []`` raised IndexError).
AGENT = {
    "format_version": "0.17",
    "meta": {"name": "SIR"},
    "domain": "agent",
    "parameters": {"beta": {"type": "quantity", "unit": "1/d", "value": "0.5 1/d"}},
    "components": [
        {
            "id": "people",
            "type": "population",
            "params": {
                "count": 100,
                "states": ["susceptible", "infected", "recovered"],
                "initial": {"susceptible": 95, "infected": 5},
            },
        },
        {
            "id": "infection",
            "type": "transition",
            "params": {
                "population": "people",
                "from": "susceptible",
                "to": "infected",
                "rate": {"$param": "beta"},
                "contact": "infected",
            },
        },
    ],
    "experiments": [{"id": "base", "length": "10 d", "time_step": "0.1 d", "replications": 3}],
}
AGENT_ENGINES = (InstalledEngine("mesa", ("agent",)),)


def _all_paths(value: object, path: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    """Every place in ``value``, objects and arrays included, so a whole list (``states``)
    can be replaced, as well as each leaf."""
    inner: list[tuple[object, ...]] = []
    if isinstance(value, dict):
        inner = [p for k, v in value.items() for p in _all_paths(v, (*path, k))]
    elif isinstance(value, list):
        inner = [p for i, v in enumerate(value) for p in _all_paths(v, (*path, i))]
    return [path, *inner] if path else inner


AGENT_PATHS = _all_paths(AGENT)


@settings(max_examples=examples(300), deadline=None)
@given(st.lists(st.tuples(st.sampled_from(AGENT_PATHS), JSON_VALUES), min_size=1, max_size=2))
@example([(("components", 0, "params", "states"), [])])
def test_an_agent_model_with_hostile_places_gives_a_model_or_an_issue(
    changes: list[tuple[tuple[object, ...], object]],
) -> None:
    document = copy.deepcopy(AGENT)
    for path, value in changes:
        target: object = document
        try:
            for key in path[:-1]:
                target = target[key]  # type: ignore[index]
            target[path[-1]] = value  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            continue  # an earlier change replaced this place's parent
    result = load_document(document, engines=AGENT_ENGINES)
    assert result.model is not None or result.issues
