"""The cold rolling pass (spec 7 "Calculators of machine parts and rolling"; #991): against the
published worked examples, and what must hold of any pass."""

import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

PASS = CALCULATORS["cold_rolling"]


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def rolled(**changed: object) -> Answer:
    done = PASS.calculate({**PASS.example, **changed})
    assert done.answer is not None, done.issues
    return done.answer


@pytest.mark.benchmark
def test_the_cold_pass_of_the_course() -> None:
    answer = rolled()
    assert value(answer, "force") == pytest.approx(18_740, rel=5e-3)
    assert value(answer, "power") == pytest.approx(7_360, rel=5e-3)
    assert value(answer, "contact_length") == pytest.approx(75, rel=1e-12)
    torque = value(answer, "force") * 0.0375  # kN on an arm of half the contact, in m
    assert value(answer, "torque") == pytest.approx(torque, rel=1e-12)
    assert value(answer, "greatest_draft") == pytest.approx(15, rel=1e-12)
    assert (value(answer, "holds"), value(answer, "lacks")) == ("no", "power")  # its motors of 5 MW


#: The thin strip of Nascimento and others (2016), Table 1.
THIN = {"entry": 0.355, "exit": 0.252, "width": 1, "radius": 277.5, "modulus": 210, "hardening": 0}


@pytest.mark.benchmark
@pytest.mark.parametrize(("load", "radius"), [(10272.04, 888.27), (17702.40, 1330.07)])
def test_the_flattened_rolls_of_the_paper(load: float, radius: float) -> None:
    """The strip is given the strength at which the pass needs the load the paper prints."""
    length = math.sqrt(radius * 0.103)
    pressure = load / (2 / math.sqrt(3) * length * (1 + 0.03 * length / 0.607))
    answer = rolled(**THIN, friction=0.03, strength=pressure)
    assert value(answer, "force") == pytest.approx(load / 1000, rel=1e-4)
    assert value(answer, "flattened_radius") == pytest.approx(radius, rel=1e-4)
    assert any("more than twice their radius" in one for one in answer.not_shown)
    # From the force the answer gives, the radius is Hitchcock's to the last digits.
    flattening = 16 * (1 - 0.3**2) / (math.pi * 210e3)
    hitchcock = 277.5 * (1 + flattening * value(answer, "force") * 1000 / 0.103)
    assert value(answer, "flattened_radius") == pytest.approx(hitchcock, rel=1e-9)


@pytest.mark.benchmark
def test_the_neutral_point_of_the_lecture() -> None:
    answer = rolled(entry=4, exit=3.3, radius=250, friction=0.06)
    assert value(answer, "neutral_angle") == pytest.approx(0.014286, rel=1e-4)
    around = 2 * math.pi * 0.25 * 100 / 60
    there = 3.3 + 2 * 250 * (1 - math.cos(0.014286))  # the strip's thickness at that angle
    leaves = around * math.cos(0.014286) * there / 3.3
    assert value(answer, "exit_speed") == pytest.approx(leaves, rel=1e-6)
    assert value(answer, "forward_slip") == pytest.approx(leaves / around - 1, rel=1e-3)


def test_thick_strip_can_leave_slower_than_the_rolls_turn() -> None:
    """Where it is far thicker than the rolls, the cosine of the neutral angle counts."""
    answer = rolled(entry=1000, exit=990, radius=100, friction=0.5)
    angle = value(answer, "neutral_angle")
    passes = math.cos(angle) * (990 + 200 * (1 - math.cos(angle)))
    assert value(answer, "forward_slip") == pytest.approx(passes / 990 - 1, rel=1e-9)
    assert value(answer, "forward_slip") < 0


def test_flattened_rolls_move_the_neutral_point() -> None:
    """Bland and Ford's angle with the flattened radius, and Hitchcock's with another Poisson."""
    thin = {"entry": 1, "exit": 0.8, "radius": 250, "friction": 0.1, "strength": 600}
    answer = rolled(**thin, modulus=210, poisson=0.2)
    radius = value(answer, "flattened_radius")
    on_width = value(answer, "force") * 1000 / 250
    flattening = 16 * (1 - 0.2**2) / (math.pi * 210e3)
    assert radius == pytest.approx(250 * (1 + flattening * on_width / 0.2), rel=1e-9)
    ratio = math.sqrt(radius / 0.8)
    entry = 2 * ratio * math.atan(ratio * math.sqrt(0.2 / radius))
    neutral = (entry - math.log(1 / 0.8) / 0.1) / 2
    angle = math.sqrt(0.8 / radius) * math.tan(math.sqrt(0.8 / radius) * neutral / 2)
    assert value(answer, "neutral_angle") == pytest.approx(angle, rel=1e-9)
    passes = math.cos(angle) * (0.8 + 2 * radius * (1 - math.cos(angle)))
    assert value(answer, "forward_slip") == pytest.approx(passes / 0.8 - 1, rel=1e-9)


def test_a_strain_too_small_to_count_is_none() -> None:
    annealed = value(rolled(hardening=1), "flow_stress")
    for before in (5e-324, 1e-300, 1e-20):
        found = value(rolled(hardening=1, strain=before), "flow_stress")
        assert found == pytest.approx(annealed, rel=1e-12)


def test_the_flow_stress_is_the_mean_over_the_pass() -> None:
    for before in (0, 0.01, 0.8):
        strain, steps = math.log(75 / 60), 20_000
        at = (before + strain * (one + 0.5) / steps for one in range(steps))
        mean = math.fsum(800 * one**0.3 for one in at) / steps
        answer = rolled(strain=before, strength=800, hardening=0.3)
        assert value(answer, "flow_stress") == pytest.approx(mean, rel=1e-4)


@settings(max_examples=examples(100))
@given(
    entry=st.floats(0.05, 50),
    share=st.floats(0.01, 0.6),
    friction=st.floats(0.01, 0.4),
    strain=st.sampled_from([0, 0.5]),
    radius=st.floats(20, 1000),
)
def test_rolls_that_flatten_need_more_and_agree_with_their_own_force(
    entry: float, share: float, friction: float, strain: float, radius: float
) -> None:
    given = {
        "entry": entry,
        "exit": entry * (1 - share),
        "friction": friction,
        "strain": strain,
        "radius": radius,
        "strength": 500,
    }
    if radius * (entry - given["exit"]) > (radius / 2) ** 2:  # touched along half the radius
        assert PASS.calculate({**PASS.example, **given}).answer is None
        return
    stiff = rolled(**given)
    assert value(stiff, "flattened_radius") == pytest.approx(radius, rel=1e-9)
    done = PASS.calculate({**PASS.example, **given, "modulus": 210})
    if done.answer is None:
        assert [issue.path for issue in done.issues] == ["/inputs/exit"]
        return
    assert value(done.answer, "force") > value(stiff, "force")
    on_width = value(done.answer, "force") * 1000 / 250
    flattening = 16 * (1 - 0.3**2) / (math.pi * 210e3)
    hitchcock = radius * (1 + flattening * on_width / (given["entry"] - given["exit"]))
    assert value(done.answer, "flattened_radius") == pytest.approx(hitchcock, rel=1e-6)


def test_another_pass_with_every_input_changed() -> None:
    """Slides 20 to 23, the flattened radius by turns, and the neutral point, written out."""
    given = {"entry": 3, "exit": 2.4, "width": 900, "radius": 200, "speed": 60, "friction": 0.08}
    steel = {"strength": 700, "hardening": 0.2, "strain": 0.1, "modulus": 180, "poisson": 0.25}
    answer = rolled(**given, **steel, arm=0.4, power=1000)
    strain = math.log(3 / 2.4)
    flow = 700 * ((0.1 + strain) ** 1.2 - 0.1**1.2) / (1.2 * strain)
    radius = 200.0
    for _ in range(200):
        length = math.sqrt(radius * 0.6)
        force = 2 / math.sqrt(3) * flow * length * (1 + 0.08 * length / (2 * 2.7))
        radius = 200 * (1 + 16 * (1 - 0.25**2) / (math.pi * 180e3) * force / 0.6)
    torque = force * 900 * 0.4 * length / 1e6
    expected = {
        "force": force * 900 / 1000,
        "torque": torque,
        "power": torque * 2 * math.pi * 60 / 60,
        "contact_length": length,
        "flattened_radius": radius,
        "greatest_draft": 0.08**2 * 200,
    }
    for name, one in expected.items():
        assert value(answer, name) == pytest.approx(one, rel=1e-9), name
    around = 2 * math.pi * 0.2 * 60 / 60
    slip = value(answer, "forward_slip")
    assert value(answer, "exit_speed") == pytest.approx(around * (1 + slip), rel=1e-12)


def test_the_arm_moves_the_torque_and_power_alone() -> None:
    half, less = rolled(), rolled(arm=0.4)
    assert value(less, "force") == value(half, "force")
    for name in ("torque", "power"):
        assert value(less, name) == pytest.approx(0.8 * value(half, name), rel=1e-12)


@pytest.mark.parametrize(
    ("changed", "lacks"),
    [
        ({"power": 7_500}, "nothing"),
        ({"force": 18_000, "power": 7_500}, "force"),
        ({"force": 18_000, "power": 7_000}, "force, power"),
        ({"force": 19_000, "power": 7_500}, "nothing"),
        ({"friction": 0.19, "power": 7_500}, "friction"),
    ],
)
def test_a_mill_is_told_what_it_lacks(changed: dict[str, object], lacks: str) -> None:
    answer = rolled(**changed)
    assert value(answer, "lacks") == lacks
    assert value(answer, "holds") == ("yes" if lacks == "nothing" else "no")


def test_a_limit_that_is_not_given_is_said_to_be_unchecked() -> None:
    inputs = {name: one for name, one in PASS.example.items() if name != "power"}
    answer = PASS.calculate(inputs).answer
    assert answer is not None
    assert (value(answer, "holds"), value(answer, "lacks")) == (None, None)
    assert any("force and power is not given" in one for one in answer.not_shown)
    assert any("greatest force is not given" in one for one in rolled().not_shown)
    for force, holds in ((19_000, "yes"), (18_000, "no")):
        alone = PASS.calculate({**inputs, "force": force}).answer
        assert alone is not None and value(alone, "holds") == holds
        assert any("greatest power is not given" in one for one in alone.not_shown)
    slips = PASS.calculate({**inputs, "friction": 0.05}).answer
    assert slips is not None and value(slips, "holds") == "no"


def test_friction_too_low_has_no_neutral_point() -> None:
    answer = rolled(friction=0.05)
    names = ("neutral_angle", "forward_slip", "exit_speed")
    assert [value(answer, name) for name in names] == [None, None, None]
    assert any("slip" in one for one in answer.not_shown)
    assert any("does not draw" in one for one in answer.not_shown)
    assert not any("taken as stiff" in one for one in rolled(modulus=210).not_shown)


@pytest.mark.parametrize(
    "changed",
    [
        {"exit": 75},
        {"entry": 0.02, "exit": 0.01, "friction": 0.3, "modulus": 210},  # no root at all
        {**THIN, "entry": 0.1135521, "exit": 0.0794865, "friction": 0.05, "strength": 600},
        {"entry": 200, "exit": 60},
    ],
)
def test_a_pass_that_cannot_be_is_refused(changed: dict[str, object]) -> None:
    done = PASS.calculate({**PASS.example, **changed})
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", "/inputs/exit")]


def test_a_contact_of_just_half_the_radius_is_answered() -> None:
    """A draft of a quarter of the radius, however it is rounded."""
    for entry in (1.1, 1.3, 1.7, 2.3):
        answer = rolled(entry=entry, exit=round(entry - 0.25, 2), radius=1)
        assert value(answer, "contact_length") == pytest.approx(0.5, rel=1e-12)


def test_the_hint_for_too_long_a_contact_is_the_one_that_helps() -> None:
    """Stiff rolls need to be larger for a draft; rolls that flatten, smaller."""

    def hint(**changed: object) -> str:
        (issue,) = PASS.calculate({**PASS.example, **changed}).issues
        return issue.hint

    thick: dict[str, object] = {"entry": 200, "exit": 60}
    assert hint(**thick) == "Try a smaller reduction, or larger rolls."
    assert hint(**thick, modulus=210) == hint(**thick)  # stiff ones touch too much as well
    rolled(**thick, radius=600)
    both = {"entry": 40, "exit": 27.6, "friction": 0.3, "strength": 500, "modulus": 210}
    assert hint(**both, radius=50) == "Try a smaller reduction, or larger or stiffer rolls."
    rolled(**both, radius=51)
    foil = {**THIN, "entry": 0.1135521, "exit": 0.0794865, "friction": 0.05, "strength": 600}
    assert hint(**foil) == "Try a smaller reduction, or smaller or stiffer rolls."
    rolled(**{**foil, "radius": 150})
