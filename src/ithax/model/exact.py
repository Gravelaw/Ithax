"""Exact arithmetic on parsed numbers, and the one test of whether a result fits a float.

Validation and the engines share these, so a check in the model and the engine that runs
the model cannot disagree on a number near the end of the floats (reviews of PRs #373 and
#375): a difference or product of finite floats is computed exactly, then tested once."""

from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction


def reported(exact: Fraction | None) -> float | None:
    """The float for an exact number: ``None`` for ``None``, or for one beyond the largest
    float, about 1.8e308 (review of PR #375: an incumbent of 1e-300 with a bound of 1e10).
    Every exact number an engine reports passes through here; ``tests/test_conventions.py``
    finds a ``float()`` of one anywhere else."""
    if exact is None:
        return None
    try:
        return float(exact)
    except OverflowError:
        return None


def to_float(value: int | float | Fraction) -> float | None:
    """A model number as a float, or ``None`` beyond the largest float: the one checked
    conversion of a number a model gives (reviews of PR #402, the class "a model whole
    number reaches a float conversion"). Validation reports ``None`` as E123, and every
    later pass skips that value; ``tests/test_conventions.py`` finds a bare ``float()``
    elsewhere in validation and the engine's translate layer."""
    if isinstance(value, float):
        return value
    return reported(Fraction(value))


def piece_mass(start: float, end: float, rate: float) -> Fraction:
    """The expected arrivals of one piece of an arrival rate, ``rate * (end - start)``,
    exactly: rounding ``end - start`` first can overflow where the product fits (review of
    PR #373)."""
    return Fraction(rate) * (Fraction(end) - Fraction(start))


def arrival_mass(pieces: Iterable[tuple[float, float, float]]) -> Fraction:
    """The expected arrivals per period of ``(start, end, rate)`` pieces, exactly."""
    return sum((piece_mass(*piece) for piece in pieces), Fraction(0))
