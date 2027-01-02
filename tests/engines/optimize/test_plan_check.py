"""No plan is reported while it breaks the model's own limits (#787; spec 2 "Mathematical
optimization in the model file", "Plan check")."""

from __future__ import annotations

import itertools
import json
import math
import pickle
import random
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import highspy
import pytest

from ithax.engines.adapter import RunIssue
from ithax.engines.optimize import solver
from ithax.engines.optimize.adapter import SOLUTION_FILE, HighsAdapter
from ithax.engines.optimize.front import front
from ithax.engines.optimize.plan_check import (
    SMALL_ROW,
    PlanBroken,
    Term,
    bounds_hold,
    plan_holds,
    row_holds,
    row_scale,
)
from ithax.engines.optimize.solver import SolverStopped, solve
from ithax.engines.optimize.translate import write_input
from ithax.model.loading import load_document
from ithax.model.model import (
    Goal,
    LinearConstraint,
    LinearObjective,
    LinearProgram,
    Model,
    TradeOff,
    Variable,
)
from large_limits import job_shop, sites

ROOT = Path(__file__).resolve().parents[3]
TWO_SITES = ((876.0, 530.0), (1.0, 5.0))


def one_row(coefficient: float, op: str, rhs: float, sense: str = "minimize") -> LinearProgram:
    row = LinearConstraint("row", {"x": coefficient}, op, rhs)  # type: ignore[arg-type]
    goal = LinearObjective(sense, {"x": 1})  # type: ignore[arg-type]
    return LinearProgram((Variable("x", "continuous", 0, None),), goal, (row,))


@pytest.mark.parametrize("limit", [1e4, 1e6, 1e7, 1e8, 1e9, 1e10])
def test_a_large_limit_gives_the_true_optimum(limit: float) -> None:
    """The smallest case of #787: 145 with neither site open was reported ``optimal``."""
    found = solve(sites(limit, *TWO_SITES))
    assert found.status == "optimal"
    assert found.objective == pytest.approx(530 + 5 * 29, abs=1e-5)
    assert (found.values["open_0"], found.values["open_1"]) == (0, 1)
    assert not found.alternate


@pytest.mark.parametrize("seed", range(8))
def test_random_sites_match_an_enumeration(seed: int) -> None:
    """The optimum opens some of the sites and ships all from the cheapest open one."""
    rng = random.Random(seed)
    fixed = tuple(float(rng.randint(100, 999)) for _ in range(4))
    unit = tuple(float(rng.randint(1, 20)) for _ in range(4))
    best = min(
        sum(fixed[i] for i in chosen) + 29 * min(unit[i] for i in chosen)
        for size in range(1, 5)
        for chosen in itertools.combinations(range(4), size)
    )
    for limit in (1e7, 1e8, 1e9):
        found = solve(sites(limit, fixed, unit), probe=False)
        assert found.status == "optimal"
        assert found.objective == pytest.approx(best, abs=1e-4)


@pytest.mark.parametrize("limit", [197, 1e7, 1e9])
def test_the_job_shop_ft06_takes_55(limit: float) -> None:
    """At 1e7 it was reported as 47. At 1e9 the strict solve still breaks a row, and the plan
    comes from the solve with its yes/no values fixed, proven by the bound."""
    solve(one_row(1.0, ">=", 1.0), options={"threads": 1})  # its one thread is not kept (#1156)
    program = job_shop(limit)
    found = solve(program, probe=False)
    assert found.status == "optimal"
    assert found.objective == pytest.approx(55, abs=1e-4)
    assert found.duals is None and found.gap is not None and found.gap <= solver.PROVEN_GAP
    assert plan_holds(program, found.values)


def test_a_limit_too_large_for_every_solve_gives_no_plan() -> None:
    with pytest.raises(PlanBroken) as stopped:
        solve(sites(1e14, *TWO_SITES))
    assert isinstance(stopped.value, RunIssue)
    assert (stopped.value.issue.code, stopped.value.issue.path) == ("E524", "/constraints")
    again = pickle.loads(pickle.dumps(stopped.value))  # it crosses to the run's own process
    assert again.issue == stopped.value.issue


@pytest.mark.parametrize("scale", [1.0, 1e-3, 1e-10, 1e-300])
@pytest.mark.parametrize(
    ("op", "sense"), [(">=", "minimize"), ("<=", "maximize"), ("==", "minimize")]
)
def test_a_row_in_tiny_numbers_is_met(scale: float, op: str, sense: str) -> None:
    """``1e-10 x >= 1e-8`` was reported as ``x = 0``: HiGHS's tolerance is absolute,
    and it takes a coefficient of 1e-9 or less as 0, which made the maximum unbounded."""
    found = solve(one_row(scale, op, 100 * scale, sense))
    assert found.status == "optimal"
    assert found.objective == pytest.approx(100)
    assert found.slacks["row"] == pytest.approx(0, abs=1e-6 * scale)
    # One more unit of the row's own right-hand side is worth 1 / scale of x.
    assert found.duals is not None and found.duals["row"] == pytest.approx(1 / scale)


def test_a_row_s_scale() -> None:
    """A power of two, only for a row whose coefficients are all small, and only while the
    right-hand side stays finite to a solver (1e20)."""
    assert row_scale([1e-300, -1e-310], 1.0) == 1.0
    assert row_scale([1e-300, -1e-310], 1e-290) == math.ldexp(1.0, 997)
    assert row_scale([5e-324], 0.0) == 2.0**1023
    assert row_scale([1e-6], 1e15) == 1.0
    assert row_scale([0.5], 1.0) == 1.0
    assert row_scale([0.5], 1.0, below=1.0) == 2.0
    assert row_scale([0.0], 1.0) == row_scale([], 1.0) == row_scale([3.0, 1e-9], 1.0) == 1.0


@pytest.mark.parametrize("kind", ["continuous", "integer"])
@pytest.mark.parametrize("unit", [1.0, 1e-3, 1e-7, 1e-8, 1e-9, 1e-12])
def test_the_unit_of_a_limit_does_not_change_the_answer(kind: str, unit: float) -> None:
    """At 1e-8 HiGHS called the linear program infeasible and gave 300 for the integer one."""
    rows = (
        LinearConstraint("low", {"x": unit, "y": 2 * unit}, ">=", 50 * unit),
        LinearConstraint("high", {"x": unit, "y": unit}, "<=", 31 * unit),
    )
    variables = tuple(Variable(name, kind, 0, 20) for name in "xy")  # type: ignore[arg-type]
    found = solve(LinearProgram(variables, LinearObjective("minimize", {"x": 9, "y": 6}), rows))
    assert found.status == "optimal"
    assert found.objective == pytest.approx(210, abs=1e-4)


def test_rounded_data_keeps_its_plan() -> None:
    """Thirds written with six figures: the plan misses 1 by 1e-6, as HiGHS lets it."""
    thirds = LinearConstraint("all", dict.fromkeys("abc", 0.333333), "==", 1)
    binaries = tuple(Variable(name, "binary", None, None) for name in "abc")
    found = solve(LinearProgram(binaries, LinearObjective("minimize", {"a": 1}), (thirds,)))
    assert (found.status, found.values) == ("optimal", {"a": 1, "b": 1, "c": 1})


def test_a_strict_solve_that_finds_no_plan_does_not_say_infeasible() -> None:
    """Beside the large limit, two rows of rounded data that no plan meets strictly."""
    rounded = (
        LinearConstraint("one", {"p": 1, "q": 1}, "==", 1),
        LinearConstraint("three", {"p": 3, "q": 3}, "==", 3.0000008),
    )
    extra = tuple(Variable(name, "continuous", 0, None) for name in "pq")

    def program(limit: float) -> LinearProgram:
        base = sites(limit, *TWO_SITES)
        return replace(
            base, variables=(*base.variables, *extra), constraints=(*base.constraints, *rounded)
        )

    found = solve(program(1e3))
    assert found.status == "optimal"
    assert found.objective == pytest.approx(675, abs=1e-4)
    with pytest.raises(PlanBroken):
        solve(program(1e8))


@pytest.mark.parametrize("limit", [1e15, 1e16, 1e300])
def test_a_coefficient_highs_refuses_gives_no_plan(limit: float) -> None:
    options = highspy.Highs()  # type: ignore[no-untyped-call]
    assert options.getOptionValue("large_matrix_value")[1] == solver.LARGEST_COEFFICIENT
    assert options.getOptionValue("small_matrix_value")[1] == 1e-9  # below SMALL_ROW
    with pytest.raises(PlanBroken):
        solve(sites(limit, *TWO_SITES))
    with pytest.raises(PlanBroken):
        solve(one_row(limit, ">=", 1.0))


@pytest.mark.parametrize(("op", "rhs"), [(">=", 1e20), ("==", -1e21), ("<=", -1e20)])
def test_a_limit_too_far_to_reach_for_highs_gives_no_plan(op: str, rhs: float) -> None:
    """HiGHS refuses such a row; before #1156 it was left out of the solve."""
    options = highspy.Highs()  # type: ignore[no-untyped-call]
    assert options.getOptionValue("infinite_bound")[1] == solver.INFINITE
    with pytest.raises(PlanBroken):
        solve(one_row(1.0, op, rhs))
    assert solve(one_row(1.0, "<=", 1e21)).status == "optimal"  # any plan meets this one


def test_a_cancel_in_the_last_solve_of_a_broken_plan_is_a_cancel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken_at(monkeypatch, 0, 1)
    real, count = solver._attempt, itertools.count()
    cancelled: list[bool] = []

    def attempt(*args: Any, **kwargs: Any) -> Any:
        if next(count) == 2:
            cancelled.append(True)
            raise SolverStopped("interrupted")
        return real(*args, **kwargs)

    monkeypatch.setattr(solver, "_attempt", attempt)
    with pytest.raises(SolverStopped, match="cancelled"):
        solve(sites(1e4, *TWO_SITES), stop=lambda: bool(cancelled))


def transport(unit: float) -> LinearProgram:
    """Flows in small units between two sources and two sinks, which balance: one of the four
    rows follows from the others, but for its rounding."""
    totals = {"s1": 488.87, "s2": 1646.77, "d1": 983.69, "d2": 1151.95}
    ends = {"s1": ("a", "b"), "s2": ("c", "d"), "d1": ("a", "c"), "d2": ("b", "d")}
    rows = tuple(
        LinearConstraint(name, dict.fromkeys(ends[name], unit), "==", total)
        for name, total in totals.items()
    )
    cost = LinearObjective("minimize", {"a": 1, "b": 2, "c": 3, "d": 1})
    return LinearProgram(tuple(Variable(n, "continuous", 0, None) for n in "abcd"), cost, rows)


def test_a_small_unit_does_not_make_a_balance_infeasible() -> None:
    """Review of PR #866: scaled to about 1, the rows held totals of 1e9, whose rounding was
    past HiGHS's tolerance."""
    found = solve(transport(1e-6))
    assert found.status == "optimal"
    assert found.objective == pytest.approx(3_125_280_000)


@pytest.mark.parametrize(
    ("unit", "status"), [(1e-8, "optimal"), (1e-9, "feasible"), (1e-10, "feasible")]
)
def test_a_plan_found_only_as_written_is_optimal_when_highs_read_every_number(
    monkeypatch: pytest.MonkeyPatch, unit: float, status: str
) -> None:
    """The scaled rows have no plan here; from 1e-9 down HiGHS reads a coefficient as 0."""
    real = solver._attempt

    def attempt(*args: Any, small: float) -> Any:
        if small:
            return replace(real(*args, small=small), outcome=solver._nothing("infeasible"))
        return real(*args, small=1.0)

    monkeypatch.setattr(solver, "_attempt", attempt)
    found = solve(one_row(unit, ">=", 100 * unit), probe=False)
    assert found.status == status
    assert found.objective == pytest.approx(100)
    assert (found.gap is None) is (found.duals is None) is (status == "feasible")


@pytest.mark.parametrize("sense", ["minimize", "maximize"])
@pytest.mark.parametrize(("unit", "cost"), [(1e-8, 1e-8), (1e-7, 1e-8), (1e-8, 1e-9), (1, 1e-8)])
def test_costs_in_small_numbers_still_give_the_best_plan(
    unit: float, cost: float, sense: str
) -> None:
    """Second review of PR #866: scaled rows beside costs of 1e-8 hid a saving of a quarter
    within HiGHS's tolerance on a reduced cost."""
    op = ">=" if sense == "minimize" else "<="
    better = 3 if sense == "minimize" else 4
    row = LinearConstraint("need", {"a": unit, "b": unit}, op, 1000)  # type: ignore[arg-type]
    goal = LinearObjective(sense, {"a": 4 * cost, "b": 3 * cost})  # type: ignore[arg-type]
    variables = tuple(Variable(name, "continuous", 0, None) for name in "ab")
    found = solve(LinearProgram(variables, goal, (row,)))
    assert found.status == "optimal"
    assert not found.alternate
    assert found.objective == pytest.approx(better * 1000 * cost / unit)
    assert found.duals is not None
    assert found.duals["need"] == pytest.approx(better * cost / unit)


@pytest.mark.parametrize("unit", [1e-6, 1e-4])
def test_a_balance_in_a_small_unit_beside_a_large_limit(unit: float) -> None:
    """Third review of PR #866: every solve after the broken first plan had its rows scaled,
    and the balance was then infeasible by its rounding, so the run ended with E524."""
    flows, two = transport(unit), sites(1e8, (500.0, 400.0), (2.0, 3.0))
    both = LinearProgram(
        (*flows.variables, *two.variables),
        LinearObjective("minimize", {**flows.objective.linear, **two.objective.linear}),
        (*flows.constraints, *two.constraints),
    )
    apart = [solve(part).objective for part in (flows, two)]
    found = solve(both)
    assert found.status == "optimal"
    assert None not in apart
    assert found.objective == pytest.approx(sum(value or 0 for value in apart))


def test_a_strict_plan_that_leaves_a_coefficient_out_is_not_called_optimal() -> None:
    """Fourth review of PR #866: beside the balance and the large limit, a cheap quantity
    whose coefficient HiGHS takes as 0. The plan holds and costs 18% too much."""
    flows, two = transport(1e-6), sites(1e8, (500.0, 400.0), (2.0, 3.0))
    rows = [
        replace(row, linear={**row.linear, "z": 1e-9}) if row.id in ("s1", "d1") else row
        for row in flows.constraints
    ]
    costs = {**flows.objective.linear, **two.objective.linear, "z": 1e-5}
    variables = (*flows.variables, *two.variables, Variable("z", "continuous", 0, None))
    goal = LinearObjective("minimize", costs)
    found = solve(LinearProgram(variables, goal, (*rows, *two.constraints)))
    assert (found.status, found.gap) == ("feasible", None)


@pytest.mark.parametrize("unit", [1.0, 1e-6, 2e-7, 1.05e-7, 1e-8])
def test_a_step_within_the_integer_tolerance_is_seen(unit: float) -> None:
    """Just above 1e-7, HiGHS gave 192 for the best plan of 163."""
    rows = (
        LinearConstraint("room", {"x": 8 * unit}, "<=", 24 * unit),
        LinearConstraint("need", {"n": 6 * unit, "x": 6 * unit}, ">=", 48 * unit),
    )
    variables = (Variable("n", "integer", 0, 6), Variable("x", "continuous", 0, 39))
    goal = LinearObjective("minimize", {"n": 29, "x": 6})
    found = solve(LinearProgram(variables, goal, rows))
    assert (found.status, found.values["n"]) == ("optimal", 5)
    assert found.objective == pytest.approx(163)


@pytest.mark.parametrize("unit", [1e-5, 1e-10])
def test_the_first_infeasible_stands_only_when_highs_read_every_number(
    monkeypatch: pytest.MonkeyPatch, unit: float
) -> None:
    """The second solve stops at its limit. At 1e-10 the first one read ``0 >= 1e-5``."""
    real = solver._attempt

    def attempt(*args: Any, small: float) -> Any:
        if small:
            raise SolverStopped("maxTimeLimit")
        return real(*args, small=small)

    monkeypatch.setattr(solver, "_attempt", attempt)
    row = one_row(unit, ">=", 1e-5)
    bounded = replace(row, variables=(Variable("x", "continuous", 0, 0.5 * 1e-5 / unit),))
    if unit == 1e-5:
        assert solve(bounded).status == "infeasible"
    else:
        with pytest.raises(SolverStopped, match="maxTimeLimit"):
            solve(bounded)


def test_tiny_costs_beside_a_balance_in_a_small_unit() -> None:
    """Only the balance as written has a plan, and costs of 1e-9 hid the cheaper site in it."""
    flows, two = transport(1e-6), sites(1e4, (900.0, 500.0), (1.0, 5.0))
    costs = {**dict.fromkeys(flows.objective.linear, 0.0), **two.objective.linear}
    whole = LinearProgram(
        (*flows.variables, *two.variables),
        LinearObjective("minimize", {name: cost * 1e-9 for name, cost in costs.items()}),
        (*flows.constraints, *two.constraints),
    )
    found = solve(whole)
    assert found.status == "optimal"
    assert found.objective == pytest.approx(645e-9)


def test_a_gain_within_the_tolerance_is_still_unbounded() -> None:
    made = LinearConstraint("room", {"made": 1}, "<=", 50)
    goal = LinearObjective("maximize", {"sold": 5e-8, "made": -2e-8})
    variables = tuple(Variable(name, "continuous", 0, None) for name in ("sold", "made"))
    assert solve(LinearProgram(variables, goal, (made,))).status == "unbounded"


@pytest.mark.parametrize("cost", [1.0, 1e-5])
@pytest.mark.parametrize("unit", [1.0, 6e-5, 2e-6, 1e-6, 9e-7])
def test_a_covering_limit_in_a_small_unit_keeps_its_best_plan(unit: float, cost: float) -> None:
    """Every number is above HiGHS's tolerance, and at 1e-6 it still called 362 optimal."""
    covers, costs = (10, 5, 16, 20), (6, 22, 27, 28)
    names = ("x0", "x1", "x2", "x3")
    found = solve(
        LinearProgram(
            tuple(
                Variable(name, "integer", 0, 1 if name in ("x1", "x3") else 10) for name in names
            ),
            LinearObjective(
                "minimize", {name: each * cost for name, each in zip(names, costs, strict=True)}
            ),
            (
                LinearConstraint(
                    "cover",
                    {name: each * unit for name, each in zip(names, covers, strict=True)},
                    ">=",
                    249 * unit,
                ),
            ),
        )
    )
    assert found.status == "optimal"
    assert found.objective == pytest.approx(324 * cost)


def test_a_plan_is_not_proven_when_the_second_solve_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    real = solver._attempt

    def attempt(*args: Any, small: float) -> Any:
        if small:
            raise SolverStopped("maxTimeLimit")
        return real(*args, small=small)

    monkeypatch.setattr(solver, "_attempt", attempt)
    found = solve(one_row(1e-5, ">=", 1e-3))
    assert (found.status, found.gap, found.duals) == ("feasible", None, None)
    assert found.values["x"] == pytest.approx(100)


def test_unbounded_is_believed_of_the_scaled_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    real = solver._attempt

    def attempt(*args: Any, small: float) -> Any:
        found = real(*args, small=small)
        return replace(found, outcome=solver._nothing("unbounded")) if small else found

    monkeypatch.setattr(solver, "_attempt", attempt)
    assert solve(one_row(1e-8, ">=", 1e-6)).status == "unbounded"


def test_of_two_plans_as_good_the_proven_one_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = solver._attempt

    def attempt(*args: Any, small: float) -> Any:
        found = real(*args, small=small)
        return found if small else replace(found, outcome=replace(found.outcome, status="feasible"))

    monkeypatch.setattr(solver, "_attempt", attempt)
    assert solve(one_row(1e-8, ">=", 1e-6), probe=False).status == "optimal"


def test_the_first_solve_is_asked_both_ways_before_it_stops_or_is_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[float] = []

    def attempt(*args: Any, small: float) -> Any:
        asked.append(small)
        raise SolverStopped("unknown")

    monkeypatch.setattr(solver, "_attempt", attempt)
    with pytest.raises(SolverStopped, match="unknown"):
        solve(transport(1e-6))
    assert asked == [0.0, SMALL_ROW]
    asked.clear()
    with pytest.raises(SolverStopped, match="cancelled"):
        solve(transport(1e-6), stop=lambda: bool(asked))
    assert asked == [0.0]


def test_no_plan_after_a_broken_one_is_not_called_infeasible() -> None:
    """The row needs ``x`` = 1; as written, HiGHS takes 0 to meet it within its tolerance."""
    row = one_row(1e-10, ">=", 1e-10)
    with pytest.raises(PlanBroken):
        solve(replace(row, variables=(Variable("x", "continuous", 0, 0.5),)))


def test_a_time_limit_is_not_spent_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[float] = []

    def attempt(*args: Any, small: float) -> Any:
        asked.append(small)
        raise SolverStopped("maxTimeLimit")

    monkeypatch.setattr(solver, "_attempt", attempt)
    with pytest.raises(SolverStopped, match="maxTimeLimit"):
        solve(transport(1e-6))
    assert len(asked) == 1


def test_a_dual_beyond_the_floats_gives_no_plan() -> None:
    costly = replace(one_row(1e-308, ">=", 1e-306), objective=LinearObjective("minimize", {"x": 5}))
    with pytest.raises(PlanBroken):
        solve(costly)


def test_a_trade_off_in_small_units_keeps_its_points() -> None:
    """Flows of 1e9 at a cost of 1e-4 each: scaled rows left 1 of 6 points, and a flow of -8e-6
    in place of 0, the rounding of the large ones, broke its bound."""
    names = [f"x{at}" for at in range(5)]
    for seed in (0, 5):
        draw = random.Random(seed)
        room = tuple(
            Variable(name, "continuous", 0, draw.randint(10**9, 10**10) + 0.37) for name in names
        )
        total = LinearConstraint("total", dict.fromkeys(names, 1.0), ">=", 1.2e10 + 0.11)
        goal = Goal("co2", "minimize", {name: draw.randint(1, 9999) * 1e-7 for name in names})
        cost = LinearObjective("minimize", {name: draw.randint(1, 9999) * 1e-7 for name in names})
        wanted = TradeOff("epsilon_constraint", (goal,), 6)
        assert len(front(LinearProgram(room, cost, (total,), trade_off=wanted))) == 6


# --- the steps after a broken plan ------------------------------------------------------------


def broken_at(monkeypatch: pytest.MonkeyPatch, *calls: int) -> None:
    """The plan check says "broken" at its ``calls``, counted from 0."""
    count = itertools.count()

    def check(program: LinearProgram, values: Any) -> bool:
        return next(count) not in calls

    monkeypatch.setattr(solver, "plan_holds", check)


def test_a_strict_solve_that_stops_leaves_the_first_plan_s_whole_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken_at(monkeypatch, 0)
    real, count = solver._attempt, itertools.count()

    def attempt(*args: Any, **kwargs: Any) -> Any:
        if next(count) == 1:
            raise SolverStopped("maxTimeLimit")
        return real(*args, **kwargs)

    monkeypatch.setattr(solver, "_attempt", attempt)
    found = solve(sites(1e4, *TWO_SITES), probe=False)
    assert found.status == "optimal"
    assert found.objective == pytest.approx(675, abs=1e-4)


def test_a_plan_the_bound_does_not_prove_is_only_feasible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken_at(monkeypatch, 0, 1)
    real = solver._attempt

    def attempt(*args: Any, **kwargs: Any) -> Any:
        return replace(real(*args, **kwargs), bound=600.0)

    monkeypatch.setattr(solver, "_attempt", attempt)
    found = solve(sites(1e4, *TWO_SITES))
    assert (found.status, found.alternate) == ("feasible", False)
    assert found.gap == pytest.approx(75 / 675, abs=1e-6)


@pytest.mark.parametrize("stopped", ["the solver", "the check"])
def test_no_plan_with_the_whole_values_fixed_is_no_plan(
    monkeypatch: pytest.MonkeyPatch, stopped: str
) -> None:
    broken_at(monkeypatch, 0, 1, 2)
    real, count = solver._attempt, itertools.count()

    def attempt(*args: Any, **kwargs: Any) -> Any:
        if stopped == "the solver" and next(count) == 2:
            raise SolverStopped("error")
        return real(*args, **kwargs)

    monkeypatch.setattr(solver, "_attempt", attempt)
    with pytest.raises(PlanBroken):
        solve(sites(1e4, *TWO_SITES))


def test_the_strict_solve_scales_every_row_below_one(monkeypatch: pytest.MonkeyPatch) -> None:
    broken_at(monkeypatch, 0)
    real, asked = solver._attempt, []

    def attempt(*args: Any, small: float) -> Any:
        asked.append(small)
        return real(*args, small=small)

    monkeypatch.setattr(solver, "_attempt", attempt)
    assert solve(one_row(0.5, ">=", 1.0), probe=False).objective == pytest.approx(2)
    assert asked == [0.0, 1.0]


@pytest.mark.parametrize("sound", [True, False])
def test_another_plan_counts_only_when_it_meets_the_limits(
    monkeypatch: pytest.MonkeyPatch, sound: bool
) -> None:
    if not sound:
        broken_at(monkeypatch, 1, 2)
    row = LinearConstraint("room", {"x": 1, "y": 1}, "<=", 10)
    variables = tuple(Variable(name, "continuous", 0, None) for name in "xy")
    goal = LinearObjective("maximize", {"x": 1, "y": 1})
    assert solve(LinearProgram(variables, goal, (row,))).alternate is sound


def test_a_linear_program_has_no_third_solve(monkeypatch: pytest.MonkeyPatch) -> None:
    broken_at(monkeypatch, 0, 1)
    with pytest.raises(PlanBroken):
        solve(one_row(1.0, ">=", 1.0))


@pytest.mark.parametrize("asked", [1, 2])
def test_a_cancelled_run_starts_no_further_solve(
    monkeypatch: pytest.MonkeyPatch, asked: int
) -> None:
    broken_at(monkeypatch, 0, 1)
    solves, real = itertools.count(1), solver._attempt
    done: list[int] = []

    def attempt(*args: Any, **kwargs: Any) -> Any:
        done.append(next(solves))
        return real(*args, **kwargs)

    monkeypatch.setattr(solver, "_attempt", attempt)
    with pytest.raises(SolverStopped, match="cancelled"):
        solve(sites(1e4, *TWO_SITES), stop=lambda: len(done) >= asked)
    assert len(done) == asked


def test_a_trade_off_leaves_out_a_point_with_no_sound_plan() -> None:
    """Every solve of this program breaks a limit, so the front is empty, not wrong."""
    goal = Goal("sites", "minimize", {"open_0": 1, "open_1": 1})
    program = replace(sites(1e12, *TWO_SITES), trade_off=TradeOff("weighted_sum", (goal,), 3))
    assert front(program) == []


@pytest.mark.parametrize("cancelled", [True, False])
def test_a_trade_off_starts_no_further_solve_once_cancelled(
    monkeypatch: pytest.MonkeyPatch, cancelled: bool
) -> None:
    broken_at(monkeypatch, 0)
    solves, real = [0], solver._attempt

    def attempt(*args: Any, **kwargs: Any) -> Any:
        solves[0] += 1
        if not cancelled:
            raise SolverStopped("error")
        return real(*args, **kwargs)

    monkeypatch.setattr(solver, "_attempt", attempt)
    goal = Goal("sites", "minimize", {"open_0": 1, "open_1": 1})
    program = replace(sites(1e4, *TWO_SITES), trade_off=TradeOff("weighted_sum", (goal,), 3))
    if cancelled:
        assert front(program, stop=lambda: solves[0] > 0) == []
    else:
        with pytest.raises(SolverStopped):
            front(program)
    assert solves[0] == 1


def test_a_trade_off_s_points_meet_a_large_limit() -> None:
    """Ship costs against opening costs, at 1e8: every point opens a site."""
    program = sites(1e8, *TWO_SITES)
    costs = Goal("opening", "minimize", {"open_0": 876, "open_1": 530})
    ships = LinearObjective("minimize", {"ship_0": 1, "ship_1": 5})
    trade = TradeOff("epsilon_constraint", (costs,), 3)
    points = front(replace(program, objective=ships, trade_off=trade))
    assert [(round(p.values["objective"], 4), p.values["opening"]) for p in points] == [
        (145, 530),
        (29, 876),
    ]
    assert all(plan_holds(program, point.variables) for point in points)


# --- the check itself -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("terms", "op", "rhs", "holds"),
    [
        # The room a rounded yes/no variable takes with it: 29 units, not 1e-6 of 1e8.
        ([(1.0, 29.0, False), (-1e8, 0.0, True)], "<=", 0.0, False),
        ([(1.0, 1e-7, False), (-1e8, 0.0, True)], "<=", 0.0, True),
        # A big limit on both sides of a row gives no room either (the job shop's rows).
        ([(1.0, 3.0, False), (-1.0, 0.0, False), (-1e7, 1.0, True)], ">=", 4.0 - 1e7, False),
        ([(1.0, 4.0, False), (-1.0, 0.0, False), (-1e7, 1.0, True)], ">=", 4.0 - 1e7, True),
        # A continuous value is known to a relative precision, a whole one exactly.
        ([(1.0, 1e9 + 100, False)], "<=", 1e9, True),
        ([(1.0, 1e9 + 100, True)], "<=", 1e9, False),
        # Tiny numbers are judged in their own size.
        ([(1e-10, 0.0, False)], ">=", 1e-8, False),
        ([(1e-10, 100.0, False)], ">=", 1e-8, True),
        # Rounding of the data and of the sum.
        ([(0.1, 3.0, True)], "<=", 0.3, True),
        ([(1.0, 2.0, True)], "==", 3.0, False),
        ([(1.0, 3.0, True)], "==", 3.0, True),
        # Beyond the floats: the terms cancel exactly, or do not.
        ([(1e308, 10.0, True), (-1e308, 10.0, True)], "<=", 0.0, True),
        ([(1e308, 10.0, True), (-1e308, 9.0, True)], "<=", 0.0, False),
        ([(1.0, 1.7e308, False), (1.0, 1.7e308, False)], "<=", 1.7e308, False),
    ],
)
def test_a_row(terms: list[tuple[float, float, bool]], op: str, rhs: float, holds: bool) -> None:
    assert row_holds([Term(*term) for term in terms], op, rhs) is holds


@pytest.mark.parametrize(
    ("value", "holds"), [(0.0, True), (-1e-7, True), (-1e-3, False), (10.0, True), (10.1, False)]
)
def test_a_bound(value: float, holds: bool) -> None:
    bounded = (Variable("x", "continuous", 0, 10), Variable("free", "continuous", None, None))
    assert bounds_hold(bounded, {"x": value, "free": -1e9}) is holds
    # Beside 1e13, a difference of 0.1 is the rounding of the large value.
    assert bounds_hold(bounded, {"x": value, "free": 1e13})
    program = LinearProgram(bounded, LinearObjective("minimize", {}), ())
    assert plan_holds(program, {"x": value, "free": 0.0}) is holds


# --- through the adapter ----------------------------------------------------------------------


@pytest.mark.parametrize("cancelled", [True, False])
def test_the_adapter_ends_quietly_only_when_the_run_was_cancelled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cancelled: bool
) -> None:
    write_input(case("knapsack"), tmp_path)
    cancel = threading.Event()

    def stopped(*_args: Any, **_kwargs: Any) -> Any:
        if cancelled:
            cancel.set()
        raise SolverStopped("cancelled")

    monkeypatch.setattr(solver, "solve", stopped)
    if cancelled:
        HighsAdapter().run(tmp_path, lambda _: None, cancel, 1)
    else:
        with pytest.raises(SolverStopped):
            HighsAdapter().run(tmp_path, lambda _: None, cancel, 1)
    assert not (tmp_path / SOLUTION_FILE).exists()


def case(name: str) -> Model:
    text = (ROOT / "benchmarks" / name / "model.json").read_text(encoding="utf-8")
    result = load_document(json.loads(text))
    assert result.model is not None
    return result.model
