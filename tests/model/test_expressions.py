"""Nonlinear expressions in an ``optimization`` model (format 0.4; #348; B1).

Spec 1 "Nonlinear expressions": an objective or constraint may hold an ``expression``, a
tree of numbers, variables, sums, products, quotients, powers by a number and the functions
SCIP takes (exp, log, sqrt, abs, sin, cos); it adds to ``linear`` and ``terms``. A node of no
known form is E520; a variable that does not exist is E175.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.optimize.adapter import HighsAdapter
from ithax.model.issues import Issue
from ithax.model.loading import LoadResult
from ithax.model.loading import load_document as load_with_installed
from ithax.model.model import Expression
from ithax.model.validation.engines import InstalledEngine

# The SCIP adapter arrives in its own PR; selection is checked against both engines.
ENGINES = (
    InstalledEngine("highs", ("optimization",)),
    InstalledEngine("scip", ("optimization",)),
    InstalledEngine("simpy", ("process",)),
)


def load_document(document: dict[str, Any]) -> LoadResult:
    return load_with_installed(document, engines=ENGINES)


ROOT = Path(__file__).resolve().parents[2]


def hs71() -> dict[str, Any]:
    xs = [{"variable": f"x{i}"} for i in range(1, 5)]
    return {
        "format_version": "0.5",
        "meta": {"name": "HS71"},
        "domain": "optimization",
        "run": {"target": "local", "fidelity": "standard", "engine": "scip"},
        "variables": [
            {"id": f"x{i}", "type": "continuous", "lower": 1, "upper": 5} for i in range(1, 5)
        ],
        "objective": {
            "sense": "minimize",
            "expression": {"sum": [{"product": [xs[0], xs[3], {"sum": xs[:3]}]}, xs[2]]},
        },
        "constraints": [
            {"id": "product", "expression": {"product": xs}, "op": ">=", "rhs": 25},
            {
                "id": "squares",
                "expression": {"sum": [{"power": [x, 2]} for x in xs]},
                "op": "==",
                "rhs": 40,
            },
        ],
    }


def issues(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


def test_an_expression_loads_into_the_program() -> None:
    result = load_document(hs71())
    assert result.issues == ()
    assert result.model is not None and result.model.program is not None
    program = result.model.program
    squares = program.constraints[1]
    assert squares.linear == {} and squares.expression is not None
    assert squares.expression.kind == "sum" and len(squares.expression.args) == 4
    assert squares.expression.args[0] == Expression(
        "power", (Expression("variable", name="x1"), Expression("number", number=2))
    )
    assert program.objective.expression is not None
    assert program.objective.linear == {}


def test_every_function_is_read() -> None:
    document = hs71()
    document["objective"]["expression"] = {
        "sum": [{name: {"variable": "x1"}} for name in ("exp", "log", "sqrt", "abs", "sin", "cos")]
        + [{"divide": [1, {"variable": "x2"}]}, -3.5]
    }
    assert issues(document) == []


@pytest.mark.parametrize(
    ("node", "path"),
    [
        ({"tan": {"variable": "x1"}}, "/objective/expression"),
        ({"sum": []}, "/objective/expression"),
        ({"divide": [1]}, "/objective/expression"),
        ({"power": [{"variable": "x1"}, {"variable": "x2"}]}, "/objective/expression/power/1"),
        ({"exp": {"variable": "x1"}, "log": 1}, "/objective/expression"),
        ("x1", "/objective/expression"),
        ({"sum": [1, [2]]}, "/objective/expression/sum/1"),
        ({"variable": 3}, "/objective/expression/variable"),
    ],
)
def test_a_node_of_no_known_form_is_e520(node: Any, path: str) -> None:
    document = hs71()
    document["objective"]["expression"] = node
    assert issues(document) == [("E520", path)]


def test_a_variable_that_does_not_exist_is_e175() -> None:
    document = hs71()
    document["constraints"][0]["expression"] = {"product": [{"variable": "x1"}, {"variable": "y"}]}
    assert issues(document) == [("E175", "/constraints/0/expression/product/1/variable")]


def test_an_expression_alone_makes_a_constraint_that_decides_something() -> None:
    # E179 (an empty constraint) does not fire: the expression names variables.
    assert "E179" not in [code for code, _ in issues(hs71())]


def test_expressions_arrived_in_0_5() -> None:
    document = hs71()
    document["format_version"] = "0.4"
    found = issues(document)
    assert ("E100", "/objective/expression") in found
    assert ("E100", "/constraints/0/expression") in found
    message = next(i.message for i in load_document(document).issues if i.code == "E100")
    assert "arrived in format version 0.5" in message


def test_a_nonlinear_model_without_run_engine_goes_to_highs_which_refuses_it() -> None:
    document = hs71()
    del document["run"]
    result = load_document(document)
    assert result.issues == () and result.model is not None
    refused: list[Issue] = HighsAdapter().validate(result.model)
    assert [(issue.code, issue.path) for issue in refused] == [
        ("E300", "/objective/expression"),
        ("E300", "/constraints/0/expression"),
        ("E300", "/constraints/1/expression"),
    ]
    assert "'scip'" in refused[0].hint


def test_two_engines_for_a_domain_and_no_run_engine_is_not_e102_with_a_default() -> None:
    # Spec 1 "Top-level keys": the domain's default engine (highs) runs it.
    document = json.loads((ROOT / "benchmarks" / "product_mix" / "model.json").read_text("utf-8"))
    assert load_document(document).issues == ()


def test_a_linear_model_without_run_engine_still_runs_on_highs() -> None:
    document = json.loads((ROOT / "benchmarks" / "product_mix" / "model.json").read_text("utf-8"))
    result = load_document(copy.deepcopy(document))
    assert result.issues == ()


def test_a_number_in_an_expression_is_checked_as_any_coefficient() -> None:
    # #259: a whole number a float cannot hold exactly is E197 inside an expression too.
    document = hs71()
    document["constraints"][0]["expression"] = {"sum": [{"variable": "x1"}, 2**53 + 1]}
    assert issues(document) == [("E197", "/constraints/0/expression/sum/1")]
