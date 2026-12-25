"""When a solver's number is 0 (#693). Two questions, each with one answer:

- a constraint's slack is a distance from a limit the solver itself met only within a
  tolerance, so it is judged by that tolerance (``is_tight``);
- a decision or a dual is judged beside the plan's own numbers of its kind (``noise_among``),
  since a real one may be far below 1e-6 in the model's units: 1e-7 of a unit that costs 5e9.

The interface's copy of the second is ``noiseAmong`` (``ui/src/results/display.ts``); a test
keeps the two equal. What a run stores keeps its value (spec 2: "Other values are not
rounded")."""

from __future__ import annotations

import math
from collections.abc import Iterable

__all__ = ["NOISE_FLOOR", "NOISE_SHARE", "TIGHT_TOLERANCE", "goal_noise", "is_tight", "noise_among"]

#: Spec 2 "Mathematical optimization in the model file": a constraint is tight when its
#: slack is at most this far from 0; at least as loose as HiGHS's default primal
#: (1e-7) and MIP (1e-6) feasibility tolerances (rule-5 reading, owner to confirm).
TIGHT_TOLERANCE = 1e-6

#: A number is noise at this share of the largest beside it: the large network's 4.37e-12.
NOISE_SHARE = 1e-9

#: The least that is a number at all, for a plan that holds nothing but noise.
NOISE_FLOOR = 1e-11


def is_tight(slack: float) -> bool:
    """Whether a constraint with ``slack`` is tight: ``|slack| <= TIGHT_TOLERANCE``."""
    return abs(slack) <= TIGHT_TOLERANCE


def noise_among(values: Iterable[float]) -> float:
    """The size up to which one of ``values``, a plan's decisions or its duals, reads as 0:
    ``NOISE_SHARE`` of the largest, at least ``NOISE_FLOOR``, and never more than
    ``TIGHT_TOLERANCE``, so that a decision of 0.5 beside one of 1e9 is kept."""
    largest = max((abs(value) for value in values if math.isfinite(value)), default=0.0)
    return min(TIGHT_TOLERANCE, max(NOISE_FLOOR, NOISE_SHARE * largest))


def goal_noise(decisions: Iterable[float]) -> float:
    """The size up to which the goal of a plan of ``decisions`` reads as 0. The engine has
    already taken away what is noise beside the goal's own terms, so the goal is what it
    reports, however small, unless every decision is itself noise."""
    values = list(decisions)
    noise = noise_among(values)
    return NOISE_FLOOR if all(abs(value) <= noise for value in values) else 0.0
