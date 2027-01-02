"""The shared rename fixture (owner-delegated decision on #498; issue 263).

``tests/fixtures/rename_cases.json`` holds ``{name, old, new, before, after}`` cases. Here,
the service's ``rename_component`` must turn each ``before`` into its ``after``, and the
cases together must show every form in which ``ithax.model.references`` finds a
component's name, so a new form fails until the fixture has it. The interface's review
(``ui/src/canvas/review.ts``) reads the same file and must see each case as exactly one
rename: the two walkers cannot drift apart unseen. Its ``parameters`` are the same for
``rename_parameter`` (#508), and its ``edited`` are writes that rename and change one thing (#507).
"""

import ast
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from ithax.model.domain import component_types, domains
from ithax.model.edits import apply_edits, renames_of
from ithax.model.references import references
from ithax.service.engines import describe_setting
from ithax.strict_json import read_json

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "rename_cases.json"
#: The module's own file, not the function's: mutmut wraps the function in one of its own (#675).
WALKER = Path(str(sys.modules[references.__module__].__file__))
#: The changed copies mutmut keeps of each function, beside the function as it was written.
MUTANT = re.compile(r"__mutmut_\d+$")


def forms_of(named: str) -> set[str]:
    """Every ``how`` the walker gives the name of a component, or of a parameter: the fourth
    argument of each ``Reference(named, ...)`` it builds, read from its source."""
    forms: set[str] = set()
    tree = ast.parse(WALKER.read_text(encoding="utf-8"))
    tree.body = [part for part in tree.body if not MUTANT.search(getattr(part, "name", ""))]
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Reference"):
            continue
        if len(node.args) < 4:
            continue
        kind, how = node.args[0], node.args[3]
        if isinstance(kind, ast.Constant) and kind.value == named:
            assert isinstance(how, ast.Constant) and isinstance(how.value, str)
            forms.add(how.value)
    return forms


def fixture() -> dict[str, Any]:
    loaded = read_json(FIXTURE.read_bytes())
    assert isinstance(loaded, dict)
    return loaded


def cases(section: str = "cases") -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = fixture()[section]
    return found


def test_the_fixture_s_types_are_the_service_s_descriptions() -> None:
    """The interface reads each case with these types, as ``GET /v1/schema`` describes them
    (``describe_setting``), so both sides read the same settings."""
    every = [*cases(), *cases("parameters"), *cases("edited")]
    used = {c["type"] for case in every for c in case["before"]["components"]}
    expected = {
        name: {"settings": [describe_setting(spec) for spec in component_types()[name][1].settings]}
        for name in used
    }
    assert fixture()["types"] == expected


@pytest.mark.parametrize("case", cases(), ids=lambda case: str(case["name"]))
def test_rename_component_turns_each_case_into_its_after(case: dict[str, Any]) -> None:
    edit = {"edit": "rename_component", "id": case["old"], "new_id": case["new"]}
    types = domains()[case["before"]["domain"]].component_types
    outcome = apply_edits(case["before"], [edit], types)
    assert outcome.issues == ()
    assert outcome.model == case["after"]


def test_the_cases_show_every_form_a_component_is_named_in() -> None:
    """A form the walker gains fails here until a case shows it."""
    shown = {
        ref.how
        for case in cases()
        for ref in references(case["before"], domains()[case["before"]["domain"]].component_types)
        if ref.kind == "component" and ref.target == case["old"]
    }
    forms = forms_of("component")
    assert forms == {"text", "item", "key", "expression", "end", "metric"}
    assert shown == forms


@pytest.mark.parametrize("case", cases("parameters"), ids=lambda case: str(case["name"]))
def test_rename_parameter_turns_each_case_into_its_after(case: dict[str, Any]) -> None:
    edit = {"edit": "rename_parameter", "id": case["old"], "new_id": case["new"]}
    types = domains()[case["before"]["domain"]].component_types
    outcome = apply_edits(case["before"], [edit], types)
    assert outcome.issues == ()
    assert outcome.model == case["after"]
    assert list(case["after"]["parameters"]).index(case["new"]) == list(
        case["before"]["parameters"]
    ).index(case["old"])


def test_the_cases_show_every_form_a_parameter_is_named_in() -> None:
    shown = {
        ref.how
        for case in cases("parameters")
        for ref in references(case["before"], domains()[case["before"]["domain"]].component_types)
        if ref.kind == "parameter" and ref.target == case["old"]
    }
    assert (
        shown
        == forms_of("parameter")
        == {
            "param",
            "expression",
            "item expression",
            "condition",
            "key",
            "item",
        }
    )


@pytest.mark.parametrize("case", cases("edited"), ids=lambda case: str(case["name"]))
def test_the_interface_s_reject_undoes_a_rename_and_what_came_with_it(case: dict[str, Any]) -> None:
    """One write renames and edits (#507): the event tells the rename, and the edits that the
    interface's Reject sends (``reject``, which its own test compares) give the model before."""
    types = domains()[case["before"]["domain"]].component_types
    assert renames_of(case["edits"]) == case["renames"]
    after = apply_edits(case["before"], case["edits"], types).model
    assert after == case["after"]
    assert apply_edits(case["after"], case["reject"], types).model == case["before"]
