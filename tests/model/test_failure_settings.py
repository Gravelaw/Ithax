"""A failure's ``per_unit`` and ``preventive`` in the model layer (spec 2 "Failure"; #357,
D13, #239; judge decision on #359): an older file holding either is E100; ``per_unit`` is
true or false; ``preventive`` has an ``age`` above 0 s and a ``duration``; W203 is silent
for a failure with ``per_unit``."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
WEAR = "/components/2/params"


def case(name: str) -> dict[str, Any]:
    document = json.loads((ROOT / "benchmarks" / name / "model.json").read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


@pytest.mark.parametrize("name", ["failure_per_unit", "failure_preventive"])
def test_the_benchmarks_load_with_zero_issues(name: str) -> None:
    assert issues(case(name)) == []


@pytest.mark.parametrize(
    ("name", "setting"), [("failure_per_unit", "per_unit"), ("failure_preventive", "preventive")]
)
def test_either_setting_in_a_file_of_format_0_12_is_e100(name: str, setting: str) -> None:
    document = case(name)
    document["format_version"] = "0.12"
    assert codes(document) == [("E100", f"{WEAR}/{setting}")]


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_per_unit_is_true_or_false(value: Any) -> None:
    document = case("failure_per_unit")
    document["components"][2]["params"]["per_unit"] = value
    assert codes(document) == [("E123", f"{WEAR}/per_unit")]


def test_w203_is_silent_with_per_unit_and_fires_without() -> None:
    document = case("failure_per_unit")
    assert issues(document) == []
    document["components"][2]["params"]["per_unit"] = False
    assert [issue.code for issue in issues(document)] == ["W203"]


def test_a_replacement_age_is_above_zero() -> None:
    document = case("failure_preventive")
    document["components"][2]["params"]["preventive"]["age"] = "0 h"
    assert codes(document) == [("E123", f"{WEAR}/preventive/age")]
