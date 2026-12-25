"""The one root finder of the calculators (build guide rule 7; spec 5 "Statistics, quality and
money"): SciPy's bracketing method, on a bracket the calculator states."""

from __future__ import annotations

from collections.abc import Callable

__all__ = ["root_between"]


def root_between(function: Callable[[float], float], low: float, high: float) -> float | None:
    """Where the continuous ``function`` is 0, from ``low`` to ``high``; ``None`` when it has one
    sign at both, so that no root is known to lie between. ``function`` gives finite numbers."""
    from scipy.optimize import brentq

    if (function(low) > 0) == (function(high) > 0) and function(low) and function(high):
        return None
    return float(brentq(function, low, high, xtol=1e-14, rtol=1e-14, maxiter=1000))
