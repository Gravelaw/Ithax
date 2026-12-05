"""Item attributes in the model layer (#358; C5, D11; spec 2 "Attributes"): a source's
``attributes``, the branch rule ``attribute`` with ``attribute`` and ``matches``, and the
``priority`` discipline with ``priority_attribute``, added in format 0.16."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]


def case(name: str) -> dict[str, Any]:
    document = json.loads((ROOT / "benchmarks" / name / "model.json").read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def params(document: dict[str, Any], index: int) -> dict[str, Any]:
    found = document["components"][index]["params"]
    assert isinstance(found, dict)
    return found


def issues(document: dict[str, Any]) -> list[tuple[str, str]]:
    found: list[Issue] = list(load_document(document).issues)
    return [(issue.code, issue.path) for issue in found]


@pytest.mark.parametrize("name", ["priority_mm1", "attribute_routing"])
def test_the_benchmarks_load_with_zero_issues(name: str) -> None:
    assert issues(case(name)) == []


@pytest.mark.parametrize(
    ("index", "setting"),
    [(0, "attributes"), (2, "priority_attribute"), (3, "attribute"), (3, "matches")],
)
def test_each_setting_in_a_file_of_format_0_15_is_e100(index: int, setting: str) -> None:
    document = case("priority_mm1")
    document["format_version"] = "0.15"
    path = f"/components/{index}/params/{setting}"
    assert ("E100", path) in issues(document)
    [issue] = [found for found in load_document(document).issues if found.path == path]
    assert issue.hint == f"Set 'format_version' to \"0.16\", or remove '{setting}'."


def test_priority_needs_its_attribute() -> None:
    document = case("priority_mm1")
    del params(document, 2)["priority_attribute"]
    assert issues(document) == [("E122", "/components/2/params/priority_attribute")]


@pytest.mark.parametrize("setting", ["attribute", "matches"])
def test_the_attribute_rule_needs_its_settings(setting: str) -> None:
    document = case("priority_mm1")
    del params(document, 3)[setting]
    assert issues(document) == [("E122", f"/components/3/params/{setting}")]


def test_an_attribute_name_must_be_an_identifier() -> None:
    document = case("attribute_routing")
    attributes = params(document, 0)["attributes"]
    attributes["Kind"] = attributes.pop("kind")
    assert ("E111", "/components/0/params/attributes/Kind") in issues(document)


@pytest.mark.parametrize(("index", "setting"), [(2, "priority_attribute"), (3, "attribute")])
def test_an_attribute_no_source_gives_is_w501(index: int, setting: str) -> None:
    document = case("priority_mm1")
    params(document, index)[setting] = "klass"
    assert issues(document) == [("W501", f"/components/{index}/params/{setting}")]


def test_a_match_keyed_by_an_unknown_route_is_refused() -> None:
    document = case("attribute_routing")
    params(document, 1)["matches"]["three"] = 3
    found = issues(document)
    assert found and all(code.startswith("E") for code, _ in found)
    assert all(path.startswith("/components/1/params/matches") for _, path in found)
