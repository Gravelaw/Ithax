"""Whether an object that an extension built holds what its class says it does (#604).

A dataclass does not check its fields, so a missing comma in another package (``settings=(x)``)
would be found where the field is first read, as an error of the service. ``misshapen`` names
the first such field instead.
"""

from __future__ import annotations

import functools
import types
from collections.abc import Callable, Mapping
from dataclasses import fields, is_dataclass
from typing import Any, Literal, Union, cast, get_args, get_origin, get_type_hints

__all__ = ["misshapen"]


def misshapen(item: object) -> str | None:
    """The first field of the dataclass ``item``, or of one inside it, whose value is not of
    its declared type, as in "component_types.tank.settings"; ``None`` when all are."""
    hints = _hints(cast(Any, type(item)))
    for each in fields(cast(Any, item)):
        wrong = _wrong(getattr(item, each.name), hints[each.name])
        if wrong is not None:
            return f"{each.name}{wrong}"
    return None


@functools.cache
def _hints(kind: type) -> Mapping[str, object]:
    return get_type_hints(kind)


def _wrong(value: object, hint: object) -> str | None:
    """The place inside ``value`` that is not of the type ``hint``: "" for all of it."""
    origin, parts = get_origin(hint), get_args(hint)
    if hint is Any:
        return None
    if origin in (Union, types.UnionType):
        found = [_wrong(value, part) for part in parts]
        # The longest is of the part that fits best: "" says that nothing did.
        return None if None in found else max((place or "" for place in found), key=len)
    if origin is Literal:
        return None if value in parts else ""
    if origin is tuple:
        return _wrong_tuple(value, parts)
    if origin is Mapping:
        return _wrong_mapping(value, parts[1])
    if origin is Callable:
        return None if callable(value) else ""
    assert isinstance(hint, type)
    if not isinstance(value, hint) or (isinstance(value, bool) and hint in (int, float)):
        return ""
    inner = misshapen(value) if is_dataclass(value) else None
    return None if inner is None else f".{inner}"


def _wrong_tuple(value: object, parts: tuple[object, ...]) -> str | None:
    if not isinstance(value, tuple):
        return ""
    hints = [parts[0]] * len(value) if parts[-1] is Ellipsis else list(parts)
    if len(hints) != len(value):
        return ""
    return _first(
        {str(at): _wrong(v, hint) for at, (v, hint) in enumerate(zip(value, hints, strict=True))}
    )


def _wrong_mapping(value: object, hint: object) -> str | None:
    if not isinstance(value, Mapping) or not all(isinstance(name, str) for name in value):
        return ""
    return _first({name: _wrong(each, hint) for name, each in value.items()})


def _first(found: Mapping[str, str | None]) -> str | None:
    return next((f".{name}{place}" for name, place in found.items() if place is not None), None)
