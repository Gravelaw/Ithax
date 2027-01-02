"""A goal of a plan's ``trade_off`` with an ``expression`` (spec 1, format 0.23; #1160)."""

from __future__ import annotations

from typing import Any

import pytest

from ithax.engines.optimize.nodes import expression_of, node_of
from ithax.engines.optimize.translate import read_input, write_input
from ithax.model.loading import load_document
from ithax.model.model import Expression, LinearProgram


def plan(goal: object, **more: Any) -> dict[str, Any]:
    return {
        "format_version": "0.23",
        "meta": {"name": "Two goals"},
        "domain": "optimization",
        "parameters": {"rate": {"type": "number", "value": 2}},
        "sets": {"parts": ["oil", "wax"]},
        "tables": {"pull": {"over": ["parts"], "values": {"oil": 3, "wax": 5}}},
        "variables": [
            {"id": "w", "type": "continuous", "lower": 0, "upper": 1, "over": ["parts"]},
        ],
        "objective": {"sense": "minimize", "expression": {"exp": {"variable": "w[oil]"}}},
        "constraints": [
            {"id": "c", "expression": {"log": {"variable": "w[wax]"}}, "op": "<=", "rhs": 0},
        ],
        "trade_off": {
            "method": "weighted_sum",
            "objectives": [{"id": "pull", "sense": "maximize", "expression": goal}],
        },
        **more,
    }


PULL = {
    "sum_over": {
        "sets": ["parts"],
        "of": {"product": [{"$param": "rate"}, {"$table": "pull"}, {"variable": "w"}]},
    }
}


def program(document: dict[str, Any]) -> LinearProgram:
    found = load_document(document)
    assert found.model is not None and found.model.program is not None, found.issues
    return found.model.program


def test_a_goal_is_written_out_over_its_sets_with_its_numbers() -> None:
    trade_off = program(plan(PULL)).trade_off
    assert trade_off is not None
    found = trade_off.goals[0].expression
    assert found is not None
    assert node_of(found) == {
        "sum": [
            {"product": [2.0, 3.0, {"variable": "w[oil]"}]},
            {"product": [2.0, 5.0, {"variable": "w[wax]"}]},
        ]
    }


def test_a_program_with_formulas_is_read_back_as_it_was_written(tmp_path: Any) -> None:
    write_input(program(plan(PULL)), tmp_path)
    once = read_input(tmp_path)
    write_input(once, tmp_path)
    assert read_input(tmp_path) == once
    assert once.trade_off is not None and once.trade_off.goals[0].expression is not None
    assert once.objective.expression is not None and once.constraints[0].expression is not None


@pytest.mark.parametrize("kind", ["sum", "product", "power", "divide", "sqrt"])
def test_each_kind_of_node_is_read_back(kind: str) -> None:
    args = (Expression("variable", name="x"), Expression("number", number=2.0))
    made = Expression(kind, args[:1] if kind == "sqrt" else args)
    assert expression_of(node_of(made)) == made  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("goal", "code", "at"),
    [
        ({"variable": "gone"}, "E175", "/variable"),
        ({"sum": [1, "two"]}, "E520", "/sum/1"),
        ({"product": [{"$param": "no_rate"}, {"variable": "w[oil]"}]}, "E150", "/product/0"),
    ],
)
def test_a_wrong_goal_is_said_at_its_place(goal: object, code: str, at: str) -> None:
    found = load_document(plan(goal))
    base = "/trade_off/objectives/0/expression"
    told = [(issue.code, issue.path) for issue in found.issues]
    assert any(one == code and path.startswith(base) for one, path in told), told
    assert (code, base + at) in told, told


def test_an_older_format_refuses_it() -> None:
    document = plan({"power": [{"variable": "x"}, 2]}, format_version="0.9")
    for key in ("parameters", "sets", "tables"):
        del document[key]
    document["variables"] = [{"id": "x", "type": "continuous", "lower": 0, "upper": 1}]
    document["objective"] = {"sense": "minimize", "linear": {"x": 1}}
    document["constraints"] = []
    (issue,) = [one for one in load_document(document).issues if one.code == "E100"]
    assert issue.path == "/trade_off/objectives/0/expression"


def test_a_goal_with_neither_numbers_nor_a_formula_is_refused() -> None:
    document = plan(PULL)
    del document["trade_off"]["objectives"][0]["expression"]
    found = load_document(document)
    assert found.model is None
    assert found.issues[0].path == "/trade_off/objectives/0/linear"
