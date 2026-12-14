"""The ``agent`` checks of the meaning pass (spec 5 "Agent-based models"; #439).

- E402: a population's ``initial`` counts that do not sum to its ``count``, or that name a
  state it lacks; a transition whose ``from``, ``to`` or ``contact`` is not a state of its
  population.
- E111 and E110 for a population's ``states``: each is an identifier, since it names a
  measure (``<population>.<state>``), and each is given once.

A transition's ``population`` that names no population is E124 (``setting_issues``), and
its transitions' states are then not checked.
"""

from __future__ import annotations

from collections.abc import Mapping

from ithax.model.issues import Issue
from ithax.model.model import Component, Model
from ithax.model.validation._common import IDENTIFIER_PATTERN, _issue, _quote, _words

__all__ = ["agent_issues", "population_states"]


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
