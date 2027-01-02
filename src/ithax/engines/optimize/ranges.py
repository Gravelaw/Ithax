"""What one unit more of each limit is worth, and between which numbers of the limit (#1157;
spec 2 "Mathematical optimization in the model file", "What a limit is worth").

HiGHS gives both for a linear plan (its ranging, guide rule 7). Where more limits meet at the plan
than are needed to fix it, its range ends at the limit's own number on one side or on both: the
program is then solved again with that limit moved a little to each side, and what it is worth may
differ between one more and one less. A plan with whole numbers has no such ranges: it is solved
once more for each fully used limit, one unit further on."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any

from ithax.engines.optimize.highs import Ranged, Ranging
from ithax.engines.optimize.plan_check import PlanBroken
from ithax.engines.optimize.solver import (
    DEADLINE,
    INTERRUPT,
    Outcome,
    SolverStopped,
    built_for,
    capped,
    solve,
)
from ithax.engines.optimize.values import clean, is_tight
from ithax.model.model import LinearConstraint, LinearProgram
from ithax.model.planning import MADE

__all__ = ["worth"]

_log = logging.getLogger(__name__)

#: The seconds that the further solves of one plan may take in all, and the largest plan, in rows
#: and columns, whose ranges are asked for: HiGHS's ranging has no time limit of its own.
SECONDS = 5.0
LARGEST = 5_000
#: The most limits of a plan that are solved again each.
MOST_MOVED = 50
MOST_MORE = 10
#: How far a limit is moved to see what one side of it is worth, as a share of its number.
STEPS = (1e-3, 1e-5)
#: How near two numbers of one kind are taken as equal, as a share of the larger.
NEAR = 1e-6
#: The worths taken as 0, as a share of the largest of a plan, and the noise of its goal, as a
#: share of it: in large units a true worth is a small number, so neither is a number of its own.
NO_WORTH = 1e-9
NO_CHANGE = 1e-11


def worth(
    program: LinearProgram,
    outcome: Outcome,
    options: Mapping[str, object],
    stop: Callable[[], bool],
) -> dict[str, dict[str, Any]]:
    """By limit, what ``summary.json`` adds to it: for a linear plan ``range``, with ``from`` and
    ``to`` (``None`` for no end), and ``more`` and ``less`` where the two differ, and for one with
    whole numbers ``one_more``. A limit of which nothing is known is left out."""
    if outcome.status != "optimal" or outcome.objective is None:
        return {}
    until, last = time.monotonic() + SECONDS, options.get(DEADLINE)
    if isinstance(last, float):  # the run's own limit, which a found plan must not break
        until = min(until, last)

    def ended() -> bool:
        return stop() or time.monotonic() > until

    given = {**capped(options, max(0.0, until - time.monotonic())), DEADLINE: until}
    rows = [item for item in program.constraints if item.linear and not item.id.startswith(MADE)]
    if ended() or not rows:
        return {}
    found: dict[str, dict[str, Any]] = {}
    try:
        if outcome.duals is None:
            found.update(_one_more(rows, program, outcome, given, ended))
        elif len(rows) + len(program.variables) <= LARGEST:
            found.update(_ranges(rows, program, outcome, given, ended))
    except Exception:  # the plan is found and proven: what HiGHS refuses here only goes untold
        _log.warning("what the limits of a plan are worth was not found", exc_info=True)
    return found


def _one_more(
    rows: list[LinearConstraint],
    program: LinearProgram,
    outcome: Outcome,
    options: Mapping[str, object],
    stop: Callable[[], bool],
) -> Iterator[tuple[str, dict[str, Any]]]:
    tight = [item for item in rows if is_tight(outcome.slacks[item.id])]
    assert outcome.objective is not None
    for item in tight if len(tight) <= MOST_MORE else []:
        if stop():
            return
        moved = replace(item, rhs=item.rhs + 1)
        changed = tuple(moved if row is item else row for row in program.constraints)
        try:
            found = solve(
                replace(program, constraints=changed), options=options, stop=stop, probe=False
            )
        except (PlanBroken, SolverStopped):
            continue
        if found.status == "infeasible":
            yield item.id, {"one_more": None}
        elif found.status == "optimal" and found.objective is not None:
            change = found.objective - outcome.objective
            # Each goal is proven only to its gap, which may be more than one unit brings.
            doubt = (outcome.gap or 0.0) * abs(outcome.objective)
            doubt += (found.gap or 0.0) * abs(found.objective)
            if doubt <= max(abs(change), NO_CHANGE * abs(outcome.objective)):
                yield item.id, {"one_more": clean(change, outcome.objective)}


@dataclass(frozen=True)
class _Side:
    """What one more or one less is worth, and how far; nothing when no plan is there."""

    dual: float
    end: float


def _ranges(
    rows: list[LinearConstraint],
    program: LinearProgram,
    outcome: Outcome,
    options: Mapping[str, object],
    stop: Callable[[], bool],
) -> Iterator[tuple[str, dict[str, Any]]]:
    built = built_for(program)
    asked = {name: value for name, value in options.items() if name not in (DEADLINE, INTERRUPT)}
    ranging = Ranging(built.model, asked, stop)
    first = ranging.now()
    assert outcome.objective is not None and outcome.duals is not None
    if first is None or not _near(first.objective / built.cost, outcome.objective, 1e-9):
        return
    nothing = NO_WORTH * max(map(abs, first.duals))
    left = MOST_MOVED
    for item in rows:
        rhs, slack = float(item.rhs), outcome.slacks[item.id]
        if not is_tight(slack):  # worth nothing while there is room left
            reached = clean(rhs - slack if item.op == "<=" else rhs + slack, rhs)
            ends = (reached, None) if item.op == "<=" else (None, reached)
            yield item.id, {"range": dict(zip(("from", "to"), ends, strict=True))}
            continue
        row, scale = built.constraints[item.id], built.scales.get(item.id, 1.0)
        low, high = first.low[row], first.high[row]
        at = rhs * scale
        margin = NEAR * max(1.0, abs(at))
        dual = first.duals[row]
        below = _Side(dual, low) if low < at - margin else None
        above = _Side(dual, high) if high > at + margin else None
        if below is None or above is None:
            left -= 1
            if left < 0 or stop():
                continue
            try:
                below = below or _moved(ranging, row, at, -1, first)
                above = above or _moved(ranging, row, at, 1, first)
            except _Unknown:
                continue
        said = _said(below, above, at, scale, built.cost, nothing)
        # One worth is the dual told beside it, or nothing is certain.
        by = scale / built.cost
        if "more" in said or _near(dual * by, outcome.duals[item.id], nothing * abs(by)):
            yield item.id, said


class _Unknown(Exception):
    """A further solve that says nothing certain."""


def _moved(ranging: Ranging, row: int, at: float, way: int, first: Ranged) -> _Side | None:
    """What a limit is worth on one side, from a plan with it moved there; ``None`` where that
    leaves no plan. ``_Unknown`` when the goal does not change as HiGHS then says."""
    for share in STEPS:
        step = way * share * max(1.0, abs(at))
        found = ranging.moved(row, at, at + step)
        if found is None:
            continue
        end = (found.high if way > 0 else found.low)[row]
        if (end - (at + step)) * way > NEAR * abs(step) and _near(
            found.duals[row] * step,
            found.objective - first.objective,
            NO_CHANGE * abs(first.objective),
        ):
            return _Side(found.duals[row], end)
    if ranging.is_impossible:
        return None
    raise _Unknown


def _said(
    below: _Side | None,
    above: _Side | None,
    at: float,
    scale: float,
    cost: float,
    nothing: float,
) -> dict[str, Any]:
    """The two sides in the model's own numbers, as ``summary.json`` holds them."""

    def end(side: _Side | None) -> float | None:
        number = at if side is None else side.end
        return clean(number / scale, at / scale) if math.isfinite(number) else None

    found: dict[str, Any] = {"range": {"from": end(below), "to": end(above)}}
    if below is not None and above is not None and _near(below.dual, above.dual, nothing):
        return found
    for name, side in (("more", above), ("less", below)):
        found[name] = None if side is None else clean(side.dual * scale / cost)
    return found


def _near(one: float, other: float, nothing: float) -> bool:
    return abs(one - other) <= NEAR * max(abs(one), abs(other)) + nothing
