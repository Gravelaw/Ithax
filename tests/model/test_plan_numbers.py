"""Parameters, products and scenarios in a plan (#835; spec 1 "Parameters in a plan")."""

from __future__ import annotations

from typing import Any

import pytest

from ithax.model.edits import apply_edits
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.model import LinearProgram, Model
from ithax.model.plan_numbers import scenario_program
from ithax.model.references import references


def plan(**more: Any) -> dict[str, Any]:
    """Two shops served from two depots; every place that takes a parameter takes one."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Depots"},
        "domain": "optimization",
        "parameters": {
            "growth": {"type": "number", "value": 1.5, "min": 0.5, "max": 4},
            "big": {"type": "integer", "value": 90},
            "fee": {"type": "number", "value": 7},
        },
        "sets": {"shops": ["inn", "bar"], "depots": ["north", "south"]},
        "tables": {
            "demand": {"over": ["shops"], "values": {"inn": 10, "bar": {"$param": "big"}}},
            "share": {
                "over": ["depots"],
                "values": {"north": 1, "south": {"product": [2, {"$param": "growth"}]}},
            },
        },
        "variables": [
            {
                "id": "ship",
                "type": "continuous",
                "lower": 0,
                "upper": {"product": [{"$table": "demand"}, {"$table": "share"}]},
                "over": ["depots", "shops"],
            },
            {"id": "vans", "type": "integer", "lower": 0, "upper": {"$param": "big"}},
        ],
        "objective": {
            "sense": "minimize",
            "linear": {"vans": {"$param": "fee"}},
            "terms": [
                {
                    "variable": "ship",
                    "coefficient": {"product": [{"$table": "share"}, {"$param": "fee"}]},
                }
            ],
        },
        "constraints": [
            {
                "id": "served",
                "for": ["shops"],
                "terms": [{"variable": "ship"}],
                "op": ">=",
                "rhs": {"product": [{"$table": "demand"}, {"$param": "growth"}]},
            },
            {"id": "enough", "linear": {"vans": {"$param": "growth"}}, "op": ">=", "rhs": 3},
        ],
        "scenarios": [
            {"id": "boom", "set": {"growth": 2}},
            {"id": "cheap", "set": {"fee": 1, "big": 30}},
        ],
        **more,
    }


def loaded(document: dict[str, Any]) -> Model:
    result = load_document(document)
    assert result.model is not None, result.issues
    return result.model


def issues(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


def written(document: dict[str, Any], values: dict[str, float]) -> LinearProgram:
    """The program of ``document`` with its numbers put in by hand, in place of its parameters."""

    def put(value: Any) -> Any:
        if isinstance(value, list):
            return [put(item) for item in value]
        if not isinstance(value, dict):
            return value
        if set(value) == {"$param"}:
            return values[value["$param"]]
        return {key: put(item) for key, item in value.items()}

    plain = put({key: document[key] for key in document if key not in ("parameters", "scenarios")})
    demand, share = (plain["tables"][name]["values"] for name in ("demand", "share"))
    share["south"] = 2 * values["growth"]
    both = {d: {s: demand[s] * share[d] for s in demand} for d in share}
    tables = {
        "both": {"over": ["depots", "shops"], "values": both},
        "cost": {"over": ["depots"], "values": {d: share[d] * values["fee"] for d in share}},
        "need": {"over": ["shops"], "values": {s: demand[s] * values["growth"] for s in demand}},
    }
    plain["tables"] |= tables
    plain["variables"][0]["upper"] = {"$table": "both"}
    plain["objective"]["terms"][0]["coefficient"] = {"$table": "cost"}
    plain["constraints"][0]["rhs"] = {"$table": "need"}
    program = loaded(plain).program
    assert program is not None
    return program


def test_every_number_takes_a_parameter_and_each_scenario_its_own_values() -> None:
    document = plan()
    model = loaded(document)
    own = {"growth": 1.5, "big": 90, "fee": 7}
    assert model.program == written(document, own)
    assert model.program.constraints[1].rhs == 90 * 1.5
    boom, cheap = model.scenarios
    assert scenario_program(model, boom) == written(document, {**own, "growth": 2})
    assert scenario_program(model, cheap) == written(document, {**own, "fee": 1, "big": 30})


def test_a_trade_off_s_goal_takes_a_parameter() -> None:
    goal = {"id": "fewer", "sense": "minimize", "linear": {"vans": {"$param": "fee"}}}
    model = loaded(plan(trade_off={"method": "weighted_sum", "objectives": [goal]}))
    for program, fee in ((model.program, 7), (scenario_program(model, model.scenarios[1]), 1)):
        assert program is not None and program.trade_off is not None
        assert dict(program.trade_off.goals[0].linear) == {"vans": fee}


def test_a_plan_without_them_is_as_before() -> None:
    document = plan(scenarios=[])
    assert loaded(document).scenarios == ()
    del document["scenarios"]
    assert loaded(document).scenarios == ()


def rhs(value: object) -> dict[str, Any]:
    document = plan()
    document["constraints"][1]["rhs"] = value
    return document


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ({"$param": "none"}, "E150"),
        ({"$param": "pause"}, "E152"),
        ({"$param": 3}, "E123"),
        ({"$param": "big", "more": 1}, "E123"),
        ({"product": []}, "E123"),
        ({"product": 3}, "E123"),
        ("3", "E123"),
        ({"product": [1e308, 1e308]}, "E123"),
        ({"product": [2**1000, 2**1000, 0.5]}, "E123"),
        ({"product": [3**20, 3**20]}, "E197"),
        ({"$param": "long"}, "E197"),
        ({"product": [{"$table": "demand"}, 2]}, "E178"),
        ({"product": [{"$table": "none"}, 2]}, "E176"),
    ],
)
def test_a_number_that_cannot_be_read(value: object, code: str) -> None:
    document = rhs(value)
    document["parameters"] |= {
        "pause": {"type": "quantity", "value": "3 min"},
        "long": {"type": "integer", "value": 2**60 + 1},
    }
    assert issues(document) == [(code, "/constraints/1/rhs")]


@pytest.mark.parametrize(
    ("value", "code", "at"),
    [
        ({"product": [2, {"$param": "none"}]}, "E150", "/product/1"),
        ({"product": [2, {"product": [2, 3]}]}, "E123", "/product/1"),
        ({"product": ["2", 3]}, "E123", "/product/0"),
    ],
)
def test_a_factor_that_cannot_be_read_is_named(value: object, code: str, at: str) -> None:
    assert issues(rhs(value)) == [(code, f"/constraints/1/rhs{at}")]


@pytest.mark.parametrize("value", [{"$table": "demand"}, {"product": [{"$table": "demand"}, 2]}])
def test_no_table_stands_in_linear_or_in_a_table(value: dict[str, Any]) -> None:
    document = plan()
    document["constraints"][1]["linear"]["vans"] = value
    place = "/product/0" if "product" in value else ""
    assert issues(document) == [("E123", f"/constraints/1/linear/vans{place}")]
    document = plan()
    document["tables"]["demand"]["values"]["inn"] = value
    code = "E123" if "product" in value else "E177"
    assert issues(document) == [(code, f"/tables/demand/values/inn{place}")]


def test_a_product_of_tables_too_large_is_at_its_place() -> None:
    document = plan(scenarios=[])
    document["tables"]["demand"]["values"]["inn"] = 1e200
    document["variables"][0]["upper"]["product"].append(1e200)
    assert issues(document) == [("E123", "/variables/0/upper")]
    document = plan(scenarios=[])
    document["tables"]["demand"]["values"]["inn"] = "ten"
    assert issues(document) == [("E123", "/tables/demand/values/inn")]


def test_a_parameter_that_cannot_be_read_is_told_once() -> None:
    document = plan(scenarios=[])
    document["parameters"]["growth"]["value"] = "fast"
    assert issues(document) == [("E123", "/parameters/growth/value")]


@pytest.mark.parametrize(
    ("values", "found"),
    [
        ({"none": 2}, ("E150", "/scenarios/0/set/none")),
        ({"growth": 9}, ("E151", "/scenarios/0/set/growth")),
        ({"growth": "2"}, ("E123", "/scenarios/0/set/growth")),
        ({"big": -1}, ("E123", "/scenarios/0/set")),  # the vans' upper is below their lower
        ({"fee": 1e308}, ("E123", "/scenarios/0/set")),
    ],
)
def test_a_scenario_whose_values_cannot_be_used(
    values: dict[str, Any], found: tuple[str, str]
) -> None:
    assert issues(plan(scenarios=[{"id": "odd", "set": values}])) == [found]


def message(document: dict[str, Any]) -> Issue:
    (issue,) = load_document(document).issues
    return issue


def test_a_scenario_says_what_its_values_do() -> None:
    crossed = message(plan(scenarios=[{"id": "odd", "set": {"big": -1}}]))
    assert crossed.message.startswith("With the values of scenario 'odd', the 'lower' of variable")
    large = plan(scenarios=[{"id": "odd", "set": {"fee": 1e308}}])
    assert "the number at /objective/terms/0/coefficient is too large" in message(large).message
    added = plan(scenarios=[{"id": "odd", "set": {"fee": 1e308}}])
    added["objective"]["terms"] = []
    added["objective"]["linear"]["ship[north,inn]"] = {"$param": "fee"}
    added["objective"]["terms"] = [{"variable": "ship", "coefficient": 1e308}]
    assert "the coefficients of 'ship[north,inn]' add up" in message(added).message
    large["objective"]["terms"] = []
    large["constraints"][1]["rhs"] = {"product": [{"$param": "fee"}, 10]}
    assert "the number at /constraints/1/rhs is too large" in message(large).message


def test_scenario_ids_are_checked_and_an_idle_parameter_is_told() -> None:
    twice = [{"id": "a", "set": {"fee": 1}}, {"id": "a", "set": {"fee": 2}}]
    assert issues(plan(scenarios=twice)) == [("E110", "/scenarios/1/id")]
    document = plan(scenarios=[{"id": "a", "set": {"idle": 2}}])
    document["parameters"]["idle"] = {"type": "number", "value": 1}
    idle = message(document)
    assert (idle.code, idle.path) == ("W209", "/parameters/idle")
    assert idle.message.startswith("Scenario 'a' of the plan changes 'idle', which no number")


@pytest.mark.parametrize("part", ["scenarios", "rhs"])
def test_an_older_file_has_none_of_them(part: str) -> None:
    document = plan() if part == "scenarios" else rhs({"$param": "big"})
    document["format_version"] = "0.22"
    found = issues(document)
    assert {code for code, _ in found} == {"E100"}
    assert f"/{part}" in {path for _, path in found} | {"/rhs" for _, p in found if "rhs" in p}


def test_a_rename_reaches_every_place_and_back() -> None:
    document = plan()
    uses = [r for r in references(document, {}) if r.target == "growth"]
    assert sorted("/".join(map(str, r.path)) for r in uses) == [
        "constraints/0/rhs/product/1",
        "constraints/1/linear/vans",
        "scenarios/0/set/growth",
        "tables/share/values/south/product/1",
    ]

    def renamed(model: dict[str, Any], old: str, new: str) -> dict[str, Any]:
        edit = {"edit": "rename_parameter", "id": old, "new_id": new}
        done = apply_edits(model, [edit], {}).model
        assert done is not None
        return done

    there = renamed(document, "growth", "rise")
    assert "growth" not in str(there)
    assert loaded(there).program == loaded(document).program
    assert renamed(there, "rise", "growth") == document


def test_a_used_parameter_stays_until_its_last_use_goes() -> None:
    document = plan(scenarios=[])
    remove = {"edit": "remove_parameter", "id": "growth"}
    refused = apply_edits(document, [remove], {})
    assert "is used by constraint 'served'" in refused.issues[0].message
    edits = [
        {"edit": "set_path", "path": "/constraints/0/rhs/product/1", "value": 2},
        {"edit": "set_path", "path": "/constraints/1/linear/vans", "value": 2},
        {"edit": "set_path", "path": "/tables/share/values/south", "value": 2},
        {"edit": "set_path", "path": "/scenarios", "value": [{"id": "s", "set": {"growth": 1}}]},
        {"edit": "remove_path", "path": "/scenarios/0"},
        remove,
    ]
    done = apply_edits(document, edits, {})
    assert done.model is not None, done.issues
    assert "growth" not in done.model["parameters"]


def test_a_decision_and_a_member_called_product_still_load_in_an_older_file() -> None:
    """``{"product": 3}`` is a coefficient of the decision ``product``, or the number of the
    member ``product``: only a list is the factors of a product."""
    document = {
        "format_version": "0.22",
        "meta": {"name": "Old"},
        "domain": "optimization",
        "sets": {"goods": ["product"]},
        "tables": {"price": {"over": ["goods"], "values": {"product": 4}}},
        "variables": [{"id": "product", "type": "continuous", "lower": 0, "upper": 5}],
        "objective": {"sense": "maximize", "linear": {"product": 3}},
        "constraints": [{"id": "most", "linear": {"product": 1}, "op": "<=", "rhs": 4}],
    }
    found = load_document(document)
    assert found.model is not None
    assert "E100" not in [issue.code for issue in found.issues]


def test_a_scenario_says_when_a_whole_number_is_not_exact() -> None:
    document = plan(scenarios=[{"id": "odd", "set": {"big": 2**53 + 1}}])
    assert "a whole number a float cannot hold exactly" in message(document).message


def test_a_scenario_s_goals_add_up_within_a_float() -> None:
    document = plan(scenarios=[{"id": "odd", "set": {"fee": 1.7e308}}])
    document["objective"] = {"sense": "minimize", "linear": {"ship[north,inn]": {"$param": "fee"}}}
    goal = {"sense": "minimize", "linear": {"ship[north,inn]": 1e308}}
    document["trade_off"] = {
        "method": "weighted_sum",
        "points": 3,
        "objectives": [{"id": "other", **goal}],
    }
    found = message(document)
    assert (found.code, found.path) == ("E123", "/scenarios/0/set")
    assert (
        "in the objective and the trade-off's goals add up to a number too large" in found.message
    )
