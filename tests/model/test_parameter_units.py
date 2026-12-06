"""A parameter's ``unit`` (format 0.17; spec 5 "Parameters"; #437).

A ``quantity`` parameter may name a unit, so a rate (``1/d``) can be a parameter that
scenarios and searches vary. Without a unit it stays a time (spec 1). A place that takes a
time refuses a rate parameter, and the reverse (E152).
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.schema import newer_minor
from ithax.model.units import Dimension, Quantity

ROOT = Path(__file__).resolve().parents[2]
COFFEE: dict[str, Any] = json.loads((ROOT / "examples" / "coffee_shop.json").read_text("utf-8"))


def coffee(**parameter: Any) -> dict[str, Any]:
    document = copy.deepcopy(COFFEE)
    document["format_version"] = "0.17"
    document["parameters"]["contact"] = {"type": "quantity", "value": "0.5 1/d", **parameter}
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


def test_a_rate_parameter_loads_in_si() -> None:
    result = load_document(coffee(unit="1/d", min="0.1 1/d", max="1 1/d"))
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    parameter = result.model.parameters["contact"]
    assert parameter.unit == "1/d"
    assert parameter.value == Quantity(0.5 / 86_400, Dimension.RATE)
    assert parameter.max == Quantity(1 / 86_400, Dimension.RATE)


def test_a_parameter_without_a_unit_stays_a_time() -> None:
    document = coffee(value="2 min")
    result = load_document(document)
    assert result.model is not None
    assert result.model.parameters["contact"].unit is None
    assert result.model.parameters["contact"].value == Quantity(120.0, Dimension.TIME)


def test_a_value_of_another_dimension_is_e140() -> None:
    assert codes(coffee(unit="1/d", value="2 h")) == [("E140", "/parameters/contact/value")]
    assert codes(coffee(unit="h")) == [("E140", "/parameters/contact/value")]


def test_scenario_values_follow_the_unit() -> None:
    document = coffee(unit="1/d")
    document["experiments"][0]["scenarios"] = [{"id": "high", "set": {"contact": "0.9 1/d"}}]
    result = load_document(document)
    assert result.model is not None
    assert result.model.experiments[0].scenarios[0].set["contact"] == Quantity(
        0.9 / 86_400, Dimension.RATE
    )
    document["experiments"][0]["scenarios"][0]["set"]["contact"] = "3 h"
    assert codes(document) == [("E140", "/experiments/0/scenarios/0/set/contact")]


@pytest.mark.parametrize(
    ("parameter", "fragment"),
    [
        ({"type": "number", "value": 2, "unit": "1/d"}, "only a 'quantity' parameter"),
        ({"unit": "1/week"}, "it must be 's', 'min', 'h', 'd', '1/s', '1/min', '1/h' or '1/d'"),
        ({"unit": 3}, "it must be"),
    ],
)
def test_e123_a_unit_that_cannot_be(parameter: dict[str, Any], fragment: str) -> None:
    found = issues(coffee(**parameter))
    assert [(issue.code, issue.path) for issue in found] == [("E123", "/parameters/contact/unit")]
    assert fragment in found[0].message


def test_e152_a_rate_parameter_where_a_time_is_taken() -> None:
    document = coffee(unit="1/d")
    till = next(item for item in document["components"] if item["type"] == "server")
    till["params"]["service"] = {"dist": "exponential", "mean": {"$param": "contact"}}
    found = issues(document)
    assert [issue.code for issue in found] == ["E152"]
    assert found[0].path.endswith("/service/mean")
    assert "which is a rate (its 'unit' is '1/d'); this place takes a time" in found[0].message


def test_a_unit_in_an_older_minor_is_e100_and_an_edit_raises_the_file() -> None:
    document = coffee(unit="1/d")
    document["format_version"] = "0.16"
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E100", "/parameters/contact/unit")]
    assert "arrived in format version 0.17" in found[0].message
    assert newer_minor(document) == "17"
