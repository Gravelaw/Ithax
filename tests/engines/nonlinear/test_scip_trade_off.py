"""Trade-offs with a formula, on SCIP (#1160; acceptance row 1092; spec 2 "Several
objectives")."""

from __future__ import annotations

import copy
import itertools
import json
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.nonlinear import trade_off as of_scip
from ithax.engines.nonlinear.adapter import OUTPUT_FILE, TRADE_OFF_FILE, ScipAdapter
from ithax.engines.optimize.adapter import HighsAdapter
from ithax.engines.optimize.plan_check import PlanBroken
from ithax.engines.optimize.solver import SolverStopped
from ithax.engines.time_limit import write_time_limit
from ithax.model.loading import load_document

BENCHMARKS = Path(__file__).resolve().parents[3] / "benchmarks"


def solved(
    document: dict[str, Any], workdir: Path, adapter: ScipAdapter | HighsAdapter | None = None
) -> dict[str, Any]:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    adapter = adapter or ScipAdapter()
    assert adapter.validate(result.model) == []
    adapter.translate(result.model, None, workdir)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(workdir).solution
    assert solution is not None
    return solution


def square(variable: str, middle: float) -> dict[str, Any]:
    return {"power": [{"sum": [{"variable": variable}, -middle]}, 2]}


def two_squares(method: str = "weighted_sum", points: int = 5) -> dict[str, Any]:
    """Minimize x^2 and (x - 2)^2: every x from 0 to 2 is as good as any, and the weighted sum
    with w on the first is least at x = 2 (1 - w)."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Two squares"},
        "domain": "optimization",
        "run": {"target": "local", "fidelity": "standard", "engine": "scip"},
        "variables": [{"id": "x", "type": "continuous", "lower": -5, "upper": 5}],
        "objective": {"sense": "minimize", "expression": square("x", 0)},
        "constraints": [{"id": "most", "linear": {"x": 1}, "op": "<=", "rhs": 4}],
        "trade_off": {
            "method": method,
            "points": points,
            "objectives": [{"id": "near_2", "sense": "minimize", "expression": square("x", 2)}],
        },
    }


def test_a_weighted_sum_of_formulas_gives_the_front_known_by_hand(tmp_path: Path) -> None:
    found = solved(two_squares(), tmp_path)["trade_off"]
    assert found["objectives"] == ["objective", "near_2"] and found["stopped"] == 0
    assert [p["variables"]["x"] for p in found["front"]] == pytest.approx(
        [2, 1.5, 1, 0.5, 0], abs=1e-3
    )
    for point in found["front"]:
        x = point["variables"]["x"]
        assert (point["objective"], point["near_2"]) == pytest.approx((x**2, (x - 2) ** 2))
    assert found["proven"] == [True] * 5
    assert [rows["most"]["slack"] for rows in found["constraints"]] == pytest.approx(
        [4 - p["variables"]["x"] for p in found["front"]]
    )


def test_an_epsilon_constraint_on_a_formula_gives_the_front_known_by_hand(tmp_path: Path) -> None:
    # near_2 from 0 to 4 in steps of 1: x = 2 - sqrt(limit).
    found = solved(two_squares("epsilon_constraint"), tmp_path)["trade_off"]
    assert [p["variables"]["x"] for p in found["front"]] == pytest.approx(
        [2 - limit**0.5 for limit in range(5)], abs=1e-3
    )


def test_a_goal_to_maximize_and_linear_terms_beside_a_formula(tmp_path: Path) -> None:
    """The second goal as its negative, and its square written out with linear terms."""
    document = two_squares()
    document["trade_off"]["objectives"] = [
        {
            "id": "near_2",
            "sense": "maximize",
            "linear": {"x": 4},
            "expression": {"product": [-1, {"power": [{"variable": "x"}, 2]}]},
        }
    ]
    found = solved(document, tmp_path)["trade_off"]
    assert [p["near_2"] for p in found["front"]] == pytest.approx([4, 3.75, 3, 1.75, 0], abs=1e-2)


def test_a_linear_trade_off_has_the_same_front_on_both_engines(tmp_path: Path) -> None:
    document = json.loads((BENCHMARKS / "trade_off" / "model.json").read_text("utf-8"))
    scip = solved(copy.deepcopy(document), tmp_path / "scip")["trade_off"]
    highs = solved(document, tmp_path / "highs", HighsAdapter())["trade_off"]
    assert set(scip) == set(highs)
    for ours, theirs in zip(scip["front"], highs["front"], strict=True):
        assert ours["variables"] == pytest.approx(theirs["variables"], abs=1e-5)
    assert scip["proven"] == highs["proven"]


def test_whole_numbers_give_the_front_an_enumeration_gives(tmp_path: Path) -> None:
    """Two whole numbers 0 to 2: cost x^2 + 3y against the product (x + 1)(y + 1)."""
    document = two_squares("epsilon_constraint", 9)
    document["variables"] = [
        {"id": name, "type": "integer", "lower": 0, "upper": 2} for name in ("x", "y")
    ]
    document["constraints"] = []
    document["objective"] = {
        "sense": "minimize",
        "linear": {"y": 3},
        "expression": {"power": [{"variable": "x"}, 2]},
    }
    made = {"product": [{"sum": [{"variable": name}, 1]} for name in ("x", "y")]}
    document["trade_off"]["objectives"] = [{"id": "made", "sense": "maximize", "expression": made}]
    every = {(x**2 + 3 * y, (x + 1) * (y + 1)) for x, y in itertools.product(range(3), repeat=2)}
    best = {
        (cost, out)
        for cost, out in every
        if not any(c <= cost and o >= out and (c, o) != (cost, out) for c, o in every)
    }
    found = solved(document, tmp_path)["trade_off"]
    assert {(round(p["objective"]), round(p["made"])) for p in found["front"]} == best
    assert len(found["front"]) == len(best)


def test_goals_over_a_set_are_written_out(tmp_path: Path) -> None:
    """A goal that sums a formula over a set (#853): the squares of two shares that make 1."""
    document = two_squares(points=3)
    document["sets"] = {"oils": ["a", "b"]}
    document["variables"] = [
        {"id": "x", "over": ["oils"], "type": "continuous", "lower": 0, "upper": 1}
    ]
    share: dict[str, Any] = {"variable": "x", "index": ["oils"]}
    everything = {"sum_over": {"sets": ["oils"], "of": share}}
    squares = {"sum_over": {"sets": ["oils"], "of": {"power": [share, 2]}}}
    document["constraints"] = []
    document["objective"] = {"sense": "minimize", "expression": squares}
    document["trade_off"]["objectives"] = [
        {"id": "total", "sense": "maximize", "expression": everything}
    ]
    found = solved(document, tmp_path)["trade_off"]
    assert found["front"][0]["variables"] == pytest.approx({"x[a]": 1, "x[b]": 1}, abs=1e-4)
    assert found["front"][-1]["objective"] == pytest.approx(0, abs=1e-4)


def test_the_front_ends_inside_the_run_s_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The plan of the first goal stays, and the front says how many solves it is short of."""
    model = load_document(two_squares()).model
    assert model is not None
    adapter = ScipAdapter()
    adapter.translate(model, None, tmp_path)
    write_time_limit(tmp_path, 1000.0)
    first = time.monotonic()
    later = iter([first, first, first, first + 1])
    monkeypatch.setattr(time, "monotonic", lambda: next(later, first + 950))
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None and solution["status"] == "optimal"
    assert solution["trade_off"]["front"] == [] and solution["trade_off"]["stopped"] > 0


def test_a_cancel_during_the_front_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = load_document(two_squares()).model
    assert model is not None
    adapter, cancel, solve = ScipAdapter(), threading.Event(), ScipAdapter._solved

    def solved_once(
        self: ScipAdapter, folder: Path, given: Path, token: Any
    ) -> dict[str, Any] | None:
        if folder.name == of_scip.FOLDER.name:
            cancel.set()
        return solve(self, folder, given, token)

    monkeypatch.setattr(ScipAdapter, "_solved", solved_once)
    adapter.translate(model, None, tmp_path)
    adapter.run(tmp_path, lambda _: None, cancel, 1)
    assert not (tmp_path / OUTPUT_FILE).exists() and not (tmp_path / TRADE_OFF_FILE).exists()


def test_a_solve_scip_fails_strictly_is_asked_again_and_a_failure_loses_one_point(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    solve = ScipAdapter._solved
    asked: list[bool] = []

    def failing(self: ScipAdapter, folder: Path, given: Path, token: Any) -> dict[str, Any] | None:
        if folder.name == of_scip.FOLDER.name:
            strict = "feasibility" in json.loads((folder / given).read_text("utf-8"))["limits"]
            asked.append(strict)
            if strict or len(asked) == 14:
                raise RuntimeError("the SCIP driver failed")
        return solve(self, folder, given, token)

    monkeypatch.setattr(ScipAdapter, "_solved", failing)
    found = solved(two_squares(), tmp_path)["trade_off"]
    assert asked[:4] == [True, False, True, False]
    assert 3 <= len(found["front"]) <= 5


def test_a_plan_at_which_a_goal_has_no_value_is_no_point(tmp_path: Path) -> None:
    """1 / x has none at the x = 0 that the first goal asks for."""
    document = two_squares("epsilon_constraint", 3)
    document["variables"][0] = {"id": "x", "type": "continuous", "lower": 0, "upper": 1}
    document["trade_off"]["objectives"] = [
        {"id": "inverse", "sense": "minimize", "expression": {"divide": [1, {"variable": "x"}]}}
    ]
    found = solved(document, tmp_path)["trade_off"]
    assert all(point["variables"]["x"] > 0 for point in found["front"])


def test_a_model_solved_again_without_its_trade_off_keeps_no_old_front(tmp_path: Path) -> None:
    solved(two_squares(points=2), tmp_path)
    document = two_squares()
    del document["trade_off"]
    assert "trade_off" not in solved(document, tmp_path)


def test_a_large_constant_part_merges_no_plans(tmp_path: Path) -> None:
    """Review of #1160: points were one within a part of the goal's value, not of its spread."""
    document = two_squares("epsilon_constraint", 4)
    document["variables"] = [
        {"id": "x", "type": "integer", "lower": 0, "upper": 3},
        {"id": "base", "type": "continuous", "lower": 1, "upper": 1},
    ]
    document["constraints"] = []
    document["objective"] = {"sense": "minimize", "linear": {"x": 1, "base": 1e6}}
    document["trade_off"]["objectives"] = [
        {"id": "other", "sense": "minimize", "linear": {"x": -1, "base": 1e6}}
    ]
    found = solved(document, tmp_path)["trade_off"]
    assert [point["variables"]["x"] for point in found["front"]] == [3, 2, 1, 0]


@pytest.mark.parametrize("size", [1e-5, 1e-9])
def test_goals_in_tiny_numbers_give_the_same_plans(size: float, tmp_path: Path) -> None:
    document = two_squares("epsilon_constraint", 3)
    for goal in (document["objective"], document["trade_off"]["objectives"][0]):
        goal["expression"] = {"product": [size, goal["expression"]]}
    found = solved(document, tmp_path)["trade_off"]
    assert [point["variables"]["x"] for point in found["front"]] == pytest.approx(
        [2, 2 - 2**0.5, 0], abs=5e-3
    )


def test_a_solve_that_does_not_end_so_strictly_is_asked_again(tmp_path: Path) -> None:
    """The least of (x - 1)^4 with (x - 1)^2 held at its least takes SCIP minutes at 1e-9."""
    document = two_squares(points=2)
    document["solver"] = {"time_limit": "5 s"}
    document["objective"]["expression"] = square("x", 1)
    document["trade_off"]["objectives"][0]["expression"] = {
        "power": [{"sum": [{"variable": "x"}, -1]}, 4]
    }
    found = solved(document, tmp_path)["trade_off"]
    assert [point["variables"]["x"] for point in found["front"]] == pytest.approx([1], abs=0.05)
    assert found["proven"] == [True] and found["stopped"] == 0


def answer(
    x: float | None = 0.0, status: str = "optimal", solutions: int = 1, objective: float = 0.0
) -> dict[str, Any]:
    """What the driver says of x² at the plan ``x``."""
    found = {"status": status, "solutions": solutions, "objective": objective, "gap": 0}
    return {**found, "values": {"x": x}, "activities": {"most": x}}


@pytest.mark.parametrize(
    ("strictly", "then", "ends"),
    [
        (RuntimeError("no answer"), answer(), "optimal"),
        (answer(1.0, "timelimit", objective=1.0), answer(), "optimal"),
        # A plan found strictly stays where SCIP's own tolerance brings no proven one.
        (answer(1.0, "timelimit", objective=1.0), RuntimeError("no answer"), "feasible"),
        (answer(1.0, "timelimit", objective=1.0), answer(9.0), "feasible"),
        (RuntimeError("no answer"), RuntimeError("no answer"), PlanBroken),
        (RuntimeError("no answer"), answer(status="timelimit", solutions=0), SolverStopped),
        (RuntimeError("no answer"), None, SolverStopped),
        (RuntimeError("no answer"), answer(9.0), PlanBroken),  # x is at most 5
        (RuntimeError("no answer"), answer(None), PlanBroken),
        (answer(status="infeasible", solutions=0), answer(status="infeasible", solutions=0), None),
    ],
)
def test_the_second_solve_of_a_point_keeps_what_the_first_found(
    strictly: Any, then: Any, ends: Any, tmp_path: Path
) -> None:
    left = [strictly, then]

    def driver(_folder: Path, _name: Path, _cancel: object) -> dict[str, Any] | None:
        given: Any = left.pop(0)
        if isinstance(given, Exception):
            raise given
        found: dict[str, Any] | None = given
        return found

    model = load_document(two_squares()).model
    assert model is not None and model.program is not None
    solver = of_scip.solver_in(tmp_path, model.program, driver, threading.Event())
    asked = replace(model.program, trade_off=None)
    if isinstance(ends, type):
        with pytest.raises(ends):
            solver.solve(asked, {}, lambda: False)
    else:
        assert solver.solve(asked, {}, lambda: False).status == (ends or "infeasible")
    assert not left


def test_a_cancel_in_the_first_solve_asks_no_second(tmp_path: Path) -> None:
    cancel = threading.Event()

    def driver(*_: object) -> None:
        cancel.set()

    model = load_document(two_squares()).model
    assert model is not None and model.program is not None
    solver = of_scip.solver_in(tmp_path, model.program, driver, cancel)
    with pytest.raises(SolverStopped):
        solver.solve(replace(model.program, trade_off=None), {}, lambda: False)
