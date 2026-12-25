"""E197 (#259; AKS-108 "Left"): a whole number in an ``optimization`` model that a float
cannot hold exactly, found at load. HiGHS works in floats, so 2**53 + 1 would be solved as
2**53, and 10**400 used to stop ``translate`` with an ``OverflowError`` (E190)."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
PRODUCT_MIX = json.loads((ROOT / "benchmarks" / "product_mix" / "model.json").read_text("utf-8"))
TRANSPORT = json.loads((ROOT / "benchmarks" / "transport" / "model.json").read_text("utf-8"))
INEXACT = 2**53 + 1


def found(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


def setter(*path: Any) -> Callable[[dict[str, Any], int], None]:
    def put(document: dict[str, Any], value: int) -> None:
        holder: Any = document
        for key in path[:-1]:
            holder = holder[key]
        holder[path[-1]] = value

    return put


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("constraints", 0, "rhs"), INEXACT),
        (("constraints", 0, "rhs"), 10**400),
        (("constraints", 0, "linear", "chairs"), -INEXACT),
        (("objective", "linear", "tables"), INEXACT),
        (("variables", 0, "lower"), INEXACT),
        (("variables", 1, "upper"), 10**400),
    ],
)
def test_an_inexact_whole_number_is_e197_where_it_is(path: tuple[Any, ...], value: int) -> None:
    document = copy.deepcopy(PRODUCT_MIX)
    setter(*path)(document, value)
    pointer = "/" + "/".join(str(part) for part in path)
    assert found(document) == [("E197", pointer)]


def test_the_message_names_the_place_and_the_float_it_would_become() -> None:
    document = copy.deepcopy(PRODUCT_MIX)
    document["constraints"][0]["rhs"] = INEXACT
    [issue] = load_document(document).issues
    assert issue.severity == "error" and issue.component is None
    assert "the 'rhs' of constraint 'wood'" in issue.message
    assert "9007199254740992" in issue.message
    assert "Traceback" not in issue.message


@pytest.mark.parametrize("value", [2**53, 2**60, -(2**53)])
def test_a_whole_number_a_float_holds_exactly_loads(value: int) -> None:
    document = copy.deepcopy(PRODUCT_MIX)
    document["constraints"][0]["rhs"] = value
    assert found(document) == []


def test_a_table_value_and_a_term_coefficient_are_checked() -> None:
    document = copy.deepcopy(TRANSPORT)
    document["tables"]["cost"]["values"]["north"]["city"] = INEXACT
    document["constraints"][0]["terms"][0]["coefficient"] = 10**400
    assert found(document) == [
        ("E197", "/tables/cost/values/north/city"),
        ("E197", "/constraints/0/terms/0/coefficient"),
    ]


def test_a_process_whole_number_is_not_e197() -> None:
    # SimPy counts in Python integers, so a large capacity is exact there.
    coffee = json.loads((ROOT / "examples" / "coffee_shop.json").read_text("utf-8"))
    for component in coffee["components"]:
        if component["type"] == "server":
            component["params"]["capacity"] = INEXACT
            break
    assert "E197" not in [code for code, _ in found(coffee)]


def test_whole_coefficients_that_cancel_to_an_exact_sum_load() -> None:
    # Review of PR #374: 2**60 + 1 - 1 is 2**60, which a float holds; the order of the terms
    # does not change that.
    document = copy.deepcopy(TRANSPORT)
    document["variables"].append({"id": "x", "type": "continuous", "lower": 0})
    terms = [{"variable": "x", "coefficient": value} for value in (2**60, 1, -1)]
    document["constraints"].append({"id": "cap", "terms": terms, "op": "<=", "rhs": 5})
    assert found(document) == [("W520", "/constraints/2/terms")]  # large for a solver (#787)
