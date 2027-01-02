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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.model.catalogue import BlockType
from ithax.model.item_expressions import renamed_item
from ithax.model.references import PARAM_KEY, Kind, Reference, references
from ithax.model.schema import known_keys, problem_count
from ithax.model.sd_expressions import renamed

__all__ = ["Change", "Place", "SchemaProblems", "Uses", "component_of", "part"]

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


@dataclass
class Place:
    """What is at ``path`` in ``item``, an entry of the model's list ``kind`` (``"scenarios"``:
    of an experiment or a plan), and names a component, or a parameter where ``is_parameter``,
    as ``how`` says (``Reference.how``), ``uses`` times (a list can repeat it). Where a parameter
    stands for a value, ``item`` is that value's object: a setting can hold many."""

    kind: str
    item: dict[str, Any]
    path: tuple[str, ...]
    how: str
    is_parameter: bool = False
    uses: int = 0

    def rename(self, old: str, new: str) -> None:
        """Writes ``new`` for ``old``, which the value names."""
        *above, key = self.path
        holder = self.item
        for step in above:
            holder = holder[step]
        value = holder[key]
        if self.how == "metric":
            holder[key] = new + value[len(old) :]
        elif self.how == "expression":
            holder[key] = renamed(value, old, new, parameter=self.is_parameter)
        elif self.how in ("item expression", "condition"):
            holder[key] = renamed_item(value, old, new, condition=self.how == "condition")
        elif self.how == "item":
            holder[key] = [new if entry == old else entry for entry in value]
        elif self.how == "key":  # in its place among the keys; one that named nothing goes
            kept = ((name, item) for name, item in value.items() if name != new)
            holder[key] = {new if name == old else name: item for name, item in kept}
        else:
            holder[key] = new

    def drop(self, name: str) -> None:
        """Takes the entry for the component ``name`` out of an object keyed by components."""
        holder = self.item
        for step in self.path:
            holder = holder[step]
        del holder[name]


def _object_at(document: dict[str, Any], path: Sequence[Segment]) -> dict[str, Any]:
    """The object that ``document`` holds at ``path``."""
    held: Any = document
    for step in path:
        held = held[int(step) if isinstance(held, list) else step]
    found: dict[str, Any] = held
    return found


class Uses:
    """The places in a model that name each parameter and each component, connections apart:
    what ``references`` finds in the model as it stands. A change takes out what its part held
    before it and enters what the part holds after."""

    def __init__(self, model: dict[str, Any], types: Mapping[str, BlockType]) -> None:
        self._types = types
        # By the kind and the name of what is named, then by the identity of the entry and the
        # path in it.
        self._places: dict[tuple[str, str], dict[tuple[int, tuple[str, ...]], Place]] = {}
        self.note(Change(model, (), model, 1))

    def note(self, change: Change) -> None:
        for use in references(change.part, self._types):
            if use.how != "end":
                self._count(change, use)

    def _count(self, change: Change, use: Reference) -> None:
        kind = str(use.path[0])
        # The part's lists hold one entry; the change's path says which.
        depth = len(change.path)
        full = (*change.path[: len(use.path)], *use.path[depth:])
        path: tuple[str, ...]
        if use.how == "param":
            item, path = _object_at(change.document, full), (PARAM_KEY,)
        elif "scenarios" in full[:3]:  # an experiment's, or a plan's own (#835)
            above = full.index("scenarios")
            kind, path = "scenarios", ("set",)
            item = _object_at(change.document, full[: above + 2])
        else:
            item = change.document[kind][int(full[1])]
            # The metric, the setting, a search's variables; an object can hold several of an item.
            end = None if use.how in ("item expression", "condition") else 4
            path = tuple(map(str, full[2:end]))
        named = (use.kind, use.target)
        places = self._places.setdefault(named, {})
        found = Place(kind, item, path, use.how, use.kind == "parameter")
        place = places.setdefault((id(item), path), found)
        place.uses += change.sign
        if not place.uses:
            del places[id(item), path]
            if not places:
                del self._places[named]

    def has(self, parameter: str) -> bool:
        return ("parameter", parameter) in self._places

    def rename_values(self, old: str, new: str) -> None:
        """Writes ``new`` where the parameter ``old`` stands for a value, each found by itself: a
        setting can hold very many. The schema reads no parameter's name in a setting, so its
        count stays."""
        held = self._places.get(("parameter", old), {})
        for key, place in list(held.items()):
            if place.how == "param":
                place.item[PARAM_KEY] = new
                self._places.setdefault(("parameter", new), {})[key] = held.pop(key)
        if not held:
            self._places.pop(("parameter", old), None)

    def places(self, name: str, kind: Kind = "component") -> list[Place]:
        """The places that name the component, or the parameter, ``name`` now."""
        return list(self._places.get((kind, name), {}).values())
