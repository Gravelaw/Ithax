"""A search's variables pass to and from its sampler exactly (review of PR #405).

Integer variables go to TPE and NSGA-II as offsets from ``min`` (exact Python integers for
TPE; floats, exact up to 2^53, for NSGA-II) and come back as ``min`` plus the rounded
offset, within ``[min, max]``; the first candidate is the baseline itself. NSGA-II that can
propose no new candidate ends the search with what it has evaluated.
"""

from pathlib import Path
from typing import Any

import pytest
from test_pareto_search import document, run

LOW = 9_007_199_254_740_993  # 2^53 + 1: no float holds it


def tills_search(*, pareto: bool, low: int, high: int, value: int) -> dict[str, Any]:
    found = document(budget=10)
    found["parameters"]["tills"].update({"value": value, "min": low, "max": high})
    if not pareto:
        search = found["experiments"][0]["search"]
        del search["objectives"]
        search["objective"] = "wait"
    return found


@pytest.mark.parametrize("pareto", [True, False], ids=["nsga-ii", "tpe"])
@pytest.mark.parametrize(
    ("low", "high", "value"),
    [(LOW, LOW + 100, LOW), (1, 2**60, LOW)],
    ids=["above 2^53", "a span above 2^53"],
)
def test_an_integer_beyond_a_float_stays_exact_and_within_its_bounds(
    tmp_path: Path, pareto: bool, low: int, high: int, value: int
) -> None:
    search = run(tills_search(pareto=pareto, low=low, high=high, value=value), tmp_path)
    assert search["method"] == ("pymoo" if pareto else "optuna")
    tills = [candidate["set"]["tills"] for candidate in search["candidates"]]
    assert tills[0] == value and type(tills[0]) is int
    assert all(type(t) is int and low <= t <= high for t in tills), tills
    assert len(tills) > 1


def test_a_number_variable_fixed_by_its_bounds_ends_the_search_at_one_candidate(
    tmp_path: Path,
) -> None:
    found = document(budget=5)
    found["parameters"]["rate"] = {"value": 1.5, "type": "number", "min": 1.5, "max": 1.5}
    found["experiments"][0]["search"]["variables"] = ["rate"]
    search = run(found, tmp_path)
    assert search["method"] == "pymoo"
    assert [c["set"] for c in search["candidates"]] == [{"rate": 1.5}]
    assert search["front"] and search["tried"] == 1


@pytest.mark.parametrize("high", [2, 3])
@pytest.mark.parametrize("seed", [1, 7, 12345])
def test_a_space_smaller_than_the_population_is_tried_whole(
    tmp_path: Path, high: int, seed: int
) -> None:
    """Review of PR #405: tills 1 to 2 with a population of 4 once tried only tills 1. The
    first population holds every tills; then NSGA-II has no new point and the search ends."""
    found = document(high=high, budget=20)
    found["experiments"][0]["seed"] = seed
    found["parameters"]["rate"] = {"value": 1.5, "type": "number", "min": 1.5, "max": 1.5}
    found["experiments"][0]["search"]["variables"] = ["tills", "rate"]
    search = run(found, tmp_path)
    assert search["method"] == "pymoo"
    tills = [c["set"]["tills"] for c in search["candidates"]]
    assert tills[0] == 1 and sorted(tills) == list(range(1, high + 1))


@pytest.mark.parametrize(("low", "high"), [(0.0, 1e-20), (-1e300, 1e300)], ids=["1e-20", "1e300"])
def test_a_real_variable_of_any_scale_is_searched_beyond_its_baseline(
    tmp_path: Path, low: float, high: float
) -> None:
    """Review of PR #405: pymoo's default dropped points within 1e-16 as duplicates, so a
    range of 1e-20 ended at the baseline. Reals go to pymoo as fractions of their range,
    and a duplicate is a decoded setting already tried."""
    found = document(budget=8)
    found["parameters"]["rate"] = {"value": low, "type": "number", "min": low, "max": high}
    found["experiments"][0]["search"]["variables"] = ["rate"]
    search = run(found, tmp_path)
    assert search["method"] == "pymoo"
    rates = [c["set"]["rate"] for c in search["candidates"]]
    assert rates[0] == low and len(set(rates)) == len(rates) == 8
    assert all(low <= rate <= high for rate in rates)


@pytest.mark.parametrize("pareto", [True, False], ids=["nsga-ii", "tpe"])
def test_an_integer_span_beyond_the_floats_is_searched_exactly(
    tmp_path: Path, pareto: bool
) -> None:
    """Review of PR #405: a span of 2 x 10^308 overflowed before any candidate. A span above
    2^53 is sampled as a fraction of itself and decoded with integer arithmetic."""
    found = tills_search(pareto=pareto, low=1, high=5, value=1)
    big = 10**308
    found["parameters"]["n"] = {"value": 7, "type": "integer", "min": -big, "max": big}
    found["experiments"][0]["search"]["variables"] = ["tills", "n"]
    search = run(found, tmp_path)
    settings = [candidate["set"] for candidate in search["candidates"]]
    assert settings[0] == {"tills": 1, "n": 7}
    assert len(settings) > 1
    assert all(type(s["n"]) is int and -big <= s["n"] <= big for s in settings), settings
