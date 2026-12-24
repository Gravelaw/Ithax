"""Solver noise and tight constraints, for both optimization adapters (#76; spec 2
"Mathematical optimization in the model file"): plain arithmetic, apart from the solver so
that the SCIP adapter uses it without loading Pyomo (#658)."""

from __future__ import annotations

import math

__all__ = ["NOISE_ULPS", "TIGHT_TOLERANCE", "clean", "is_tight"]

#: Spec 2 "Mathematical optimization in the model file": a constraint is tight when its
#: slack is at most this far from 0; at least as loose as HiGHS's default primal
#: (1e-7) and MIP (1e-6) feasibility tolerances (rule-5 reading, owner to confirm).
TIGHT_TOLERANCE = 1e-6

#: How many units in the last place (ulps) from a whole number a number is taken as
#: floating-point noise (#76): HiGHS's arithmetic leaves the product mix 1 or 2 ulps off.
#: 64 ulps is about 1.4e-14 of a value, so a fraction a model means is kept, however large
#: the value (review of PR #164: 1,000,000,000.25 is not 1,000,000,000).
NOISE_ULPS = 64


def clean(value: float, scale: float = 0.0) -> float:
    """``value`` without floating-point noise: the nearest whole number when within
    ``NOISE_ULPS`` ulps of it, an ulp taken at ``max(1, |value|, |scale|)``, where
    ``scale`` is the size of the numbers ``value`` was computed from (a slack of 5.7e-14
    is 1 ulp of its constraint's 400); otherwise ``value``. Never -0.0."""
    whole = round(value)
    if abs(value - whole) <= NOISE_ULPS * math.ulp(max(1.0, abs(value), abs(scale))):
        return float(whole)  # float(0) is 0.0, so a -0.0 becomes 0.0
    return value


def is_tight(slack: float) -> bool:
    """Whether a constraint with ``slack`` is tight: ``|slack| <= TIGHT_TOLERANCE``."""
    return abs(slack) <= TIGHT_TOLERANCE
