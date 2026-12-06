"""A Pareto search on simulations (#350; spec 2 "Simulation-based optimization";
``docs/research/m20-pareto-search.md``).

The search runs through ``run_experiment`` with ``SearchAdapter``, whose ``pareto`` recipe
gives wait 10 / tills + (staff - 2)² and utilization 1 / tills, so with "minimize wait" and
"maximize utilization" every tills is on the front at staff 2 and nowhere else.
"""

import json
import math
import threading
from fractions import Fraction
from pathlib import Path
from typing import Any

import pymoo
import pytest
from dummy_adapters import SearchAdapter

from ithax.findings.rules import find
from ithax.model.loading import load_document
from ithax.runs import pareto
from ithax.runs.manager import RunOutcome, run_experiment
from ithax.runs.search import optimizer_record, run_search, search_method

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

pytestmark = pytest.mark.filterwarnings("error")


def document(
    recipe: str = "pareto", *, high: int = 5, budget: int = 10, staff: int | None = None
) -> dict[str, Any]:
    """The coffee shop named ``recipe``, tills 1 to ``high`` (and staff 1 to ``staff``),
    searched on wait and utilization with ``budget`` candidates."""
    found: dict[str, Any] = json.loads((EXAMPLES / "coffee_shop.json").read_text("utf-8"))
    found["format_version"] = "0.10"
    found["meta"]["name"] = recipe
    found["parameters"]["tills"].update({"value": 1, "max": high})
    if staff is not None:
        found["parameters"]["staff"] = {"value": 1, "type": "integer", "min": 1, "max": staff}
    found["objectives"] = [
        {"id": "wait", "metric": "till.wait.mean", "sense": "minimize"},
        {"id": "busy", "metric": "till.utilization", "sense": "maximize"},
    ]
    found["experiments"][0]["search"] = {"objectives": ["wait", "busy"], "budget": budget}
    return found


def run(found: dict[str, Any], workdir: Path) -> dict[str, Any]:
    result = load_document(found)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    outcome: RunOutcome = run_experiment(SearchAdapter(), result.model, "base", workdir)
    assert outcome.state == "done" and outcome.summary is not None
    search: dict[str, Any] = outcome.summary["search"]
    return search


def front_sets(search: dict[str, Any]) -> list[dict[str, int]]:
    return [point["set"] for point in search["front"]]


def test_every_tills_is_on_the_front_ordered_by_wait_worst_first(tmp_path: Path) -> None:
    search = run(document(), tmp_path)
    assert search["method"] == "exhaustive" and search["status"] == "feasible"
    assert front_sets(search) == [{"tills": t} for t in range(1, 6)]
    assert search["best"]["set"] == {"tills": 5}
    assert search["objective"]["metric"] == "till.wait.mean"
    assert search["separated"] is False and "selection" not in search
    assert search["objectives"] == [
        {"id": "wait", "metric": "till.wait.mean", "sense": "minimize"},
        {"id": "busy", "metric": "till.utilization", "sense": "maximize"},
    ]
    assert search["front_truncated"] is False
    assert search["front_basis"] == pareto.front_basis(30)
    assert "30 replications" in search["front_basis"]
    point = search["front"][0]
    assert set(point["metrics"]) == {"till.wait.mean", "till.utilization"}
    assert point["metrics"]["till.wait.mean"]["mean"] == pytest.approx(10)
    assert point["metrics"]["till.wait.mean"]["half_width"] == 0
    assert all(c["confirmed"] for c in search["candidates"])


def test_a_dominated_setting_is_neither_confirmed_nor_on_the_front(tmp_path: Path) -> None:
    search = run(document(staff=3, budget=20), tmp_path)
    assert front_sets(search) == [{"tills": t, "staff": 2} for t in range(1, 6)]
    confirmed = [c["set"] for c in search["candidates"] if c["confirmed"]]
    assert confirmed == [{"tills": 1, "staff": 1}, *front_sets(search)]


def test_dominance_is_decided_on_the_confirmed_means(tmp_path: Path) -> None:
    """``pareto late``: tills 3 is on the search stage's front and dominated by tills 4
    once confirmed (wait 100 at utilization 0 from replication 10)."""
    search = run(document("pareto late"), tmp_path)
    third = next(c for c in search["candidates"] if c["set"] == {"tills": 3})
    assert third["confirmed"]
    assert front_sets(search) == [{"tills": t} for t in (1, 2, 4, 5)]


def test_a_front_beyond_the_cap_keeps_its_ends(tmp_path: Path) -> None:
    search = run(document(high=30, budget=30), tmp_path)
    confirmed = [c["set"]["tills"] for c in search["candidates"] if c["confirmed"]]
    assert search["front_truncated"] is True
    assert len(confirmed) == pareto.CONFIRM_LIMIT
    assert {1, 30} <= set(confirmed)
    assert front_sets(search) == [{"tills": t} for t in sorted(confirmed)]


def test_no_feasible_setting_gives_an_empty_front(tmp_path: Path) -> None:
    found = document()
    found["constraints"] = [{"id": "x", "metric": "till.utilization", "op": ">=", "value": 2}]
    search = run(found, tmp_path)
    assert search["status"] == "infeasible" and search["front"] == []
    assert search["best"]["set"] == {"tills": 1}


def test_nsga_ii_searches_a_space_beyond_the_budget_and_repeats(tmp_path: Path) -> None:
    found = document(high=10, staff=10, budget=40)
    first = run(found, tmp_path / "a")
    again = run(found, tmp_path / "b")
    assert first["method"] == "pymoo" and first["tried"] == 40
    assert first["front"] and first == again
    points = {
        index: [p["metrics"]["till.wait.mean"]["mean"], -p["metrics"]["till.utilization"]["mean"]]
        for index, p in enumerate(first["front"])
    }
    assert pareto.non_dominated(points) == sorted(points)


def test_a_sampled_pareto_search_is_pymoo_and_records_its_version() -> None:
    result = load_document(document(high=10, staff=10, budget=40))
    assert result.model is not None
    search = result.model.experiments[0].search
    assert search is not None
    assert search_method(result.model, search) == "pymoo"
    assert optimizer_record("pymoo") == {"name": "pymoo", "version": pymoo.__version__}


@pytest.mark.parametrize(("budget", "size"), [(1, 2), (10, 2), (40, 8), (250, 50), (999, 50)])
def test_the_population_gives_at_least_five_generations(budget: int, size: int) -> None:
    assert pareto.population_size(budget) == size


def test_dominance_is_exact_and_crowding_keeps_the_ends() -> None:
    assert pareto.dominates([1, 2], [1, 3]) and not pareto.dominates([1, 2], [1, 2])
    assert not pareto.dominates([0, 3], [1, 2])
    points = {0: [0.0, 4.0], 1: [1.0, 3.0], 2: [3.0, 1.0], 3: [4.0, 0.0], 4: [2.0, 2.0]}
    distance = pareto.crowding(points)
    assert distance[0] is None and distance[3] is None
    assert distance[1] == Fraction(1)
    assert pareto.crowding({0: [1.0, 1.0], 1: [1.0, 1.0]}) == {0: None, 1: None}
    assert pareto.crowding({0: [math.inf, 1.0], 1: [1.0, 2.0], 2: [2.0, 0.0]})[0] is None
    assert pareto.crowding({0: [math.inf, 1.0], 1: [math.nan, 2.0]}) == {0: None, 1: None}


def test_crowding_is_exact_beside_a_range_near_the_largest_float() -> None:
    """Review of PR #385: gaps near 1e-300 over a span near 1e308 underflow to 0 in floats,
    so the cap kept candidates by number; exactly, the widest gaps are kept."""
    xs = [0.0, *(k * (k + 1) / 2 * 1e-300 for k in range(1, 21)), 1e308]
    points = {key: [x, -x] for key, x in enumerate(xs)}
    kept, truncated = pareto.to_confirm(points)
    assert truncated and kept == [0, *range(3, 22)]


def test_finding_the_front_stops_when_asked() -> None:
    points = {key: [float(key), -float(key)] for key in range(30)}
    with pytest.raises(pareto.Stopped):
        pareto.to_confirm(points, lambda: True)
    with pytest.raises(pareto.Stopped):
        pareto.crowding(points, lambda: True)


def test_a_stop_while_the_front_is_found_ends_the_search(tmp_path: Path) -> None:
    result = load_document(document())
    assert result.model is not None
    adapter = SearchAdapter()

    def evaluate(model: Any, experiment: str, folder: Path, report: Any) -> Any:
        folder.mkdir(parents=True)
        adapter.translate(model, experiment, folder)
        adapter.run(folder, report, threading.Event(), 1)
        return adapter.collect(folder)

    assert run_search(result.model, "base", tmp_path, evaluate, stop=lambda: True) is None
    assert not (tmp_path / "confirm-000").exists()


def test_the_finding_names_the_front_and_how_it_was_decided(tmp_path: Path) -> None:
    found = document()
    result = load_document(found)
    assert result.model is not None
    outcome = run_experiment(SearchAdapter(), result.model, "base", tmp_path)
    assert outcome.summary is not None
    (finding,) = [f for f in find(outcome.summary, result.model) if f.rule == "optimization_result"]
    assert "The trade-off front holds 5 settings" in finding.text
    assert "tills = 1, tills = 2, tills = 3, tills = 4 and tills = 5" in finding.text
    assert "this one is its best in the average wait at till." in finding.text
    assert finding.text.endswith(pareto.front_basis(30))
    assert finding.evidence["front"] == [{"tills": t} for t in range(1, 6)]


def test_a_long_front_is_named_in_part(tmp_path: Path) -> None:
    found = document(high=12, budget=12)
    result = load_document(found)
    assert result.model is not None
    outcome = run_experiment(SearchAdapter(), result.model, "base", tmp_path)
    assert outcome.summary is not None
    (finding,) = [f for f in find(outcome.summary, result.model) if f.rule == "optimization_result"]
    assert "holds 12 settings" in finding.text and "and 3 others;" in finding.text


def test_a_cancel_during_the_front_confirmation_ends_the_search(tmp_path: Path) -> None:
    result = load_document(document())
    assert result.model is not None
    adapter = SearchAdapter()

    def evaluate(model: Any, experiment: str, folder: Path, report: Any) -> Any:
        if folder.name == "confirm-002":
            return None  # cancelled
        folder.mkdir(parents=True)
        adapter.translate(model, experiment, folder)
        adapter.run(folder, report, threading.Event(), 1)
        return adapter.collect(folder)

    assert run_search(result.model, "base", tmp_path, evaluate) is None


def test_a_pareto_search_within_scenarios_gives_each_its_front(tmp_path: Path) -> None:
    """With #254 a search runs within each listed scenario; each keeps its own front."""
    found = document(high=3)
    found["parameters"]["staff"] = {"value": 2, "type": "integer"}
    found["experiments"][0]["search"]["variables"] = ["tills"]
    found["experiments"][0]["scenarios"] = [
        {"id": "two", "set": {"staff": 2}},
        {"id": "three", "set": {"staff": 3}},
    ]
    result = load_document(found)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    outcome = run_experiment(SearchAdapter(), result.model, "base", tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    searches = outcome.summary["searches"]
    for scenario in ("two", "three"):
        assert front_sets(searches[scenario]) == [{"tills": t} for t in (1, 2, 3)]
        assert searches[scenario]["front_basis"] == pareto.front_basis(30)
