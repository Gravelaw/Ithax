"""What a limit is worth, and between which numbers (spec 2 "What a limit is worth, and how far";
#1157), against programs solved on their own with the limit moved."""

from __future__ import annotations

import random
import time
from dataclasses import replace
from typing import Any

import pytest

from ithax.engines.optimize import ranges
from ithax.engines.optimize.highs import Ranging
from ithax.engines.optimize.ranges import worth
from ithax.engines.optimize.solver import DEADLINE, SolverStopped, solve
from ithax.model.model import LinearConstraint, LinearObjective, LinearProgram, Variable


def program(
    sense: Any, costs: list[float], rows: list[LinearConstraint], kind: Any = "continuous"
) -> LinearProgram:
    return LinearProgram(
        variables=tuple(Variable(f"x{n}", kind, 0, None) for n in range(len(costs))),
        objective=LinearObjective(sense, {f"x{n}": cost for n, cost in enumerate(costs)}),
        constraints=tuple(rows),
    )


def row(name: str, numbers: list[float], op: Any, rhs: float) -> LinearConstraint:
    return LinearConstraint(name, {f"x{n}": k for n, k in enumerate(numbers) if k}, op, rhs)


WOOD, LABOUR = row("wood", [5, 20], "<=", 400), row("labour", [10, 15], "<=", 450)


def of(given: LinearProgram, **options: object) -> dict[str, dict[str, Any]]:
    return worth(given, solve(given, probe=False), options, lambda: False)


def reached(given: LinearProgram, moved: LinearConstraint, rhs: float) -> float | None:
    rows = tuple(replace(item, rhs=rhs) if item is moved else item for item in given.constraints)
    return solve(replace(given, constraints=rows), probe=False).objective


def test_the_product_mix_s_limits_are_worth_what_they_are_between_known_ends() -> None:
    found = of(program("maximize", [45, 80], [WOOD, LABOUR, row("room", [1, 0], "<=", 40)]))
    assert found["labour"] == {"range": {"from": pytest.approx(300), "to": pytest.approx(550)}}
    assert found["room"] == {"range": {"from": pytest.approx(24), "to": None}}
    found = of(program("maximize", [45, 80], [WOOD, LABOUR]))
    assert found == {
        "wood": {"range": {"from": pytest.approx(225), "to": pytest.approx(600)}},
        "labour": {"range": {"from": pytest.approx(300), "to": pytest.approx(800)}},
    }


def test_a_plan_where_more_limits_meet_than_fix_it_has_two_worths() -> None:
    """24 chairs and 14 tables take 38 packings, as spec 2's example has it."""
    given = program("maximize", [45, 80], [WOOD, LABOUR, row("packing", [1, 1], "<=", 38)])
    packing = of(given)["packing"]
    assert packing["more"] == 0 and packing["range"]["to"] is None
    assert packing["less"] == pytest.approx(100 / 3)
    assert reached(given, given.constraints[2], 37) == pytest.approx(2200 - 100 / 3)


def test_a_side_with_no_plan_has_no_worth() -> None:
    given = program("minimize", [1], [row("most", [1], "<=", 4), row("least", [1], ">=", 4)])
    assert of(given)["most"]["less"] is None
    assert of(given)["least"] == {
        "range": {"from": 0, "to": 4},
        "more": None,
        "less": pytest.approx(1),
    }


def test_random_plans_keep_what_their_limits_are_said_to_be_worth() -> None:
    chance = random.Random(1157)
    sides = 0
    for _ in range(120):
        rows = [
            row(
                f"r{n}",
                [chance.choice([0, 1, 1, 2, 3, -1]) for _ in range(3)],
                chance.choice(["<=", "<=", ">=", "=="]),
                chance.choice([2, 4, 6, 8]),
            )
            for n in range(chance.randint(2, 4))
        ]
        costs: list[float] = [chance.choice([-2, 1, 2, 3, 5]) for _ in range(3)]
        given = program(chance.choice(["maximize", "minimize"]), costs, rows)
        plan = solve(given, probe=False)
        if plan.status != "optimal" or plan.objective is None or plan.duals is None:
            continue
        for item, said in ((item, of(given).get(item.id)) for item in rows if item.linear):
            assert said is not None
            for side, end, way in (("more", "to", 1), ("less", "from", -1)):
                dual, far = said.get(side, plan.duals[item.id]), said["range"][end]
                if dual is None or far == item.rhs:
                    assert dual is not None or reached(given, item, item.rhs + way * 1e-3) is None
                    continue
                for rhs in (item.rhs + way * 1e-3, item.rhs + way * 50 if far is None else far):
                    goal = reached(given, item, rhs)
                    assert goal == pytest.approx(plan.objective + dual * (rhs - item.rhs), abs=1e-5)
                    sides += 1
    assert sides > 300


def test_a_plan_in_whole_numbers_is_solved_again_for_one_more() -> None:
    given = program("maximize", [45, 80], [WOOD, LABOUR], "integer")
    found = of(given)
    assert set(found) == {"wood", "labour"}
    for item in given.constraints:
        more = reached(given, item, item.rhs + 1)
        assert more is not None and found[item.id] == {"one_more": more - 2200}


def test_worths_in_large_units_are_told_apart_as_in_small_ones() -> None:
    rows = [WOOD, LABOUR, row("packing", [1, 1], "<=", 38)]
    large = [
        replace(item, linear={k: v * 1e5 for k, v in item.linear.items()}, rhs=item.rhs * 1e5)
        for item in rows
    ]
    small, found = (
        of(program("maximize", [45, 80], rows)),
        of(program("maximize", [0.045, 0.08], large)),
    )
    for name, said in small.items():
        for side in ("more", "less"):
            assert found[name][side] == pytest.approx(said[side] * 1e-8, abs=1e-15)


def test_one_more_that_leaves_no_plan_says_so() -> None:
    whole = program("maximize", [1], [row("pairs", [2], "==", 4)], "integer")
    assert of(whole) == {"pairs": {"one_more": None}}


def test_one_more_is_not_told_within_the_doubt_of_the_goals() -> None:
    given = program("maximize", [45, 80], [WOOD, LABOUR], "integer")
    plan = replace(solve(given, probe=False), gap=1e-1)
    assert worth(given, plan, {}, lambda: False) == {}


def test_nothing_is_looked_for_past_the_run_s_own_limit() -> None:
    given = program("maximize", [45, 80], [WOOD, LABOUR])
    plan = solve(given, probe=False)
    assert worth(given, plan, {DEADLINE: time.monotonic() - 1}, lambda: False) == {}
    assert set(worth(given, plan, {DEADLINE: time.monotonic() + 9}, lambda: False)) == {
        "wood",
        "labour",
    }


@pytest.mark.parametrize("kind", ["continuous", "integer"])
def test_a_solver_that_fails_here_fails_no_run(
    kind: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    given = program("maximize", [45, 80], [WOOD, LABOUR], kind)
    plan = solve(given, probe=False)

    def fails(*_: object, **__: object) -> None:
        raise RuntimeError("HiGHS")

    monkeypatch.setattr(ranges, "Ranging" if kind == "continuous" else "solve", fails)
    assert worth(given, plan, {}, lambda: False) == {}
    assert "was not found" in caplog.text


def test_a_further_solve_that_ends_early_says_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    packed = program("maximize", [45, 80], [WOOD, LABOUR, row("packing", [1, 1], "<=", 38)])
    monkeypatch.setattr(Ranging, "moved", lambda *_: None)
    assert "packing" not in of(packed)
    whole = program("maximize", [45, 80], [WOOD, LABOUR], "integer")
    plan = solve(whole, probe=False)

    def stopped(*_: object, **__: object) -> None:
        raise SolverStopped("time")

    monkeypatch.setattr(ranges, "solve", stopped)
    assert worth(whole, plan, {}, lambda: False) == {}


def test_nothing_is_said_where_nothing_is_known(monkeypatch: pytest.MonkeyPatch) -> None:
    given = program("maximize", [45, 80], [WOOD, LABOUR])
    assert of(program("maximize", [1], [row("none", [-1], "<=", 1)])) == {}  # no end to the goal
    plan = solve(given, probe=False)
    assert worth(given, replace(plan, objective=9.0), {}, lambda: False) == {}
    monkeypatch.setattr(ranges, "LARGEST", 3)
    assert of(given) == {}
    monkeypatch.setattr(ranges, "LARGEST", 5_000)
    monkeypatch.setattr(ranges, "MOST_MOVED", 0)
    packed = program("maximize", [45, 80], [WOOD, LABOUR, row("packing", [1, 1], "<=", 38)])
    assert set(of(packed)) <= {"wood", "labour"}
    whole = program("maximize", [45, 80], [WOOD, LABOUR], "integer")
    assert worth(whole, solve(whole, probe=False), {}, lambda: True) == {}
