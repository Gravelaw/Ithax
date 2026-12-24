"""The indexes a batch of edits finds things by, so that a batch takes time that grows with
its length and the model's size, not with their product (#701).

``Batch`` holds the model being changed and an index of each list the edits look things up
in: the components, the experiments and each experiment's scenarios by ``id``, and the
connections by their ``from`` end and by the components at their ends. A list is indexed
when an edit first needs it. After that, everything the edits add to it, remove from it or
rename in it goes through ``Batch``, which keeps its index right.

- An index gives what a walk of the list would: the first object with the ``id``, of several.
  What is not an object, or has an ``id`` or an end that is not text, is never found.
- A removed object stays in its list until ``settle``, since taking one out of a list moves
  all that follow it. Whatever reads a list whole or by position settles it first.
- An index is known by its list. A list an edit puts in place of another (an experiment's
  ``scenarios``) is a new list, so it gets a new index.
- A rename rewrites the connections' ends in place, so it drops their index
  (``forget_connections``). The rename walks the whole model in any case.

The objects are told apart by identity: a model read from JSON holds no object twice.
"""

from __future__ import annotations

from collections import deque
from typing import Any

__all__ = ["Batch", "component_of"]

Item = dict[str, Any]


def component_of(end: object) -> str | None:
    """The component part of a connection end ``<id>.<port>``, or ``None`` for an end
    without a dot or that is not text."""
    if not isinstance(end, str):
        return None
    name, dot, _ = end.partition(".")
    return name if dot else None


class _Removals:
    """A list and the objects removed from it, which leave it when it is settled."""

    def __init__(self, items: list[Any]) -> None:
        self.items = items
        # By identity. The objects are kept, so that no new object takes the identity of one.
        self._gone: dict[int, Item] = {}
        self._settled = True

    def drop(self, item: Item) -> None:
        self._gone[id(item)] = item
        self._settled = False

    def is_gone(self, item: Item) -> bool:
        return id(item) in self._gone

    def settle(self) -> None:
        if not self._settled:
            self.items[:] = [item for item in self.items if id(item) not in self._gone]
            self._settled = True


class _ById(_Removals):
    """A list whose objects are found by their ``id``."""

    def __init__(self, items: list[Any]) -> None:
        super().__init__(items)
        self._held: dict[str, deque[Item]] = {}  # in the list's order
        for item in items:
            self._enter(item)

    def _enter(self, item: object) -> None:
        if isinstance(item, dict) and isinstance(ident := item.get("id"), str):
            self._held.setdefault(ident, deque()).append(item)

    def first(self, ident: str) -> Item | None:
        held = self._held.get(ident)
        return held[0] if held else None

    def append(self, item: Item) -> None:
        self.items.append(item)
        self._enter(item)

    def remove_first(self, ident: str) -> None:
        self.drop(self._held[ident].popleft())

    def rename_first(self, old: str, new: str) -> None:
        """Gives the first object with the id ``old`` the id ``new``, which no other has."""
        item = self._held[old].popleft()
        item["id"] = new
        self._enter(item)


class _Connections(_Removals):
    """The connections, found by their ``from`` end and by the components at their ends.

    An entry is not taken out when its connection is removed or gets another ``to``; it is
    checked when it is read, and each is read once."""

    def __init__(self, items: list[Any]) -> None:
        super().__init__(items)
        self._from: dict[str, list[Item]] = {}  # in the list's order
        self._at: dict[str, list[Item]] = {}
        for item in items:
            if isinstance(item, dict):
                self._enter(item)

    def _enter(self, item: Item) -> None:
        start = item.get("from")
        if isinstance(start, str):
            self._from.setdefault(start, []).append(item)
        self._enter_at(start, item)
        self._enter_at(item.get("to"), item)

    def _enter_at(self, end: object, item: Item) -> None:
        name = component_of(end)
        if name is not None:
            self._at.setdefault(name, []).append(item)

    def connect(self, start: str, to: str) -> None:
        """Leads ``start`` to ``to``: its first connection is changed and its others are
        removed; one is added when it has none."""
        held = [item for item in self._from.pop(start, ()) if not self.is_gone(item)]
        if not held:
            added = {"from": start, "to": to}
            self.items.append(added)
            self._enter(added)
            return
        first, *others = held
        first["to"] = to
        self._from[start] = [first]
        self._enter_at(to, first)
        for item in others:
            self.drop(item)

    def disconnect(self, start: str) -> None:
        for item in self._from.pop(start, ()):
            self.drop(item)

    def remove_component(self, ident: str) -> None:
        """Removes each connection with the component ``ident`` at an end."""
        for item in self._at.pop(ident, ()):
            if ident in (component_of(item.get("from")), component_of(item.get("to"))):
                self.drop(item)


class Batch:
    """The model a batch of edits changes, and the indexes of its lists."""

    def __init__(self, model: dict[str, Any]) -> None:
        self.model = model
        self._by_id: dict[int, _ById] = {}  # by its list's identity; each keeps its list
        self._connections: _Connections | None = None

    def _ids(self, items: list[Any]) -> _ById:
        found = self._by_id.get(id(items))
        if found is None:
            found = self._by_id[id(items)] = _ById(items)
        return found

    def _ends(self, connections: list[Any]) -> _Connections:
        if self._connections is None:
            self._connections = _Connections(connections)
        return self._connections

    def first(self, items: object, ident: str) -> Item | None:
        """The first object of the list ``items`` whose ``id`` is ``ident``."""
        return self._ids(items).first(ident) if isinstance(items, list) else None

    def append(self, items: list[Any], item: Item) -> None:
        self._ids(items).append(item)

    def remove_first(self, items: list[Any], ident: str) -> None:
        """Removes the object ``first`` finds."""
        self._ids(items).remove_first(ident)

    def rename_first(self, items: list[Any], old: str, new: str) -> None:
        """Gives the object ``first`` finds for ``old`` the id ``new``, which none has."""
        self._ids(items).rename_first(old, new)

    def connect(self, connections: list[Any], start: str, to: str) -> None:
        self._ends(connections).connect(start, to)

    def disconnect(self, connections: list[Any], start: str) -> None:
        self._ends(connections).disconnect(start)

    def disconnect_component(self, connections: list[Any], ident: str) -> None:
        self._ends(connections).remove_component(ident)

    def forget_connections(self) -> None:
        """For after their ends were changed in place; they are settled."""
        self._connections = None

    def settle(self) -> None:
        """Takes what was removed out of every list, for a reader of the whole model."""
        for held in self._by_id.values():
            held.settle()
        if self._connections is not None:
            self._connections.settle()

    def settle_list(self, items: object) -> None:
        """Takes what was removed out of ``items``, for a reader of it by position."""
        if (held := self._by_id.get(id(items))) is not None:
            held.settle()
