"""A template's ``inputs`` (spec 4 "Template package", #599)."""

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from ithax.templates.inputs import BLANK, MAX_HELP_WORDS, input_problems
from ithax.templates.package import installed_types

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"


def read(tid: str, name: str) -> Any:
    return json.loads((TEMPLATES / tid / name).read_text(encoding="utf-8"))


def problems(inputs: object, tid: str = "coffee_shop") -> list[str]:
    model: Mapping[str, Any] = read(tid, "model.json")
    return [found.path for found in input_problems(inputs, model, installed_types(model["domain"]))]


def inputs_with(change: Callable[[list[Any]], object]) -> list[Any]:
    inputs: list[Any] = read("coffee_shop", "template.json")["inputs"]
    change(inputs)
    return inputs


@pytest.mark.parametrize(
    ("change", "paths"),
    [
        (lambda inputs: None, []),
        (lambda inputs: inputs[2].update(help="Now."), []),
        (lambda inputs: inputs.__delitem__(slice(1, None)), [""]),
        (lambda inputs: inputs.extend(inputs * 2), [""]),
        (lambda inputs: inputs[0].update(unit="min"), ["/0"]),
        (lambda inputs: inputs[1].pop("label"), ["/1"]),
        (lambda inputs: inputs.__setitem__(1, "tills"), ["/1"]),
        (lambda inputs: inputs[1].update(label="It takes long"), ["/1/label"]),
        (lambda inputs: inputs[1].update(label=f"{BLANK} or {BLANK}"), ["/1/label"]),
        (lambda inputs: inputs[1].update(label=3), ["/1/label"]),
        (lambda inputs: inputs[1].update(help="a " * MAX_HELP_WORDS), []),
        (lambda inputs: inputs[1].update(help="a " * (MAX_HELP_WORDS + 1)), ["/1/help"]),
        (lambda inputs: inputs[1].update(help=""), ["/1/help"]),
        (lambda inputs: inputs[1].update(help=None), ["/1/help"]),
        (lambda inputs: inputs[1].update(place=inputs[0]["place"]), ["/1/place"]),
        # The same number, named by its distribution and by itself.
        (
            lambda inputs: inputs[1].update(
                place={**inputs[0]["place"], "path": "/interarrival/mean"}
            ),
            ["/1/place"],
        ),
    ],
)
def test_each_rule_of_the_list(change: Callable[[list[Any]], object], paths: list[str]) -> None:
    assert problems(inputs_with(change)) == paths


@pytest.mark.parametrize("inputs", [None, {}, "tills", 3])
def test_the_inputs_are_a_list(inputs: object) -> None:
    assert problems(inputs) == [""]


SERVICE = {"edit": "set_setting", "id": "till", "path": "/service"}


@pytest.mark.parametrize(
    ("place", "tid", "is_right"),
    [
        (SERVICE, "coffee_shop", True),
        ({**SERVICE, "path": "/service/mean"}, "coffee_shop", True),
        # A word, a block, a parameter reference and what is in it are no number to type.
        ({**SERVICE, "path": "/service/dist"}, "coffee_shop", False),
        ({**SERVICE, "path": ""}, "coffee_shop", False),
        ({**SERVICE, "path": "/capacity"}, "coffee_shop", False),
        ({**SERVICE, "path": "/capacity/$param"}, "coffee_shop", False),
        ({**SERVICE, "path": "/queue_capacity"}, "coffee_shop", False),
        ({**SERVICE, "path": "service"}, "coffee_shop", False),
        ({**SERVICE, "id": "desk"}, "coffee_shop", False),
        ({**SERVICE, "value": 3}, "coffee_shop", False),
        ({**SERVICE, "path": 3}, "coffee_shop", False),
        ({"edit": "set_parameter", "id": "tills"}, "coffee_shop", True),
        ({"edit": "set_parameter", "id": "desks"}, "coffee_shop", False),
        ({"edit": "set_label", "id": "till"}, "coffee_shop", False),
        ({"edit": ["set_path"]}, "coffee_shop", False),
        ({}, "coffee_shop", False),
        ("till", "coffee_shop", False),
        # A number that no edit reaches.
        ({"edit": "set_path", "path": "/experiments/0/replications"}, "coffee_shop", False),
        ({"edit": "set_path", "path": "/constraints/1/rhs"}, "product_mix", True),
        ({"edit": "set_path", "path": "/constraints/2/rhs"}, "product_mix", False),
        ({"edit": "set_path", "path": "/tables/need/values/mon"}, "staff_rota", True),
        ({"edit": "set_path", "path": "/tables/need/values"}, "staff_rota", False),
        # A number written as an expression is one; a formula is not.
        ({"edit": "set_setting", "id": "bag", "path": "/initial"}, "drug_infusion", True),
        ({"edit": "set_setting", "id": "infusion", "path": "/rate"}, "drug_infusion", False),
    ],
)
def test_a_place_holds_one_number_that_an_edit_sets(
    place: object, tid: str, is_right: bool
) -> None:
    inputs = read(tid, "template.json")["inputs"]
    # Not another way to name the same number.
    ident = place.get("id") if isinstance(place, dict) else None
    others = [
        item
        for item in inputs
        if item["place"] != place and (ident is None or item["place"].get("id") != ident)
    ][:2]
    assert problems([*others, {"label": f"It is {BLANK}", "place": place}], tid) == (
        [] if is_right else ["/2/place"]
    )
