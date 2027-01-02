"""A plan's ``expression`` over sets, tables and parameters (spec 1 "Nonlinear expressions",
format 0.23; #853): how it is written out, and what is wrong with one that cannot be."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from ithax.model.loading import load_document
from ithax.model.model import Expression, LinearProgram
from ithax.model.plan_numbers import scenario_program, used_parameters

W = {"variable": "w"}


def plan(goal: object = 0, limit: object = 1, **more: Any) -> dict[str, Any]:
    """Two blends of two parts: ``w`` is the share of each part, ``size`` one number."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Blends"},
        "domain": "optimization",
        "parameters": {"rate": {"type": "number", "value": 2}},
        "sets": {"blends": ["a", "b"], "parts": ["oil", "wax"], "others": {"alias": "parts"}},
        "tables": {
            "pull": {"over": ["parts"], "values": {"oil": 3, "wax": 5}},
            "least": {"over": ["blends"], "values": {"a": 1, "b": 2}},
        },
        "variables": [
            {"id": "w", "type": "continuous", "lower": 0, "upper": 1, "over": ["blends", "parts"]},
            {"id": "size", "type": "continuous", "lower": 0, "upper": 9},
        ],
        "objective": {"sense": "minimize", "linear": {"size": 1}, "expression": goal},
        "constraints": [
            {"id": "c", "for": ["blends"], "expression": limit, "op": ">=", "rhs": 0},
        ],
        **more,
    }


def words(node: Expression) -> str:
    """``node`` in short: ``sum(product(3, w[a,oil]), 1)``."""
    if node.kind == "number":
        return str(node.number)
    if node.kind == "variable":
        assert node.sets is None
        return str(node.name)
    return f"{node.kind}({', '.join(map(words, node.args))})"


def program(document: dict[str, Any]) -> LinearProgram:
    found = load_document(document)
    assert found.model is not None and found.model.program is not None, found.issues
    assert not [issue for issue in found.issues if issue.code.startswith("E")]
    return found.model.program


def limits(document: dict[str, Any]) -> list[str]:
    return [words(item.expression) for item in program(document).constraints if item.expression]


def over(sets: list[str], of: object) -> dict[str, Any]:
    return {"sum_over": {"sets": sets, "of": of}}


def test_a_sum_over_a_set_reads_each_member_and_table() -> None:
    node = {"exp": over(["parts"], {"product": [{"$table": "pull"}, W]})}
    inside = "product(3, w[{0},oil]), product(5, w[{0},wax])"
    assert limits(plan(limit=node)) == [f"exp(sum({inside.format(each)}))" for each in "ab"]


def test_the_goal_sums_over_every_set() -> None:
    goal = program(plan(over(["blends", "parts"], {"power": [W, {"$table": "least"}]})))
    assert goal.objective.expression is not None
    assert words(goal.objective.expression) == (
        "sum(power(w[a,oil], 1), power(w[a,wax], 1), power(w[b,oil], 2), power(w[b,wax], 2))"
    )


def test_an_index_takes_the_members_of_an_alias() -> None:
    other = {"variable": "w", "index": ["blends", "others"]}
    found = limits(plan(limit=over(["parts"], over(["others"], {"product": [W, other]}))))
    assert found[0] == (
        "sum(sum(product(w[a,oil], w[a,oil]), product(w[a,oil], w[a,wax])), "
        "sum(product(w[a,wax], w[a,oil]), product(w[a,wax], w[a,wax])))"
    )


def test_a_plain_expression_is_what_it_was() -> None:
    node = {"product": [{"variable": "w[a,oil]"}, {"variable": "size"}]}
    assert limits(plan(limit=node)) == ["product(w[a,oil], size)"] * 2


def test_a_parameter_has_its_value_and_a_scenario_s() -> None:
    node = {"product": [{"$param": "rate"}, {"power": [{"variable": "size"}, {"$param": "rate"}]}]}
    document = plan(node, scenarios=[{"id": "slow", "set": {"rate": 3}}])
    assert program(document).objective.expression is not None
    model = load_document(document).model
    assert model is not None and model.declared is not None
    assert used_parameters(model.declared) == {"rate"}
    slow = scenario_program(model, model.scenarios[0])
    assert slow.objective.expression is not None
    assert words(slow.objective.expression) == "product(3, power(size, 3))"


EXPRESSION = "/constraints/0/expression"


@pytest.mark.parametrize(
    ("node", "code", "at"),
    [
        (W, "E178", ""),  # no part is chosen
        ({"$table": "pull"}, "E178", ""),
        (over(["blends"], 1), "E178", "/sum_over/sets/0"),  # the 'for' has chosen one
        (over(["parts"], over(["parts"], W)), "E178", "/sum_over/of/sum_over/sets/0"),
        (over(["gone"], 1), "E176", "/sum_over/sets/0"),
        ({"$table": "gone"}, "E176", ""),
        ({"$param": "gone"}, "E150", ""),
        ({"variable": "gone", "index": ["blends"]}, "E175", "/variable"),
        ({"variable": "gone"}, "E175", "/variable"),
        ({"variable": "w", "index": ["blends"]}, "E178", "/index"),
        ({"variable": "w", "index": ["blends", "blends"]}, "E178", "/index/1"),
        ({"variable": "w", "index": ["blends", "gone"]}, "E176", "/index/1"),
        ({"variable": "w", "index": "blends"}, "E520", ""),
        ({"variable": 3, "index": ["blends"]}, "E520", ""),
        (over([], 1), "E520", ""),
        ({"sum_over": {"sets": ["parts"]}}, "E520", ""),
        ({"sum_over": 3}, "E520", ""),
        ({"power": [{"variable": "size"}, {"variable": "size"}]}, "E520", "/power/1"),
        ({"sum": [1, "two"]}, "E520", "/sum/1"),
    ],
)
def test_what_is_wrong_is_told_at_its_node(node: object, code: str, at: str) -> None:
    found = load_document(plan(limit=node)).issues
    assert [(issue.code, issue.path) for issue in found] == [(code, EXPRESSION + at)]


def test_what_is_wrong_elsewhere_is_not_told_again() -> None:
    document = plan(limit={"product": [W, {"$table": "least"}]})
    document["variables"][0]["over"] = ["blends", "gone"]
    document["tables"]["least"]["values"] = {"a": 1}
    assert [issue.code for issue in load_document(document).issues] == ["E177", "E176"]
    document = plan(limit={"sum": [over(["parts"], W), {"$param": "rate"}]})
    document["constraints"][0]["for"] = ["gone"]
    document["parameters"]["rate"]["value"] = "fast"
    assert sorted(issue.code for issue in load_document(document).issues) == ["E123", "E176"]


def test_an_error_over_sets_offers_a_sum() -> None:
    (issue,) = load_document(plan(W)).issues
    assert "no 'sum_over' around it names, so no member" in issue.message
    assert '"sets": ["blends"]' in issue.hint


def test_one_member_under_a_for_warns() -> None:
    (issue,) = load_document(plan(limit={"variable": "w[a,oil]"})).issues
    assert (issue.code, issue.path) == ("W521", f"{EXPRESSION}/variable")
    assert "every one of its constraints reads 'w[a,oil]'" in issue.message
    by_part = plan(limit={"variable": "size"})
    assert load_document(by_part).issues == ()


def test_an_older_file_has_none_of_them() -> None:
    for node in (
        over(["parts"], W),
        {"exp": {"$table": "least"}},
        {"sum": [{"$param": "rate"}]},
        {"exp": W},
    ):
        document = plan(limit=node)
        document["format_version"] = "0.22"
        issues = load_document(copy.deepcopy(document)).issues
        assert [issue.code for issue in issues] == ["E100"]
        assert issues[0].path.startswith(EXPRESSION)


@pytest.mark.parametrize(
    ("node", "why"),
    [
        (over(["parts"], {"divide": [W, {"$table": "pull"}]}), "divides by 0"),
        ({"log": {"$param": "rate"}}, "takes the logarithm of 0, which is not above 0"),
        ({"sqrt": {"sum": [{"$param": "rate"}, -4]}}, "takes the square root of -4"),
        ({"power": [{"$param": "rate"}, -1]}, "raises 0 to a power below 0"),
        ({"power": [{"product": [-1, 2]}, 0.5]}, "raises -2, which is below 0, to the power 0.5"),
        ({"exp": {"divide": [1000, {"abs": -1}]}}, "has a part whose number is too large"),
    ],
)
def test_a_part_with_no_value_is_told_before_a_run(node: object, why: str) -> None:
    document = plan(limit={"sum": [{"variable": "size"}, node]})
    document["parameters"]["rate"]["value"] = 0
    document["tables"]["pull"]["values"]["wax"] = 0
    (issue,) = load_document(document).issues
    assert (issue.code, issue.path) == ("E123", EXPRESSION)
    assert issue.message.startswith(f"The 'expression' of constraint 'c[a]' {why}")


def test_a_scenario_that_leaves_a_part_without_a_value_is_told() -> None:
    document = plan({"divide": [{"variable": "size"}, {"$param": "rate"}]})
    document["scenarios"] = [{"id": "none", "set": {"rate": 0}}]
    (issue,) = load_document(document).issues
    assert (issue.code, issue.path) == ("E123", "/scenarios/0/set")
    assert "the 'expression' of the objective divides by 0" in issue.message


def test_a_formula_that_grows_too_large_is_refused_before_it_is_written_out() -> None:
    document = plan(limit=over(["s", "t", "u"], 1))
    document["sets"] |= {name: [f"{name}{n}" for n in range(100)] for name in "stu"}
    (issue,) = load_document(document).issues
    assert (issue.code, issue.path) == ("E178", EXPRESSION)
    assert "comes to 2,000,002 numbers" in issue.message


def test_an_exponent_over_a_set_is_not_told_to_be_a_sum() -> None:
    (issue,) = load_document(plan(limit={"power": [2, {"$table": "pull"}]})).issues
    assert issue.code == "E178" and "sum_over" not in issue.hint
