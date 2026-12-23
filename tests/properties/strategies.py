"""Hostile JSON values shared by the property tests (P6; #99): numbers at and beyond the
limits of a float, NaN and infinity, and strings that have caused findings before (a lone
surrogate, ``constructor``, path fragments)."""

import copy
from collections.abc import Sequence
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
