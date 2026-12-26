"""Whether an agent run's step was short enough (spec 5 "Steps that are too long"; #1033).

The hazards are held for a whole step, so a long one lets an epidemic grow too fast. A second
set of replications at half the step cannot show it: in the epidemic template the range of the
peak over 30 replications is 13%, and a step ten times too long moves it by 12%. So each scenario
is run again with chance left out (``wellmixed.Crowd``), at its step and at half of it, and
the key numbers of the two are compared, as for a system dynamics run.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

import numpy as np

from ithax.engines.adapter import CancelToken
from ithax.engines.agent.wellmixed import Cancelled, Crowd, Population, Transition, recorded
from ithax.engines.stepped import Recorder
from ithax.engines.system_dynamics.step_check import Moved, moved

__all__ = ["TOLERANCE", "checked"]

#: How far a key number may move when the step is halved. It is more than a system dynamics run's
#: 1%: at the step W207 suggests, halving moves an epidemic's peak by up to 2.9%, and chance moves
#: it by more than that in most models.
TOLERANCE = 0.03
#: A smaller move changes no answer: half an agent, or 1% of a population of fewer than 50.
LEAST = (0.5, 0.01)
#: How often a move must be found again, with other draws, before it is laid to the step.
TRIES = 5
#: About how many points of the curves are compared.
CURVE = 1_000


def checked(
    scenario: str,
    populations: Sequence[Population],
    transitions: Sequence[Transition],
    step_s: Fraction,
    steps: int,
    warmup_steps: int,
    rng: np.random.Generator,
    cancel: CancelToken,
) -> list[Moved] | None:
    """The key numbers that halving the step moves; ``None`` when cancelled. A move
    counts when it is there with ``TRIES`` sets of draws: chance decides some answers however
    large the crowd is, as which of two equal opinions wins, and when."""
    first: list[Moved] | None = None
    for _ in range(TRIES):
        found = _compared(
            scenario, populations, transitions, step_s, steps, warmup_steps, rng, cancel
        )
        if found is None:
            return None
        again = {item.metric for item in found}
        first = found if first is None else [item for item in first if item.metric in again]
        if not first:
            break
    return first


def _compared(
    scenario: str,
    populations: Sequence[Population],
    transitions: Sequence[Transition],
    step_s: Fraction,
    steps: int,
    warmup_steps: int,
    rng: np.random.Generator,
    cancel: CancelToken,
) -> list[Moved] | None:
    """``checked`` for one set of draws. The run at the model's step is made twice, and a
    measure whose curve is not the same in both is left out."""
    runs = []
    for parts in (1, 1, 2):
        every = max(1, steps * parts // CURVE)
        try:
            model = Crowd(populations, transitions, float(step_s / parts), rng, cancel.is_set)
        except Cancelled:
            return None
        found = recorded(model, step_s / parts, every, steps * parts, warmup_steps * parts)
        if found is None:
            return None
        runs.append(found)
    run, again, half = runs
    measures = [f"{population}.{state}" for population, state in model.keys]
    chance = {name for column, name in enumerate(measures) if _apart(run, again, column)}
    least = {item.id: min(LEAST[0], LEAST[1] * item.count) for item in populations}
    return [
        item
        for item in moved(scenario, measures, run, half, tolerance=TOLERANCE)
        if item.metric.rpartition(".")[0] not in chance
        and abs(item.value - item.half) >= least[item.metric.partition(".")[0]]
    ]


def _apart(run: Recorder, again: Recorder, column: int) -> bool:
    """Whether two runs at one step differ in a measure by a third of what the check allows."""
    one, other = np.array(run.curve(column)), np.array(again.curve(column))
    return bool(np.max(np.abs(one - other)) > TOLERANCE / 3 * np.max(np.abs(one)))
