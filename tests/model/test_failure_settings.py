"""A failure's ``per_unit`` and ``preventive`` in the model layer (spec 2 "Failure"; #357,
D13, #239; judge decision on #359): an older file holding either is E100; ``per_unit`` is
true or false; ``preventive`` has an ``age`` above 0 s and a ``duration``; W203 is silent
for a failure with ``per_unit``."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
WEAR = "/components/2/params"


def case(name: str) -> dict[str, Any]:
    document = json.loads((ROOT / "benchmarks" / name / "model.json").read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


@pytest.mark.parametrize("name", ["failure_per_unit", "failure_preventive"])
def test_the_benchmarks_load_with_zero_issues(name: str) -> None:
    assert issues(case(name)) == []


@pytest.mark.parametrize(
    ("name", "setting"), [("failure_per_unit", "per_unit"), ("failure_preventive", "preventive")]
)
def test_either_setting_in_a_file_of_format_0_12_is_e100(name: str, setting: str) -> None:
    document = case(name)
    document["format_version"] = "0.12"
    assert codes(document) == [("E100", f"{WEAR}/{setting}")]


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_per_unit_is_true_or_false(value: Any) -> None:
    document = case("failure_per_unit")
    document["components"][2]["params"]["per_unit"] = value
    assert codes(document) == [("E123", f"{WEAR}/per_unit")]


def test_w203_is_silent_with_per_unit_and_fires_without() -> None:
    document = case("failure_per_unit")
    assert issues(document) == []
    document["components"][2]["params"]["per_unit"] = False
    assert [issue.code for issue in issues(document)] == ["W203"]


def test_a_replacement_age_is_above_zero() -> None:
    document = case("failure_preventive")
    document["components"][2]["params"]["preventive"]["age"] = "0 h"
    assert codes(document) == [("E123", f"{WEAR}/preventive/age")]


def loaded(name: str, service: dict[str, Any]) -> dict[str, Any]:
    """The benchmark with arrivals every 1 min and the server's ``service`` replaced."""
    document = case(name)
    components = {component["id"]: component for component in document["components"]}
    components["arrivals"]["params"]["interarrival"] = {"dist": "constant", "value": "1 min"}
    components["till"]["params"]["service"] = service
    return document


def test_w201_counts_a_failure_process_per_unit() -> None:
    """Review of PR #388: capacity 2, each unit up 100 min and down 25 min on average, so
    1.6 units on average with ``per_unit`` (1.8 with one process): a load of 1.7 is W201
    only with ``per_unit``."""
    document = loaded("failure_per_unit", {"dist": "constant", "value": "1.7 min"})
    assert [code for code, _ in codes(document)] == ["W201"]
    assert "1.6" in issues(document)[0].message
    del document["components"][2]["params"]["per_unit"]
    assert codes(document) == [("W203", f"{WEAR}/target")]  # one process, no W201


def test_w201_counts_preventive_replacement() -> None:
    """Review of PR #388: life uniform on [0, 10 h], repair 2 h, replaced at 6 h in 1 h:
    available 4.2/5.8 = 0.724 (0.714 = 5/7 without replacement). A load of 0.72 is W201
    only without ``preventive``."""
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.72 min"})
    assert codes(document) == []
    del document["components"][2]["params"]["preventive"]
    assert [code for code, _ in codes(document)] == ["W201"]


@pytest.mark.parametrize(
    ("life", "available"),
    [
        ({"dist": "constant", "value": "5 h"}, "0.7143"),  # fails at 5 h before the 6 h age
        ({"dist": "constant", "value": "8 h"}, "0.8571"),  # replaced at 6 h: 6/7
        ({"dist": "exponential", "mean": "5 h"}, "0.6729"),
        ({"dist": "uniform", "min": "7 h", "max": "9 h"}, "0.8571"),  # always replaced
        ({"dist": "uniform", "min": "1 h", "max": "3 h"}, "0.5"),  # always fails: 2/4
    ],
)
def test_w201_names_the_available_share_under_replacement(
    life: dict[str, Any], available: str
) -> None:
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.99 min"})
    document["components"][2]["params"]["time_to_failure"] = life
    [issue] = issues(document)
    assert issue.code == "W201"
    assert f"capacity of {available}" in issue.message


def test_w201_is_not_judged_for_replacement_of_another_life() -> None:
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.99 min"})
    document["components"][2]["params"]["time_to_failure"] = {
        "dist": "triangular",
        "min": "1 h",
        "mode": "2 h",
        "max": "9 h",
    }
    assert codes(document) == []


def test_w201_takes_an_exponential_life_far_beyond_its_age() -> None:
    """Review of PR #388: mean 1e-300 s replaced at 1e300 s, a ratio beyond a float: the
    unit fails first for certain, and loading raises nothing."""
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.99 min"})
    params = document["components"][2]["params"]
    params["time_to_failure"] = {"dist": "exponential", "mean": "1e-300 s"}
    params["preventive"]["age"] = "1e300 s"
    [issue] = issues(document)
    assert issue.code == "W201"
    assert "capacity of 1.389e-304" in issue.message  # up 1e-300 s of each 2 h cycle


def test_w201_counts_per_unit_processes_without_listing_them() -> None:
    """Review of PR #388: a capacity of 1e20 with ``per_unit`` is judged at once: 0.8 of
    the units on average."""
    document = loaded("failure_per_unit", {"dist": "constant", "value": "1 min"})
    document["components"][1]["params"]["capacity"] = 10**20
    assert issues(document) == []


def test_w201_keeps_the_uptime_of_a_ratio_below_a_float() -> None:
    """Review of PR #388: mean life 1e300 s, replaced at 1e-300 s for 1e-300 s: the ratio
    underflows a float, but the unit is up about half the time, so a load of 0.25 is not
    W201."""
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.25 min"})
    params = document["components"][2]["params"]
    params["time_to_failure"] = {"dist": "exponential", "mean": "1e300 s"}
    params["preventive"] = {
        "age": "1e-300 s",
        "duration": {"dist": "constant", "value": "1e-300 s"},
    }
    assert codes(document) == []
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.51 min"})
    params = document["components"][2]["params"]
    params["time_to_failure"] = {"dist": "exponential", "mean": "1e300 s"}
    params["preventive"] = {
        "age": "1e-300 s",
        "duration": {"dist": "constant", "value": "1e-300 s"},
    }
    [issue] = issues(document)
    assert "capacity of 0.5" in issue.message


@pytest.mark.parametrize("exponent", range(-320, 320, 7))
def test_the_chance_of_failing_first_is_exact_across_the_float_range(exponent: int) -> None:
    """1 - exp(-r) for r from 1e-320 to 1e313, exactly as Fractions: positive, at most 1,
    and within a float's precision of r for a small r and of the float form elsewhere."""
    import math
    from fractions import Fraction

    from ithax.model.validation.warnings import _failed_before

    ratio = Fraction(10) ** exponent
    failed, survived = _failed_before(ratio, Fraction(1))
    assert 0 < failed <= 1 and 0 <= survived < 1
    assert abs(failed + survived - 1) < Fraction(1, 10**15)
    if ratio < Fraction(1, 10**6):
        assert abs(failed / ratio - 1) < Fraction(1, 10**11)
    elif ratio < 700:
        assert math.isclose(float(failed), -math.expm1(-float(ratio)), rel_tol=1e-15)
        assert math.isclose(float(survived), math.exp(-float(ratio)), rel_tol=1e-13)


def test_w201_keeps_the_chance_of_replacement_when_failing_rounds_to_1() -> None:
    """Review of PR #388: mean life 1 s, replaced at 40 s for 1e20 s, repair 1 s: the
    chance of reaching 40 s, e^-40, rounds 1 - P(fail) to 0 in floats, yet with a
    replacement of 1e20 s it leaves the unit up about 0.0023 of the time: W201 at a load
    of 0.25."""
    document = loaded("failure_preventive", {"dist": "constant", "value": "0.25 min"})
    params = document["components"][2]["params"]
    params["time_to_failure"] = {"dist": "exponential", "mean": "1 s"}
    params["time_to_repair"] = {"dist": "constant", "value": "1 s"}
    params["preventive"] = {"age": "40 s", "duration": {"dist": "constant", "value": "1e20 s"}}
    [issue] = issues(document)
    assert issue.code == "W201"
    assert "capacity of 0.002343" in issue.message


def test_w201_keeps_a_tiny_survival_that_a_long_replacement_brings_back() -> None:
    """Review of PR #388: mean life 1e-300 s, replaced at 2.001e-297 s (a ratio of 2,001)
    for 1e308 s, repair 0 s: the survival, about e^-2001, times 1e308 s over the uptime
    leaves a down share near 9.48e-262, so a load of 1 - 1e-300 is W201."""
    document = loaded("failure_preventive", {"dist": "constant", "value": "1 s"})
    document["components"][0]["params"] = {
        "arrival_rate": {
            "pieces": [{"start": "1e-300 s", "end": "1 s", "rate": "1 1/s"}],
            "period": "1 s",
        }
    }
    params = document["components"][2]["params"]
    params["time_to_failure"] = {"dist": "exponential", "mean": "1e-300 s"}
    params["time_to_repair"] = {"dist": "constant", "value": "0 s"}
    params["preventive"] = {
        "age": "2.001e-297 s",
        "duration": {"dist": "constant", "value": "1e308 s"},
    }
    assert [code for code, _ in codes(document)] == ["W201"]


def test_two_failures_on_one_server_are_e125_so_w201_never_counts_them() -> None:
    """Review of PR #388: a second ``per_unit`` failure on the same server is E125, so
    W201's capacity never sees more failure processes than units."""
    document = loaded("failure_per_unit", {"dist": "constant", "value": "1.5 min"})
    second = copy.deepcopy(document["components"][2])
    second["id"] = "wear_2"
    document["components"].append(second)
    assert codes(document) == [("E125", "/components/4/params/target")]
