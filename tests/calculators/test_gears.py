"""Spur gears (spec 7 "Calculators of machine parts and rolling"; #990): against the published
worked examples, and what must hold of any two gears."""

import math
from typing import Any

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

STRENGTH = CALCULATORS["gear_strength"]
LIFE = CALCULATORS["gear_life"]


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def column(answer: Answer, name: str) -> list[Any]:
    (table,) = answer.tables
    at = [one.name for one in table.columns].index(name)
    return [row[at] for row in table.rows]


def strength(**changed: object) -> Answer:
    done = STRENGTH.calculate({**STRENGTH.example, **changed})
    assert done.answer is not None, done.issues
    return done.answer


def life(**changed: object) -> Answer:
    done = LIFE.calculate({**LIFE.example, **changed})
    assert done.answer is not None, done.issues
    return done.answer


def hard(name: str) -> dict[str, object]:
    """A gear of the example whose surface never decides."""
    return {**STRENGTH.example[name], "contact": 1e5}


@pytest.mark.benchmark
def test_the_gears_of_the_lecture_in_bending() -> None:
    answer = strength(pinion=hard("pinion"), gear=hard("gear"))
    assert column(answer, "bending_load") == pytest.approx([947, 962], rel=5e-3)
    assert value(answer, "greatest_power") == pytest.approx(3.84, rel=5e-3)
    assert value(answer, "decides") == "bending of the pinion"
    assert value(answer, "pitch_speed") == pytest.approx(4.051, rel=1e-3)


@pytest.mark.benchmark
def test_the_gears_of_the_lecture_in_contact() -> None:
    """The contact stress is 191 times the root of the load, the factors and 1 over b d I."""
    answer = strength(safety=1.2)
    assert column(answer, "contact_load") == pytest.approx([931, 931], rel=5e-3)
    raised = value(answer, "load") * value(answer, "dynamic") * 1.25 * 1.6
    form = raised / (35 * 45) * (191 / column(answer, "contact")[0]) ** 2
    assert form == pytest.approx(0.1071, rel=5e-3)


@settings(max_examples=examples(100))
@given(
    teeth=st.tuples(st.integers(12, 60), st.integers(0, 90)),
    power=st.floats(0.01, 1000),
    safety=st.floats(1, 10),
    dynamic=st.none() | st.floats(1, 3),
)
def test_the_greatest_power_has_just_the_safety(
    teeth: tuple[int, int], power: float, safety: float, dynamic: float | None
) -> None:
    given: dict[str, object] = {
        "pinion": {**STRENGTH.example["pinion"], "teeth": teeth[0]},
        "gear": {**STRENGTH.example["gear"], "teeth": sum(teeth)},
        "safety": safety,
        **({} if dynamic is None else {"dynamic": dynamic}),
    }
    most = value(strength(**given, power=power), "greatest_power")
    assume(1e-5 < most < 1e6)
    at_most = strength(**given, power=most)
    assert value(at_most, "holds") == "yes"
    assert value(at_most, "safety") == pytest.approx(safety, rel=1e-9)
    assert value(strength(**given, power=most * 1.001), "holds") == "no"


@pytest.mark.benchmark
def test_the_gear_tooth_of_the_nasa_report() -> None:
    answer = life()
    assert column(answer, "tooth_cycles")[0] == pytest.approx(627, rel=0.02)
    assert column(answer, "tooth_life")[0] == pytest.approx(1045, rel=0.02)
    assert column(answer, "tooth_life_at")[0] == pytest.approx(408, rel=0.02)
    assert value(answer, "contact_ratio") == pytest.approx(1.61, rel=0.02)


def test_a_gear_lasts_until_its_first_tooth_and_a_pair_until_its_first_gear() -> None:
    """Survivals multiply: 28 teeth, then two gears, each a Weibull life of slope 2.5."""
    answer = life()
    tooth, gear = column(answer, "tooth_life")[0], column(answer, "gear_life")[0]
    survives = 0.9 ** ((gear / tooth) ** 2.5 * 28)
    assert survives == pytest.approx(0.9, rel=1e-9)
    pair = value(answer, "pair_life")
    assert 0.9 ** (2 * (pair / gear) ** 2.5) == pytest.approx(0.9, rel=1e-9)
    at_99 = value(answer, "pair_life_at")
    assert 0.9 ** ((at_99 / pair) ** 2.5) == pytest.approx(0.99, rel=1e-9)
    assert column(answer, "gear_life_at")[0] / gear == pytest.approx(at_99 / pair, rel=1e-12)
    assert value(life(reliability=90), "pair_life_at") == pytest.approx(pair, rel=1e-12)


def by_hand(pinion: int, gear: int, module: float, angle: float) -> list[float]:
    """Each gear's tooth life in millions of turns, its flank taken from the radii of contact."""
    slant, width, power, speed = math.radians(angle), 20, 40, 1500
    radii = [module * teeth / 2 for teeth in (pinion, gear)]
    bases = [radius * math.cos(slant) for radius in radii]
    reaches = [math.sqrt((r + module) ** 2 - b**2) for r, b in zip(radii, bases, strict=True)]
    between, step = sum(radii) * math.sin(slant), math.pi * module * math.cos(slant)
    load = 1000 * power / (speed * math.pi / 30 * bases[0] / 1000)
    curved = (1 / radii[0] + 1 / radii[1]) / math.sin(slant)
    lives = []
    for own, other, base in ((0, 1, bases[0]), (1, 0, bases[1])):
        low, high = reaches[own] - step, between - reaches[other] + step
        flank = (high**2 - low**2) / (2 * base)
        lives.append(6.44e9 * load**-4.3 * width**3.9 * curved**-5 * flank**-0.4)
    return lives


@pytest.mark.parametrize(
    ("pinion", "gear", "module", "angle"), [(20, 55, 4, 20), (17, 90, 2, 25), (30, 31, 5, 20)]
)
def test_unequal_gears_each_wear_their_own_flank(
    pinion: int, gear: int, module: float, angle: float
) -> None:
    size = {"pinion": pinion, "gear": gear, "module": module, "angle": angle}
    answer = life(**size, width=20, power=40, speed=1500, material=3, reliability=95)
    expected = [3 * one for one in by_hand(pinion, gear, module, angle)]
    assert column(answer, "tooth_cycles") == pytest.approx(expected, rel=1e-9)
    turns = [1500 * 60, 1500 * 60 * pinion / gear]  # in an hour
    hours = [1e6 * one / speed for one, speed in zip(expected, turns, strict=True)]
    assert column(answer, "tooth_life") == pytest.approx(hours, rel=1e-9)
    # Survivals multiply: over a gear's teeth, then over the two gears.
    gears = [one / teeth**0.4 for one, teeth in zip(hours, (pinion, gear), strict=True)]
    pair = math.fsum(one**-2.5 for one in gears) ** -0.4
    at_95 = (math.log(0.95) / math.log(0.9)) ** 0.4
    assert column(answer, "gear_life") == pytest.approx(gears, rel=1e-9)
    assert value(answer, "pair_life") == pytest.approx(pair, rel=1e-9)
    assert column(answer, "tooth_life_at") == pytest.approx([at_95 * one for one in hours])
    assert column(answer, "gear_life_at") == pytest.approx([at_95 * one for one in gears])
    assert value(answer, "pair_life_at") == pytest.approx(at_95 * pair, rel=1e-9)


def test_contact_stress_at_another_ratio() -> None:
    """Gears of 20 and 80 teeth, module 4, 25 degrees: d 80 mm, I = sin cos / 2 * 4 / 5."""
    pinion = {**STRENGTH.example["pinion"], "teeth": 20}
    gear = {**STRENGTH.example["gear"], "teeth": 80, "contact": 800}
    answer = strength(pinion=pinion, gear=gear, module=4, angle=25, dynamic=1.1, power=10)
    load = 10_000 / (math.pi * 0.08 * 1720 / 60)
    form = math.sin(math.radians(50)) / 4 * 4 / 5
    stress = 191 * math.sqrt(load * 1.1 * 1.25 * 1.6 / (35 * 80 * form))
    assert column(answer, "contact") == pytest.approx([stress] * 2, rel=1e-12)
    expected = [954 / stress, 800 / stress]
    assert column(answer, "contact_safety") == pytest.approx(expected, rel=1e-12)


def test_the_strength_of_other_gears_is_the_lectures() -> None:
    """Equations 9.1, 9.2, 9.9 and 9.11 with every input away from the example."""
    pinion = {"teeth": 24, "shape": 0.36, "bending": 210, "contact": 700}
    gear = {"teeth": 60, "shape": 0.42, "bending": 180, "contact": 650}
    size = {"module": 3, "width": 28, "angle": 25, "speed": 900, "power": 5}
    factors = {"overload": 1.5, "mounting": 1.3, "elastic": 160, "safety": 1.7}
    answer = strength(**size, **factors, pinion=pinion, gear=gear)
    along = math.pi * 0.072 * 900 / 60
    dynamic = (50 + math.sqrt(200 * along)) / 50
    raised = 5000 / along * dynamic * 1.5 * 1.3
    bending = [raised / (28 * 3 * shape) for shape in (0.36, 0.42)]
    form = math.sin(math.radians(25)) * math.cos(math.radians(25)) / 2 * 2.5 / 3.5
    contact = 160 * math.sqrt(raised / (28 * 72 * form))
    assert value(answer, "dynamic") == pytest.approx(dynamic, rel=1e-12)
    assert column(answer, "bending") == pytest.approx(bending, rel=1e-12)
    assert column(answer, "contact") == pytest.approx([contact] * 2, rel=1e-12)
    room = min(210 / bending[0], 180 / bending[1], (650 / contact) ** 2 / 1.7) / 1.7
    assert value(answer, "greatest_power") == pytest.approx(5 * room, rel=1e-12)


def test_what_decides_is_what_limits_the_power() -> None:
    """Contact stress grows with the root of the load, so its larger factor can leave less room."""
    pinion, gear = ({**STRENGTH.example[name], "contact": 1300} for name in ("pinion", "gear"))
    answer = strength(pinion=pinion, gear=gear, safety=3)
    assert column(answer, "contact_safety")[0] > column(answer, "bending_safety")[0]
    assert value(answer, "decides") == "contact of the pinion"


def test_nearly_two_pairs_in_contact_is_qualified() -> None:
    def told(answer: Answer) -> bool:
        return any("Nearly two pairs" in one for one in answer.not_shown)

    assert told(life(pinion=1000, gear=1000)) and not told(life())


def test_a_larger_gear_turns_slower_and_lasts_longer() -> None:
    answer = life(pinion=25, gear=50)
    pinion, gear = column(answer, "gear_life")
    assert gear > pinion > value(answer, "pair_life")
    cycles, hours = column(answer, "tooth_cycles")[1], column(answer, "tooth_life")[1]
    assert hours == pytest.approx(cycles * 1e6 / 5000 / 60, rel=1e-12)


def test_the_length_that_carries_alone_is_the_involutes() -> None:
    """Between two radii of the pinion's flank, the involute is (r2^2 - r1^2) / (2 base) long."""
    module, base = 3.175, 14 * 3.175 * math.cos(math.radians(20))
    pitch, tip = 14 * module, 15 * module
    reach = math.sqrt(tip**2 - base**2)
    step = math.pi * module * math.cos(math.radians(20))
    # The load is carried alone from one step before the end of contact to one after its start.
    low, high = reach - step, 2 * pitch * math.sin(math.radians(20)) - reach + step
    flank = (high**2 - low**2) / (2 * base)
    load = 149e6 / (10_000 * math.pi / 30) / base
    curved = 2 / (pitch * math.sin(math.radians(20)))
    expected = 6.44e9 * load**-4.3 * 9.52**3.9 * curved**-5 * flank**-0.4
    assert column(life(), "tooth_cycles") == pytest.approx([expected] * 2, rel=1e-9)


@pytest.mark.parametrize(
    ("calculator", "changed", "at"),
    [
        (STRENGTH, {"gear": {**STRENGTH.example["gear"], "teeth": 17}}, "/inputs/gear/teeth"),
        (LIFE, {"gear": 27}, "/inputs/gear"),
        (LIFE, {"pinion": 8, "gear": 60}, "/inputs/pinion"),
        (LIFE, {"angle": 35, "pinion": 10, "gear": 10}, "/inputs/pinion"),
        (LIFE, {"angle": 14, "pinion": 200, "gear": 200}, "/inputs/angle"),
    ],
)
def test_gears_that_do_not_fit_are_refused(
    calculator: Any, changed: dict[str, object], at: str
) -> None:
    done = calculator.calculate({**calculator.example, **changed})
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", at)]
