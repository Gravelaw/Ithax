"""SPAR-H (spec 5 "Benchmarks", SPAR-H, examples 1 and 2; #779).

The report prints 0.81 for example 1, where its formula gives 0.8016, and 6.41E-5 for example 2,
where it adjusts a product with no negative factor; Ithax follows the worksheets, which adjust
only with three or more (#238)."""

from typing import Any

import pytest

from ithax.calculators import CALCULATORS

SPAR_H = CALCULATORS["spar_h"]


def answer(inputs: dict[str, Any]) -> dict[str, Any]:
    done = SPAR_H.calculate(inputs)
    assert done.answer is not None and done.issues == (), done.issues
    return {item.name: item.value for item in done.answer.values}


@pytest.mark.benchmark
def test_examples_1_and_2_of_the_report() -> None:
    given = answer(dict(SPAR_H.example))
    assert given["diagnosis"] == pytest.approx(0.01 * 400 / (0.01 * 399 + 1), rel=1e-12)
    assert f"{given['diagnosis']:.4f}" == "0.8016" and given["diagnosis_adjusted"] == "yes"
    assert f"{given['action']:.2e}" == "6.40e-05" and given["action_adjusted"] == "no"
    assert given["total"] == given["diagnosis"] + given["action"]


def test_a_nominal_task_has_the_nominal_probabilities() -> None:
    assert answer({"action": {}}) == {
        "action": 0.001,
        "action_adjusted": "no",
        "action_raised": "no",
        "total": 0.001,
    }
    assert answer({"diagnosis": {}})["total"] == 0.01


def test_two_negative_factors_are_not_adjusted_and_the_product_stops_at_1() -> None:
    two = {"procedures": "not_available", "ergonomics": "missing"}
    assert answer({"action": two})["action"] == 1
    assert answer({"diagnosis": {"procedures": "poor", "stress": "high"}})["diagnosis"] == 0.1
    three = answer({"action": {**two, "stress": "high"}})
    assert three["action"] == pytest.approx(5 / 5.999) and three["action_adjusted"] == "yes"


@pytest.mark.parametrize("certain", [{"time": "inadequate"}, {"fitness": "unfit"}])
def test_a_level_that_is_certain_to_fail_gives_1(certain: dict[str, str]) -> None:
    given = answer({"diagnosis": {**certain, "stress": "high"}, "action": {}})
    assert given["diagnosis"] == 1 and given["total"] == 1


#: The at-power worksheets (Appendix A, parts I and II), as printed.
WORKSHEETS: dict[str, dict[str, dict[str, float]]] = {
    "diagnosis": {
        "time": {"barely_adequate": 10, "nominal": 1, "extra": 0.1, "expansive": 0.01},
        "stress": {"extreme": 5, "high": 2, "nominal": 1},
        "complexity": {"high": 5, "moderate": 2, "nominal": 1, "obvious": 0.1},
        "experience": {"low": 10, "nominal": 1, "high": 0.5},
        "procedures": {
            "not_available": 50,
            "incomplete": 20,
            "poor": 5,
            "nominal": 1,
            "symptom": 0.5,
        },
        "ergonomics": {"missing": 50, "poor": 10, "nominal": 1, "good": 0.5},
        "fitness": {"degraded": 5, "nominal": 1},
        "work_processes": {"poor": 2, "nominal": 1, "good": 0.8},
    },
    "action": {
        "time": {"barely_adequate": 10, "nominal": 1, "extra": 0.1, "expansive": 0.01},
        "stress": {"extreme": 5, "high": 2, "nominal": 1},
        "complexity": {"high": 5, "moderate": 2, "nominal": 1},
        "experience": {"low": 3, "nominal": 1, "high": 0.5},
        "procedures": {"not_available": 50, "incomplete": 20, "poor": 5, "nominal": 1},
        "ergonomics": {"missing": 50, "poor": 10, "nominal": 1, "good": 0.5},
        "fitness": {"degraded": 5, "nominal": 1},
        "work_processes": {"poor": 5, "nominal": 1, "good": 0.5},
    },
}


@pytest.mark.parametrize(("part", "nominal"), [("diagnosis", 0.01), ("action", 0.001)])
def test_every_level_has_the_worksheets_multiplier(part: str, nominal: float) -> None:
    shown = SPAR_H.entry()["inputs"]["properties"][part]["properties"]
    assert set(shown) == set(WORKSHEETS[part])
    for factor, levels in WORKSHEETS[part].items():
        names = {option["const"] for option in shown[factor]["anyOf"][0]["oneOf"]}
        assert names - {"inadequate", "unfit"} == set(levels)
        for level, multiplier in levels.items():
            given = answer({part: {factor: level}})[part]
            assert given == pytest.approx(min(nominal * multiplier, 1), rel=1e-12), (factor, level)


@pytest.mark.parametrize("part", ["diagnosis", "action"])
def test_no_part_is_given_less_than_the_reports_lower_bound(part: str) -> None:
    given = answer({part: {"time": "expansive", "experience": "high", "work_processes": 0.1}})
    assert (given[part], given["total"], given[f"{part}_raised"]) == (1e-5, 1e-5, "yes")
    assert answer({part: {}})[f"{part}_raised"] == "no"


def test_a_task_with_neither_part_is_refused() -> None:
    done = SPAR_H.calculate({})
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", "/inputs")]
