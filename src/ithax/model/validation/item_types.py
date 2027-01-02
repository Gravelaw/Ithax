"""The item types of a server or a sink (spec 2 "Item types"; #1164), and the interruption of
a less urgent item (spec 2 "Discipline"; #1180)."""

from __future__ import annotations

from collections.abc import Mapping

from ithax.model.issues import Issue
from ithax.model.model import Component, Model
from ithax.model.validation._common import (
    Segment,
    _issue,
    _listed,
    _number_text,
    _quote,
)
from ithax.model.validation.structure import names_not_identifiers


def item_type_issues(model: Model) -> list[Issue]:
    """- E123: no type under ``each``, or a number that an earlier type already has.
    - E111: a type's name that is not an identifier; results are named after it.
    - E121: a ``setup_after`` key that is not another of the types.
    - E122: no ``discipline`` ``priority`` beside ``interrupts``.
    """
    issues: list[Issue] = []
    for index, component in enumerate(model.components if model.domain == "process" else ()):
        types = component.settings.get("types")
        if isinstance(types, Mapping):
            each = types["each"]
            assert isinstance(each, Mapping)
            at = ("components", index, "params", "types", "each")
            issues += _each_issues(component, each, at)
        if component.settings.get("interrupts") is True:
            issues += _without_priority(component, index)
    return issues


def _without_priority(server: Component, index: int) -> list[Issue]:
    if server.settings.get("discipline") == "priority":
        return []
    return [
        _issue(
            "E122",
            ("components", index, "params", "discipline"),
            f"{_quote(server.id)} has 'interrupts', and no 'discipline' 'priority' to say which "
            "item is more urgent.",
            "Set 'discipline' to 'priority' and name the 'priority_attribute', or remove "
            "'interrupts'.",
            server.id,
        )
    ]


def _each_issues(
    component: Component, each: Mapping[str, object], at: tuple[Segment, ...]
) -> list[Issue]:
    owner = _quote(component.id)
    if not each:
        return [
            _issue(
                "E123",
                at,
                f"The 'types' of {owner} have no entry in 'each'; they need at least one type.",
                'Add a type and its number, as in {"bread": {"equals": 1}}, or remove \'types\'.',
                component.id,
            )
        ]
    issues = names_not_identifiers(component.id, f"An item type of {owner}", each, at)
    numbers: dict[float, str] = {}
    listed = _listed(list(each))  # once: there can be as many as the file is long
    for name, entry in each.items():
        assert isinstance(entry, Mapping)
        equals = entry["equals"]
        if isinstance(equals, int | float):  # not a parameter, whose value a scenario changes
            earlier = numbers.setdefault(equals, name)
            if earlier != name:
                issues.append(
                    _issue(
                        "E123",
                        (*at, name, "equals"),
                        f"The item type {_quote(name)} of {owner} is told by the number "
                        f"{_number_text(equals)}, as {_quote(earlier)} already is.",
                        "Give each type its own number.",
                        component.id,
                    )
                )
        issues += _after_issues(component, name, entry.get("setup_after"), each, listed, at)
    return issues


def _after_issues(
    component: Component,
    name: str,
    after: object,
    each: Mapping[str, object],
    listed: str,
    at: tuple[Segment, ...],
) -> list[Issue]:
    return [
        _issue(
            "E121",
            (*at, name, "setup_after", key),
            f"The 'setup_after' of the item type {_quote(name)} of {_quote(component.id)} has a "
            f"key {_quote(key)}, which is "
            + ("the type itself." if key == name else "not one of its item types."),
            "A unit that goes on with the same type needs no set-up: remove it."
            if key == name
            else f"Name the type made before, one of the item types{listed}.",
            component.id,
        )
        for key in (after if isinstance(after, Mapping) else ())
        if key == name or key not in each
    ]
