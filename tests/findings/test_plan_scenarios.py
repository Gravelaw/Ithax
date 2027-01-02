"""What a plan's scenarios say beside the model as written (#835; spec 4, "A plan's scenarios")."""

from __future__ import annotations

from typing import Any

import pytest
from findings_support import read_run

from ithax.findings import find

MORE: dict[str, Any] = {
    "set": {"hours": 500},
    "status": "optimal",
    "objective": 2400,
    "variables": {"chairs": 32, "tables": 12},
    "constraints": {},
    "alternate": False,
}


def said(plan: dict[str, Any], **base: Any) -> Any:
    """The finding of the scenario ``more`` with ``plan``, beside the product mix's answer."""
    summary, model = read_run("optimization_result_program")
    found = find({**summary, **base, "scenario_plans": {"more": plan}}, model)
    assert [item.rule for item in found] == ["optimization_result"] * 2
    assert (found[0].scenario, found[1].scenario) == (None, "more")
    return found[1]


def test_a_scenario_says_its_goal_and_what_it_changes() -> None:
    finding = said(MORE)
    assert finding.text == (
        "In the scenario more, the best plan reaches a goal of 2,400, against 2,200 for the "
        "model as written. It changes chairs from 24 to 32 and tables from 14 to 12."
    )
    assert finding.severity == "info"
    assert finding.evidence == {
        "status": "optimal",
        "set": {"hours": 500},
        "objective": 2400,
        "variables": {"chairs": 32, "tables": 12},
        "changed": 2,
    }


def test_a_scenario_that_changes_no_decision_says_so() -> None:
    same = said({**MORE, "variables": {"chairs": 24 + 1e-12, "tables": 14}})
    assert same.text.endswith(" Every decision stays the same.")


def test_many_changed_decisions_are_counted() -> None:
    before = {f"x{n}": 1.0 for n in range(9)}
    plan = {**MORE, "variables": {**dict.fromkeys(before, 2.0), "x0": 1.0}}
    assert said(plan, variables=before).text.endswith(" It changes 8 of 9 decisions.")


@pytest.mark.parametrize("where", ["scenario", "base"])
def test_plans_as_good_are_a_reason_to_differ(where: str) -> None:
    warnings = [{"code": "W211", "message": "", "severity": "warning"}] if where == "base" else []
    finding = said({**MORE, "alternate": where == "scenario"}, warnings=warnings)
    assert finding.text.endswith(
        " Other plans are as good, so a decision may differ for that reason alone."
    )
    assert finding.evidence["alternate"] is True


def test_a_plan_that_is_not_proven_says_so() -> None:
    text = said({**MORE, "status": "feasible"}).text
    assert text.startswith("In the scenario more, the plan found, not proven the best, reaches")


def test_a_scenario_stands_alone_beside_a_model_without_a_plan() -> None:
    base: dict[str, Any] = {
        "status": "infeasible",
        "objective": None,
        "variables": {},
        "constraints": {},
    }
    assert said(MORE, **base).text == (
        "In the scenario more, the best plan reaches a goal of 2,400."
    )


@pytest.mark.parametrize(
    ("plan", "words"),
    [
        ({"status": "infeasible"}, "no plan keeps every limit."),
        ({"status": "unbounded"}, "the goal can be improved without limit."),
        (
            {"status": None, "issue": {"code": "E192", "message": "The time was up."}},
            "no plan was found. The time was up.",
        ),
    ],
)
def test_a_scenario_without_a_plan_is_a_warning(plan: dict[str, Any], words: str) -> None:
    finding = said({"set": {"hours": 500}, **plan})
    assert (finding.severity, finding.text) == ("warning", f"In the scenario more, {words}")
