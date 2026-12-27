"""The answers of ``templates/delivery_day`` (#627), by counting every plan there is, and what
its key measure rests on. Nothing here uses the engine, so the two are checked apart."""

import itertools
import math
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from ithax.findings import KeyMeasure, find
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.templates import key_measure, load_package
from ithax.templates.expected import RUNS, Run

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"


def document(run: Run = "template") -> dict[str, Any]:
    package = load_package(TEMPLATES / "delivery_day").package
    assert package is not None
    return dict(package.document(run))


def hours(params: Mapping[str, Any], name: str, without: float) -> float:
    return float(params[name].removesuffix(" h")) if name in params else without


def route_length(order: tuple[str, ...], places: Mapping[str, Any], van: Any) -> float | None:
    """The km of one van's round, or ``None`` when it breaks a limit."""
    if sum(places[name]["demand"] for name in order) > van["capacity"]:
        return None
    clock, length, here = hours(van, "earliest", 0), 0.0, "bakery"
    for name in order:
        there = places[name]
        leg = math.dist((places[here]["x"], places[here]["y"]), (there["x"], there["y"]))
        clock = max(clock + leg / 30, hours(there, "earliest", 0))
        if clock > hours(there, "latest", math.inf):
            return None
        clock, length, here = clock + 1 / 6, length + leg, name
    return length + math.hypot(places[here]["x"], places[here]["y"])


def splits(names: tuple[str, ...], most: int) -> Iterator[list[tuple[str, ...]]]:
    """Every way to share ``names`` among at most ``most`` vans that are alike."""
    if not names:
        yield []
    elif most:
        for size in range(len(names)):
            for others in itertools.combinations(names[1:], size):
                rest = tuple(name for name in names[1:] if name not in others)
                for more in splits(rest, most - 1):
                    yield [(names[0], *others), *more]


def best_plan(model: Mapping[str, Any]) -> tuple[float, float, int]:
    """The least cost of every plan, with its km and its number of routes."""
    places = {part["id"]: part["params"] for part in model["components"]}
    van = places.pop("van")
    stops = tuple(name for name in places if name != "bakery")
    plans = []
    shortest: dict[tuple[str, ...], float] = {}
    for size in range(1, len(stops) + 1):
        for group in itertools.combinations(stops, size):
            lengths = (route_length(way, places, van) for way in itertools.permutations(group))
            shortest[group] = min((one for one in lengths if one is not None), default=math.inf)
    for routes in splits(stops, van["count"]):
        length = sum(shortest[route] for route in routes)
        plans.append((van["fixed_cost"] * len(routes) + length, length, len(routes)))
    return min(plans)


@pytest.mark.parametrize("run", RUNS)
def test_the_expected_answers_are_the_cheapest_of_all_plans(run: Run) -> None:
    package = load_package(TEMPLATES / "delivery_day").package
    assert package is not None
    expected = {row.metric: row.value for row in package.rows(run)}
    cost, length, routes = best_plan(document(run))
    assert expected["objective"] == pytest.approx(cost, abs=1e-4)
    assert expected["distance"] == pytest.approx(length, abs=1e-4)
    assert expected["routes"] == routes


def loaded(given: Mapping[str, Any]) -> Model:
    model = load_document(given).model
    assert model is not None
    return model


def test_its_words_stay_true_of_the_users_own_stops() -> None:
    """#595: they speak of the day's cost, which is what every routing model asks for."""
    changed = document()
    changed["components"] = [part for part in changed["components"] if part["id"] != "kiosk"]
    found = key_measure(TEMPLATES, "delivery_day", loaded(changed))
    assert found == ("objective", "The day's deliveries cost £….")
    # Without a price, or with one of 0, the cost is the distance, and no money.
    for part in changed["components"]:
        part["params"] = {k: v for k, v in part["params"].items() if not k.endswith("_cost")}
        if part["type"] == "vehicle":
            part["params"] |= {"fixed_cost": {"$param": "nothing"}, "time_cost": "0 1/h"}
    changed["parameters"] = {"nothing": {"type": "number", "value": 0}}
    assert key_measure(TEMPLATES, "delivery_day", loaded(changed)) is None


SUMMARY = {
    "status": "feasible",
    "objective": 185.5,
    "distance": 65.5,
    "time_s": 60.0,
    "stops": 6,
    "routes": [{}, {}, {}],
    "stopped": "patience",
}


@pytest.mark.parametrize(
    ("metric", "said"), [("objective", "185.5"), ("distance", "65.5"), ("routes", "3")]
)
def test_the_answer_is_said_in_the_words_of_the_template(metric: str, said: str) -> None:
    found = find(SUMMARY, loaded(document()), key_measure=KeyMeasure(metric, "It is …."))
    assert [item.rule for item in found] == ["answer", "optimization_result"]
    assert found[0].text == f"It is {said}. It is not proven the best."
    assert found[0].evidence == {metric: pytest.approx(float(said))}


def test_no_plan_has_no_answer_in_those_words() -> None:
    summary = {**SUMMARY, "status": "no_plan", "objective": None, "distance": None, "routes": []}
    found = find(summary, loaded(document()), key_measure=KeyMeasure("objective", "It is …."))
    assert [item.rule for item in found] == ["optimization_result"]
