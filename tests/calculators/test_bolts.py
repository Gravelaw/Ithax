"""The bolted joint (spec 7 "Calculators of machine parts and rolling"; #989): against the
published worked examples, the give of the parts summed slice by slice, and what must hold of any
joint."""

import copy
import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

JOINT = CALCULATORS["bolted_joint"]
INCH, POUND = 25.4, 4.4482216152605
PSI = POUND / INCH**2


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def joint(bolt: dict[str, object] | None = None, **changed: object) -> Answer:
    inputs = {**copy.deepcopy(dict(JOINT.example)), **changed}
    inputs["bolt"] = {**inputs["bolt"], **(bolt or {})}
    done = JOINT.calculate({name: one for name, one in inputs.items() if one is not None})
    assert done.answer is not None, done.issues
    return done.answer


def the_report() -> Answer:
    """Appendix C of NASA/TM-20250005284, in the units it is printed in."""
    parts = [(0.42, 1.06e7), (0.05, 1.06e7), (1.5, 2.9e7), (0.078, 2.91e7)]
    return joint(
        bolt={"diameter": 0.375 * INCH, "stiffness": 1_557_000 * POUND / INCH / 1000},
        head=0.54375 * INCH,
        nut=0.575 * INCH,
        hole=0.3835 * INCH,
        parts=[{"thickness": one * INCH, "modulus": psi * PSI / 1000} for one, psi in parts],
        load_from=0.21 * INCH,
        load_to=1.22 * INCH,
        preload=3000 * POUND,
        load=2500 * POUND,
    )


@pytest.mark.benchmark
def test_the_stiffness_of_the_nasa_joint() -> None:
    answer = the_report()
    clamped = value(answer, "clamped_stiffness") * 1000 / (POUND / INCH)
    assert clamped == pytest.approx(4_761_678, rel=1e-4)
    assert value(answer, "introduction") == pytest.approx(0.2958, rel=1e-4)


@pytest.mark.benchmark
def test_the_loads_of_the_nasa_joint() -> None:
    answer = the_report()
    assert value(answer, "bolt_load") / POUND == pytest.approx(3182.222, rel=1e-4)
    assert value(answer, "clamp_load") / POUND == pytest.approx(682.2219, rel=1e-4)


@pytest.mark.benchmark
def test_the_preload_of_a_torque() -> None:
    """400 ft-lb on a 7/8 in bolt."""
    answer = joint(
        bolt={"diameter": 0.875 * INCH},
        head=30,
        nut=30,
        hole=23,
        preload=None,
        torque=400 * 12 * INCH * POUND / 1000,
        nut_factor=0.15,
    )
    assert value(answer, "preload") / POUND == pytest.approx(36_500, rel=5e-3)
    assert any("scatters widely" in one for one in answer.not_shown)


def test_the_example_is_the_reports_joint_in_metric_units() -> None:
    assert value(joint(), "clamp_load") == pytest.approx(682.2219 * POUND, rel=1e-3)
    assert value(joint(), "holds") == "no"  # it opens at 1.16 times the load


def summed(head: float, nut: float, hole: float, parts: list[tuple[float, float]]) -> float:
    """The give of the parts from thin rings, each as wide as the narrower cone is there."""
    length = math.fsum(thick for thick, _ in parts)
    slices, top, give = 4000, 0.0, 0.0
    for thick, modulus in parts:
        step = thick / slices
        for at in range(slices):
            depth = top + (at + 0.5) * step
            grown = 2 * math.tan(math.pi / 6) * depth
            back = 2 * math.tan(math.pi / 6) * (length - depth)
            wide = min(head + grown, nut + back)
            give += step / (modulus * math.pi / 4 * (wide**2 - hole**2))
        top += thick
    return give


@pytest.mark.parametrize(
    ("head", "nut", "parts"),
    [
        (15, 15, [(20, 200)]),
        (15, 22, [(5, 70), (30, 200), (3, 110)]),
        (40, 15, [(4, 70), (6, 200)]),  # one cone alone: the head is past the nut's
        (15, 40, [(4, 70), (6, 200)]),
    ],
)
def test_the_parts_give_what_thin_rings_do(
    head: float, nut: float, parts: list[tuple[float, float]]
) -> None:
    listed = [{"thickness": thick, "modulus": modulus} for thick, modulus in parts]
    length = math.fsum(thick for thick, _ in parts)
    answer = joint(head=head, nut=nut, hole=11, parts=listed, load_from=0, load_to=length)
    found = 1 / value(answer, "clamped_stiffness")
    assert found == pytest.approx(summed(head, nut, 11, parts), rel=1e-5)
    assert value(answer, "introduction") == pytest.approx(1, rel=1e-12)


@settings(max_examples=examples(100))
@given(
    preload=st.floats(1, 1e6),
    load=st.floats(1, 1e6),
    ends=st.tuples(st.floats(0, 52), st.floats(0, 52)).filter(lambda two: two[0] < two[1]),
)
def test_the_forces_balance(preload: float, load: float, ends: tuple[float, float]) -> None:
    """What the bolt carries is the outside load and what still presses the parts together."""
    answer = joint(preload=preload, load=load, load_from=ends[0], load_to=ends[1])
    carried, left = value(answer, "bolt_load"), value(answer, "clamp_load")
    assert carried == pytest.approx(load + left, rel=1e-9)
    assert (left == 0) == (load >= value(answer, "opens_at"))
    assert 0 <= value(answer, "share") < 1 and 0 <= value(answer, "introduction") <= 1


def test_a_joint_that_opens_is_never_safe() -> None:
    opens_at = value(joint(), "opens_at")
    for load in (opens_at, 2 * opens_at):
        answer = joint(load=load, safety=1, bolt={"proof": 1e5})
        assert value(answer, "holds") == "no"
        assert value(answer, "bolt_load") == load
        assert "The joint opens, so the bolt carries the whole load." in answer.not_shown
    assert value(joint(load=opens_at * 0.99, safety=1, bolt={"proof": 1e5}), "holds") == "yes"


@settings(max_examples=examples(200))
@given(preload=st.floats(1, 1e6))
def test_a_joint_loaded_to_just_its_opening_load_is_open(preload: float) -> None:
    strong: dict[str, object] = {"proof": 1e5}
    opens_at = value(joint(preload=preload, load=0), "opens_at")
    answer = joint(preload=preload, load=opens_at, safety=1, bolt=strong)
    assert value(answer, "holds") == "no" and value(answer, "clamp_load") == 0
    assert "The joint opens, so the bolt carries the whole load." in answer.not_shown


def test_the_depths_of_the_load_cut_both_ways() -> None:
    """Farther apart the bolt carries more; closer together the joint opens sooner."""
    near, far = joint(), joint(load_from=0, load_to=52.0192)
    assert value(far, "bolt_load") > value(near, "bolt_load")
    assert value(far, "opens_at") > value(near, "opens_at")
    assert any("closer together the joint opens sooner" in one for one in near.not_shown)


def test_the_whole_thickness_is_told_however_it_is_summed() -> None:
    """These four add up to a little more than 140.2 in floating point."""
    parts = [{"thickness": thick, "modulus": 0.001} for thick in (32.6, 58.2, 13.8, 35.6)]
    answer = joint(bolt={"stiffness": 1e12}, parts=parts, load_from=0, load_to=140.2)
    assert value(answer, "introduction") == 1
    expected = 13344.67 * (1 + 1e12 / value(answer, "clamped_stiffness"))
    assert value(answer, "opens_at") == pytest.approx(expected, rel=1e-12)


def test_a_first_depth_at_the_whole_thickness_is_refused() -> None:
    """Rounding alone may put it past the parts, where a cone is narrower than the hole."""
    parts = [{"thickness": thick, "modulus": 200} for thick in (6.9, 29.2, 39.2)]
    ends = {"load_from": 75.300000001, "load_to": 75.300000002}
    wide = {"head": 15, "nut": 11.000000000000002, "hole": 11}
    done = JOINT.calculate({**JOINT.example, "parts": parts, **ends, **wide})
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", "/inputs/load_from")]


def test_a_bolt_past_its_proof_strength_does_not_hold() -> None:
    answer = joint(load=0, bolt={"proof": 200})
    assert value(answer, "opening_safety") is None
    assert value(answer, "bolt_safety") == pytest.approx(200 * 56.65 / 13344.67, rel=1e-12)
    assert value(answer, "holds") == "no"


def test_the_bolt_is_held_against_all_it_carries() -> None:
    answer = joint()
    expected = 586 * 56.65 / value(answer, "bolt_load")
    assert value(answer, "bolt_safety") == pytest.approx(expected, rel=1e-12)
    assert value(answer, "bolt_load") > 13344.67


def test_a_bolt_far_stiffer_than_the_parts_keeps_the_digits() -> None:
    """With the load under head and nut the joint opens at preload (1 + bolt / parts)."""
    soft = [{"thickness": 100, "modulus": 0.001}]
    answer = joint(bolt={"stiffness": 1e12}, parts=soft, load_from=0, load_to=100)
    expected = 13344.67 * (1 + 1e12 / value(answer, "clamped_stiffness"))
    assert value(answer, "opens_at") == pytest.approx(expected, rel=1e-12)
    assert value(answer, "clamp_load") == pytest.approx(13344.67, rel=1e-9)


def test_a_joint_with_neither_preload_nor_load_is_not_closed() -> None:
    answer = joint(load=0, preload=0)
    assert value(answer, "bolt_safety") is None and value(answer, "holds") == "no"
    assert not any("The joint opens" in one for one in answer.not_shown)


def test_a_bolt_whose_stiffness_is_left_out_is_a_plain_rod() -> None:
    inputs = copy.deepcopy(dict(JOINT.example))
    del inputs["bolt"]["stiffness"]
    answer = JOINT.calculate(inputs).answer
    assert answer is not None
    expected = math.pi / 4 * 9.525**2 * 199.95 / 52.0192
    assert value(answer, "bolt_stiffness") == pytest.approx(expected, rel=1e-12)
    assert any("plain rod" in one for one in answer.not_shown)


@pytest.mark.parametrize(
    ("changed", "at"),
    [
        ({"hole": 9}, "/inputs/hole"),
        ({"head": 9.7409}, "/inputs/head"),
        ({"nut": 9}, "/inputs/nut"),
        ({"load_from": 31}, "/inputs/load_to"),
        ({"load_to": 53}, "/inputs/load_to"),
        ({"torque": 10}, "/inputs/preload"),
        ({"preload": None}, "/inputs/preload"),
        ({"preload": None, "torque": 10}, "/inputs/nut_factor"),
    ],
)
def test_inputs_that_do_not_fit_are_refused(changed: dict[str, object], at: str) -> None:
    inputs = {**copy.deepcopy(dict(JOINT.example)), **changed}
    done = JOINT.calculate({name: one for name, one in inputs.items() if one is not None})
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", at)]
