"""Filters, lags, soft limits, limits that depend on a yes/no decision, and decisions that are 0
or within their bounds (#1158; spec 2 "Planning words"), on both engines, against plans worked
out by hand, written without the words, or found by trying every one."""

from __future__ import annotations

import itertools
import random
import threading
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.nonlinear.adapter import ScipAdapter
from ithax.engines.optimize.adapter import HighsAdapter
from ithax.engines.optimize.scenarios import PLANS, PlanAdapter
from ithax.findings.rules import _program_result
from ithax.model.loading import load_document
from ithax.model.model import Model

Document = dict[str, Any]

BOTH = pytest.mark.parametrize("adapter", [HighsAdapter(), ScipAdapter()], ids=["highs", "scip"])


def plan(**keys: Any) -> Document:
    return {
        "format_version": "0.23",
        "meta": {"name": "Plan"},
        "domain": "optimization",
        "run": {"target": "local", "fidelity": "standard"},
        **keys,
    }


def model(document: Document) -> Model:
    found = load_document(document)
    assert found.model is not None, found.issues
    return found.model


def solved(adapter: PlanAdapter, document: Document, workdir: Path) -> dict[str, Any]:
    adapter.translate(model(document), None, workdir)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(workdir).solution
    assert solution is not None
    return solution


def decision(name: str, kind: str = "continuous", **keys: Any) -> Document:
    return {"id": name, "type": kind, **({} if kind == "binary" else {"lower": 0}), **keys}


# --- a lag ------------------------------------------------------------------------------------


def stock(opening: Any = 20) -> Document:
    """Three months' demand, at most 100 made in one, and stock carried on at 0.5 a unit."""
    before = {"variable": "stock", "index": [{"set": "months", "lag": 1}], "outside": opening}
    return plan(
        sets={"months": ["jan", "feb", "mar"]},
        tables={"demand": {"over": ["months"], "values": {"jan": 50, "feb": 80, "mar": 120}}},
        parameters={"opening": {"type": "number", "value": 20}},
        variables=[
            decision("make", over=["months"], upper=100),
            decision("stock", over=["months"]),
        ],
        objective={
            "sense": "minimize",
            "terms": [{"variable": "make"}, {"variable": "stock", "coefficient": 0.5}],
        },
        constraints=[
            {
                "id": "balance",
                "for": ["months"],
                "terms": [{"variable": "make"}, before, {"variable": "stock", "coefficient": -1}],
                "op": "==",
                "rhs": {"$table": "demand"},
            }
        ],
    )


@BOTH
def test_stock_is_carried_from_month_to_month(adapter: PlanAdapter, tmp_path: Path) -> None:
    """By hand: March takes all 100 and 20 of February's, which makes 100 too, and January makes
    its 50 less the 20 there at the start: 230 made and 20 kept a month, 240."""
    solution = solved(adapter, stock(), tmp_path)
    assert solution["objective"] == pytest.approx(240)
    assert solution["variables"] == pytest.approx(
        {
            "make[jan]": 30,
            "make[feb]": 100,
            "make[mar]": 100,
            "stock[jan]": 0,
            "stock[feb]": 20,
            "stock[mar]": 0,
        },
        abs=1e-6,
    )
    assert list(solution["constraints"]) == ["balance[jan]", "balance[feb]", "balance[mar]"]


def test_a_scenario_changes_the_number_read_before_the_first_member(tmp_path: Path) -> None:
    document = stock({"$param": "opening"})
    document["scenarios"] = [{"id": "empty", "set": {"opening": 0}}]
    solution = solved(HighsAdapter(), document, tmp_path)
    assert solution["objective"] == pytest.approx(240)
    assert solution[PLANS]["empty"]["objective"] == pytest.approx(260)


def test_the_range_of_a_limit_with_a_number_from_outside_is_of_its_own_number(
    tmp_path: Path,
) -> None:
    """January's 30 made may be 0 to 100, so its demand of 50 may be 20 to 120."""
    january = solved(HighsAdapter(), stock(), tmp_path)["constraints"]["balance[jan]"]
    assert january["dual"] == pytest.approx(1)
    assert january["range"] == {"from": pytest.approx(20), "to": pytest.approx(120)}


def test_a_number_from_outside_in_the_goal_is_part_of_it(tmp_path: Path) -> None:
    document = stock()
    document["objective"]["terms"].append(
        {"variable": "stock", "index": [{"set": "months", "lag": 1}], "outside": 20}
    )
    # 20 at the start, and February's 20 a second time.
    assert solved(HighsAdapter(), document, tmp_path)["objective"] == pytest.approx(280)


# --- a filter ---------------------------------------------------------------------------------


def routes(*, words: bool) -> Document:
    cost = {"north": {"city": 4, "port": 1}, "south": {"city": 6, "port": 8}}
    exists = [("north", "city"), ("south", "city"), ("south", "port")]
    flat = plan(
        variables=[decision(f"{a}_{b}") for a in cost for b in cost[a]],
        objective={"sense": "minimize", "linear": {f"{a}_{b}": cost[a][b] for a, b in exists}},
        constraints=[
            *(
                {
                    "id": f"supply_{a}",
                    "linear": {f"{a}_{b}": 1 for c, b in exists if c == a},
                    "op": "<=",
                    "rhs": 60,
                }
                for a in cost
            ),
            {
                "id": "city",
                "linear": {"north_city": 1, "south_city": 1},
                "op": ">=",
                "rhs": 50,
            },
            {"id": "port", "linear": {"south_port": 1}, "op": ">=", "rhs": 50},
        ],
    )
    if not words:
        return flat
    term = {"variable": "ship", "where": "routes"}
    return plan(
        sets={
            "depots": ["north", "south"],
            "towns": ["city", "port"],
            "routes": {"over": ["depots", "towns"], "members": [list(each) for each in exists]},
        },
        tables={"cost": {"over": ["depots", "towns"], "values": cost}},
        variables=[decision("ship", over=["depots", "towns"])],
        objective={"sense": "minimize", "terms": [{**term, "coefficient": {"$table": "cost"}}]},
        constraints=[
            {"id": "supply", "for": ["depots"], "terms": [term], "op": "<=", "rhs": 60},
            {"id": "demand", "for": ["towns"], "terms": [term], "op": ">=", "rhs": 50},
        ],
    )


@BOTH
def test_a_filter_leaves_out_the_routes_that_do_not_exist(
    adapter: PlanAdapter, tmp_path: Path
) -> None:
    solution = solved(adapter, routes(words=True), tmp_path / "words")
    written = solved(adapter, routes(words=False), tmp_path / "written")
    assert solution["objective"] == pytest.approx(written["objective"]) == pytest.approx(600)
    assert solution["variables"]["ship[south,port]"] == pytest.approx(50)


def test_a_limit_for_a_filter_is_there_for_its_combinations_alone() -> None:
    document = routes(words=True)
    document["constraints"].append(
        {
            "id": "most",
            "for": ["depots", "towns"],
            "where": "routes",
            "terms": [{"variable": "ship"}],
            "op": "<=",
            "rhs": 55,
        }
    )
    program = model(document).program
    assert program is not None
    assert [item.id for item in program.constraints][4:] == [
        "most[north,city]",
        "most[south,city]",
        "most[south,port]",
    ]


# --- formulas ---------------------------------------------------------------------------------


def test_a_formula_reads_the_member_before_and_sums_over_a_filter(tmp_path: Path) -> None:
    """The change from month to month squared, from 4: 4, x, y, 1 in equal steps of 1, each
    change 1, so 3; and only the two pairs of the filter count, twice."""
    change = {
        "power": [
            {
                "sum": [
                    {"variable": "level"},
                    {
                        "product": [
                            -1,
                            {
                                "variable": "level",
                                "index": [{"set": "months", "lag": 1}],
                                "outside": 4,
                            },
                        ]
                    },
                ]
            },
            2,
        ]
    }
    document = plan(
        sets={
            "months": ["jan", "feb", "mar"],
            "late": {"over": ["months"], "members": [["mar"]]},
        },
        variables=[decision("level", over=["months"], upper=10)],
        objective={
            "sense": "minimize",
            "expression": {"sum_over": {"sets": ["months"], "of": change}},
        },
        constraints=[
            {
                "id": "end",
                "expression": {
                    "sum_over": {"sets": ["months"], "where": "late", "of": {"variable": "level"}}
                },
                "op": "==",
                "rhs": 1,
            }
        ],
    )
    solution = solved(ScipAdapter(), document, tmp_path)
    assert solution["objective"] == pytest.approx(3, abs=1e-4)
    assert solution["variables"] == pytest.approx(
        {"level[jan]": 3, "level[feb]": 2, "level[mar]": 1}, abs=2e-2
    )


# --- soft limits ------------------------------------------------------------------------------


def soft(penalty: Any, op: str = ">=", rhs: int = 10) -> Document:
    return plan(
        variables=[decision("make", upper=6)],
        objective={"sense": "minimize", "linear": {"make": 2}},
        constraints=[
            {
                "id": "demand",
                "linear": {"make": 1},
                "op": op,
                "rhs": rhs,
                "soft": {"penalty": penalty},
            }
        ],
    )


@BOTH
@pytest.mark.parametrize(("penalty", "goal", "missed"), [(3, 24, 4), (1, 10, 10)])
def test_a_soft_limit_is_missed_at_its_price(
    adapter: PlanAdapter, tmp_path: Path, penalty: float, goal: float, missed: float
) -> None:
    """At 3 a unit missed it pays to make all 6 at 2 each; at 1 to make none."""
    solution = solved(adapter, soft(penalty), tmp_path)
    assert solution["objective"] == pytest.approx(goal)
    demand = solution["constraints"]["demand"]
    assert demand["missed"] == pytest.approx(missed)
    assert demand["cost"] == pytest.approx(missed * penalty)
    assert demand["tight"] is True and demand["slack"] == pytest.approx(0, abs=1e-6)
    assert list(solution["variables"]) == ["make"]


def test_a_soft_limit_that_is_kept_is_missed_by_0_and_an_equality_on_both_sides(
    tmp_path: Path,
) -> None:
    kept = solved(HighsAdapter(), soft(3, rhs=5), tmp_path / "kept")["constraints"]["demand"]
    assert kept["missed"] == kept["cost"] == 0
    for rhs, missed in ((-2, 2), (9, 3)):
        found = solved(HighsAdapter(), soft(3, "==", rhs), tmp_path / str(rhs))
        assert found["constraints"]["demand"]["missed"] == pytest.approx(missed)


# --- a yes/no decision, and 0 or within the bounds --------------------------------------------


def holds(row: Document, left: float) -> bool:
    rhs: float = row["rhs"]
    return {"<=": left <= rhs, ">=": left >= rhs, "==": left == rhs}[row["op"]]


def best(document: Document) -> float | None:
    """The best goal, by trying every whole number that the decisions can be."""
    variables = document["variables"]
    ranges = [
        {0, *range(item["lower"], item["upper"] + 1)}
        if item.get("or_zero")
        else range(2)
        if item["type"] == "binary"
        else range(item["lower"], item["upper"] + 1)
        for item in variables
    ]
    sense = 1 if document["objective"]["sense"] == "maximize" else -1
    goals = []
    for chosen in itertools.product(*ranges):
        at = dict(zip((item["id"] for item in variables), chosen, strict=True))
        goal = sum(c * at[name] for name, c in document["objective"]["linear"].items())
        for row in document["constraints"]:
            left = sum(c * at[name] for name, c in row["linear"].items())
            when = row.get("when")
            if (when and at[when["variable"]] != when["is"]) or holds(row, left):
                continue
            if "soft" not in row:
                break
            goal -= sense * row["soft"]["penalty"] * abs(left - row["rhs"])
        else:
            goals.append(sense * goal)
    return sense * max(goals) if goals else None


def random_plan(chance: random.Random) -> Document:
    names = ["a", "b", "c"]
    variables = []
    for name in names:
        low = chance.choice([-5, -4, 0, 0, 2, 3])
        item = decision(name, "integer", lower=low, upper=low + chance.choice([2, 3, 5]))
        variables.append({**item, "or_zero": True} if chance.random() < 0.5 else item)
    variables.append(decision("open", "binary"))
    constraints = []
    for number in range(chance.randint(1, 4)):
        row = {
            "id": f"r{number}",
            "linear": {n: chance.choice([-2, -1, 1, 1, 2, 3]) for n in chance.sample(names, 2)},
            "op": chance.choice(["<=", ">=", "=="]),
            "rhs": chance.randint(-6, 12),
        }
        if chance.random() < 0.6:
            row["when"] = {"variable": "open", "is": chance.choice([0, 1])}
        if chance.random() < 0.4:
            row["soft"] = {"penalty": chance.choice([1, 2.5, 7])}
        constraints.append(row)
    linear = {name: chance.choice([-3, -1, 1, 2, 4]) for name in [*names, "open"]}
    sense = chance.choice(["maximize", "minimize"])
    return plan(
        variables=variables,
        objective={"sense": sense, "linear": linear},
        constraints=constraints,
    )


def test_random_plans_are_as_good_as_the_best_of_every_one_tried(tmp_path: Path) -> None:
    chance = random.Random(1158)
    plans = 0
    for number in range(150):
        document = random_plan(chance)
        expected = best(document)
        solution = solved(HighsAdapter(), document, tmp_path / str(number))
        if expected is None:
            assert solution["status"] == "infeasible", document
            continue
        plans += 1
        assert solution["objective"] == pytest.approx(expected, abs=1e-5), document
        for row in document["constraints"]:
            said = solution["constraints"][row["id"]]
            left = sum(c * solution["variables"][n] for n, c in row["linear"].items())
            if "when" in row:
                open_now = solution["variables"]["open"] == row["when"]["is"]
                assert said["in_force"] is open_now
                if not open_now:
                    assert said["slack"] is None and said["tight"] is False
            if "soft" in row and said.get("in_force", True):
                miss = 0 if holds(row, left) else abs(left - row["rhs"])
                assert said["missed"] == pytest.approx(miss, abs=1e-5)
    assert plans > 80


def test_scip_takes_the_same_words(tmp_path: Path) -> None:
    chance = random.Random(2)
    for number in range(6):
        document = random_plan(chance)
        expected = best(document)
        solution = solved(ScipAdapter(), document, tmp_path / str(number))
        assert solution["objective"] == (expected and pytest.approx(expected, abs=1e-5))


# --- beside the other parts of a plan ---------------------------------------------------------


def soft_labour(**keys: Any) -> Document:
    """The product mix's numbers with hours that can be bought at 3 each beyond 400: chairs take
    5 h and earn 45, tables 20 h and earn 80, and wood allows 5 chairs + 20 tables in 450."""
    return plan(
        parameters={"overtime": {"type": "number", "value": 3}},
        variables=[decision("chairs"), decision("tables")],
        objective={"sense": "maximize", "linear": {"chairs": 45, "tables": 80}},
        constraints=[
            {"id": "wood", "linear": {"chairs": 5, "tables": 20}, "op": "<=", "rhs": 400},
            {
                "id": "labour",
                "linear": {"chairs": 10, "tables": 15},
                "op": "<=",
                "rhs": 450,
                "soft": {"penalty": {"$param": "overtime"}},
            },
        ],
        **keys,
    )


@BOTH
def test_each_scenario_has_its_own_penalty(adapter: PlanAdapter, tmp_path: Path) -> None:
    """At 3 an hour, 80 chairs take all the wood and 350 hours more: 3,600 - 1,050. At 10 none
    is bought, which gives the product mix's 24 chairs and 14 tables."""
    dear = [{"id": "dear", "set": {"overtime": 10}}]
    found = solved(adapter, soft_labour(scenarios=dear), tmp_path)
    assert found["objective"] == pytest.approx(2550)
    assert found["constraints"]["labour"]["missed"] == pytest.approx(350)
    assert found["constraints"]["labour"]["cost"] == pytest.approx(1050)
    other = found[PLANS]["dear"]
    assert other["objective"] == pytest.approx(2200)
    assert other["constraints"]["labour"]["missed"] == pytest.approx(0)
    assert set(other["variables"]) == {"chairs", "tables"}


def test_a_trade_off_says_what_each_of_its_plans_misses(tmp_path: Path) -> None:
    goals = [{"id": "made", "sense": "maximize", "linear": {"tables": 1}}]
    trade_off = {"method": "epsilon_constraint", "points": 3, "objectives": goals}
    found = solved(HighsAdapter(), soft_labour(trade_off=trade_off), tmp_path)
    front = found["trade_off"]["front"]
    limits = found["trade_off"]["constraints"]
    for point, held in zip(front, limits, strict=True):
        values = point["variables"]
        assert set(values) == {"chairs", "tables"} and set(held) == {"wood", "labour"}
        used = 10 * values["chairs"] + 15 * values["tables"]
        assert held["labour"]["missed"] == pytest.approx(max(0, used - 450), abs=1e-5)


def test_why_there_is_no_plan_names_what_the_file_has(tmp_path: Path) -> None:
    """A lot of 30 to 60 that is made, and a limit that leaves no room for it."""
    found = solved(
        HighsAdapter(),
        plan(
            variables=[
                {"id": "lot", "type": "continuous", "lower": 30, "upper": 60, "or_zero": True},
                decision("open", "binary"),
            ],
            objective={"sense": "minimize", "linear": {"lot": 1}},
            constraints=[
                {"id": "least", "linear": {"lot": 1}, "op": ">=", "rhs": 10},
                {"id": "most", "linear": {"lot": 1}, "op": "<=", "rhs": 20},
                {
                    "id": "shut",
                    "linear": {"lot": 1},
                    "op": "<=",
                    "rhs": 0,
                    "when": {"variable": "open", "is": 0},
                },
            ],
        ),
        tmp_path,
    )
    assert found["status"] == "infeasible"
    assert "#" not in str(found["why"])


@pytest.mark.parametrize(
    ("overtime", "says", "missed"),
    [
        (3, "It misses labour by 350, which counts for 1,050 in the goal.", {"labour": 350}),
        (10, "No soft limit is missed.", {}),
    ],
)
def test_the_finding_says_what_is_missed(
    overtime: float, says: str, missed: dict[str, float], tmp_path: Path
) -> None:
    document = soft_labour()
    document["parameters"]["overtime"]["value"] = overtime
    found = solved(HighsAdapter(), document, tmp_path)
    (finding,) = _program_result(found | {"warnings": []}, model(document))
    assert says in finding.text
    assert finding.evidence["missed"] == pytest.approx(missed)
    assert str(finding.evidence["goal"]).endswith(", less the cost of what is missed")


def switched(rhs: float, **keys: Any) -> Document:
    """x from 0 to 20, at least ``rhs`` when ``open`` is yes."""
    row = {"id": "least", "linear": {"x": 1}, "op": ">=", "rhs": rhs}
    return plan(
        variables=[decision("x", upper=20), decision("open", "binary")],
        constraints=[{**row, "when": {"variable": "open", "is": 1}}],
        **keys,
    )


def test_a_plan_that_is_the_only_one_is_not_told_to_have_others(tmp_path: Path) -> None:
    """The room that a limit not in force is given is no decision."""
    given = switched(5, objective={"sense": "minimize", "linear": {"x": 1, "open": 3}})
    given["constraints"].append({"id": "two", "linear": {"x": 1}, "op": ">=", "rhs": 2})
    adapter = HighsAdapter()
    assert solved(adapter, given, tmp_path / "one")["variables"] == {"x": 2, "open": 0}
    assert [item.code for item in adapter.collect(tmp_path / "one").warnings] == []
    given["objective"]["linear"] = {"open": 3}
    solved(adapter, given, tmp_path / "many")
    assert [item.code for item in adapter.collect(tmp_path / "many").warnings] == ["W211"]


@pytest.mark.parametrize("upper", [20, 5])
def test_one_more_of_a_limit_with_when_can_switch_it_off(upper: float, tmp_path: Path) -> None:
    """At 5 it is worth 5.5 to open, and at 6 no longer: the goal goes from -0.5 to 0."""
    given = switched(5, objective={"sense": "minimize", "linear": {"x": 1, "open": -5.5}})
    given["variables"][0]["upper"] = upper
    found = solved(HighsAdapter(), given, tmp_path)
    assert found["objective"] == pytest.approx(-0.5)
    assert found["constraints"]["least"]["one_more"] == pytest.approx(0.5)


def test_what_grows_without_end_counts_only_the_decisions_of_the_file(tmp_path: Path) -> None:
    given = plan(
        variables=[decision("x")],
        objective={"sense": "maximize", "linear": {"x": 5}},
        constraints=[
            {"id": "ten", "linear": {"x": 1}, "op": "<=", "rhs": 10, "soft": {"penalty": 3}}
        ],
    )
    why = solved(HighsAdapter(), given, tmp_path)["why"]
    assert why == {"runs_away": [{"variable": "x", "direction": "up"}], "in_all": 1}


def test_a_yes_no_decision_has_its_bounds_without_writing_them(tmp_path: Path) -> None:
    sure = {"id": "sure", "type": "binary", "lower": 1, "or_zero": True}
    given = plan(
        variables=[sure],
        objective={"sense": "minimize", "linear": {"sure": 1}},
        constraints=[],
    )
    assert solved(HighsAdapter(), given, tmp_path)["variables"] == {"sure": 0}
