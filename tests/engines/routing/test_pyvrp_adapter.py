"""The ``routing`` domain on PyVRP: from a model to ``summary.json``
(``docs/specs/domains/routing.md``; #627)."""

import itertools
import json
import math
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ithax.engines.adapter import Progress, RunIssue
from ithax.engines.registry import installed_adapters
from ithax.engines.routing import solver
from ithax.engines.routing.adapter import SOLUTION_FILE, PyvrpAdapter
from ithax.engines.routing.plan import PlanBroken
from ithax.engines.routing.translate import problem_of, read_input
from ithax.engines.time_limit import write_time_limit
from ithax.findings.rules import find
from ithax.model.loading import load_document
from ithax.model.model import Model
from routing_models import changed, day, part, routing


def loaded(document: dict[str, Any]) -> Model:
    result = load_document(document)
    assert result.model is not None and result.issues == ()
    return result.model


def solved(document: dict[str, Any], folder: Path) -> dict[str, Any]:
    adapter, model = PyvrpAdapter(), loaded(document)
    assert adapter.validate(model) == []
    said: list[Progress] = []
    adapter.translate(model, None, folder)
    adapter.run(folder, said.append, threading.Event(), 1)
    results = adapter.collect(folder)
    assert (results.tables, results.warnings) == ({}, [])
    assert said[-1].fraction == 1
    assert results.solution is not None
    return dict(results.solution)


def test_it_is_the_engine_of_the_routing_domain() -> None:
    found = installed_adapters()["pyvrp"].capabilities()
    assert (found.domains, found.licence) == (("routing",), "MIT")
    assert list(found.component_types) == ["depot", "stop", "vehicle"]


def test_a_day_is_one_round_worked_out_by_hand(tmp_path: Path) -> None:
    """5 km to the bakery, sqrt(97) on to the school and 10 back, or the other way round, at
    50 km/h: the van leaves so that it comes to the bakery when it opens."""
    found = solved(day(), tmp_path)
    way = 15 + 97**0.5
    hours = way / 50 + 5 / 60
    assert (found["status"], found["stops"], found["vehicles"]) == ("feasible", 2, 1)
    assert found["distance"] == pytest.approx(way)
    assert found["time_s"] == pytest.approx(hours * 3600, abs=1)
    assert found["objective"] == pytest.approx(way + 20 * hours, abs=0.01)
    [route] = found["routes"]
    assert (route["vehicle"], route["load"]) == ("van", 3)
    assert (route["start"], route["end"]) == ("yard", "yard")
    [bakery] = [visit for visit in route["visits"] if visit["stop"] == "bakery"]
    assert 3600 <= bakery["starts_s"] <= 7200
    assert bakery["leaves_s"] == bakery["starts_s"] + 300
    assert found["places"]["school"] == {"type": "stop", "x": -6, "y": 8}


def test_a_few_stops_get_the_best_plan_where_one_search_does_not(tmp_path: Path) -> None:
    """One search keeps to a plan of 49.41, however long it is (#1085). By every plan there is,
    the best is the cheaper van's round of all four stops, at half the distance and 4 more."""
    places = {"d0": (14, 12.11), "s1": (19, 2.84), "s2": (20, 2.76), "s0": (20, 1.05)}
    places |= {"s3": (-17, 5.66), "d1": (-16, -2.64)}

    def stop(name: str, demand: int) -> dict[str, Any]:
        return part(name, "stop", x=places[name][0], y=places[name][1], demand=demand)

    depots = [part(name, "depot", x=places[name][0], y=places[name][1]) for name in ("d1", "d0")]
    far = {"end": "d1", "max_distance": 93, "fixed_cost": 4, "distance_cost": 0.5}
    document = routing(
        *[stop("s2", 1), part("near", "vehicle", start="d0", capacity=3), stop("s3", 1)],
        *[depots[0], stop("s0", 0), part("far", "vehicle", start="d0", **far)],
        *[depots[1], stop("s1", 1)],
    )
    found = solved(document, tmp_path)
    best = sum(math.dist(*leg) for leg in itertools.pairwise(places.values())) / 2 + 4
    assert found["objective"] == pytest.approx(best)


def test_times_that_the_model_does_not_say_are_not_given(tmp_path: Path) -> None:
    """The van without a speed has no times of its own; the total is not known with it."""
    document = routing(
        part("yard", "depot", x=0, y=0),
        part("bakery", "stop", x=3, y=4, demand=1, service="5 min"),
        part("school", "stop", x=0, y=8, demand=1),
        part("slow", "vehicle", start="yard", capacity=1),
        part("van", "vehicle", start="yard", capacity=1, speed="10 1/h"),
    )
    found = solved(document, tmp_path)
    routes = {route["vehicle"]: route for route in found["routes"]}
    assert (found["distance"], found["time_s"]) == (26, None)
    slow, van = routes["slow"], routes["van"]
    times = {"leaves_s", "returns_s"}
    assert {slow[key] for key in times} == {None}
    assert {slow["visits"][0][key] for key in ("arrives_s", "starts_s", "leaves_s")} == {None}
    assert None not in {van[key] for key in times}


def test_the_input_holds_the_whole_problem(tmp_path: Path) -> None:
    model = loaded(
        changed(day(), "van", count={"$param": "vans"})
        | {"parameters": {"vans": {"type": "integer", "value": 2}}}
    )
    PyvrpAdapter().translate(model, None, tmp_path)
    given, read = problem_of(model), read_input(tmp_path)
    assert (read.depots, read.stops, read.vehicles) == (given.depots, given.stops, given.vehicles)
    assert (given.vehicles[0].count, given.vehicles[0].end) == (2, "yard")
    assert read.distances is None and read.times is None
    with pytest.raises(ValueError, match="has no experiments"):
        PyvrpAdapter().translate(model, "base", tmp_path)


def chain() -> dict[str, Any]:
    """yard to a to b, one way, and b back to the yard; no other way."""
    return routing(
        part("van", "vehicle", start="yard"),
        part("b", "stop", distance_to={"yard": 4}, time_to={"yard": "40 s"}),
        part("a", "stop", distance_to={"b": 0}, time_to={"b": "20 s"}),
        part("yard", "depot", distance_to={"a": 1, "b": 9}, time_to={"a": "10 s", "b": "5 s"}),
    )


def test_a_way_left_out_is_the_shortest_through_other_places(tmp_path: Path) -> None:
    model = loaded(chain())
    problem = problem_of(model)
    assert problem.distances is not None and problem.times is not None
    # yard, b, a: the ways given stay, even one longer than another way round.
    assert problem.distances.tolist() == [[0, 9, 1], [4, 0, 5], [4, 0, 0]]
    assert problem.times.tolist() == [[0, 5, 10], [40, 0, 50], [60, 20, 0]]
    PyvrpAdapter().translate(model, None, tmp_path)
    read = read_input(tmp_path)
    assert np.array_equal(read.ways, problem.distances)
    found = solved(chain(), tmp_path / "run")
    assert found["distance"] == 5 and found["places"] == {}
    assert [visit["stop"] for visit in found["routes"][0]["visits"]] == ["a", "b"]


def test_times_alone_leave_the_distances_straight() -> None:
    document = chain()
    for item in document["components"][1:]:
        item["params"].pop("distance_to")
        item["params"].update(x=0, y=0)
    problem = problem_of(loaded(document))
    assert problem.distances is None and problem.times is not None
    assert problem.times.tolist() == [[0, 5, 10], [40, 0, 50], [60, 20, 0]]


def test_two_places_with_no_way_between_them_are_an_issue() -> None:
    alone, through = PyvrpAdapter().validate(
        loaded(changed(chain(), "b", distance_to={}, time_to={}))
    )
    assert (alone.code, alone.path) == ("E554", "/components/1/params/distance_to")
    assert "'b' to 'yard' and 1 more" in alone.message
    assert (through.component, "'a' to 'yard'," in through.message) == ("a", True)


@pytest.mark.parametrize(("name", "most"), [("distance_to", 1e12), ("time_to", "1e12 s")])
def test_a_way_through_others_that_is_too_long_is_none(name: str, most: Any) -> None:
    document = changed(chain(), "b", **{name: {"yard": most}})
    changed(document, "a", distance_to={"b": 1})
    assert [issue.component for issue in PyvrpAdapter().validate(loaded(document))] == ["b", "a"]


def test_no_plan_is_not_called_impossible(tmp_path: Path) -> None:
    document = changed(day(), "van", max_distance=9)
    found = solved(document, tmp_path)
    assert (found["status"], found["objective"], found["routes"]) == ("no_plan", None, [])
    [finding] = find(found, loaded(document))
    assert (finding.rule, finding.severity) == ("optimization_result", "warning")
    assert "There may still be one." in finding.text
    assert "time limit" not in finding.text
    [finding] = find({**found, "stopped": "time_limit"}, loaded(document))
    assert finding.text.endswith("The search ended by its time limit.")


def test_the_finding_says_the_cost_and_that_it_is_not_proven(tmp_path: Path) -> None:
    found = solved(chain(), tmp_path)
    [finding] = find(found, loaded(chain()))
    assert finding.severity == "info"
    assert finding.text == (
        "The best plan found visits 2 stops in 1 route, at a cost of 5. It is not proven the best."
    )
    assert finding.evidence["routes"] == 1
    [finding] = find({**found, "stopped": "time_limit"}, loaded(chain()))
    assert "another run may find another plan" in finding.text


@pytest.mark.parametrize(("limit", "expected"), [(None, 30.0), (10.0, 8.0), (3600.0, 30.0)])
def test_the_search_ends_within_the_runs_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: float | None, expected: float
) -> None:
    seen: list[float] = []

    def solve(_problem: object, *, time_limit: float, **_: object) -> solver.Outcome:
        seen.append(time_limit)
        return solver.Outcome(None, "time_limit", 1)

    monkeypatch.setattr(solver, "solve", solve)
    if limit is not None:
        write_time_limit(tmp_path, limit)
    assert solved(day(), tmp_path)["stopped"] == "time_limit"
    assert seen == [expected]


def test_a_cancelled_run_leaves_no_solution(tmp_path: Path) -> None:
    adapter = PyvrpAdapter()
    solved(day(), tmp_path)
    cancel = threading.Event()
    cancel.set()
    adapter.run(tmp_path, lambda _: None, cancel, 1)
    assert not (tmp_path / SOLUTION_FILE).exists()
    with pytest.raises(FileNotFoundError):
        adapter.collect(tmp_path)


def test_a_plan_that_breaks_a_limit_is_an_issue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def solve(*_: object, **__: object) -> solver.Outcome:
        raise PlanBroken("late")

    monkeypatch.setattr(solver, "solve", solve)
    with pytest.raises(RunIssue) as raised:
        solved(day(), tmp_path)
    assert raised.value.issue.code == "E524"


def test_the_solution_is_strict_json(tmp_path: Path) -> None:
    solved(day(), tmp_path)
    json.loads((tmp_path / SOLUTION_FILE).read_text("utf-8"))
