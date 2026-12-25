"""Parts combined by groups, as a reliability block diagram and a fault tree both are (spec 5
"Reliability and maintenance"; #780): a list of parts and a list of groups, each group naming
what it combines, with one group that nothing else holds, the whole.

``arranged`` checks the names and gives the groups in an order in which each comes after what it
holds, without recursion, so that no nesting is too deep. What a group may hold twice is the
caller's rule: a fault tree shares an event, a block diagram drawn twice does not reduce.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ithax.calculators.fields import Choice, Field, Group, Name, Number, Problems, Rows
from ithax.model.issues import quoted

__all__ = ["MOST_HELD", "arranged", "groups_field"]

#: The most groups, and the most parts and groups all of them hold together.
_MOST_GROUPS = 200
MOST_HELD = 1000


def groups_field(title: str, kinds: Mapping[str, str], description: str) -> Field:
    """The input ``groups``: each an ``id``, a ``kind`` of ``kinds``, what it is ``of``, and for
    ``k_of_n`` how many are ``needed``."""
    group = Group(
        (
            Field("id", "Name", Name()),
            Field("kind", "Kind", Choice(kinds)),
            Field("of", "Made of", Rows(Name(), MOST_HELD), "The names it combines."),
            Field(
                "needed",
                "How many (k)",
                Number(1, MOST_HELD, whole=True),
                "For k out of n only.",
                required=False,
            ),
        )
    )
    return Field("groups", title, Rows(group, _MOST_GROUPS), description)


def arranged(
    parts: Sequence[Mapping[str, Any]],
    groups: Sequence[Mapping[str, Any]],
    parts_name: str,
    problems: Problems,
) -> list[Mapping[str, Any]] | None:
    """The groups from the innermost to the whole, or ``None`` with an issue: a name used twice,
    one that names nothing, a ``needed`` that does not fit, groups that hold each other, a part
    or a group that belongs to nothing, or too much held."""
    before = len(problems.issues)
    names = _names(parts, groups, parts_name, problems)
    for at, group in enumerate(groups):
        _check_group(at, group, names, problems)
    if sum(len(group["of"]) for group in groups) > MOST_HELD:
        message = f"The groups name more than {MOST_HELD:,} parts together."
        problems.add(("inputs", "groups"), message, "Work out part of the system on its own first.")
    if len(problems.issues) > before:
        return None
    return _in_order(parts, groups, parts_name, problems)


def _names(
    parts: Sequence[Mapping[str, Any]],
    groups: Sequence[Mapping[str, Any]],
    parts_name: str,
    problems: Problems,
) -> set[str]:
    names: set[str] = set()
    for where, items in ((parts_name, parts), ("groups", groups)):
        for at, item in enumerate(items):
            if item["id"] in names:
                message = f"The name {quoted(item['id'])} is used twice."
                problems.add(("inputs", where, at, "id"), message, "Give each a name of its own.")
            names.add(item["id"])
    return names


def _check_group(at: int, group: Mapping[str, Any], names: set[str], problems: Problems) -> None:
    held, needed, shown = group["of"], group["needed"], quoted(group["id"])
    for position, name in enumerate(held):
        if name not in names:
            message = f"{shown} is made of {quoted(name)}, which is not given."
            place = ("inputs", "groups", at, "of", position)
            problems.add(place, message, "Add it, or correct the name.")
    if group["kind"] == "k_of_n" and (needed is None or needed > len(held)):
        message = f"{shown} needs 'needed', a whole number from 1 to {len(held):,}."
        problems.add(
            ("inputs", "groups", at, "needed"), message, "Say how many of its parts count."
        )
    elif group["kind"] != "k_of_n" and needed is not None:
        message = f"{shown} takes no 'needed': it is not k out of n."
        problems.add(("inputs", "groups", at, "needed"), message, "Leave it out.")


def _in_order(
    parts: Sequence[Mapping[str, Any]],
    groups: Sequence[Mapping[str, Any]],
    parts_name: str,
    problems: Problems,
) -> list[Mapping[str, Any]] | None:
    """The groups sorted so that each follows what it holds, the whole last."""
    by_name = {group["id"]: group for group in groups}
    holders: dict[str, list[str]] = {}
    waits = {group["id"]: len(group["of"]) for group in groups}
    for group in groups:
        for name in group["of"]:
            holders.setdefault(name, []).append(group["id"])
    order: list[Mapping[str, Any]] = []
    ready = [part["id"] for part in parts]
    while ready:  # bound: each part and group enters once, when all it holds has
        for holder in holders.get(ready.pop(), ()):
            waits[holder] -= 1
            if waits[holder] == 0:
                order.append(by_name[holder])
                ready.append(holder)
    if len(order) < len(groups):
        name, seen = next(name for name, left in waits.items() if left > 0), set[str]()
        while name not in seen:  # bound: each group once; one that waits holds one that waits
            seen.add(name)
            name = next(held for held in by_name[name]["of"] if waits.get(held, 0) > 0)
        inside = quoted(name)
        message = f"The group {inside} is made of itself, through the groups it names."
        problems.add(("inputs", "groups"), message, "Take it out of one of them.")
        return None
    loose = [
        (where, at, item["id"])
        for where, items in ((parts_name, parts), ("groups", groups))
        for at, item in enumerate(items)
        if item["id"] not in holders and item is not order[-1]
    ]
    for where, at, name in loose:
        message = f"{quoted(name)} is in no group, and {quoted(order[-1]['id'])} is the whole."
        problems.add(("inputs", where, at), message, "Name it in a group, or take it out.")
    return None if loose else order
