"""Property: no document makes the model loader raise; it returns a model or an issue.

Covers the input-robustness findings of Phase 1 (docs/retrospective/
phase-1-engineering-review.md, W2; proposed-agent-setup.md, P6; #99). The answer is judged by
the harness every loader shares (``documents.py``, #568); here are the models' own cases.
"""

import copy
import json
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.model.loading import load_document, load_text
from properties.documents import AGENT, agent_model_or_issue, check, model_or_issue
from properties.profiles import examples
from properties.strategies import JSON_VALUES, Place, all_paths, with_changes

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = json.loads((ROOT / "examples" / "coffee_shop.json").read_text(encoding="utf-8"))


#: Every place in the example: each leaf, and each object and array.
PLACES = all_paths(EXAMPLE)


@given(JSON_VALUES)
def test_any_document_gives_a_model_or_an_issue(document: object) -> None:
    model_or_issue(load_document(document))


# No deadline: a valid model reaches the engine discovery and the meaning pass, and the first
# such call took 920 ms when this test was tried on 2026-11-09.
@settings(max_examples=examples(300), deadline=None)
@given(st.sampled_from(PLACES), JSON_VALUES)
def test_the_example_with_one_hostile_leaf_gives_a_model_or_an_issue(
    path: Place, value: object
) -> None:
    model_or_issue(load_document(with_changes(EXAMPLE, [(path, value)])))


@given(st.binary(max_size=200) | st.text(max_size=200))
def test_any_bytes_or_text_gives_a_model_or_an_issue(text: bytes | str) -> None:
    if isinstance(text, bytes):
        check("model text", text)
    else:
        model_or_issue(load_text(text))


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
CHAIN_PLACES = all_paths(CHAIN)


# Review of PR #495: a link ``unit`` of [] raised TypeError, and a link to an unknown member
# raised IndexError when no member loaded (two leaves at once). Up to three hostile leaves.
@settings(max_examples=examples(300), deadline=None)
@given(st.lists(st.tuples(st.sampled_from(CHAIN_PLACES), JSON_VALUES), min_size=1, max_size=3))
def test_a_chain_with_hostile_leaves_gives_a_model_or_an_issue(
    changes: list[tuple[Place, object]],
) -> None:
    model_or_issue(load_document(with_changes(CHAIN, changes)))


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
    model_or_issue(load_document(document))


AGENT_PATHS = all_paths(AGENT)


@settings(max_examples=examples(300), deadline=None)
@given(st.lists(st.tuples(st.sampled_from(AGENT_PATHS), JSON_VALUES), min_size=1, max_size=2))
@example([(("components", 0, "params", "states"), [])])
def test_an_agent_model_with_hostile_places_gives_a_model_or_an_issue(
    changes: list[tuple[Place, object]],
) -> None:
    agent_model_or_issue(with_changes(AGENT, changes))
