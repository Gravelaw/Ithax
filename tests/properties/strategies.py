"""Hostile JSON values shared by the property tests (P6; #99): numbers at and beyond the
limits of a float, NaN and infinity, and strings that have caused findings before (a lone
surrogate, ``constructor``, path fragments)."""

import copy
from collections.abc import Iterator, Sequence
from typing import Any

from hypothesis import strategies as st

EXTREME_NUMBERS = st.one_of(
    st.integers(min_value=-(10**400), max_value=10**400),
    st.floats(allow_nan=True, allow_infinity=True),
    st.sampled_from([0, -1, 10**309, 1e308, -1e308, 5e-324]),
)
HOSTILE_STRINGS = st.one_of(
    st.text(max_size=20),
    st.sampled_from(["", "\ud800", "constructor", "__proto__", "..", "C:", "\\projects"]),
)
JSON_VALUES = st.recursive(
    st.none() | st.booleans() | EXTREME_NUMBERS | HOSTILE_STRINGS,
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(HOSTILE_STRINGS, inner, max_size=4),
    max_leaves=25,
)

#: A place in a JSON document: the keys and indexes that lead to it.
Place = tuple[str | int, ...]


def all_paths(value: object, path: Place = ()) -> list[Place]:
    """Every place in ``value``, objects and arrays included, so a whole list can be replaced,
    as well as each leaf; not the document itself."""
    inner: list[Place] = []
    if isinstance(value, dict):
        inner = [p for key, item in value.items() for p in all_paths(item, (*path, key))]
    elif isinstance(value, list):
        inner = [p for at, item in enumerate(value) for p in all_paths(item, (*path, at))]
    return [path, *inner] if path else inner


def with_changes(document: object, changes: Sequence[tuple[Place, object]]) -> Any:
    """A copy of ``document`` with the value at each place replaced, in order. A change whose
    place an earlier one removed is left out; the empty place is the whole document."""
    changed: Any = copy.deepcopy(document)
    for path, value in changes:
        if not path:
            changed = value
            continue
        target = changed
        try:
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
        except (KeyError, IndexError, TypeError):
            continue
    return changed


#: What each place of a valid document is set to: each JSON kind, a text that is no number and
#: one that is empty, a number below every range and one that is not whole.
FIXED_VALUES: tuple[object, ...] = (None, "", "x", -1, 0.5, [], {})


def without(document: object, path: Place) -> Any:
    """A copy of ``document`` with the key or list item at ``path`` taken out."""
    changed: Any = copy.deepcopy(document)
    target = changed
    for key in path[:-1]:
        target = target[key]
    del target[path[-1]]
    return changed


def each_single_change(document: object) -> Iterator[tuple[str, Any]]:
    """``document`` with one place removed, or set to one of ``FIXED_VALUES``: every place and
    value in turn, never by chance; each with what was done to it."""
    for path in all_paths(document):
        yield f"{path} removed", without(document, path)
        for value in FIXED_VALUES:
            yield f"{path} set to {value!r}", with_changes(document, [(path, value)])


def each_change_beside_an_empty_list(document: object) -> Iterator[tuple[str, Any]]:
    """``each_single_change`` of ``document`` with one of its lists emptied, each list in turn:
    what a message says of a list's members is asked for only when another place is wrong too
    (#742: a table over an empty set whose ``values`` was no object)."""
    for path in all_paths(document):
        emptied = with_changes(document, [(path, [])])
        if emptied == document or not isinstance(_at(document, path), list):
            continue
        for change, changed in each_single_change(emptied):
            yield f"{path} emptied, {change}", changed


def _at(document: object, path: Place) -> object:
    found: Any = document
    for key in path:
        found = found[key]
    return found
