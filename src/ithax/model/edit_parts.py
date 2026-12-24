"""What one edit changes, as a small document, for what is counted over a whole model while a
batch of edits changes it (#717).

``part`` gives the model with nothing in it but the place an edit changes and what stands
right beside that place. Its size is the edit's, not the model's. Two things are counted in
it, before the change and after: the schema's problems (``SchemaProblems``) and the uses of
each parameter (``Uses``). Both are sums over the places of a model, so the count of the
whole model changes by the difference of the two. ``ithax.model.edit_index.Batch`` makes the
parts and tells what counts of each.
"""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.model.catalogue import BlockType
from ithax.model.references import Reference, references
from ithax.model.schema import known_keys, problem_count
from ithax.model.sd_expressions import renamed

__all__ = ["Change", "SchemaProblems", "Uses", "component_of", "part"]

Segment = str | int
#: The depth of a component's settings in a model: ``components/<n>/params``.
_SETTINGS = 3


def component_of(end: object) -> str | None:
    """The component part of a connection end ``<id>.<port>``, or ``None`` for an end
    without a dot or that is not text."""
    if not isinstance(end, str):
        return None
    name, dot, _ = end.partition(".")
    return name if dot else None


def _beside(holder: dict[str, Any], segment: Segment, *, alone: bool) -> dict[str, Any]:
    """The other keys of ``holder`` that a rule about its key ``segment`` can read: those the
    format names, and two of the rest, which tell a last unknown key, and a parameter's use (an
    object of one key), from one of several. What lists and objects among them hold is left out."""
    if alone:
        return {}
    known = known_keys()
    named = (key for key in known if key in holder and key != segment)
    rest = itertools.islice((key for key in holder if key not in known and key != segment), 2)
    return {key: _emptied(holder[key]) for key in (*named, *rest)}


def _emptied(value: object) -> object:
    return {} if isinstance(value, dict) else [] if isinstance(value, list) else value


def part(
    document: dict[str, Any], path: Sequence[Segment], *, gone: bool = False
) -> dict[str, Any]:
    """``document`` with only what is at ``path``, and beside each step to it (``_beside``). A
    list holds only the entry on the path. ``gone``: the path's last entry has left its list,
    where another now stands."""
    whole: dict[str, Any] = {}
    holder: Any = whole
    key: Segment = ""
    value: Any = document
    for depth, segment in enumerate(path):
        if isinstance(value, list):
            at = int(segment)
            if at >= len(value) or (gone and depth == len(path) - 1):
                value = []
                break
            holder[key] = kept = [None]
            holder, key, value = kept, 0, value[at]
        else:
            alone = depth == _SETTINGS and path[0] == "components"
            named = _beside(value, segment, alone=alone)
            if segment not in value:
                value = named
                break
            holder[key] = named
            holder, key, value = named, segment, value[segment]
    holder[key] = value
    found: dict[str, Any] = whole[""]
    return found


@dataclass(frozen=True)
class Change:
    """One side of a change, before it (``sign`` -1) or after it (1): ``part`` of the
    ``document`` at ``path``."""

    document: dict[str, Any]
    path: tuple[Segment, ...]
    part: dict[str, Any]
    sign: int


class SchemaProblems:
    """How many problems the schema pass finds in a model; none when it passes."""

    def __init__(self, model: dict[str, Any]) -> None:
        self.count = problem_count(model)

    def note(self, change: Change) -> None:
        self.count += change.sign * problem_count(change.part)


@dataclass(frozen=True)
class _Place:
    """The value ``holder[key]``, which names a component as ``how`` says (``Reference.how``)."""

    holder: dict[str, Any]
    key: str
    how: str

    def rename(self, old: str, new: str) -> bool:
        """Names ``new`` where it names ``old``; whether it did."""
        before = after = self.holder.get(self.key)
        if self.how == "metric":
            if component_of(before) == old:
                after = new + str(before)[len(old) :]
        elif isinstance(before, list):
            after = [new if item == old else item for item in before]
        elif self.how == "expression":
            after = renamed(before, old, new) if isinstance(before, str) else before
        elif before == old:
            after = new
        self.holder[self.key] = after
        return bool(after != before)


class Uses:
    """The uses of a model's parameters, counted, and the places that name each component,
    connections apart.

    A place is not taken out when its value is changed or removed: it is checked when it is
    read. A value taken out of the model is no longer seen by anyone, so renaming in it is
    harmless."""

    def __init__(self, model: dict[str, Any], types: Mapping[str, BlockType]) -> None:
        self._types = types
        self._parameters: Counter[str] = Counter()
        self._places: dict[str, dict[tuple[int, str], _Place]] = {}
        self.note(Change(model, (), model, 1))

    def note(self, change: Change) -> None:
        for use in references(change.part, self._types):
            if use.kind == "parameter":
                self._parameters[use.target] += change.sign
            elif use.how != "end" and change.sign > 0:
                self._enter(change, use)

    def _enter(self, change: Change, use: Reference) -> None:
        depth = 2 if use.how == "metric" else _SETTINGS
        holder: Any = change.document
        for at in range(depth):
            # The part's lists hold one entry; the change's path says which.
            step = change.path[at] if at < len(change.path) else use.path[at]
            holder = holder[int(step) if isinstance(holder, list) else step]
        place = _Place(holder, str(use.path[depth]), use.how)
        self._places.setdefault(use.target, {})[id(holder), place.key] = place

    def has(self, parameter: str) -> bool:
        return self._parameters[parameter] > 0

    def rename_component(self, old: str, new: str) -> None:
        for at, place in self._places.pop(old, {}).items():
            if place.rename(old, new):
                self._places.setdefault(new, {})[at] = place
