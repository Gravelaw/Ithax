"""The ``assemble`` block in the model layer (spec 2 "Assembly"; #354, D11; judge decision
on #359): format 0.12 adds the type, so an older file holding it is E100; its input ports
are the keys of ``parts``, which has at least one entry, each an identifier other than
``out`` with a whole quantity of at least 1."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
PARTS = "/components/2/params/parts"


def kit() -> dict[str, Any]:
    path = ROOT / "benchmarks" / "assemble_deterministic" / "model.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


def test_the_benchmark_loads_and_its_ports_are_its_parts() -> None:
    result = load_document(kit())
    assert result.issues == ()
    assert result.model is not None
    assert result.model.components[2].input_ports == ("a", "b")


def test_assemble_in_a_file_of_format_0_11_is_e100() -> None:
    document = kit()
    document["format_version"] = "0.11"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E100", "/components/2/type")
    assert issue.hint == "Set 'format_version' to \"0.12\", or use another type."


def test_a_connection_to_a_port_not_in_parts_is_e130() -> None:
    document = kit()
    document["connections"][1]["to"] = "kit.c"
    assert ("E130", "/connections/1/to") in codes(document)


def test_parts_needs_an_entry() -> None:
    document = kit()
    document["components"][2]["params"]["parts"] = {}
    document["connections"] = [document["connections"][2]]
    assert ("E123", PARTS) in codes(document)


@pytest.mark.parametrize(("name", "code"), [("out", "E123"), ("Wheel", "E111")])
def test_a_part_is_an_identifier_other_than_out(name: str, code: str) -> None:
    document = kit()
    document["components"][2]["params"]["parts"] = {"a": 2, name: 1}
    document["connections"][1]["to"] = f"kit.{name}"
    assert (code, f"{PARTS}/{name}") in codes(document)


@pytest.mark.parametrize("count", [0, 1.5])
def test_a_quantity_is_a_whole_number_of_at_least_1(count: Any) -> None:
    document = kit()
    document["components"][2]["params"]["parts"]["a"] = count
    assert codes(document) == [("E123", f"{PARTS}/a")]
