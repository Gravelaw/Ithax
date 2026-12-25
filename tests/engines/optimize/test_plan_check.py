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
    broken_at(monkeypatch, 0, 1)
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
