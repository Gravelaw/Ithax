"""The indexes a batch of edits finds things by, so that a batch takes time that grows with
its length and the model's size, not with their product (#701).

``Batch`` holds the model being changed and an index of each list the edits look things up
in: the components, the experiments and each experiment's scenarios by ``id``, and the
connections by their ``from`` end and by the components at their ends. A list is indexed
when an edit first needs it. After that, everything the edits add to it, remove from it or
rename in it goes through ``Batch``, which keeps its index right.

- After every edit an index holds what a new index of the model as it then stands would hold
  (``tests/properties/test_edit_index.py`` compares the two). So a change takes out what the
  index says of the old value and enters what a new index would say of the new one, read from
  the value itself, never worked out from the edit.
- An index gives what a walk of the list would: the first object with the ``id``, of several.
  What is not an object, or has an ``id`` or an end that is not text, is never found.
- A removed object stays in its list until ``settle``, since taking one out of a list moves
  all that follow it. Whatever reads a list whole or by position settles it first; ``_note``
  does for an experiment's scenarios.
- An index is known by its list. A list an edit puts in place of another (an experiment's
  ``scenarios``) is a new list, so it gets a new index.
- What reads an experiment by its position (``position``) counts those still in the list.
- The uses of the components and parameters (``Uses``) are indexed when an edit first renames
  a component or a parameter, or removes a parameter. Every change to the model's JSON is made
  inside ``changing``, or by a method here, so that the uses, and ``SchemaProblems`` for a batch
  that is applied again, are counted as they change (#717).

The objects are told apart by identity: a model read from JSON holds no object twice.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from ithax.model.catalogue import BlockType
from ithax.model.edit_parts import (
    Change,
    SchemaProblems,
    Segment,
    Uses,
    component_of,
    part,
)
from ithax.model.references import Reference, references

__all__ = ["WHOLE", "Batch", "component_of"]

Item = dict[str, Any]
#: The kind of a change that names its place from the top of the model.
WHOLE = "model"


class _Live:
    """The places of a list's items that are still in it, counted in sums over ranges (a
    Fenwick tree), so that adding, removing and finding one takes the logarithm of the length."""

    def __init__(self, items: list[Any]) -> None:
        self._sums = [0]  # the n-th: of the (n & -n) items up to the n-th
        self._places: dict[int, int] = {}
        for item in items:
            self.append(item)

    def append(self, item: object) -> None:
        place = len(self._sums)
        self._places[id(item)] = place
        total, below = 1, place - 1
        while below > place - (place & -place):
            total += self._sums[below]
            below -= below & -below
        self._sums.append(total)

    def drop(self, item: Item) -> None:
        place = self._places[id(item)]
        while place < len(self._sums):
            self._sums[place] -= 1
            place += place & -place

    def place(self, position: int) -> int | None:
        """The index in the list of the item at ``position`` among those still in it."""
        place, last = 0, len(self._sums) - 1
        for step in reversed(range(last.bit_length())):
            after = place + (1 << step)
            if after <= last and self._sums[after] <= position:
                place = after
                position -= self._sums[after]
        return place if place < last else None


class _Removals:
    """A list and the objects removed from it, which leave it when it is settled."""

    def __init__(self, items: list[Any]) -> None:
        self.items = items
        # By identity. The objects are kept, so that no new object takes the identity of one.
        self._gone: dict[int, Item] = {}
        self._settled = True
        self._live: _Live | None = None  # while it is not settled, once asked for

    def add(self, item: Item) -> None:
        self.items.append(item)
        if self._live is not None:
            self._live.append(item)

    def drop(self, item: Item) -> None:
        self._gone[id(item)] = item
        self._settled = False
        if self._live is not None:
            self._live.drop(item)

    def position(self, position: int) -> int | None:
        """The index in ``items`` of what is at ``position`` once settled, if anything is."""
        if self._settled:
            return position if position < len(self.items) else None
        if self._live is None:
            self._live = _Live(self.items)
            for item in self.items:
                if id(item) in self._gone:
                    self._live.drop(item)
        return self._live.place(position)

    def is_gone(self, item: Item) -> bool:
        return id(item) in self._gone

    def settle(self) -> None:
        if not self._settled:
            self.items[:] = [item for item in self.items if id(item) not in self._gone]
            self._settled = True
            self._live = None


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
        self.add(item)
        self._enter(item)

    def remove_first(self, ident: str) -> Item:
        item = self._take_first(ident)
        self.drop(item)
        return item

    def _take_first(self, ident: str) -> Item:
        held = self._held[ident]
        item = held.popleft()
        if not held:
            del self._held[ident]
        return item

    def rename_first(self, old: str, new: str) -> None:
        """Gives the first object with the id ``old`` the id ``new``, which no other has."""
        item = self._take_first(old)
        item["id"] = new
        self._enter(item)


class _Connections(_Removals):
    """The connections, found by their ``from`` end and by the components at their ends.

    A connection is under what its ends say now: ``_leave`` before an end is written or the
    connection is removed, ``_enter`` after. One that leads from a component to itself is under
    it once."""

    def __init__(self, items: list[Any], batch: Batch) -> None:
        super().__init__(items)
        self._batch = batch
        self._order: dict[int, int] = {}  # each connection's place in the list, by identity
        self._from: dict[str, dict[int, Item]] = {}  # by its place in the list
        self._at: dict[str, dict[int, Item]] = {}
        for item in items:
            if isinstance(item, dict):
                self._enter(item)

    def _keys(self, item: Item) -> Iterator[tuple[dict[str, dict[int, Item]], str]]:
        """Where ``item`` is held: each index, and the name it is under there."""
        start = item.get("from")
        if isinstance(start, str):
            yield self._from, start
        ends = (component_of(start), component_of(item.get("to")))
        for name in dict.fromkeys(ends):
            if name is not None:
                yield self._at, name

    def _enter(self, item: Item) -> None:
        order = self._order.setdefault(id(item), len(self._order))
        for index, name in self._keys(item):
            index.setdefault(name, {})[order] = item

    def _leave(self, item: Item) -> None:
        for index, name in self._keys(item):
            del index[name][self._order[id(item)]]
            if not index[name]:
                del index[name]

    def _write(self, item: Item, end: str, value: str) -> None:
        self._leave(item)
        with self._batch.changing("connections", item, end):
            item[end] = value
        self._enter(item)

    def _remove(self, items: Iterable[Item]) -> None:
        for item in items:
            self._leave(item)
            self.drop(item)
            self._batch.left("connections", item)

    def connect(self, start: str, to: str) -> None:
        """Leads ``start`` to ``to``: its first connection is changed and its others are
        removed; one is added when it has none."""
        by_place = self._from.get(start, {})
        held = [by_place[place] for place in sorted(by_place)]
        if held:
            self._write(held[0], "to", to)
            self._remove(held[1:])
            return
        added = {"from": start, "to": to}
        self.add(added)
        self._enter(added)
        self._batch.entered("connections", added)

    def disconnect(self, start: str) -> None:
        self._remove(list(self._from.get(start, {}).values()))

    def rename_component(self, old: str, new: str) -> None:
        """Writes ``new`` for the component ``old`` at each end that names it."""
        for item in list(self._at.get(old, {}).values()):
            for end in ("from", "to"):
                if component_of(before := item.get(end)) == old:
                    self._write(item, end, new + str(before)[len(old) :])

    def remove_component(self, ident: str) -> None:
        """Removes each connection with the component ``ident`` at an end."""
        self._remove(list(self._at.get(ident, {}).values()))


class _KeyOrder:
    """The order of an object's keys while some are renamed: a renamed key is put back in its
    place by ``settle``, once for a batch, as making the object again takes its whole length."""

    def __init__(self, held: dict[str, Any]) -> None:
        self._held = held
        self._places = {key: place for place, key in enumerate(held)}
        self._next = len(held)

    def entered(self, key: str) -> None:
        self._places[key] = self._next
        self._next += 1

    def left(self, key: str) -> None:
        del self._places[key]

    def renamed(self, old: str, new: str) -> None:
        self._places[new] = self._places.pop(old)

    def items(self) -> list[tuple[str, Any]]:
        return sorted(self._held.items(), key=lambda item: self._places[item[0]])

    def settle(self) -> None:
        items = self.items()
        self._held.clear()
        self._held.update(items)


class Batch:
    """The model a batch of edits changes, and the indexes of its lists. ``problems`` are the
    schema's, counted as the edits change them."""

    def __init__(self, model: dict[str, Any], problems: SchemaProblems | None = None) -> None:
        self.model = model
        self._notes: list[Callable[[Change], None]] = [problems.note] if problems else []
        self._uses: Uses | None = None
        self._by_id: dict[int, _ById] = {}  # by its list's identity; each keeps its list
        self._connections: _Connections | None = None
        self._parameters: _KeyOrder | None = None

    def _ids(self, items: list[Any]) -> _ById:
        found = self._by_id.get(id(items))
        if found is None:
            found = self._by_id[id(items)] = _ById(items)
        return found

    def _ends(self, connections: list[Any]) -> _Connections:
        if self._connections is None:
            self._connections = _Connections(connections, self)
        return self._connections

    def _note(
        self, kind: str, item: Item, path: tuple[Segment, ...], sign: int, *, gone: bool
    ) -> None:
        """Counts what is at ``path`` in ``item``, an entry of the model's list ``kind``."""
        if not self._notes:
            return
        if kind == "experiments" and path[:1] in ((), ("scenarios",)):
            self.settle_list(item.get("scenarios"))  # the part holds them whole
        document = item
        if kind != WHOLE:
            held: Item = (
                {"experiments": [{kind: [item]}]} if kind == "scenarios" else {kind: [item]}
            )
            above = ("experiments", 0, kind, 0) if kind == "scenarios" else (kind, 0)
            head = ("format_version", "domain")
            document = {**{key: self.model[key] for key in head if key in self.model}, **held}
            path = (*above, *path)
        change = Change(document, path, part(document, path, gone=gone), sign)
        for note in self._notes:
            note(change)

    @contextmanager
    def changing(self, kind: str, item: Item, *path: Segment, gone: bool = False) -> Iterator[None]:
        """Around a change of what is at ``path`` in ``item``, an entry of the list ``kind`` of
        the model (``"scenarios"``: of an experiment) or the model (``WHOLE``). ``gone``: it takes
        an entry out of a list."""
        self._note(kind, item, path, -1, gone=False)
        yield
        self._note(kind, item, path, 1, gone=gone)

    def entered(self, kind: str, item: Item) -> None:
        """For after ``item`` was added to the list ``kind``."""
        self._note(kind, item, (), -1, gone=True)
        self._note(kind, item, (), 1, gone=False)

    def left(self, kind: str, item: Item) -> None:
        """For after ``item`` was removed from the list ``kind``."""
        self._note(kind, item, (), -1, gone=False)
        self._note(kind, item, (), 1, gone=True)

    def _kind(self, items: list[Any]) -> str:
        named = (key for key in ("components", "experiments") if self.model.get(key) is items)
        return next(named, "scenarios")

    def first(self, items: object, ident: str) -> Item | None:
        """The first object of the list ``items`` whose ``id`` is ``ident``."""
        return self._ids(items).first(ident) if isinstance(items, list) else None

    def append(self, items: list[Any], item: Item) -> None:
        self._ids(items).append(item)
        self.entered(self._kind(items), item)

    def remove_first(self, items: list[Any], ident: str) -> None:
        """Removes the object ``first`` finds."""
        self.left(self._kind(items), self._ids(items).remove_first(ident))

    def rename_first(self, items: list[Any], old: str, new: str) -> None:
        """Gives the object ``first`` finds for ``old`` the id ``new``, which none has."""
        held = self._ids(items)
        if (item := held.first(old)) is not None:
            with self.changing(self._kind(items), item, "id"):
                held.rename_first(old, new)

    def connect(self, connections: list[Any], start: str, to: str) -> None:
        self._ends(connections).connect(start, to)

    def disconnect(self, connections: list[Any], start: str) -> None:
        self._ends(connections).disconnect(start)

    def disconnect_component(self, connections: list[Any], ident: str) -> None:
        self._ends(connections).remove_component(ident)

    def _used(self, types: Mapping[str, BlockType]) -> Uses:
        if self._uses is None:
            self.settle()
            self._uses = Uses(self.model, types)
            self._notes.append(self._uses.note)
        return self._uses

    def rename_uses(self, old: str, new: str, types: Mapping[str, BlockType]) -> None:
        """Writes ``new`` wherever the model names the component ``old``."""
        for place in self._used(types).places(old):
            with self.changing(place.kind, place.item, *place.path):
                place.rename(old, new)
        if isinstance(connections := self.model.get("connections"), list):
            self._ends(connections).rename_component(old, new)

    def rename_parameter(self, old: str, new: str, types: Mapping[str, BlockType]) -> None:
        """Gives the parameter ``old`` the id ``new``, which none has, wherever it is named."""
        uses = self._used(types)
        uses.rename_values(old, new)
        for place in uses.places(old, "parameter"):
            with self.changing(place.kind, place.item, *place.path):
                place.rename(old, new)
        parameters = self.model["parameters"]
        if self._parameters is None:
            self._parameters = _KeyOrder(parameters)
        with (
            self.changing(WHOLE, self.model, "parameters", old),
            self.changing(WHOLE, self.model, "parameters", new),
        ):
            parameters[new] = parameters.pop(old)
        self._parameters.renamed(old, new)

    def add_parameter(self, ident: str) -> None:
        """Makes the parameter ``ident``, which there is none of, with no fields yet."""
        self.model["parameters"][ident] = {}
        if self._parameters is not None:
            self._parameters.entered(ident)

    def remove_parameter(self, ident: str) -> None:
        del self.model["parameters"][ident]
        if self._parameters is not None:
            self._parameters.left(ident)

    def drop_keys(self, ident: str, types: Mapping[str, BlockType]) -> None:
        """Takes the entry for the component ``ident`` out of each object setting keyed by
        components: a distance to a place goes with the place, as a connection does. One that says
        what a block needs (the ``pools`` of a server) stays, for E124 to tell of."""
        settings = [spec for block in types.values() for spec in block.settings]
        leaving = {spec.name for spec in settings if spec.keys_refer_to and not spec.keys_needed}
        if not leaving:
            return
        for place in self._used(types).places(ident):
            if place.how == "key" and place.path[-1] in leaving:
                with self.changing(place.kind, place.item, *place.path):
                    place.drop(ident)

    def first_use(self, parameter: str, types: Mapping[str, BlockType]) -> Reference | None:
        """The first place in the model that uses ``parameter``."""
        if not self._used(types).has(parameter):
            return None
        self.settle()  # the edit is refused, which ends the batch
        found = references(self.model, types)
        named = (use for use in found if (use.kind, use.target) == ("parameter", parameter))
        return next(named, None)

    def position(self, items: object, position: int) -> int | None:
        """The index in the list ``items`` of what is at ``position`` once settled."""
        if not isinstance(items, list):
            return None
        held = self._by_id.get(id(items))
        if held is None:
            return position if position < len(items) else None
        return held.position(position)

    def settle(self) -> None:
        """Takes what was removed out of every list, for a reader of the whole model."""
        for held in self._by_id.values():
            held.settle()
        if self._connections is not None:
            self._connections.settle()
        if self._parameters is not None:
            self._parameters.settle()

    def settle_list(self, items: object) -> None:
        """Takes what was removed out of ``items``, for a reader of it by position."""
        if (held := self._by_id.get(id(items))) is not None:
            held.settle()
