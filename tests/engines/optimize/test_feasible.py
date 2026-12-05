"""A solve stopped with a good solution is ``feasible``, with its gap and the ``solver``
settings ``time_limit`` and ``mip_gap`` (#347; E1 M5-1, M5-10; spec 2 "Status").

The case is a 0-1 knapsack of 40 items whose optimum, 1547, is found here by dynamic
programming over the capacity (an exact method independent of HiGHS). With ``mip_gap`` 0.05
HiGHS stops at 1547 with a bound of 1548 (a gap of 1/1547, about 6.5e-4, above HiGHS's
default 1e-4), so the answer is ``feasible``; without the setting it is ``optimal``.
"""

from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from pyomo.contrib.solver.common.results import TerminationCondition

from ithax.engines.optimize.adapter import SOLUTION_FILE, HighsAdapter
from ithax.engines.optimize.solver import SolverStopped
from ithax.model.loading import load_document

COUNT = 40
WEIGHTS = [(i * 7919 % 97) + 3 for i in range(1, COUNT + 1)]
VALUES = [(i * 104729 % 89) + 5 for i in range(1, COUNT + 1)]
CAPACITY = sum(WEIGHTS) // 2


def best_by_dynamic_programming() -> int:
    """The knapsack's optimum: the best value for each capacity, item by item."""
    best = [0] * (CAPACITY + 1)
    for weight, value in zip(WEIGHTS, VALUES, strict=True):
        for room in range(CAPACITY, weight - 1, -1):
            best[room] = max(best[room], best[room - weight] + value)
    return best[CAPACITY]


def knapsack(**solver: Any) -> dict[str, Any]:
    names = [f"item{i}" for i in range(COUNT)]
    document: dict[str, Any] = {
        "format_version": "0.7",
        "meta": {"name": "Forty-item knapsack"},
        "domain": "optimization",
        "variables": [{"id": name, "type": "binary"} for name in names],
        "objective": {"sense": "maximize", "linear": dict(zip(names, VALUES, strict=True))},
        "constraints": [
            {
                "id": "weight",
                "linear": dict(zip(names, WEIGHTS, strict=True)),
                "op": "<=",
                "rhs": CAPACITY,
            }
        ],
    }
    if solver:
        document["solver"] = solver
    return document


def solved(document: dict[str, Any], workdir: Path) -> dict[str, Any]:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    adapter = HighsAdapter()
    adapter.translate(result.model, None, workdir)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(workdir).solution
    assert solution is not None
    return solution


def test_the_optimum_is_1547() -> None:
    assert best_by_dynamic_programming() == 1547


def test_without_settings_the_solve_is_optimal_with_its_gap(tmp_path: Path) -> None:
    solution = solved(knapsack(), tmp_path)
    assert solution["status"] == "optimal"
    assert solution["objective"] == 1547
    assert solution["gap"] <= 1e-4
    assert solution["settings"] == {"time_limit": None, "mip_gap": None}


def test_a_gap_limit_stops_feasible_with_a_gap_within_it(tmp_path: Path) -> None:
    solution = solved(knapsack(mip_gap=0.05), tmp_path)
    assert solution["status"] == "feasible"
    assert solution["objective"] == 1547
    assert solution["gap"] == pytest.approx(1 / 1547)
    # The true gap, from the known optimum, is no larger than the gap reported.
    assert abs(best_by_dynamic_programming() - solution["objective"]) / 1547 <= solution["gap"]
    assert solution["settings"] == {"time_limit": None, "mip_gap": 0.05}
    assert sum(solution["variables"].values()) > 0
    assert solution["constraints"]["weight"]["dual"] is None


def test_a_time_limit_is_passed_in_seconds(tmp_path: Path) -> None:
    solution = solved(knapsack(time_limit="2 min"), tmp_path)
    assert solution["status"] == "optimal"
    assert solution["settings"] == {"time_limit": 120.0, "mip_gap": None}


def test_a_linear_program_has_a_gap_of_0(tmp_path: Path) -> None:
    document = knapsack()
    for variable in document["variables"]:
        variable.update(type="continuous", lower=0, upper=1)
    solution = solved(document, tmp_path)
    assert (solution["status"], solution["gap"]) == ("optimal", 0)


def test_an_infeasible_model_has_no_gap(tmp_path: Path) -> None:
    document = knapsack(mip_gap=0.05)
    document["constraints"][0]["op"] = ">="
    document["constraints"][0]["rhs"] = sum(WEIGHTS) + 1
    solution = solved(document, tmp_path)
    assert (solution["status"], solution["objective"], solution["gap"]) == (
        "infeasible",
        None,
        None,
    )


def test_a_stop_without_a_solution_is_still_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A time limit reached before any plan is found leaves nothing to report: E190.
    from ithax.engines.optimize import solver

    class Stopped:
        termination_condition = TerminationCondition.maxTimeLimit
        incumbent_objective = None
        objective_bound = None

    monkeypatch.setattr(solver, "_solve_once", lambda *_: Stopped())
    result = load_document(knapsack(time_limit="1 s"))
    assert result.model is not None
    HighsAdapter().translate(result.model, None, tmp_path)
    with pytest.raises(SolverStopped, match="maxTimeLimit"):
        HighsAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)
    assert not (tmp_path / SOLUTION_FILE).exists()


def test_the_engine_input_carries_the_settings(tmp_path: Path) -> None:
    result = load_document(knapsack(time_limit="30 s", mip_gap=0.01))
    assert result.model is not None
    HighsAdapter().translate(result.model, None, tmp_path)
    written = json.loads((tmp_path / "input.json").read_text(encoding="utf-8"))
    assert written["settings"] == {"time_limit": 30.0, "mip_gap": 0.01}


# --- loading ---------------------------------------------------------------------------------


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


@pytest.mark.parametrize(
    ("solver", "expected"),
    [
        ({"mip_gap": -0.1}, ("E123", "/solver/mip_gap")),
        ({"mip_gap": 1.5}, ("E123", "/solver/mip_gap")),
        ({"mip_gap": "1 %"}, ("E123", "/solver/mip_gap")),
        ({"time_limit": "0 s"}, ("E123", "/solver/time_limit")),
        ({"time_limit": "5 m"}, ("E140", "/solver/time_limit")),
        ({"time_limit": "soon"}, ("E141", "/solver/time_limit")),
    ],
)
def test_a_setting_out_of_its_range_or_kind_is_refused(
    solver: dict[str, Any], expected: tuple[str, str]
) -> None:
    assert codes(knapsack(**solver)) == [expected]


def test_an_unknown_setting_fails_the_schema() -> None:
    assert ("E100", "/solver/threads") in codes(knapsack(threads=4))


def test_solver_settings_arrived_in_0_7() -> None:
    document = knapsack(mip_gap=0.1)
    document["format_version"] = "0.6"
    assert codes(document) == [("E100", "/solver")]


def test_a_process_model_has_no_solver_settings() -> None:
    coffee = json.loads(
        (Path(__file__).resolve().parents[3] / "examples" / "coffee_shop.json").read_text("utf-8")
    )
    coffee = copy.deepcopy(coffee)
    coffee["format_version"] = "0.7"
    coffee["solver"] = {"mip_gap": 0.1}
    assert ("E100", "/solver") in codes(coffee)


@pytest.mark.parametrize("condition", ["maxTimeLimit", "iterationLimit", "interrupted"])
def test_a_limit_with_a_plan_is_feasible_only_for_an_integer_program(condition: str) -> None:
    from ithax.engines.optimize import solver

    class Stopped:
        termination_condition = getattr(TerminationCondition, condition)
        incumbent_objective = 12.0
        objective_bound = 15.0

    assert solver._status(Stopped(), integer=True) == "feasible"
    assert solver._status(Stopped(), integer=False) is None
    assert solver._gap(Stopped(), continuous=False) == pytest.approx(0.25)


def test_a_gap_is_none_without_a_finite_bound_or_with_a_zero_plan() -> None:
    from ithax.engines.optimize import solver

    class Results:
        def __init__(self, incumbent: float | None, bound: float | None) -> None:
            self.incumbent_objective = incumbent
            self.objective_bound = bound

    assert solver._gap(Results(3.0, None), continuous=False) is None
    assert solver._gap(Results(3.0, float("inf")), continuous=False) is None
    assert solver._gap(Results(0.0, 1.0), continuous=False) is None
    assert solver._gap(Results(0.0, 0.0), continuous=False) == 0


def test_the_gap_is_compared_exactly_at_the_threshold() -> None:
    # Review of PR #375: these two floats give a float gap of exactly 1e-4, while the exact
    # ratio is above it, so the answer is feasible, not optimal.
    from fractions import Fraction

    from ithax.engines.optimize import solver

    class Results:
        incumbent_objective = 8325635763.4449
        objective_bound = 8324803199.868555

    exact = solver.exact_gap(Results(), continuous=False)
    assert exact is not None
    assert abs(8325635763.4449 - 8324803199.868555) / 8325635763.4449 == 1e-4
    assert exact > Fraction(solver.PROVEN_GAP)
    assert exact == abs(Fraction(8325635763.4449) - Fraction(8324803199.868555)) / Fraction(
        8325635763.4449
    )


def test_a_program_with_no_variables_has_a_gap_of_0() -> None:
    # Review of PR #375: the no-variable path is optimal with gap 0, as any linear program.
    from ithax.engines.optimize.solver import solve
    from ithax.model.model import LinearObjective, LinearProgram

    found = solve(LinearProgram((), LinearObjective("minimize", {}), ()))
    assert (found.status, found.gap) == ("optimal", 0.0)


def test_a_gap_beyond_the_largest_float_is_reported_as_none() -> None:
    # Review of PR #375: an incumbent of 1e-300 with a bound of 1e10 has an exact gap of
    # about 1e310, beyond a float; the status still compares it exactly.
    from fractions import Fraction

    from ithax.engines.optimize import solver
    from ithax.model import exact as exact_module

    class Results:
        incumbent_objective = 1e-300
        objective_bound = 1e10

    exact = solver.exact_gap(Results(), continuous=False)
    assert exact is not None and exact > Fraction(solver.PROVEN_GAP)
    assert solver._gap(Results(), continuous=False) is None
    assert exact_module.reported(None) is None
    assert exact_module.reported(Fraction(1, 4)) == 0.25


def test_a_plan_with_a_gap_beyond_a_float_keeps_its_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fractions import Fraction

    from ithax.engines.optimize import solver

    monkeypatch.setattr(solver, "exact_gap", lambda results, continuous: Fraction(10**400))
    solution = solved(knapsack(), tmp_path)
    assert solution["status"] == "feasible"
    assert solution["gap"] is None
    assert solution["objective"] == best_by_dynamic_programming()


@pytest.mark.parametrize("incumbent", [float("inf"), float("-inf"), float("nan")])
def test_a_gap_is_none_for_an_incumbent_that_is_not_finite(incumbent: float) -> None:
    """#395: the bound was checked for finiteness but the incumbent was not, so
    ``Fraction(inf)`` raised. HiGHS through Pyomo is not known to report such an incumbent
    with a finite bound; the guard is a defence, as the bound's is."""
    from ithax.engines.optimize import solver

    class Results:
        incumbent_objective = incumbent
        objective_bound = 10.0

    assert solver.exact_gap(Results(), continuous=False) is None
    assert solver._gap(Results(), continuous=False) is None
