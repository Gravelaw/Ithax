"""The ``agent`` checks of the meaning pass (spec 5 "Agent-based models"; #439).

- E402: a population's ``initial`` counts that do not sum to its ``count``, or that name a
  state it lacks; a transition whose ``from``, ``to`` or ``contact`` is not a state of its
  population.
- E111 and E110 for a population's ``states``: each is an identifier, since it names a
  measure (``<population>.<state>``), and each is given once.

- W207 (#806): an experiment's ``time_step`` that is long for the rates.

A transition's ``population`` that names no population is E124 (``setting_issues``), and
its transitions' states are then not checked.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from ithax.model.issues import Issue
from ithax.model.model import Component, Experiment, Model, ParamRef
from ithax.model.steps import shorter_step, step_share, step_unit
from ithax.model.units import UNIT_SIZES, Dimension, Quantity
from ithax.model.validation._common import (
    IDENTIFIER_PATTERN,
    _Case,
    _figures,
    _fits,
    _issue,
    _quote,
    _resolve,
    _words,
)

__all__ = ["LongStep", "agent_issues", "agent_step_issues", "long_step", "population_states"]

#: The largest rate times step at which a step is taken as short (spec 5 "Steps that are
#: too long"), and the room for a rate that is a float.
MAX_RATE_STEP = Fraction(1, 10)
_ROUNDING = Fraction(1, 10**9)


def population_states(component: Component) -> tuple[str, ...]:
    """A population's states, as given."""
    states = component.settings.get("states")
    return (
        tuple(item for item in states if isinstance(item, str)) if isinstance(states, tuple) else ()
    )


def agent_issues(model: Model) -> list[Issue]:
    """E402, E111 and E110 for an ``agent`` model."""
    if model.domain != "agent":
        return []
    issues: list[Issue] = []
    populations: dict[str, Component] = {}
    for index, component in enumerate(model.components):
        if component.type == "population":
            populations.setdefault(component.id, component)
            issues += _population_issues(index, component)
    for index, component in enumerate(model.components):
        if component.type == "transition":
            issues += _transition_issues(index, component, populations)
    return issues


def _population_issues(index: int, component: Component) -> list[Issue]:
    at = ("components", index, "params")
    states = population_states(component)
    issues: list[Issue] = []
    seen: set[str] = set()
    for number, state in enumerate(states):
        where = (*at, "states", number)
        if IDENTIFIER_PATTERN.fullmatch(state) is None:
            issues.append(
                _issue(
                    "E111",
                    where,
                    f"State {number + 1} of {_quote(component.id)}, {_quote(state)}, is not an "
                    "identifier: a lower-case letter, then lower-case letters, digits or '_'.",
                    "Rename the state, as in 'infected'.",
                    component.id,
                )
            )
        elif state in seen:
            issues.append(
                _issue(
                    "E110",
                    where,
                    f"The state {_quote(state)} of {_quote(component.id)} is given twice.",
                    "Give each state once.",
                    component.id,
                )
            )
        seen.add(state)
    initial = component.settings.get("initial")
    count = component.settings.get("count")
    if not states or not isinstance(initial, Mapping) or not isinstance(count, int):
        return issues  # no states is E123 ('states' needs one); nothing to check against
    for key in initial:
        if key not in seen:
            issues.append(
                _issue(
                    "E402",
                    (*at, "initial", key),
                    f"The 'initial' of {_quote(component.id)} gives a count for {_quote(key)}, "
                    f"which is not one of its 'states' ({_words(list(states))}).",
                    f"Remove {_quote(key)} from 'initial', or add it to 'states'.",
                    component.id,
                )
            )
    total = sum(value for value in initial.values() if isinstance(value, int))
    if total != count and not issues:
        issues.append(
            _issue(
                "E402",
                (*at, "initial"),
                f"The 'initial' counts of {_quote(component.id)} sum to {total}, but its "
                f"'count' is {count}.",
                "Make the counts in 'initial' add up to 'count'; a state left out has none.",
                component.id,
            )
        )
    return issues


def _transition_issues(
    index: int, component: Component, populations: Mapping[str, Component]
) -> list[Issue]:
    population = populations.get(str(component.settings.get("population")))
    if population is None:
        return []
    states = population_states(population)
    if not states:
        return []  # E123 at the population's 'states' (review of PR #500: _words([]) raised)
    issues: list[Issue] = []
    for key in ("from", "to", "contact"):
        state = component.settings.get(key)
        if isinstance(state, str) and state not in states:
            issues.append(
                _issue(
                    "E402",
                    ("components", index, "params", key),
                    f"The '{key}' of {_quote(component.id)} is {_quote(state)}, which is not a "
                    f"state of {_quote(population.id)} ({_words(list(states))}).",
                    f"Name one of the states of {_quote(population.id)}.",
                    component.id,
                )
            )
    return issues


@dataclass(frozen=True)
class LongStep:
    """The state an agent can leave fastest for an experiment's step: ``reach`` is the sum of
    the rates out of it times the step, above ``MAX_RATE_STEP``."""

    population: str
    state: str
    transitions: tuple[str, ...]
    reach: Fraction
    case: _Case
    step: Fraction

    @property
    def share(self) -> int:
        """What to divide the step by, so that ``reach`` is ``MAX_RATE_STEP`` or less."""
        return step_share(self.reach / MAX_RATE_STEP * (1 - _ROUNDING))

    @property
    def shorter(self) -> str:
        """The step to use, as a person types it: "0.05 d"."""
        unit = step_unit(self.step / self.share)
        return shorter_step(self.step / UNIT_SIZES[unit], self.share, unit)


def long_step(model: Model, experiment: Experiment) -> LongStep | None:
    """The largest rate times step of ``experiment`` over its scenarios, when it can pass
    ``MAX_RATE_STEP``; ``None`` when it cannot. A ``contact`` rate counts in full, which it
    is when every agent is in that state."""
    step = experiment.grid.time_step if experiment.grid is not None else None
    if step is None or step <= 0:
        return None
    found: LongStep | None = None
    for scenario in experiment.scenarios:
        case = _Case(scenario.set, f" in scenario {_quote(scenario.id)}" if scenario.set else "")
        leaving: dict[tuple[str, str], list[tuple[str, Fraction]]] = {}
        for item in model.components:
            rate = _rate(model, item, case)
            if rate:
                key = (str(item.settings["population"]), str(item.settings["from"]))
                leaving.setdefault(key, []).append((item.id, rate))
        for (population, state), rates in leaving.items():
            reach = step * sum((rate for _, rate in rates), Fraction(0))
            if reach > (found.reach if found else MAX_RATE_STEP * (1 + _ROUNDING)):
                names = tuple(name for name, _ in rates)
                found = LongStep(population, state, names, reach, case, step)
    return found


def _rate(model: Model, item: Component, case: _Case) -> Fraction | None:
    """A transition's rate per second in ``case``; ``None`` for another component, for one
    that leaves an agent where it is, and for a rate another check refuses."""
    settings = item.settings
    if item.type != "transition" or settings.get("from") == settings.get("to"):
        return None
    rate = settings.get("rate")
    if not isinstance(rate, Quantity | ParamRef) or not _fits(
        model, rate, "quantity", Dimension.RATE
    ):
        return None
    return Fraction(_resolve(model, rate, case))


def agent_step_issues(model: Model) -> list[Issue]:
    """W207 for each experiment of an ``agent`` model whose step is long for its rates."""
    if model.domain != "agent":
        return []
    issues: list[Issue] = []
    for index, experiment in enumerate(model.experiments):
        found = long_step(model, experiment)
        if found is None:
            continue
        issues.append(
            _issue(
                "W207",
                ("experiments", index, "time_step"),
                f"The 'time_step' of experiment {_quote(experiment.id)} is long for the "
                f"model's rates{found.case.text}: the rate out of {_quote(found.state)} of "
                f"{_quote(found.population)} ({_words(found.transitions, last='and')}) times "
                f"the step can reach {_figures(found.reach)}, above 0.1. The counts can then be "
                "far from those at a short step, and the range over the replications does not "
                "show it.",
                f"Use a 'time_step' of {found.shorter} or shorter.",
            )
        )
    return issues
