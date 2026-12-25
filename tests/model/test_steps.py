"""A shorter step for a stepped experiment (spec 5; #805, #806)."""

from fractions import Fraction

import pytest

from ithax.model.steps import MAX_SHARE, shorter_step, step_share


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
