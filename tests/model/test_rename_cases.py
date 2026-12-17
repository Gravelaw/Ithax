"""The shared rename fixture (owner-delegated decision on #498; issue 263).

``tests/fixtures/rename_cases.json`` holds ``{name, old, new, before, after}`` cases, and
under ``parameter_cases`` the same for a parameter's ``rename_parameter`` (#508). Here,
the service's ``rename_component`` must turn each ``before`` into its ``after``, and the
cases together must show every form in which ``ithax.model.references`` finds a
component's name, so a new form fails until the fixture has it. The interface's review
(``ui/src/canvas/review.ts``) reads the same file and must see each case as exactly one
rename: the two walkers cannot drift apart unseen.
"""

import ast
from pathlib import Path
from typing import Any

import pytest

from ithax.model.catalogue import ALL_TYPES, COMPONENT_TYPES
from ithax.model.edits import apply_edits
from ithax.model.references import references
from ithax.service.engines import describe_setting
from ithax.strict_json import read_json

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "rename_cases.json"
WALKER = Path(references.__code__.co_filename)


def forms_of(kind: str) -> set[str]:
    """Every ``how`` the walker gives a ``kind``'s name: the fourth argument of each
    ``Reference(kind, ...)`` it builds, read from its source."""
    forms: set[str] = set()
    for node in ast.walk(ast.parse(WALKER.read_text(encoding="utf-8"))):
        if not (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Reference"):
            continue
        if len(node.args) < 4:
            continue
        how = node.args[3]
        if isinstance(node.args[0], ast.Constant) and node.args[0].value == kind:
            assert isinstance(how, ast.Constant) and isinstance(how.value, str)
            forms.add(how.value)
    return forms


def fixture() -> dict[str, Any]:
    loaded = read_json(FIXTURE.read_bytes())
    assert isinstance(loaded, dict)
    return loaded


def cases() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = fixture()["cases"]
    return found


def parameter_cases() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = fixture()["parameter_cases"]
    return found


def test_the_fixture_s_types_are_the_service_s_descriptions() -> None:
    """The interface reads each case with these types, as ``GET /v1/schema`` describes them
    (``describe_setting``), so both sides read the same settings."""
    every = cases() + parameter_cases()
    used = {c["type"] for case in every for c in case["before"]["components"]}
    expected = {
        name: {"settings": [describe_setting(spec) for spec in ALL_TYPES[name].settings]}
        for name in used
    }
    assert fixture()["types"] == expected


@pytest.mark.parametrize("case", cases(), ids=lambda case: str(case["name"]))
def test_rename_component_turns_each_case_into_its_after(case: dict[str, Any]) -> None:
    edit = {"edit": "rename_component", "id": case["old"], "new_id": case["new"]}
    types = COMPONENT_TYPES[case["before"]["domain"]]
    outcome = apply_edits(case["before"], [edit], types)
    assert outcome.issues == ()
    assert outcome.model == case["after"]


def test_the_cases_show_every_form_a_component_is_named_in() -> None:
    """A form the walker gains fails here until a case shows it."""
    shown = {
        ref.how
        for case in cases()
        for ref in references(case["before"], COMPONENT_TYPES[case["before"]["domain"]])
        if ref.kind == "component" and ref.target == case["old"]
    }
    forms = forms_of("component")
    assert forms == {"text", "item", "expression", "end", "metric"}
    assert shown == forms


@pytest.mark.parametrize("case", parameter_cases(), ids=lambda case: str(case["name"]))
def test_rename_parameter_turns_each_case_into_its_after(case: dict[str, Any]) -> None:
    edit = {"edit": "rename_parameter", "id": case["old"], "new_id": case["new"]}
    types = COMPONENT_TYPES[case["before"]["domain"]]
    outcome = apply_edits(case["before"], [edit], types)
    assert outcome.issues == ()
    assert outcome.model == case["after"]


def test_the_parameter_cases_show_every_form_a_parameter_is_named_in() -> None:
    """A form the walker gains for parameters fails here until a case shows it."""
    shown = {
        ref.how
        for case in parameter_cases()
        for ref in references(case["before"], COMPONENT_TYPES[case["before"]["domain"]])
        if ref.kind == "parameter" and ref.target == case["old"]
    }
    forms = forms_of("parameter")
    assert forms == {"expression", "param", "key", "item"}
    assert shown == forms
