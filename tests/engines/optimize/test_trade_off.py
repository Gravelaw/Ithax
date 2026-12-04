"""Several objectives by weighted sum and by ε-constraint on HiGHS (#349; B1; format 0.4).

The case: minimize x and y over x + y >= 2 and x + 3y >= 3, 0 <= x <= 3, 0 <= y <= 2. Its
front is the broken line through (3, 0), (1.5, 0.5) and (0, 2) (``benchmarks/trade_off``).
"""

from __future__ import annotations

import copy
import json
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


def test_a_trade_off_arrived_in_0_4() -> None:
    document = two_goals()
    document["format_version"] = "0.3"
    assert codes(document) == [("E100", "/trade_off")]
