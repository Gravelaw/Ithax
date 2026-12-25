"""The shaft (spec 7 "Calculators of machine parts and rolling"; #988): against the published
worked example, its equations written out, and what must hold of any shaft."""

import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

SHAFT = CALCULATORS["shaft_fatigue"]


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def shaft(**changed: object) -> Answer:
    done = SHAFT.calculate({**SHAFT.example, **changed})
    assert done.answer is not None, done.issues
    return done.answer


@pytest.mark.benchmark
def test_the_shaft_of_the_nasa_report() -> None:
    answer = shaft()
    assert value(answer, "smallest_diameter") == pytest.approx(56, abs=0.5)
    assert value(answer, "holds") == "yes"
    largest = shaft(schedule=[{"moment": 2000, "cycles": 15000}])
    assert value(largest, "smallest_diameter") == pytest.approx(54, abs=0.7)


def by_the_report(diameter: float) -> float:
    """Equations 28 to 31 of the report as printed, in N and m, for the example's shaft."""
    held = 323e6 * math.sqrt(1 - 77.8 * (3000 / (diameter**3 * 634e6)) ** 2)
    limit = 0.4 * held
    slope = math.log10(1227e6 / limit) / 6
    schedule = [(2000, 15_000), (1500, 35_000), (1000, 50_000)]
    moment = math.pow(math.fsum(n / 1e6 * m ** (1 / slope) for m, n in schedule), slope)
    return math.pi * limit * diameter**3 / (32 * moment)


@pytest.mark.parametrize("diameter", [40, 56, 80])
def test_the_factor_of_safety_is_the_reports(diameter: float) -> None:
    found = value(shaft(diameter=diameter), "bending_safety")
    assert found == pytest.approx(by_the_report(diameter / 1000), rel=1e-9)


def test_repeating_the_schedule_that_often_uses_the_life_up() -> None:
    """Miner's sum, with each stress's life read from the line."""
    answer = shaft()
    limit = value(answer, "limit")
    slope = math.log10(1227 / limit) / 6
    rows = [(float(row[1] or 0), float(row[2] or 0)) for row in answer.tables[0].rows]
    used = math.fsum(cycles / (1227 / stress) ** (1 / slope) for cycles, stress in rows)
    assert value(answer, "repeats") * used == pytest.approx(1, rel=1e-9)


def test_yielding_is_that_of_the_largest_moment_and_the_torque() -> None:
    bend, twist = (scale * 1e3 / (math.pi * 56**3) for scale in (32 * 2000, 16 * 3000))
    expected = 634 / math.sqrt(bend**2 + 3 * twist**2)
    assert value(shaft(), "yield_safety") == pytest.approx(expected, rel=1e-12)


def test_the_strengths_left_out_are_the_reports_estimates() -> None:
    given = shaft(fatigue_limit=362, fracture_strength=1069)
    inputs = {
        name: one
        for name, one in SHAFT.example.items()
        if name not in ("fatigue_limit", "fracture_strength")
    }
    assert SHAFT.calculate(inputs).answer == given


#: A load the torque dominates: the diameter that half the limit asks for is below the least one.
TWISTED = {"schedule": [{"moment": 200, "cycles": 100_000}]}


@settings(max_examples=examples(200))
@given(
    torque=st.sampled_from([0, 1e-6, 1, 3000, 1e9]),
    moments=st.lists(
        st.tuples(st.floats(1e-3, 1e9), st.integers(1, 10**12)), min_size=1, max_size=4
    ),
    factor=st.floats(0.01, 1),
    safety=st.floats(1, 100),
)
def test_the_smallest_diameter_has_the_safety_and_a_smaller_one_has_not(
    torque: float, moments: list[tuple[float, int]], factor: float, safety: float
) -> None:
    schedule = [{"moment": moment, "cycles": cycles} for moment, cycles in moments]
    given = {"torque": torque, "schedule": schedule, "factor": factor, "safety": safety}
    least = value(shaft(**given), "smallest_diameter")
    assert least is not None
    if 0.11 < least < 9000:
        assert value(shaft(**given, diameter=least), "holds") == "yes"
        assert value(shaft(**given, diameter=least * 1.001), "holds") == "yes"
        assert value(shaft(**given, diameter=least * 0.999), "holds") == "no"


def test_a_shaft_the_torque_dominates_has_a_smallest_diameter() -> None:
    answer = shaft(**TWISTED)
    assert value(answer, "smallest_diameter") == pytest.approx(43.7, abs=0.05)  # by yielding
    # Without yielding to decide, the root is the reviewer's of #994: 35.76 mm.
    assert value(shaft(**TWISTED, diameter=35.76), "bending_safety") == pytest.approx(2, abs=5e-3)
    assert value(answer, "decides") == "yielding"


def test_a_torque_that_leaves_no_fatigue_limit() -> None:
    answer = shaft(diameter=30)
    assert (value(answer, "bending_safety"), value(answer, "repeats")) == (0, 0)
    assert value(answer, "holds") == "no" and value(answer, "decides") == "fatigue"
    assert "The torque alone leaves this diameter no fatigue limit." in answer.not_shown


def test_a_life_beyond_counting_is_left_out_and_said() -> None:
    answer = shaft(diameter=1000)
    assert value(answer, "repeats") is None
    assert any("more than 10^15 times" in one for one in answer.not_shown)


def test_a_torque_too_small_to_count_is_none() -> None:
    steel = {"tensile": 1e5, "yield_strength": 1e5}
    assert shaft(torque=5e-324, **steel) == shaft(torque=0, **steel)


def test_a_short_life_is_qualified() -> None:
    def told(answer: Answer) -> bool:
        return any("Below about 1,000 cycles" in one for one in answer.not_shown)

    assert told(shaft(schedule=[{"moment": 1000, "cycles": 100}]))  # asked for so few
    assert told(shaft(diameter=35))  # lasts for so few
    assert not told(shaft())


def test_no_standard_is_claimed_and_a_long_life_is_qualified() -> None:
    assert any("nor that a design standard is met" in one for one in shaft().not_shown)
    assert any("Past a million cycles" in one for one in shaft().not_shown)
    assert not any("Past a million" in one for one in shaft(diameter=48).not_shown)


@pytest.mark.parametrize(
    ("changed", "at"),
    [
        ({"yield_strength": 725}, "/inputs/yield_strength"),
        ({"fracture_strength": 323}, "/inputs/fracture_strength"),
        ({"fracture_strength": 400, "factor": 1.5}, "/inputs/fracture_strength"),
        ({"schedule": []}, "/inputs/schedule"),
    ],
)
def test_strengths_that_do_not_fit_are_refused(changed: dict[str, object], at: str) -> None:
    done = SHAFT.calculate({**SHAFT.example, **changed})
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", at)]
