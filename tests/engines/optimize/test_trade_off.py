"""Several objectives by weighted sum and by ε-constraint on HiGHS (#349; B1; format 0.4).

The case: minimize x and y over x + y >= 2 and x + 3y >= 3, 0 <= x <= 3, 0 <= y <= 2. Its
front is the broken line through (3, 0), (1.5, 0.5) and (0, 2) (``benchmarks/trade_off``).
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import operator
import random
import threading
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.optimize.adapter import HighsAdapter
from ithax.model.loading import load_document

CASE = Path(__file__).resolve().parents[3] / "benchmarks" / "trade_off" / "model.json"


def two_goals(**trade_off: Any) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(CASE.read_text(encoding="utf-8"))
    document["trade_off"].update(trade_off)
    return document


def front(document: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    adapter = HighsAdapter()
    adapter.translate(result.model, None, tmp_path)
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    trade_off: dict[str, Any] = solution["trade_off"]
    return trade_off


def pairs(trade_off: dict[str, Any]) -> list[tuple[float, float]]:
    return [
        (round(point["objective"], 9), round(point["y_goal"], 9)) for point in trade_off["front"]
    ]


def test_epsilon_constraint_gives_the_five_points_of_the_front(tmp_path: Path) -> None:
    found = front(two_goals(), tmp_path)
    assert found["method"] == "epsilon_constraint"
    assert found["objectives"] == ["objective", "y_goal"]
    assert pairs(found) == [(3, 0), (1.5, 0.5), (1, 1), (0.5, 1.5), (0, 2)]
    assert found["front"][2]["variables"] == pytest.approx({"x": 1, "y": 1})


def test_weighted_sum_finds_the_three_corners(tmp_path: Path) -> None:
    found = front(two_goals(method="weighted_sum"), tmp_path)
    assert pairs(found) == [(3, 0), (1.5, 0.5), (0, 2)]


def test_a_goal_that_cancels_is_0_beside_its_own_terms(tmp_path: Path) -> None:
    """#693: 0.1 a + 0.2 a - 0.3 a is 5.8e-11 in floats at a = 1,234,567, and 0 in the front."""
    document = two_goals()
    document["variables"] = [
        {"id": name, "type": "continuous", "lower": 1234567, "upper": 1234567} for name in "xyz"
    ]
    document["constraints"] = []
    linear = {"x": 0.1, "y": 0.2, "z": -0.3}
    document["trade_off"]["objectives"][0]["linear"] = linear
    assert sum(cost * 1234567.0 for cost in linear.values()) != 0
    assert {point["y_goal"] for point in front(document, tmp_path)["front"]} == {0}


def test_a_maximized_goal_keeps_its_sense(tmp_path: Path) -> None:
    # Maximizing -y is minimizing y: the same front, with the goal's values negated.
    document = two_goals(objectives=[{"id": "y_goal", "sense": "maximize", "linear": {"y": -1}}])
    assert [(x, -y) for x, y in pairs(front(document, tmp_path))] == [
        (3, 0),
        (1.5, 0.5),
        (1, 1),
        (0.5, 1.5),
        (0, 2),
    ]


def test_the_summary_keeps_the_first_objectives_own_optimum(tmp_path: Path) -> None:
    result = load_document(two_goals())
    assert result.model is not None
    adapter = HighsAdapter()
    adapter.translate(result.model, None, tmp_path)
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    assert (solution["status"], solution["objective"]) == ("optimal", 0)


def test_a_model_without_trade_off_has_none(tmp_path: Path) -> None:
    document = two_goals()
    del document["trade_off"]
    result = load_document(document)
    assert result.model is not None
    HighsAdapter().translate(result.model, None, tmp_path)
    HighsAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = HighsAdapter().collect(tmp_path).solution
    assert solution is not None and "trade_off" not in solution


def whole_plans(seed: int, method: str) -> tuple[dict[str, Any], list[tuple[int, ...]]]:
    """Four whole-number decisions from 0 to 3 with two limits, a cost, a benefit and (for a
    weighted sum, whose two-goal corners the payoff table settles) a third goal; and the goals
    of every plan that keeps the limits, each as an amount to minimize."""
    draw = random.Random(seed)
    names = [f"x{index}" for index in range(4)]
    cost, benefit, waste = ([draw.randint(1, 20) for _ in names] for _ in range(3))
    size = [draw.randint(1, 6) for _ in names]
    goals = [
        {"id": "benefit", "sense": "maximize", "linear": dict(zip(names, benefit, strict=True))}
    ]
    if method == "weighted_sum":
        goals.append(
            {"id": "waste", "sense": "minimize", "linear": dict(zip(names, waste, strict=True))}
        )
    document = two_goals(
        method=method, points=9 if method == "epsilon_constraint" else 4, objectives=goals
    )
    document["variables"] = [
        {"id": name, "type": "integer", "lower": 0, "upper": 3} for name in names
    ]
    document["objective"] = {"sense": "minimize", "linear": dict(zip(names, cost, strict=True))}
    document["constraints"] = [
        {"id": "room", "linear": dict(zip(names, size, strict=True)), "op": "<=", "rhs": 19},
        {"id": "need", "linear": dict.fromkeys(names, 1), "op": ">=", "rhs": 3},
    ]
    signed = [cost, [-gain for gain in benefit], waste][: len(goals) + 1]
    plans = [
        tuple(sum(map(operator.mul, line, plan)) for line in signed)
        for plan in itertools.product(range(4), repeat=4)
        if sum(map(operator.mul, size, plan)) <= 19 and sum(plan) >= 3
    ]
    return document, plans


@pytest.mark.parametrize("method", ["epsilon_constraint", "weighted_sum"])
def test_no_plan_beats_a_point_over_whole_numbers(method: str, tmp_path: Path) -> None:
    """#1021: with the tie-break weight alone, 5 of 402 such points were beaten."""
    for seed in range(15 if method == "epsilon_constraint" else 5):
        document, plans = whole_plans(seed, method)
        found = front(document, tmp_path / str(seed))
        assert found["front"] and all(found["proven"])
        for point in found["front"]:
            mine = (point["objective"], -point["benefit"], point.get("waste"))
            here = mine[: len(plans[0])]
            assert here in plans
            assert not any(plan != here and all(map(operator.le, plan, here)) for plan in plans), (
                seed,
                here,
            )


def test_each_point_has_the_room_its_plan_leaves_in_every_limit(tmp_path: Path) -> None:
    """#1026: the model's own limits, and none of those that the front's solves add."""
    found = front(two_goals(), tmp_path)
    names = [item["id"] for item in two_goals()["constraints"]]
    assert len(found["constraints"]) == len(found["front"])
    for point, limits in zip(found["front"], found["constraints"], strict=True):
        x, y = point["variables"]["x"], point["variables"]["y"]
        rooms = dict(zip(names, (x + y - 2, x + 3 * y - 3), strict=True))
        assert {name: limit["slack"] for name, limit in limits.items()} == pytest.approx(
            rooms, abs=1e-6
        )
        assert [limit["tight"] for limit in limits.values()] == [
            abs(room) <= 1e-6 for room in rooms.values()
        ]


# --- loading ---------------------------------------------------------------------------------


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"method": "pareto"}, ("E123", "/trade_off/method")),
        ({"points": 1}, ("E123", "/trade_off/points")),
        ({"points": 2.5}, ("E123", "/trade_off/points")),
        ({"objectives": []}, ("E521", "/trade_off/objectives")),
        (
            {"objectives": [{"id": "objective", "sense": "minimize", "linear": {"y": 1}}]},
            ("E521", "/trade_off/objectives/0/id"),
        ),
        (
            {"objectives": [{"id": "g", "sense": "down", "linear": {"y": 1}}]},
            ("E123", "/trade_off/objectives/0/sense"),
        ),
        (
            {"objectives": [{"id": "g", "sense": "minimize", "linear": {"z": 1}}]},
            ("E175", "/trade_off/objectives/0/linear/z"),
        ),
    ],
)
def test_a_wrong_trade_off_is_refused(change: dict[str, Any], expected: tuple[str, str]) -> None:
    assert codes(two_goals(**change)) == [expected]


def test_two_goals_with_one_id_are_e521() -> None:
    goal = {"id": "g", "sense": "minimize", "linear": {"y": 1}}
    assert codes(two_goals(objectives=[goal, copy.deepcopy(goal)])) == [
        ("E521", "/trade_off/objectives/1/id")
    ]


def test_too_many_solves_are_e521() -> None:
    goals = [{"id": f"g{i}", "sense": "minimize", "linear": {"y": 1}} for i in range(4)]
    assert codes(two_goals(objectives=goals, points=101)) == [("E521", "/trade_off/points")]


def test_a_trade_off_arrived_in_0_9() -> None:
    document = two_goals()
    document["format_version"] = "0.8"
    assert codes(document) == [("E100", "/trade_off")]


# --- review of PR #377 -------------------------------------------------------------------------


@pytest.mark.parametrize("reserved", ["objective", "variables"])
def test_a_goal_named_like_a_key_of_a_front_point_is_e521(reserved: str) -> None:
    goal = {"id": reserved, "sense": "minimize", "linear": {"y": 1}}
    assert codes(two_goals(objectives=[goal])) == [("E521", "/trade_off/objectives/0/id")]


def test_a_model_constraint_named_like_a_generated_one_does_not_clash(tmp_path: Path) -> None:
    # Generated bounds are named through solver.generated_name, which no identifier matches.
    document = two_goals()
    document["constraints"].append(
        {"id": "trade_off_y_goal", "linear": {"x": 1}, "op": "<=", "rhs": 3}
    )
    document["constraints"].append(
        {"id": "trade_off_hold", "linear": {"y": 1}, "op": "<=", "rhs": 2}
    )
    assert pairs(front(document, tmp_path)) == [(3, 0), (1.5, 0.5), (1, 1), (0.5, 1.5), (0, 2)]


def test_two_constraints_of_one_name_are_refused_by_the_solver() -> None:
    # The check that catches the next generated-name clash: no silent overwrite.
    from types import MappingProxyType

    from ithax.engines.optimize.solver import solve
    from ithax.model.model import LinearConstraint, LinearObjective, LinearProgram, Variable

    limit = LinearConstraint("c", MappingProxyType({"x": 1.0}), "<=", 1.0)
    program = LinearProgram(
        variables=(Variable("x", "continuous", 0, None),),
        objective=LinearObjective("maximize", MappingProxyType({"x": 1.0})),
        constraints=(limit, limit),
    )
    with pytest.raises(ValueError, match="'c' twice"):
        solve(program)


def test_generated_names_cannot_be_identifiers() -> None:
    from ithax.engines.optimize.solver import generated_name
    from ithax.model.validation._common import IDENTIFIER_PATTERN as IDENTIFIER

    assert generated_name("hold").startswith("#")
    assert IDENTIFIER.fullmatch(generated_name("hold")) is None


def test_the_payoff_table_stops_once_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    from ithax.engines.optimize import front as front_module

    calls: list[object] = []

    def counted(*args: Any) -> Any:
        calls.append(args)
        raise AssertionError("no solve starts once cancelled")

    monkeypatch.setattr(front_module, "_solve", counted)
    result = load_document(two_goals())
    assert result.model is not None and result.model.program is not None
    assert front_module.front(result.model.program, stop=lambda: True) == []
    assert calls == []


def test_dominance_with_a_tolerance_cannot_cycle() -> None:
    # Review of PR #377: corners (b, b+2, b+1), (b+1, b, b+2), (b+2, b+1, b) with b = 1e9
    # dominate none of each other, so all three stay.
    from types import MappingProxyType

    from ithax.engines.optimize.front import Point, _dominates
    from ithax.model.model import Goal

    b = 1e9
    goals = [Goal(name, "minimize", MappingProxyType({})) for name in ("a", "b", "c")]
    corners = [(b, b + 2, b + 1), (b + 1, b, b + 2), (b + 2, b + 1, b)]
    points = [Point(MappingProxyType(dict(zip("abc", c, strict=True))), {}) for c in corners]
    assert not any(_dominates(goals, p, q) for p in points for q in points)


def test_a_goal_unbounded_on_the_first_optimum_adds_no_dominated_plan(tmp_path: Path) -> None:
    # Review of PR #377: minimize x, maximize y, 0 <= x <= 1, y >= 0: y has no best, so no
    # plan is Pareto optimal and none is reported, for either method.
    for method in ("weighted_sum", "epsilon_constraint"):
        document = two_goals(
            method=method,
            objectives=[{"id": "y_goal", "sense": "maximize", "linear": {"y": 1}}],
        )
        document["variables"] = [
            {"id": "x", "type": "continuous", "lower": 0, "upper": 1},
            {"id": "y", "type": "continuous", "lower": 0},
        ]
        document["constraints"] = []
        assert front(document, tmp_path / method)["front"] == []


def test_the_solve_budget_counts_the_payoff_table() -> None:
    # Review of PR #377: 3 more goals with epsilon-constraint and 10 points is 1,000 grid
    # solves plus 8 for the payoff table, so it is refused.
    goals = [{"id": f"g{i}", "sense": "minimize", "linear": {"y": 1}} for i in range(3)]
    assert codes(two_goals(objectives=goals, points=10)) == [("E521", "/trade_off/points")]
    assert codes(two_goals(objectives=goals[:2], points=10)) == []


def test_a_goal_coefficient_a_float_cannot_hold_is_e197() -> None:
    """Review of PR #377: front.py converts goal coefficients to floats, so one too large
    is refused at load (E197, #259) rather than raising there."""
    goal = {"id": "g", "sense": "minimize", "linear": {"x": 10**400}}
    assert codes(two_goals(objectives=[goal])) == [("E197", "/trade_off/objectives/0/linear/x")]


def test_the_solver_settings_reach_every_point_of_the_front(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With #347 merged, a model's ``solver`` settings pass to each of the front's solves."""
    from ithax.engines.optimize import front as front_module

    seen: list[dict[str, object]] = []
    from ithax.engines.optimize.solver import solve as real

    def spy(program: Any, *, options: Any = None, **rest: Any) -> Any:
        seen.append(dict(options or {}))
        return real(program, options=options, **rest)

    monkeypatch.setattr(front_module, "solve", spy)
    document = two_goals()
    document["solver"] = {"time_limit": "1 min", "mip_gap": 0.01}
    assert front(document, tmp_path)["front"]
    assert seen
    assert all((o["time_limit"], o["mip_rel_gap"]) == (60.0, 0.01) for o in seen)


def test_goals_whose_coefficients_sum_beyond_a_float_are_e521() -> None:
    """Review of PR #377: two goals of 1e308 on one variable are finite each, but the payoff
    table adds them into one objective, which a float cannot hold."""
    goals = [{"id": f"g{n}", "sense": "minimize", "linear": {"x": 1e308}} for n in range(2)]
    assert codes(two_goals(objectives=goals)) == [("E521", "/trade_off/objectives")]


def test_a_combined_objective_beyond_a_float_is_not_solved() -> None:
    from fractions import Fraction
    from types import MappingProxyType

    from ithax.engines.optimize import front as front_module
    from ithax.model.model import Goal, LinearObjective

    goal = Goal("g", "maximize", MappingProxyType({"x": 1e300, "y": 2}))
    assert front_module._combined([(Fraction(10**10), goal)]) is None
    assert front_module._combined([(Fraction(1, 2), goal)]) == LinearObjective(
        "minimize", MappingProxyType({"x": -5e299, "y": -1.0})
    )
    solves = front_module._Solves({}, lambda: False, lambda _: None, 1)
    assert front_module._solve(None, None, (), solves) is None  # type: ignore[arg-type]
    assert front_module._range(1.0, 1.0) == 1 and front_module._range(0.0, math.inf) == 1
    assert front_module._range(3.0, 1.0) == 2
