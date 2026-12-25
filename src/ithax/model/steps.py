"""Shorter steps for a stepped experiment (spec 5 "Steps that are too long"; #805, #806).

A step is suggested as a whole share of the one the model has, so that the ``length`` and the
``record_interval`` stay whole numbers of steps (E407, E401). The shares have no prime factor
but 2 and 5, so a step written as a decimal stays one.
"""

from __future__ import annotations

import math
from fractions import Fraction

from ithax.model.exact import to_float
from ithax.model.units import UNIT_SIZES

__all__ = ["MAX_SHARE", "shorter_step", "step_in_words", "step_share", "step_unit"]

_LEADING = (1, 2, 4, 5, 10)
#: The smallest share of a step ever suggested: past it, the estimate is no guide.
MAX_SHARE = 1_000_000


def step_share(needed: float | Fraction, most: int | None = MAX_SHARE) -> int:
    """The smallest of 2, 4, 5, 10, 20, 40, 50, 100, ... that is at least ``needed``: a step
    divided by it is at least ``needed`` times shorter. It is at most ``most``, or without
    bound when ``most`` is ``None``, for a need that is exact and not an estimate."""
    scale = 1
    while most is None or scale < most:  # bound: ``scale`` grows tenfold to ``needed``
        for leading in _LEADING:
            if leading * scale > 1 and leading * scale >= needed:
                return leading * scale
        scale *= 10
    return most


def shorter_step(step: Fraction, share: int, unit: str) -> str:
    """``step`` (in ``unit``) divided by ``share``, as a quantity a person can type: "0.05 d",
    or "about 0.0333333 d" when no short decimal is equal to it."""
    exact = step / share
    number = to_float(exact)
    if number is None or number == 0 or not math.isfinite(number):
        return f"1/{share} of it"
    text = f"{number:.12g}"
    return f"{text} {unit}" if Fraction(text) == exact else f"about {number:.6g} {unit}"


def step_unit(step: Fraction) -> str:
    """The largest time unit in which ``step`` (in seconds) is a decimal of at most two
    places, so 8,640 s is in days (0.1 d) and 90 s in minutes; seconds when none is."""
    for unit in ("d", "h", "min"):
        if (step / UNIT_SIZES[unit] * 100).denominator == 1:
            return unit
    return "s"


def step_in_words(step: Fraction, unit: str) -> str:
    """``step`` (in ``unit``) as the label writes it: a unit fraction as "1/64 d", else its
    decimal (spec 5 "The method in the label")."""
    if step.numerator == 1 and step.denominator > 1:
        return f"1/{step.denominator} {unit}"
    if step.denominator == 1:
        return f"{step.numerator} {unit}"
    number = to_float(step)
    if number is None:
        raise ValueError(f"{step} is beyond the largest float")
    return f"{number!r} {unit}"
