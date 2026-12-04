"""Exact numbers an engine reports as floats (review of PR #375)."""

from __future__ import annotations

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
