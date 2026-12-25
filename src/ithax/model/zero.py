"""When a solver's number is 0 (#693): one tolerance and one test, for the engines that call a
limit fully used, the findings that write a plan in words, and the MCP answers cut to what
matters. The interface's copy is ``atZero`` (``ui/src/results/display.ts``); a test keeps the
two equal. What a run stores keeps its value (spec 2: "unrounded values")."""

from __future__ import annotations

__all__ = ["TIGHT_TOLERANCE", "at_zero"]

#: Spec 2 "Mathematical optimization in the model file": a constraint is tight when its
#: slack is at most this far from 0; at least as loose as HiGHS's default primal
#: (1e-7) and MIP (1e-6) feasibility tolerances (rule-5 reading, owner to confirm).
TIGHT_TOLERANCE = 1e-6


def at_zero(value: float) -> bool:
    """Whether a number a solver gave is 0 within its tolerance: ``|value| <= 1e-6``."""
    return abs(value) <= TIGHT_TOLERANCE
