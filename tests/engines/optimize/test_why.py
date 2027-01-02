"""Why a program has no plan (#826; ``ithax.engines.optimize.why``)."""

import random
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.optimize import why as module
from ithax.engines.optimize.adapter import HighsAdapter
from ithax.engines.optimize.solver import DEADLINE, solve
from ithax.engines.optimize.why import MOST_CUT, MOST_NAMED, SECONDS, why
from ithax.findings.rules import _exact
from ithax.model.loading import load_document
from ithax.model.model import LinearConstraint, LinearObjective, LinearProgram, Variable

LIMITS = [
    ("wood", {"chairs": 5, "tables": 20}, "<=", 400),
    ("labour", {"chairs": 10, "tables": 15}, "<=", 450),
    ("order", {"chairs": 1}, ">=", 50),
]


def program(
    variables: Sequence[tuple[str, str, float | None, float | None]],
    limits: Sequence[tuple[str, Mapping[str, float], str, float]] = (),
    goal: Mapping[str, float] | None = None,
    sense: str = "maximize",
) -> LinearProgram:
    return LinearProgram(
        tuple(Variable(*item) for item in variables),  # type: ignore[arg-type]
        LinearObjective(sense, goal or {}),  # type: ignore[arg-type]
        tuple(LinearConstraint(*item) for item in limits),  # type: ignore[arg-type]
    )


def workshop(kind: str) -> LinearProgram:
    made = [("chairs", kind, 0, None), ("tables", kind, 0, None)]
    return program(made, LIMITS, {"chairs": 45, "tables": 80})


def reasons(asked: LinearProgram, status: str = "infeasible") -> dict[str, Any]:
    """What ``why`` says of ``asked``, which a solve ends with ``status``."""
    assert solve(asked).status == status
    found = why(asked, status)
    assert found is not None
    return found


def test_a_linear_plan_names_the_limits_in_conflict_and_the_least_change() -> None:
    """50 chairs take 500 h of the 450 h of labour; the wood is not in the way."""
    assert reasons(workshop("continuous")) == {
        "conflict": {
            "constraints": ["labour", "order"],
            "bounds": [{"variable": "tables", "bound": "lower"}],
        },
        "changes": [{"constraint": "order", "from": 50, "to": 45.0}],
        "in_all": 1,
        "smallest": True,
        "no_whole_number": [],
    }


def test_a_whole_number_plan_claims_no_conflict_and_gets_the_least_change() -> None:
    found = reasons(workshop("integer"))
    assert found["conflict"] is None
    assert found["changes"] == [{"constraint": "order", "from": 50, "to": 45.0}]
    # Whole numbers alone rule this out: 2x + 2y is never 3.
    odd = program([("x", "binary", None, None), ("y", "binary", None, None)])
    odd = replace(odd, constraints=(LinearConstraint("odd", {"x": 2, "y": 2}, "==", 3),))
    found = reasons(odd)
    assert found["conflict"] is None and found["changes"][0]["to"] in (2, 4)


def test_bounds_have_their_part_in_a_conflict() -> None:
    small = [("x", "continuous", 0, 3), ("y", "continuous", 0, 3)]
    found = reasons(program(small, [("demand", {"x": 1, "y": 1}, ">=", 10)]))
    assert found["conflict"] == {
        "constraints": ["demand"],
        "bounds": [{"variable": name, "bound": "upper"} for name in "xy"],
    }
    assert found["changes"] == [{"constraint": "demand", "from": 10, "to": 6.0}]


def test_a_limit_on_nothing_is_a_conflict_of_its_own() -> None:
    found = reasons(program([("x", "continuous", 0, 1)], [("none", {}, ">=", 5)]))
    assert found["conflict"] == {"constraints": ["none"], "bounds": []}
    assert found["changes"] == [{"constraint": "none", "from": 5, "to": 0.0}]


def test_a_decision_whose_bounds_hold_no_whole_number_is_named() -> None:
    held = [("x", "integer", 0.2, 0.8), ("y", "integer", 0, 5), ("z", "continuous", 0.2, 0.8)]
    found = reasons(program(held))
    assert found["no_whole_number"] == ["x"]
    assert found["changes"] is None and found["conflict"] is None


def typed(asked: LinearProgram, changes: Sequence[Mapping[str, Any]]) -> LinearProgram:
    """``asked`` with each new number as the finding shows it (``_exact``)."""
    to = {item["constraint"]: float(_exact(item["to"]).replace(",", "")) for item in changes}
    rows = tuple(replace(row, rhs=to.get(row.id, row.rhs)) for row in asked.constraints)
    return replace(asked, constraints=rows)


@pytest.mark.parametrize("scale", [1e-6, 1.0, 1e6])
def test_a_change_is_a_short_number_that_allows_a_plan(scale: float) -> None:
    """The plan needs a third: rounded, the new number still leaves room for it."""
    asked = program(
        [("x", "continuous", 0, None)],
        [("third", {"x": 3 * scale}, ">=", scale), ("cap", {"x": 1}, "<=", 0.25)],
    )
    changes = reasons(asked)["changes"]
    assert solve(typed(asked, changes)).status == "optimal"
    assert len(f"{changes[0]['to']:.15g}".replace(".", "").lstrip("0")) <= 6


def test_an_equality_gets_all_the_digits_that_it_needs() -> None:
    """Review of #826: 571.429 allows no plan, 571.428571428571 does."""
    asked = program(
        [("x", "continuous", 0, None), ("y", "continuous", 0, None)],
        [
            ("total", {"x": 1, "y": 1}, "==", 1000),
            ("share", {"x": 3, "y": -4}, "==", 0),
            ("need", {"x": 1}, "==", 700),
        ],
    )
    assert solve(typed(asked, reasons(asked)["changes"])).status == "optimal"


@pytest.mark.parametrize("needed", [1_000_003, 1_000_025, 1_000_000.5])
def test_a_small_change_of_a_large_limit_is_not_rounded_up(needed: float) -> None:
    """Review of #826: 1,000,010 was called the least change that allows 1,000,003."""
    asked = program(
        [("staff", "continuous", needed, None)], [("budget", {"staff": 1}, "<=", 1_000_000)]
    )
    assert reasons(asked)["changes"][0]["to"] == needed


def test_what_is_said_of_random_programs_holds() -> None:
    """A conflict has no plan, each of its limits is needed, and the changes allow a plan."""
    draw, seen = random.Random(826), 0
    for _ in range(80):
        names = [f"x{at}" for at in range(4)]
        kind = draw.choice(["continuous", "integer"])
        limits = [
            (
                f"c{at}",
                {name: draw.randint(-4, 9) for name in draw.sample(names, 2)},
                draw.choice(["<=", ">=", "=="]),
                draw.randint(-20, 40),
            )
            for at in range(6)
        ]
        asked = program([(name, kind, 0, draw.choice([None, 6])) for name in names], limits)
        if solve(asked).status != "infeasible":
            continue
        seen += 1
        found = why(asked, "infeasible")
        assert found is not None and found["smallest"]
        assert solve(typed(asked, found["changes"])).status == "optimal"
        if kind == "integer":
            assert found["conflict"] is None
            continue
        named = found["conflict"]["constraints"]
        rows = [row for row in asked.constraints if row.id in named]
        assert solve(replace(asked, constraints=tuple(rows))).status == "infeasible"
        by_id = {item.id: item for item in asked.variables}
        for row in rows:
            fewer = tuple(other for other in rows if other is not row)
            held = {(item["variable"], item["bound"]) for item in found["conflict"]["bounds"]}
            assert all(getattr(by_id[name], side) is not None for name, side in held)
            loose = tuple(
                replace(
                    item,
                    lower=item.lower if (item.id, "lower") in held else None,
                    upper=item.upper if (item.id, "upper") in held else None,
                )
                for item in asked.variables
            )
            left = replace(asked, variables=loose, constraints=fewer)
            assert solve(left).status == "optimal"
    assert seen >= 20


def test_a_set_too_large_to_read_is_not_named() -> None:
    """Every one of the demands has a part in it, and so have as many bounds."""
    count = MOST_CUT + 1
    names = [f"x{at}" for at in range(count)]
    demands = [(f"d{name}", {name: 1.0}, ">=", 1.0) for name in names]
    total = ("total", dict.fromkeys(names, 1.0), "<=", 5.0)
    asked = program([(name, "continuous", 0, 9) for name in names], [*demands, total])
    found = reasons(asked)
    assert found["conflict"] is None
    assert found["changes"] == [{"constraint": "total", "from": 5.0, "to": float(count)}]


def test_the_changes_named_are_counted() -> None:
    count = MOST_NAMED + 20
    made = [(f"x{at}", "continuous", 0, 1) for at in range(count)]
    limits = [(f"d{at}", {f"x{at}": 1.0}, ">=", 2.0) for at in range(count)]
    found = reasons(program(made, limits))
    assert (len(found["changes"]), found["in_all"]) == (MOST_NAMED, count)


# --- a goal without a limit ------------------------------------------------------------------


def test_the_decisions_that_run_away_are_named_and_no_others() -> None:
    """More x needs more y; z costs, and w is held by its bound."""
    asked = program(
        [("y", "continuous", 0, None), ("x", "integer", 0, None), ("z", "continuous", 0, None)],
        [("each", {"x": 1, "y": -1}, "<=", 10)],
        {"x": 1, "z": -1},
    )
    away = [{"variable": "x", "direction": "up"}, {"variable": "y", "direction": "up"}]
    assert reasons(asked, "unbounded") == {"runs_away": away, "in_all": 2}


def test_a_decision_can_run_away_downwards() -> None:
    asked = program([("x", "continuous", None, 3)], [], {"x": 1e-7}, "minimize")
    away = [{"variable": "x", "direction": "down"}]
    assert reasons(asked, "unbounded")["runs_away"] == away


# --- time, cancel and the run ----------------------------------------------------------------


def test_nothing_is_said_when_the_time_is_over_or_the_run_is_cancelled() -> None:
    asked = workshop("continuous")
    late = why(asked, "infeasible", options={DEADLINE: 0.0})
    stopped = why(asked, "infeasible", stop=lambda: True)
    assert late == stopped
    assert late is not None and late["conflict"] is None and late["changes"] is None
    unbounded = program([("x", "continuous", 0, None)], [], {"x": 1})
    none = why(unbounded, "unbounded", stop=lambda: True)
    assert none == {"runs_away": None, "in_all": 0}
    assert why(asked, "optimal") is None


def test_the_reasons_of_a_model_that_getiis_never_ended_on_keep_to_their_time() -> None:
    """Review of #826: 100 limits on 300 decisions, every number filled in, took 12.5 s."""
    draw = random.Random(1)
    names = [f"x{at}" for at in range(300)]
    rows = [{name: draw.uniform(-5, 9) for name in names} for _ in range(40)]
    total = {name: sum(row[name] for row in rows) for name in names}
    limits = [(f"c{at}", row, ">=", 1000.0 + at) for at, row in enumerate(rows)]
    made = [(name, "continuous", 0, None) for name in names]
    asked = program(made, [*limits, ("total", total, "<=", 20_000.0)])
    started = time.monotonic()
    found = why(asked, "infeasible", options={DEADLINE: started + 2.0})
    assert time.monotonic() - started < 6.0  # one more solve may be on its way
    assert found is not None and found["changes"] is not None


def test_a_solve_that_could_not_be_built_in_time_is_not_started(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "BUILD_S", SECONDS)
    found = why(workshop("continuous"), "infeasible")
    assert found is not None and found["changes"] is None


def test_a_conflict_that_a_solve_does_not_confirm_is_not_named(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "_is_conflict", lambda *given: False)
    assert reasons(workshop("continuous"))["conflict"] is None


def test_the_bounds_of_many_decisions_are_not_named() -> None:
    names = [f"x{at}" for at in range(MOST_NAMED + 1)]
    demand = ("demand", dict.fromkeys(names, 1.0), ">=", 10_000.0)
    found = reasons(program([(name, "continuous", 0, 5) for name in names], [demand]))
    assert found["conflict"] == {"constraints": ["demand"], "bounds": None}


def model(kind: str) -> dict[str, Any]:
    return {
        "format_version": "0.1",
        "meta": {"name": "Workshop"},
        "domain": "optimization",
        "variables": [{"id": name, "type": kind, "lower": 0} for name in ("chairs", "tables")],
        "objective": {"sense": "maximize", "linear": {"chairs": 45, "tables": 80}},
        "constraints": [
            {"id": name, "linear": linear, "op": op, "rhs": rhs} for name, linear, op, rhs in LIMITS
        ],
    }


def test_the_run_writes_its_reasons(tmp_path: Path) -> None:
    loaded = load_document(model("integer")).model
    assert loaded is not None
    adapter = HighsAdapter()
    adapter.translate(loaded, None, tmp_path)
    adapter.run(tmp_path, lambda progress: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None and solution["status"] == "infeasible"
    assert solution["why"]["changes"] == [{"constraint": "order", "from": 50, "to": 45.0}]


def test_a_stop_gives_no_reason() -> None:
    """A cancelled run is not kept waiting for why it has no plan."""
    found = why(workshop("continuous"), "infeasible", stop=lambda: True)
    assert found is not None and found["conflict"] is None and found["changes"] is None
    freed = program([("x", "continuous", 0, None)], goal={"x": 1})
    assert why(freed, "unbounded", stop=lambda: True) == {"runs_away": None, "in_all": 0}
    assert why(freed, "optimal") is None
