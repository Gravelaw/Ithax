"""A shorter step for a stepped experiment (spec 5; #805, #806)."""

from fractions import Fraction

import pytest

from ithax.model.steps import MAX_SHARE, shorter_step, step_in_words, step_share, step_unit
from ithax.model.units import UNIT_SIZES


@pytest.mark.parametrize(
    ("needed", "share"),
    [(0.1, 2), (2, 2), (2.1, 4), (4.5, 5), (6, 10), (11, 20), (30, 40), (Fraction(101), 200)],
)
def test_the_share_is_the_next_on_the_scale(needed: float | Fraction, share: int) -> None:
    assert step_share(needed) == share


def test_the_share_is_bounded() -> None:
    assert step_share(1e300) == step_share(MAX_SHARE) == MAX_SHARE


def test_a_shorter_step_is_written_as_a_quantity() -> None:
    assert shorter_step(Fraction(1), 20, "d") == "0.05 d"
    assert shorter_step(Fraction(1, 64), 25, "h") == "0.000625 h"
    assert shorter_step(Fraction(1, 3), 10, "d") == "about 0.0333333 d"
    assert shorter_step(Fraction(1, 10**400), 2, "d") == "1/2 of it"


@pytest.mark.parametrize(
    ("seconds", "unit", "words"),
    [
        (Fraction(8_640), "d", "1/10 d"),
        (Fraction(86_400), "d", "1 d"),
        (Fraction(3_600), "h", "1 h"),
        (Fraction(90), "min", "1.5 min"),
        (Fraction(86_400, 64), "min", "22.5 min"),
        (Fraction(1, 3), "s", "1/3 s"),
    ],
)
def test_a_step_is_written_in_the_largest_unit_with_a_short_decimal(
    seconds: Fraction, unit: str, words: str
) -> None:
    assert step_unit(seconds) == unit
    assert step_in_words(seconds / UNIT_SIZES[unit], unit) == words


def test_a_share_is_bounded_only_for_an_estimate() -> None:
    assert step_share(3e9) == MAX_SHARE
    assert step_share(3e9, most=None) == 4 * 10**9


def test_a_step_beyond_the_floats_has_no_words() -> None:
    with pytest.raises(ValueError, match="largest float"):
        step_in_words(Fraction(10**400, 3), "s")
