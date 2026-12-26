"""The routing core on published problems (``docs/specs/domains/routing.md`` "Benchmarks"; #627).

Each case is ``benchmarks/routing/<case>/``: ``problem.json``, its places as published, and
``expected.json``: the best-known cost, the gap allowed above it and the seconds allowed. The
search ends by its patience, so its answer does not depend on the machine; the seconds are its
time limit. The ``routing`` domain replaces these with model files when M35 has landed."""

import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ithax.engines.routing.problem import Depot, Problem, Stop, Vehicle
from ithax.engines.routing.solver import solve

ROUTING = Path(__file__).resolve().parents[2] / "benchmarks" / "routing"
CASES = sorted(path.parent.name for path in ROUTING.glob("*/problem.json"))
ROUNDED: dict[str, Callable[[float], float]] = {
    "nearest": lambda way: math.floor(way + 0.5),
    "one decimal, cut off": lambda way: math.floor(way * 10) / 10,
}


def read(case: str, name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((ROUTING / case / name).read_text("utf-8"))
    return document


def problem_of(case: str) -> Problem:
    document = read(case, "problem.json")
    places = [dict(zip(document["columns"], row, strict=True)) for row in document["places"]]
    rounded = ROUNDED[document["distance"]]
    ways = np.array(
        [[rounded(math.hypot(a["x"] - b["x"], a["y"] - b["y"])) for b in places] for a in places],
        dtype=np.float64,
    )
    windows = "latest" in document["columns"]
    return Problem(
        depots=(Depot("depot"),),
        stops=tuple(
            Stop(
                f"stop_{number}",
                demand=place["demand"],
                service=document.get("service", 0),
                earliest=place.get("earliest", 0),
                latest=place.get("latest"),
            )
            for number, place in enumerate(places[1:], start=1)
        ),
        vehicles=(
            Vehicle(
                "van",
                start="depot",
                end="depot",
                count=document["vehicles"],
                capacity=document["capacity"],
                latest=places[0].get("latest"),
            ),
        ),
        distances=ways,
        times=ways if windows else None,
    )


def test_the_cases_are_those_the_spec_names() -> None:
    assert CASES == ["rc208", "x_n101_k25"]


@pytest.mark.benchmark
@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_published_problem_is_solved_within_its_gap_and_time(case: str, seed: int) -> None:
    expected = read(case, "expected.json")
    outcome = solve(problem_of(case), seed=seed, time_limit=expected["seconds"])
    assert outcome.plan is not None
    print(case, seed, outcome.plan.cost, outcome.stopped, outcome.steps)
    # No plan costs less than the best known: one that does breaks a rule of the problem.
    assert expected["cost"] - 1e-6 <= outcome.plan.cost <= expected["cost"] * (1 + expected["gap"])
