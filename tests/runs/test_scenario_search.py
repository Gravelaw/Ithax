"""A search within each scenario (#254; M5-21): an experiment with a ``search`` that lists
scenarios runs the search once per scenario, from the scenario's values."""

import json
from pathlib import Path
from typing import Any

import pytest
from test_search import load, machine_count, run, searching

from ithax.engines.process.adapter import ProcessAdapter
from ithax.findings.rules import find
from ithax.runs.manager import run_experiment

pytestmark = pytest.mark.filterwarnings("error")


def staffed_scenarios(**scenario_sets: dict[str, Any]) -> dict[str, Any]:
    """The ``bowl`` search over `tills` (1 to 5, best 4), with a parameter `staff` the recipe
    adds (staff - 2)² for, and one scenario per keyword."""
    document = searching("bowl", variables=["tills"])
    document["parameters"]["staff"] = {"value": 2, "type": "integer"}
    document["experiments"][0]["scenarios"] = [
        {"id": name, "set": values} for name, values in scenario_sets.items()
    ]
    return document


def test_each_scenario_gets_its_own_search(tmp_path: Path) -> None:
    outcome = run(staffed_scenarios(calm={"staff": 2}, busy={"staff": 5}), tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    summary = outcome.summary
    assert "search" not in summary
    assert list(summary["searches"]) == ["calm", "busy"]
    for name in ("calm", "busy"):
        assert summary["searches"][name]["best"] == {"set": {"tills": 4}}
    # The scenario's values with its best over them, and its confirmed metrics.
    assert summary["scenarios"]["calm"]["set"] == {"staff": 2, "tills": 4}
    assert summary["scenarios"]["busy"]["set"] == {"staff": 5, "tills": 4}
    calm = summary["scenarios"]["calm"]["metrics"]["till.wait.mean"]
    busy = summary["scenarios"]["busy"]["metrics"]["till.wait.mean"]
    assert busy["mean"] - calm["mean"] == pytest.approx(9.0)
    assert calm["n"] == busy["n"] == 30
    # The bests are compared on paired replications, as any two scenarios are.
    [difference] = summary["differences"]
    assert (difference["scenario"], difference["against"]) == ("busy", "calm")
    assert difference["metrics"]["till.wait.mean"]["mean"] == pytest.approx(9.0)


def test_a_scenario_search_starts_from_the_scenarios_values(tmp_path: Path) -> None:
    outcome = run(staffed_scenarios(three={"tills": 3}, busy={"staff": 5}), tmp_path)
    assert outcome.summary is not None
    three = outcome.summary["searches"]["three"]["candidates"]
    busy = outcome.summary["searches"]["busy"]["candidates"]
    assert three[0]["set"] == {"tills": 3}
    assert busy[0]["set"] == {"tills": 1}


def test_runs_are_in_folders_named_by_scenario_and_tables_by_scenario(tmp_path: Path) -> None:
    outcome = run(staffed_scenarios(calm={"staff": 2}, busy={"staff": 5}), tmp_path)
    assert outcome.summary is not None
    evaluations = outcome.summary["searches"]["busy"]["candidates"][0]["evaluations"]
    assert evaluations[0]["folder"] == "engine/busy-search-000"
    assert (tmp_path / "busy-confirm-000").is_dir()
    assert (tmp_path / "calm-search-000").is_dir()
    assert outcome.results is not None
    table = outcome.results.tables["replications"]
    assert set(table.column("scenario").to_pylist()) == {"calm", "busy"}


def test_one_search_without_scenarios_keeps_its_layout(tmp_path: Path) -> None:
    outcome = run(searching("bowl"), tmp_path)
    assert outcome.summary is not None
    assert "searches" not in outcome.summary
    assert outcome.summary["search"]["best"] == {"set": {"tills": 4}}


def test_the_findings_give_each_scenarios_search_result(tmp_path: Path) -> None:
    document = staffed_scenarios(calm={"staff": 2}, busy={"staff": 5})
    outcome = run(document, tmp_path)
    assert outcome.summary is not None
    results = [
        item for item in find(outcome.summary, load(document)) if item.rule == "optimization_result"
    ]
    assert [item.scenario for item in results] == ["calm", "busy"]
    assert all(
        item.text.startswith("Best found: tills = 4, from the option's tills = ")
        for item in results
    )


@pytest.mark.benchmark
def test_the_machine_count_search_within_two_scenarios_finds_each_theory_best(
    tmp_path: Path,
) -> None:
    """A benchmark with a known answer (#254): spec 2's machine count (`tills` 1 to 5,
    minimize `till.wait.mean`, `till.utilization >= 0.35`, 30 replications of 200 h) in two
    scenarios of the arrival gap. Utilization is λ/(cμ) = 1.5 min / (gap x tills) and the
    wait falls as tills rise (Erlang C), so the best is the most tills that still keep 35 %
    busy: 2 with a 2 min gap (0.375), 4 with a 1 min gap (0.375)."""
    document = machine_count(10)
    document["parameters"]["gap"] = {"value": "2 min", "type": "quantity"}
    arrivals = document["components"][0]["params"]["interarrival"]
    arrivals["mean"] = {"$param": "gap"}
    document["experiments"][0]["scenarios"] = [
        {"id": "usual", "set": {"gap": "2 min"}},
        {"id": "rush", "set": {"gap": "1 min"}},
    ]
    model = load(document)
    outcome = run_experiment(ProcessAdapter(), model, "base", tmp_path, workers=4)
    assert outcome.state == "done" and outcome.summary is not None
    searches = outcome.summary["searches"]
    assert searches["usual"]["best"] == {"set": {"tills": 2}}
    assert searches["rush"]["best"] == {"set": {"tills": 4}}
    for name in ("usual", "rush"):
        metrics = outcome.summary["scenarios"][name]["metrics"]
        assert metrics["till.utilization"]["mean"] == pytest.approx(0.375, rel=0.02)


def test_a_scenario_value_with_a_search_bound_is_checked_together() -> None:
    """Review of #380: a uniform service from `low` (1 s, searched 1 to 4 s) to `high` (5 s,
    no bounds); scenario `tight` sets `high` to 2 s, so `low` at its max, 4 s, would put the
    minimum above the maximum. Validation checks the scenario's value with the search
    bound together and refuses the file (E160) instead of failing the run."""
    from ithax.model.loading import load_document

    document = json.loads(
        (
            Path(__file__).resolve().parents[2] / "templates" / "how_many_machines" / "model.json"
        ).read_text(encoding="utf-8")
    )
    document["parameters"]["low"] = {"value": "1 s", "type": "quantity", "min": "1 s", "max": "4 s"}
    document["parameters"]["high"] = {"value": "5 s", "type": "quantity"}
    till = next(item for item in document["components"] if item["id"] == "till")
    till["params"]["service"] = {
        "dist": "uniform",
        "min": {"$param": "low"},
        "max": {"$param": "high"},
    }
    experiment = document["experiments"][0]
    experiment["search"]["variables"] = ["low"]
    experiment["scenarios"] = [{"id": "tight", "set": {"high": "2 s"}}]
    issues = load_document(document).issues
    found = [issue for issue in issues if issue.code == "E160"]
    assert found, [issue.as_dict() for issue in issues]
    assert "scenario 'tight'" in found[0].message
    # Without the scenario the same search is fine.
    experiment["scenarios"] = []
    assert not [issue for issue in load_document(document).issues if issue.code == "E160"]


def test_a_sketch_search_within_each_scenario_is_a_preview_in_each(tmp_path: Path) -> None:
    """#253 with #254: a sketch runs each scenario's search at sketch replications, each
    search states the sketch reason, and the findings say once that it is a preview."""
    document = staffed_scenarios(calm={"staff": 2}, busy={"staff": 5})
    document["run"]["fidelity"] = "sketch"
    outcome = run(document, tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    summary = outcome.summary
    assert summary["replications"] == 5
    assert summary["replications_requested"] == 30
    for name in ("calm", "busy"):
        search = summary["searches"][name]
        assert search["selection"]["reason"] == "sketch_preview"
        assert summary["scenarios"][name]["metrics"]["till.wait.mean"]["n"] == 5
    rules = [item.rule for item in find(summary, load(document))]
    assert rules.count("sketch_preview") == 1
    assert rules[0] == "sketch_preview"
    assert rules.count("optimization_result") == 2
