"""Each engine's answer against its own model (#846; spec 2 "Benchmarks").

A benchmark compares an answer with one known from elsewhere. These need none: a plan meets
the limits it was given, a stepped answer stays when the step is halved, and the items of a
simulation are where they were counted. ``CHECKS`` names the check of every installed engine,
so an engine added later fails here until it has one.
"""

import copy
import statistics
import threading
from pathlib import Path
from typing import Any

import pytest

from benchmarks import test_benchmarks as harness
from benchmarks import test_spec_5 as spec_5
from ithax.engines.optimize.plan_check import plan_holds
from ithax.engines.registry import installed_adapters, select_adapter
from ithax.model.loading import load_document
from ithax.runs.manager import run_experiment

#: The check of each engine's answer in this file.
CHECKS = {
    "highs": "test_a_plan_meets_the_limits_of_its_model",
    "scip": "test_a_plan_meets_the_limits_of_its_model",
    "pysd": "test_a_system_dynamics_answer_stays_at_half_its_step",
    "mesa": "test_an_agent_answer_stays_at_half_its_step",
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


@pytest.mark.benchmark
@pytest.mark.parametrize("case", PLANS)
def test_a_plan_meets_the_limits_of_its_model(case: str, tmp_path: Path) -> None:
    """Every bound and linear limit, read from the model at the values reported; the nonlinear
    ones of ``hs71`` and ``server_count`` by their formulas."""
    model = harness.load(harness.read_case(case)[0])
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None and model.program is not None
    adapter.translate(model, None, tmp_path)
    adapter.run(tmp_path, lambda _progress: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None and solution["status"] == "optimal"
    values: dict[str, Any] = solution["variables"]
    assert plan_holds(model.program, values)
    if case == "hs71":
        x = [values[f"x{number}"] for number in (1, 2, 3, 4)]
        assert x[0] * x[1] * x[2] * x[3] >= 25 * (1 - 1e-6)
        assert sum(each**2 for each in x) == pytest.approx(40, rel=1e-6)
    if case == "server_count":
        assert values["w"] * (values["s"] - 4) >= 4 * (1 - 1e-6)


@pytest.mark.benchmark
@pytest.mark.parametrize("case", STEPPED)
def test_a_system_dynamics_answer_stays_at_half_its_step(case: str, tmp_path: Path) -> None:
    """The engine makes the comparison itself in every run (W212)."""
    model = load_document(spec_5.read_case(case)[0]).model
    assert model is not None
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None
    outcome = run_experiment(adapter, model, "base", tmp_path)
    assert outcome.summary is not None and outcome.summary["warnings"] == []


@pytest.mark.benchmark
def test_an_agent_answer_stays_at_half_its_step(tmp_path: Path) -> None:
    """An agent run is not repeated at half its step, so its benchmark is: the peak moves by
    less than the tolerance the benchmark states."""
    document, [row] = spec_5.read_case("sir_agents_fast")
    document["experiments"][0]["replications"] = 12
    half = copy.deepcopy(document)
    half["experiments"][0]["time_step"] = "0.025 d"
    peaks = [
        statistics.fmean(
            found["value"]
            for found in spec_5.run_case(each, tmp_path / name)
            if found["metric"] == row["metric"]
        )
        for name, each in (("whole", document), ("half", half))
    ]
    assert document["experiments"][0]["time_step"] == "0.05 d"
    assert peaks[0] == pytest.approx(peaks[1], rel=row["tolerance"])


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
