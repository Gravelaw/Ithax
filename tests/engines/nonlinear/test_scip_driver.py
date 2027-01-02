"""The SCIP driver (#348) on the M17 trial's cases with known optima
(``docs/research/spec-2-nonlinear-engine-trial.md``), its limits, and its file interface."""

from __future__ import annotations

import itertools
import json
import math
import random
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from pyscipopt import Model

from ithax_scip_driver.__main__ import Reader, main, reported, solve


def var(name: str) -> dict[str, str]:
    return {"variable": name}


def variable(
    name: str, lower: float | None, upper: float | None, kind: str = "continuous"
) -> dict[str, Any]:
    return {"name": name, "type": kind, "lower": lower, "upper": upper}


def program(
    variables: list[dict[str, Any]],
    goal: Any,
    constraints: list[dict[str, Any]],
    sense: str = "minimize",
    **limits: float,
) -> dict[str, Any]:
    return {
        "variables": variables,
        "objective": {"sense": sense, "expression": goal},
        "constraints": constraints,
        "limits": limits,
    }


def hs71() -> dict[str, Any]:
    """Hock and Schittkowski (1981), problem 71: 17.0140173."""
    xs = [var(f"x{i}") for i in range(1, 5)]
    return program(
        [variable(f"x{i}", 1, 5) for i in range(1, 5)],
        {"sum": [{"product": [xs[0], xs[3], {"sum": xs[:3]}]}, xs[2]]},
        [
            {"name": "product", "expression": {"product": xs}, "op": ">=", "rhs": 25},
            {
                "name": "squares",
                "expression": {"sum": [{"power": [x, 2]} for x in xs]},
                "op": "==",
                "rhs": 40,
            },
        ],
    )


def camel() -> dict[str, Any]:
    """The six-hump camel (Dixon and Szegő 1978): -1.0316285, two global minima."""
    x, y = var("x"), var("y")
    x2 = {"power": [x, 2]}
    goal = {
        "sum": [
            {
                "product": [
                    {"sum": [4, {"product": [-2.1, x2]}, {"divide": [{"power": [x, 4]}, 3]}]},
                    x2,
                ]
            },
            {"product": [x, y]},
            {"product": [{"sum": [-4, {"product": [4, {"power": [y, 2]}]}]}, {"power": [y, 2]}]},
        ]
    }
    return program([variable("x", -3, 3), variable("y", -2, 2)], goal, [])


def test_hs71_reaches_its_known_optimum() -> None:
    found = solve(hs71())
    assert found["status"] == "optimal" and found["gap"] == 0
    assert found["objective"] == pytest.approx(17.0140173, abs=1e-5)
    assert found["activities"]["squares"] == pytest.approx(40, abs=1e-5)
    assert found["activities"]["product"] >= 25 - 1e-5


def test_the_camel_reaches_its_global_minimum() -> None:
    found = solve(camel())
    assert found["status"] == "optimal"
    assert found["objective"] == pytest.approx(-1.0316285, abs=1e-5)
    assert abs(found["values"]["x"]) == pytest.approx(0.0898, abs=1e-3)


def test_a_server_count_minlp_reaches_its_enumerated_optimum() -> None:
    # 5s + 40w with w(s - 4) >= 4, s whole in 5..30: 76.6667 at s = 10 (enumerated).
    s, w = var("s"), var("w")
    found = solve(
        program(
            [variable("s", 5, 30, "integer"), variable("w", 0, None)],
            {"sum": [{"product": [5, s]}, {"product": [40, w]}]},
            [
                {
                    "name": "wait",
                    "expression": {"product": [w, {"sum": [s, -4]}]},
                    "op": ">=",
                    "rhs": 4,
                }
            ],
        )
    )
    assert found["status"] == "optimal"
    assert found["objective"] == pytest.approx(76.6666667, abs=1e-5)
    assert found["values"]["s"] == pytest.approx(10)


def test_a_facility_minlp_reaches_its_enumerated_optimum() -> None:
    # At most two of three sites, cost (x - t)^2 + f per open site: 5.45 at y = (0, 1, 1).
    targets, fixed = (1.5, 2.5, 3.0), (0.8, 1.2, 2.0)
    names = range(3)
    variables = [variable(f"x{i}", 0, 3) for i in names]
    variables += [variable(f"y{i}", 0, 1, "binary") for i in names]
    terms = [
        {
            "sum": [
                {"power": [{"sum": [var(f"x{i}"), -targets[i]]}, 2]},
                {"product": [fixed[i], var(f"y{i}")]},
            ]
        }
        for i in names
    ]
    limits = [
        {
            "name": f"open{i}",
            "expression": {"sum": [var(f"x{i}"), {"product": [-3, var(f"y{i}")]}]},
            "op": "<=",
            "rhs": 0,
        }
        for i in names
    ]
    limits.append(
        {
            "name": "sites",
            "expression": {"sum": [var(f"y{i}") for i in names]},
            "op": "<=",
            "rhs": 2,
        }
    )
    found = solve(program(variables, {"sum": terms}, limits))
    assert found["status"] == "optimal"
    assert found["objective"] == pytest.approx(5.45, abs=1e-5)
    assert [round(found["values"][f"y{i}"]) for i in names] == [0, 1, 1]


def test_a_maximization_is_solved_as_one() -> None:
    # max -(x - 2)^2 + 3 over [0, 5]: 3 at x = 2.
    goal = {"sum": [{"product": [-1, {"power": [{"sum": [var("x"), -2]}, 2]}]}, 3]}
    found = solve(program([variable("x", 0, 5)], goal, [], sense="maximize"))
    assert found["objective"] == pytest.approx(3, abs=1e-6)
    assert found["values"]["x"] == pytest.approx(2, abs=1e-3)


def test_the_functions_build_the_expressions_scip_takes() -> None:
    # min exp(x) + |y| - log(z) + sqrt(w) + sin(v) + cos(v) on boxes: each part at its bound.
    goal = {
        "sum": [
            {"exp": var("x")},
            {"abs": var("y")},
            {"product": [-1, {"log": var("z")}]},
            {"sqrt": var("w")},
        ]
    }
    variables = [
        variable("x", 0, 1),
        variable("y", -1, 1),
        variable("z", 1, 2),
        variable("w", 0, 4),
    ]
    found = solve(program(variables, goal, []))
    assert found["status"] == "optimal"
    assert found["objective"] == pytest.approx(1 - 0.6931472, abs=1e-5)


def test_an_infeasible_program_has_no_solution() -> None:
    limit = {"name": "far", "expression": {"power": [var("x"), 2]}, "op": ">=", "rhs": 10}
    found = solve(program([variable("x", 0, 1)], var("x"), [limit]))
    assert found["status"] == "infeasible"
    assert (found["solutions"], found["objective"], found["values"]) == (0, None, {})


def test_a_gap_limit_stops_with_a_solution_and_its_gap() -> None:
    found = solve({**hs71(), "limits": {"mip_gap": 0.5}})
    assert found["solutions"] >= 1
    assert found["status"] in ("gaplimit", "optimal")
    assert found["gap"] is not None and found["gap"] <= 0.5


@pytest.mark.parametrize(
    "node",
    [
        True,
        "x",
        {"variable": "x", "sum": []},
        {"tan": 1},
        {"power": [1, {"variable": "x"}]},
        {"sum": []},
    ],
)
def test_a_node_of_no_known_form_is_refused(node: Any) -> None:
    with pytest.raises(ValueError, match="expression"):
        Reader(Model(), {}).expression(node)


def test_the_module_reads_and_writes_files(tmp_path: Path) -> None:
    source, target = tmp_path / "in.json", tmp_path / "out.json"
    source.write_text(json.dumps(camel()), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "ithax_scip_driver", str(source), str(target)],
        check=False,
        capture_output=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    written = json.loads(target.read_text(encoding="utf-8"))
    assert written["status"] == "optimal" and written["scip_version"].startswith("10.")


def test_wrong_arguments_and_a_constant_that_is_not_a_number(tmp_path: Path) -> None:
    assert main([]) == 2
    source = tmp_path / "in.json"
    source.write_text('{"variables": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="NaN"):
        main([str(source), str(tmp_path / "out.json")])


@pytest.mark.parametrize(
    ("node", "op", "rhs"),
    [(0, "<=", 1), ({"product": [2, 3]}, "==", 6), ({"sum": [1, {"exp": 0}]}, ">=", 2)],
)
def test_a_constant_constraint_that_holds_is_kept_beside_the_solve(
    node: Any, op: str, rhs: float
) -> None:
    # Review of PR #369: a constant compared with a number is a bool, which addCons refuses.
    found = solve(
        program(
            [variable("x", 0, 1)],
            var("x"),
            [{"name": "c", "expression": node, "op": op, "rhs": rhs}],
        )
    )
    assert found["status"] == "optimal"
    assert found["activities"]["c"] == pytest.approx(rhs if op != "<=" else 0)


def test_a_constant_constraint_that_fails_makes_the_program_infeasible() -> None:
    limit = {"name": "c", "expression": 2, "op": "<=", "rhs": 1}
    found = solve(program([variable("x", 0, 1)], var("x"), [limit]))
    assert found["status"] == "infeasible"
    assert (found["solutions"], found["objective"], found["values"]) == (0, None, {})
    assert found["scip_version"].startswith("10.")


def test_scips_infinity_is_written_as_null() -> None:
    # Review of PR #369: SCIPgetGap returns SCIP's infinity (1e20, a finite float) when the
    # bounds have opposite signs; it is no number to report.
    from pyscipopt import Model

    model = Model()
    assert reported(model, model.infinity()) is None
    assert reported(model, -model.infinity()) is None
    assert reported(model, float("inf")) is None
    assert reported(model, 0.25) == 0.25


def test_a_variable_at_scips_infinity_is_written_as_null() -> None:
    # Review of PR #369: every number the driver writes passes through `reported`; a lower
    # bound of 1e20 is SCIP's infinity, so x's value and the activity reading it are null.
    found = solve(
        program(
            [variable("x", 1e20, None), variable("y", 0, 1)],
            var("y"),
            [{"name": "c", "expression": var("x"), "op": ">=", "rhs": 0}],
        )
    )
    assert found["status"] == "optimal"
    assert found["values"] == {"x": None, "y": 0.0}
    assert found["activities"] == {"c": None}


def plus(*parts: Any) -> dict[str, Any]:
    return {"sum": list(parts)}


Z = var("z")


@pytest.mark.parametrize(
    ("goal", "best"),
    [
        ({"sqrt": plus({"product": [18, Z]}, 3)}, 3**0.5),  # at 0: below it there is no root
        ({"log": plus({"sqrt": plus(Z, 2)}, 8)}, math.log(8)),  # at -2
        ({"power": [plus(Z, 1.25), 0.5]}, 0.5),  # at -1
        (plus({"sqrt": {"abs": Z}}, {"sqrt": 4}), 2),
    ],
)
def test_a_root_is_read_only_where_it_has_a_value(goal: Any, best: float) -> None:
    """AOPT-8 (the adversarial council of 2026-12-26), over whole numbers from -3 to 4, checked
    against every one of them."""
    found = solve(program([variable("z", -3, 4, "integer")], goal, []))
    assert (found["status"], found["objective"]) == ("optimal", pytest.approx(best, abs=1e-6))
    assert found["activities"] == {}


def test_a_root_in_a_limit_keeps_to_its_range_too() -> None:
    limit = {"name": "c", "expression": {"sqrt": Z}, "op": "<=", "rhs": 1}
    found = solve(program([variable("z", -3, 4)], Z, [limit, {**limit, "name": "d"}]))
    assert found["objective"] == pytest.approx(0, abs=1e-5)
    assert set(found["activities"]) == {"c", "d"}


@pytest.mark.parametrize("root", [lambda base: {"sqrt": base}, lambda base: {"power": [base, 0.6]}])
def test_a_plan_at_the_end_of_a_root_is_found_and_best(root: Callable[[Any], Any]) -> None:
    """A concave goal is least at a corner of the plans, or where the root's part is 0 (#853):
    SCIP once called a corner best that was not. The corners are counted here."""
    chance = random.Random(853)
    for _ in range(40):
        top = round(chance.uniform(0.3, 2), 1)
        start, steep = round(chance.uniform(0.3, 3), 1), chance.choice([1, 2, 10])
        less = [round(chance.uniform(0.1, 3), 1) for _ in "xy"]
        worth = [round(chance.uniform(-1, 3), 1) for _ in "xy"]
        base = plus(start, *({"product": [-k, var(n)]} for k, n in zip(less, "xy", strict=True)))
        linear = ({"product": [-k, var(n)]} for k, n in zip(worth, "xy", strict=True))
        goal = plus({"product": [steep, root(base)]}, *linear)
        found = solve(program([variable(n, 0, top) for n in "xy"], goal, []))

        def left(point: Sequence[float], less: list[float] = less, start: float = start) -> float:
            return start - sum(k * at for k, at in zip(less, point, strict=True))

        corners = [(x, y) for x in (0, top) for y in (0, top)]
        corners += [((start - less[1] * y) / less[0], y) for y in (0, top)]
        corners += [(x, (start - less[0] * x) / less[1]) for x in (0, top)]
        power = 0.5 if "sqrt" in root(0) else 0.6
        best = min(
            steep * max(left(point), 0) ** power
            - sum(k * at for k, at in zip(worth, point, strict=True))
            for point in corners
            if left(point) > -1e-9 and all(0 <= at <= top for at in point)
        )
        assert found["status"] == "optimal"
        assert found["objective"] == pytest.approx(best, abs=2e-2 * max(1, abs(best)))


def test_a_ratio_of_whole_numbers_reaches_its_counted_optimum() -> None:
    """Each plan of three whole numbers from 0 to 3 is counted; none divides by 0."""
    chance = random.Random(853)
    names = "xyz"
    for _ in range(25):
        over, under, worth = ([chance.choice([-1, 0, 1, 2, 3]) for _ in range(4)] for _ in range(3))
        op, rhs = chance.choice([">=", "<="]), chance.choice([0.5, 1, 2, 3])

        def line(numbers: list[int]) -> dict[str, Any]:
            return plus(
                numbers[3],
                *({"product": [k, var(n)]} for k, n in zip(numbers, names, strict=False)),
            )

        def at(numbers: list[int], point: tuple[int, ...]) -> int:
            return numbers[3] + sum(k * x for k, x in zip(numbers, point, strict=False))

        counted = [
            at(worth, point)
            for point in itertools.product(range(4), repeat=3)
            if at(under, point) != 0
            and (at(over, point) / at(under, point) - rhs) * (1 if op == ">=" else -1) >= -1e-9
        ]
        ratio = {"name": "r", "expression": {"divide": [line(over), line(under)]}}
        whole = [variable(n, 0, 3, "integer") for n in names]
        found = solve(program(whole, line(worth), [{**ratio, "op": op, "rhs": rhs}]))
        assert found["status"] == ("optimal" if counted else "infeasible")
        assert found["objective"] == (pytest.approx(min(counted), abs=1e-5) if counted else None)


def test_a_limit_with_no_value_at_the_plan_has_no_activity() -> None:
    log = {"name": "c", "expression": {"log": var("x")}, "op": "<=", "rhs": 1}
    found = solve(program([variable("x", 0, 4)], var("x"), [log]))
    assert (found["status"], found["values"], found["activities"]) == (
        "optimal",
        {"x": 0},
        {"c": None},
    )


def test_a_function_of_a_plain_number_is_a_number() -> None:
    node = {"product": [{"exp": 0}, {"log": 1}, {"cos": 0}, {"sin": 0}, {"abs": -2}]}
    found = solve(program([variable("z", 0, 1)], plus(Z, node), []))
    assert found["objective"] == 0
