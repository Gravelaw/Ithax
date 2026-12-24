"""Which selection a search uses after its search stage, and the KN run when it applies
(owner decision D1; judge decisions on #300 and #301,
``docs/decisions/2026-12-03-ranking-and-selection-rule.md`` and
``2026-12-03-constrained-search-selection.md``).

The rule, from facts the model already gives:

| ``indifference_zone`` | constraints | settings compared | selection |
|---|---|---|---|
| absent | any | any | the top-three confirmation, no guarantee |
| given | present | any | the top-three confirmation, no guarantee: constraints |
| given | none | 2 to 500 | KN on common random numbers, Theorem 1's guarantee |
| given | none | 1, or over 500 | the top-three confirmation, no guarantee |

KN cut short (an undefined objective in a replication, or ``KN_REPLICATION_CAP``) falls back
to the top-three confirmation, with no guarantee. The compared settings are every search
candidate whose search-stage mean objective is defined; KN's first stage is ``n0`` fresh
replications of each, numbered from ``first``, and each later round runs ``n0`` more
replications of every survivor ahead of KN's decisions, which still take one replication at
a time in replication order (reading, ``docs/decisions/2026-12-04-kn-in-the-search.md``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from ithax.runs.selection import KN

__all__ = [
    "KN_REPLICATION_CAP",
    "MAX_COMPARED",
    "KnOutcome",
    "Reason",
    "Selection",
    "run_kn",
    "selection_entry",
    "selection_reason",
]

#: KN's cost limit on the number of settings compared (Kim and Nelson 2003, 3.5).
MAX_COMPARED = 500
#: KN is cut short once a survivor has had this many KN replications, or 10 x n0 if more
#: (reading, ``docs/decisions/2026-12-04-kn-in-the-search.md``): a zone far too small for
#: the noise makes KN's own limit, max N_i + 1, astronomically large.
KN_REPLICATION_CAP = 1000

#: Why a selection gives no guarantee.
Reason = Literal[
    "no_indifference_zone",
    "constraints",
    "too_many_settings",
    "too_few_settings",
    "stopped_early",
    "replication_cap",
    "sketch_preview",
]

#: Runs ``count`` replications of the compared setting ``key`` from replication ``first`` and
#: returns its objective value in each replication, or ``None`` when the run was cancelled.
Runner = Callable[[int, int, int], Mapping[int, float] | None]


@dataclass(frozen=True)
class Selection:
    """How a search chose its best: ``procedure`` ``kn`` or ``top_three``, whether the
    Theorem 1 guarantee holds, the indifference zone δ (SI, ``None`` when absent), the
    experiment's confidence 1 - alpha, how many settings were compared, why there is no
    guarantee, and the candidate KN selected."""

    procedure: Literal["kn", "top_three"]
    guarantee: bool
    indifference_zone: float | None
    confidence: float
    compared: int
    reason: Reason | None
    selected: int | None = None
    #: The settings still in contention when KN stopped at its replication cap, by
    #: candidate number (``replication_cap`` only).
    in_contention: tuple[int, ...] = ()
    #: The cap KN stopped at, replications per setting (``replication_cap`` only).
    cap: int | None = None


@dataclass(frozen=True)
class KnOutcome:
    """KN's selection, or ``cancelled``, or ``None`` with neither when it was cut short;
    ``capped`` when it stopped at ``cap`` with ``in_contention`` left."""

    selected: int | None
    cancelled: bool = False
    capped: bool = False
    in_contention: tuple[int, ...] = ()
    cap: int | None = None


def selection_reason(zone: float | None, constrained: bool, compared: int) -> Reason | None:
    """Why the rule gives no guarantee, or ``None`` when KN applies."""
    if zone is None:
        return "no_indifference_zone"
    if constrained:
        return "constraints"
    if compared > MAX_COMPARED:
        return "too_many_settings"
    if compared < 2:
        return "too_few_settings"
    return None


def _ordered(values: Mapping[int, float], first: int, count: int) -> list[float] | None:
    """The values of replications ``first`` to ``first + count - 1`` in order, or ``None``
    when one is missing or not finite (an undefined objective)."""
    row = [values.get(rep, math.nan) for rep in range(first, first + count)]
    return row if all(math.isfinite(value) for value in row) else None


def _first_stage(
    keys: Sequence[int], first: int, n0: int, sign: float, run: Runner
) -> dict[int, list[float]] | KnOutcome:
    """KN's first stage: every observation is used, so any undefined one cuts KN short."""
    stage: dict[int, list[float]] = {}
    for key in keys:
        values = run(key, first, n0)
        if values is None:
            return KnOutcome(None, cancelled=True)
        row = _ordered(values, first, n0)
        if row is None:
            return KnOutcome(None)
        stage[key] = [sign * value for value in row]
    return stage


def _round(kn: KN, values: Mapping[int, Mapping[int, float]], first: int, count: int) -> bool:
    """Feeds KN the round's replications ``first`` to ``first + count - 1`` one at a time,
    stopping once it selects; ``False`` when an observation it consumes is undefined. An
    undefined value it never reaches is not used (review of #367)."""
    for rep in range(first, first + count):
        if kn.selected is not None:
            return True
        step = {key: values[key].get(rep, math.nan) for key in kn.survivors}
        try:
            kn.observe(step)
        except ValueError:  # an undefined objective: KN cannot use it
            return False
    return True


def run_kn(
    keys: Sequence[int],
    first: int,
    n0: int,
    delta: float,
    alpha: float,
    maximize: bool,
    run: Runner,
) -> KnOutcome:
    """KN over the settings ``keys`` (at least two), largest mean best when ``maximize``,
    smallest otherwise. Each round runs ``n0`` more replications of every survivor, the
    last round only up to the cap, so KN never observes past ``cap`` (review of #367)."""
    sign = 1.0 if maximize else -1.0
    stage = _first_stage(keys, first, n0, sign, run)
    if isinstance(stage, KnOutcome):
        return stage
    try:
        kn = KN(stage, delta, alpha)
    except ValueError:  # h2 S2 / delta2 beyond a float: the zone is too small for the data
        return KnOutcome(None)
    cap = max(KN_REPLICATION_CAP, 10 * n0)
    while kn.selected is None:  # bound: r rises each round and the cap ends it
        if kn.r >= cap:
            return KnOutcome(None, capped=True, in_contention=kn.survivors, cap=cap)
        start, count = first + kn.r, min(n0, cap - kn.r)
        values: dict[int, dict[int, float]] = {}
        for key in kn.survivors:
            found = run(key, start, count)
            if found is None:
                return KnOutcome(None, cancelled=True)
            values[key] = {rep: sign * value for rep, value in found.items()}
        if not _round(kn, values, start, count):
            return KnOutcome(None)
    return KnOutcome(kn.selected)


#: The plain-words reason after "No correct-selection guarantee: " (condition 6 of #300).
_REASON_TEXT: Mapping[Reason, str] = {
    "no_indifference_zone": "the search gives no indifference zone.",
    "constraints": "this search has constraints. The constraints were checked on the "
    "confirmed averages.",
    "too_many_settings": f"more than {MAX_COMPARED:,} settings were compared.",
    "too_few_settings": "fewer than two settings had a defined objective.",
    "stopped_early": "the selection procedure stopped early.",
    "replication_cap": "the selection procedure stopped at its replication limit.",
    "sketch_preview": "this is a sketch preview; run at Standard fidelity for one.",
}


def _capped_statement(selection: Selection) -> str:
    """KN stopped at its cap before one setting was left (orchestrator's condition on the
    cap, 2026-12-04): which settings were left, that there is no guarantee, and what helps."""
    left = selection.in_contention
    names = ", ".join(str(index) for index in left)
    return (
        f"No correct-selection guarantee: the selection procedure stopped at its limit of "
        f"{selection.cap:,} replications per setting with {len(left):,} settings still in "
        f"contention (candidates {names}, numbered from 0, the starting values), so the best "
        "shown is from the usual confirmation of the best search averages, not a KN "
        "selection. A larger indifference zone lets it finish."
    )


def statement(selection: Selection, unit: str) -> str:
    """What the result may claim (judge decision on #300, condition 6): Theorem 1 over the
    settings compared, never "within δ of the best" or "optimal"."""
    if selection.reason == "replication_cap":
        return _capped_statement(selection)
    if not selection.guarantee or selection.indifference_zone is None:
        reason = selection.reason or "stopped_early"
        return f"No correct-selection guarantee: {_REASON_TEXT[reason]}"
    zone = f"{selection.indifference_zone:.6g} {unit}".strip()
    return (
        f"Compared {selection.compared:,} settings. If one of them is truly better than every "
        f"other by at least {zone}, this method picks it at least "
        f"{selection.confidence * 100:.6g}% of the time. This assumes replication results "
        "are roughly normal."
    )


def selection_entry(selection: Selection, unit: str) -> dict[str, Any]:
    """``summary.json``'s ``search.selection`` (condition 8 of #300): ``{procedure,
    guarantee, indifference_zone, confidence, compared, reason, statement}``,
    ``indifference_zone`` in SI units or ``null``."""
    return {
        "procedure": selection.procedure,
        "guarantee": selection.guarantee,
        "indifference_zone": selection.indifference_zone,
        "confidence": selection.confidence,
        "compared": selection.compared,
        "reason": selection.reason,
        "in_contention": list(selection.in_contention),
        "statement": statement(selection, unit),
    }
