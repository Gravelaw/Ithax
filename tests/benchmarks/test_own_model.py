"""Each engine's answer against its own model (#846; spec 2 "Benchmarks").

A benchmark compares an answer with one known from elsewhere. These need none: a plan meets
the limits it was given, a stepped answer stays when the step is halved, and the items of a
simulation are where they were counted. ``CHECKS`` names the check of every installed engine,
so an engine added later fails here until it has one.
"""

import copy
import math
import statistics
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from benchmarks import test_benchmarks as harness
from benchmarks import test_spec_5 as spec_5
from ithax.engines.registry import installed_adapters, select_adapter
from ithax.model.loading import load_document
from ithax.model.model import LinearProgram
from ithax.runs.manager import run_experiment

#: The check of each engine's answer in this file.
CHECKS = {
    "highs": "test_a_plan_meets_the_limits_of_its_model",
    "scip": "test_a_plan_meets_the_limits_of_its_model",
    "pysd": "test_a_system_dynamics_answer_stays_at_half_its_step",
    "mesa": "test_an_agent_answer_stays_at_half_its_step",
    "pyvrp": "test_a_routing_plan_drives_as_the_model_says",
    "simpy": "test_the_waits_and_the_queue_of_a_simulation_agree",
}
PLANS = [case for case in harness.CASES if harness.is_optimization(harness.read_case(case)[0])]
STEPPED = [
    case for case in spec_5.CASES if spec_5.read_case(case)[0]["domain"] == "system_dynamics"
]


def test_every_engine_has_a_check() -> None:
    assert set(CHECKS) == set(installed_adapters())
    assert all(name in globals() for name in CHECKS.values())


def test_the_plans_are_from_both_engines() -> None:
    models = [harness.load(harness.read_case(case)[0]) for case in PLANS]
    names = {select_adapter(model.domain, model.run.engine).adapter.name for model in models}  # type: ignore[union-attr]
    assert names == {"highs", "scip"}


def broken(program: LinearProgram, x: Mapping[str, float]) -> list[str]:
    """The bounds and limits a plan misses by more than 1e-6 of the larger of 1 and the limit.
    Its own arithmetic: the engines' ``plan_check`` is what this stands beside."""
    missed = []
    for variable in program.variables:
        value = x[variable.id]
        lower = -math.inf if variable.lower is None else variable.lower
        upper = math.inf if variable.upper is None else variable.upper
        if not lower - 1e-6 * max(1, abs(lower)) <= value <= upper + 1e-6 * max(1, abs(upper)):
            missed.append(variable.id)
        if variable.type != "continuous" and value != round(value):
            missed.append(variable.id)
    for row in program.constraints:
        if row.expression is not None:
            continue  # ``NONLINEAR``
        over = math.fsum(factor * x[name] for name, factor in row.linear.items()) - row.rhs
        room = 1e-6 * max(1, abs(row.rhs))
        if (over > room and row.op != ">=") or (over < -room and row.op != "<="):
            missed.append(row.id)
    return missed


#: The nonlinear limits of the cases that have any, by their formulas: each is 0 or more.
NONLINEAR: dict[str, Callable[[Mapping[str, float]], list[float]]] = {
    "hs71": lambda x: [
        x["x1"] * x["x2"] * x["x3"] * x["x4"] - 25,
        1e-4 - abs(sum(x[f"x{number}"] ** 2 for number in (1, 2, 3, 4)) - 40),
    ],
    "server_count": lambda x: [x["w"] * (x["s"] - 4) - 4],
}


def test_every_nonlinear_limit_has_its_formula() -> None:
    found = {
        case: len([row for row in program.constraints if row.expression is not None])
        for case in PLANS
        if (program := harness.load(harness.read_case(case)[0]).program) is not None
    }
    assert {case: count for case, count in found.items() if count} == {"hs71": 2, "server_count": 1}
    assert set(NONLINEAR) == {"hs71", "server_count"}


@pytest.mark.benchmark
@pytest.mark.parametrize("case", PLANS)
def test_a_plan_meets_the_limits_of_its_model(case: str, tmp_path: Path) -> None:
    """The plan reported, and each point of a trade-off, against the model as loaded. The
    link of ``linked_decision`` is what HiGHS broke before #787."""
    model = harness.load(harness.read_case(case)[0])
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None and model.program is not None
    adapter.translate(model, None, tmp_path)
    adapter.run(tmp_path, lambda _progress: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None and solution["status"] == "optimal"
    front = solution.get("trade_off", {}).get("front", [])
    assert len(front) == (5 if case == "trade_off" else 0)
    for plan in (solution, *front):
        assert broken(model.program, plan["variables"]) == []
        for room in NONLINEAR.get(case, lambda _x: [])(plan["variables"]):
            assert room >= -1e-4


def test_a_broken_limit_is_seen() -> None:
    program = harness.load(harness.read_case("linked_decision")[0]).program
    assert program is not None
    assert broken(program, {"open": 0.0, "ship": 29.0, "buy": 0.0}) == ["link"]
    assert broken(program, {"open": 0.5, "ship": -1.0, "buy": 3.0}) == ["open", "ship", "need"]


@pytest.mark.benchmark
@pytest.mark.parametrize("case", STEPPED)
def test_a_system_dynamics_answer_stays_at_half_its_step(case: str, tmp_path: Path) -> None:
    """The engine makes the comparison itself in every run (W212); that it speaks up when the
    step is long is ``test_a_wrong_answer_at_a_new_project_s_step_is_flagged``."""
    model = load_document(spec_5.read_case(case)[0]).model
    assert model is not None
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None
    outcome = run_experiment(adapter, model, "base", tmp_path)
    assert outcome.summary is not None and outcome.summary["warnings"] == []


@pytest.mark.benchmark
def test_an_agent_answer_stays_at_half_its_step(tmp_path: Path) -> None:
    """An agent run is not repeated at half its step, so its benchmark is: the peak moves by
    less than the tolerance the benchmark states. Its time, which spreads by about 6% from
    replication to replication, shows a step or rates that the engine does not take as given."""
    document, [row] = spec_5.read_case("sir_agents_fast")
    document["experiments"][0]["replications"] = 12
    half = copy.deepcopy(document)
    assert document["experiments"][0]["time_step"] == "0.05 d"
    half["experiments"][0]["time_step"] = "0.025 d"
    whole, halved = (
        spec_5.run_case(each, tmp_path / name)
        for name, each in (("whole", document), ("half", half))
    )

    def mean(rows: list[dict[str, Any]], metric: str) -> float:
        return statistics.fmean(found["value"] for found in rows if found["metric"] == metric)

    assert mean(whole, row["metric"]) == pytest.approx(
        mean(halved, row["metric"]), rel=row["tolerance"]
    )
    time = "people.infected.time_of_max"
    assert mean(whole, time) == pytest.approx(mean(halved, time), rel=0.1)


@pytest.mark.benchmark
def test_the_waits_and_the_queue_of_a_simulation_agree(tmp_path: Path) -> None:
    """Little's law item by item: when every item has left, the queue's mean length times the
    run is the sum of the waits, and the items in the model that of their times in it. The
    engine counts the two sides apart, one by levels over time and one by items."""
    document, _ = harness.read_case("shared_capacity")
    values = harness.run_case(document, tmp_path)
    length, items = 140 * 60, 4
    lines = [name.removesuffix(".wait.mean") for name in values if name.endswith(".wait.mean")]
    lines = [name for name in lines if not name.endswith("_pack")]
    assert len(lines) == 6
    for line in lines:
        assert values[f"{line}_in.created"] == values[f"{line}_out.count"] == [items, items]
        waited = [wait * items for wait in values[f"{line}.wait.mean"]]
        assert [mean * length for mean in values[f"{line}.queue_length.mean"]] == pytest.approx(
            waited
        ), line
    in_model = sum(values[f"{line}_out.cycle_time.mean"][0] * items for line in lines)
    assert values["model.wip.mean"][0] * length == pytest.approx(in_model)


def test_a_routing_plan_drives_as_the_model_says(tmp_path: Path) -> None:
    """Each round driven again from the model's own numbers: every stop once, in its window,
    within the van's room, and at the cost told."""
    stops = {
        f"s{n}": {"x": 7 * n % 11 - 5, "y": 5 * n % 9 - 4, "demand": 1 + n % 3, "open": n % 4}
        for n in range(12)
    }
    components: list[dict[str, Any]] = [{"id": "yard", "type": "depot", "params": {"x": 0, "y": 0}}]
    for name, stop in stops.items():
        window = {"earliest": f"{stop['open']} h", "latest": f"{stop['open'] + 1} h"}
        places = {key: stop[key] for key in ("x", "y", "demand")}
        params = {**places, **window, "service": "6 min"}
        components.append({"id": name, "type": "stop", "params": params})
    van = {"start": "yard", "count": 6, "capacity": 9, "speed": "30 1/h", "fixed_cost": 4}
    components.append({"id": "van", "type": "vehicle", "params": van})
    head = {"format_version": "0.23", "meta": {"name": "Round"}, "domain": "routing"}
    model = load_document({**head, "components": components}).model
    adapter = installed_adapters()["pyvrp"]
    assert model is not None
    outcome = run_experiment(adapter, model, None, tmp_path)
    assert outcome.summary is not None and outcome.summary["status"] == "feasible"
    visited, total = [], 0.0
    for route in outcome.summary["routes"]:
        here, clock, driven = (0, 0), route["leaves_s"], 0.0
        for visit in route["visits"]:
            stop = stops[visit["stop"]]
            way = math.dist(here, (stop["x"], stop["y"]))
            clock = max(clock + way * 120, stop["open"] * 3600)
            assert clock == pytest.approx(visit["starts_s"], abs=1e-3)
            assert clock <= (stop["open"] + 1) * 3600 + 1e-3
            here, clock, driven = (stop["x"], stop["y"]), clock + 360, driven + way
            visited.append(visit["stop"])
        driven += math.dist(here, (0, 0))
        assert sum(stops[visit["stop"]]["demand"] for visit in route["visits"]) <= 9
        total += 4 + driven
    assert sorted(visited) == sorted(stops)
    assert total == pytest.approx(outcome.summary["objective"], rel=1e-9)
