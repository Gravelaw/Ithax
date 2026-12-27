"""The product's JSON files: one encoder for what it writes and one strict reader for what it
reads back from disk (review of PR #36).

``encode_json`` gives the exact bytes the product writes: JSON indented by two spaces and
ending in a newline, in strict UTF-8, with no NaN or infinity. ``read_json`` admits a
document only when ``encode_json`` could write it back: a file changed outside the product
may hold ``NaN``, ``Infinity``, a number such as ``1e999`` (which Python reads as an
infinity) or a lone surrogate escape (``"\\ud800"``), which the standard reader takes but
which no file the product writes, and no response it sends, may hold. Such a document, like
one that is not JSON in UTF-8, raises ``UnreadableJSON``; each caller turns that into its own
coded issue for that file (an unreadable project, a run that is not a run, default
settings), never a 500.

A number read from such a file and then used in arithmetic or a comparison is taken through
``whole_in`` or ``real_in``, which declare its kind and range and give ``None`` for anything
else, a ``bool`` included; they never raise, so a whole number too large for a float (such
as ``10**400`` written out) is refused, not converted (review of PR #36). Each caller says
what ``None`` means for its field: a default for a setting, an unreadable file otherwise.

A key written twice in one object is refused only where a reader asks for it: Python keeps the
last value, and ``read_json`` does too, unless ``unique_keys`` is true. Every reader of a model
file asks (#570; ``tests/test_conventions.py`` checks it): the loader (``ithax.model.loading``)
and the store (``ithax.service.model_store``) through ``parse_json``, whose ``RepeatedKeys``
names the first places and counts them all.

The model file has its own admission (``ithax.service.model_store.admit``), built on
``encode_json``, since its issue names the place of the value.

``json_text`` is the one place JSON text is made for anything but a file: a message that
quotes a value, a line of a progress stream, a response body, an MCP request or result. It
too refuses NaN and infinity. Ruff's ``banned-api`` sends every other use of the ``json``
module here (docs/retrospective/proposed-agent-setup.md, P5; #99).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable, Iterator
from itertools import islice
from pathlib import Path
from typing import Any, TypeGuard

from ithax.files import open_read

__all__ = [
    "MAX_DEPTH",
    "MAX_JSON_DEPTH",
    "MAX_PLACES",
    "MAX_WHOLE",
    "WRAPPING_DEPTH",
    "RepeatedKeys",
    "UnreadableJSON",
    "encode_json",
    "floats_exactly",
    "is_finite_real",
    "is_number",
    "is_whole",
    "json_text",
    "nesting_depth",
    "parse_json",
    "read_json",
    "read_json_file",
    "read_json_object_file",
    "real_in",
    "too_deep",
    "whole_in",
]

#: The largest whole number a stored count, revision or size may hold: a signed 64-bit
#: integer, which every reader of the files (and SQLite) can hold.
MAX_WHOLE = 2**63 - 1


#: The deepest nesting the product reads or writes: each object or array is one level, the
#: top-level value level 1 (judge decision on #290,
#: ``docs/decisions/2026-12-03-json-nesting-limit.md``). The recursive walkers in ``src`` can
#: then rely on it (P22).
MAX_DEPTH = 64
#: The levels a message may wrap around a model: a response envelope (``{model, revision}``),
#: an engine input or a manifest embeds a model a few levels down (review of PR #302).
WRAPPING_DEPTH = 8
#: The deepest JSON ``read_json`` reads and ``encode_json`` writes: a model at ``MAX_DEPTH``
#: inside its wrapping. Model documents themselves are held to ``MAX_DEPTH`` by the loader.
MAX_JSON_DEPTH = MAX_DEPTH + WRAPPING_DEPTH


def nesting_depth(value: object, limit: int = MAX_DEPTH) -> int:
    """The nesting depth of ``value``: 0 for a scalar, 1 for an object or array of scalars,
    one more per level within. Counted with an explicit stack, never by recursion, and it
    stops at ``limit + 1`` once the depth passes ``limit``. Only objects and arrays go on the
    stack: a plan holds a hundred thousand numbers (#696)."""
    deepest = 0
    stack: list[tuple[object, int]] = [(value, 1)] if isinstance(value, dict | list) else []
    while stack:
        item, depth = stack.pop()
        deepest = max(deepest, depth)
        if deepest > limit:
            return deepest
        children = item.values() if isinstance(item, dict) else item
        assert isinstance(children, Iterable)  # an object's values, or an array
        stack.extend((child, depth + 1) for child in children if isinstance(child, dict | list))
    return deepest


def too_deep(value: object, limit: int = MAX_DEPTH) -> bool:
    """Whether ``value`` nests objects and arrays more than ``limit`` levels deep (by
    default ``MAX_DEPTH``, a model document's limit)."""
    return nesting_depth(value, limit) > limit


#: The most places ``RepeatedKeys`` holds: a file can repeat a key every few bytes, and a place
#: is as long as the key is deep (review of PR #688).
MAX_PLACES = 100


class UnreadableJSON(ValueError):
    """A JSON file the product cannot read, or could not write back."""


class RepeatedKeys(UnreadableJSON):
    """A JSON text with a key written more than once in one object. ``places`` holds the path
    of each of the first ``MAX_PLACES``, in document order, the key last. A key deeper than
    ``MAX_JSON_DEPTH`` has no place, so ``places`` is empty when every one is; nor has one inside
    a value that a later repeat of its key replaced. ``count`` counts every key that has a
    place, once for each object that repeats it."""

    def __init__(self, places: tuple[tuple[str | int, ...], ...], count: int) -> None:
        super().__init__("a key is written more than once in the same object")
        self.places = places
        self.count = count


def is_unicode(text: str) -> bool:
    """Whether ``text`` is valid Unicode: it encodes as strict UTF-8, so it holds no lone
    surrogate (a JSON escape such as ``"\\ud800"``, or a multipart charset such as UTF-7,
    can carry one). Every text a request brings in is checked with this before any other
    check that encodes it (#480)."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def all_unicode(value: object) -> bool:
    """Whether every text in ``value``, JSON content of any depth, is valid Unicode
    (``is_unicode``), its keys included. Walked without recursion."""
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str) and not is_unicode(item):
            return False
        if isinstance(item, dict):
            pending.extend((*item, *item.values()))
        elif isinstance(item, list):
            pending.extend(item)
    return True


def unicode_text(value: str | None) -> str | None:
    """``value`` when it is ``None`` or valid Unicode (``is_unicode``); ``ValueError``
    otherwise, for a request model's field validator (E184)."""
    if value is not None and not is_unicode(value):
        raise ValueError("not valid Unicode")
    return value


class TooMuchJSON(ValueError):
    """A value that as JSON would hold more than the limit it was given."""


def encode_json(value: object, limit: int | None = None) -> bytes:
    """The exact bytes the service writes for ``value``: JSON indented by two spaces and
    ending in a newline, encoded as strict UTF-8. ``ValueError`` when that is impossible:
    a NaN or an infinity, or text that is not valid Unicode (a lone surrogate such as
    ``"\\ud800"``, which a JSON escape can carry); ``UnicodeEncodeError`` is one; or nesting
    deeper than ``MAX_JSON_DEPTH``. ``TooMuchJSON`` when they would be more than ``limit``,
    raised before more is made: a small and deep value takes gigabytes indented (#1104)."""
    if too_deep(value, MAX_JSON_DEPTH):
        raise ValueError(f"the value nests more than {MAX_JSON_DEPTH} levels deep")
    try:
        encoder = json.JSONEncoder(indent=2, ensure_ascii=False, allow_nan=False)
        pieces = encoder.iterencode(value)
        text = "".join(pieces if limit is None else _within(pieces, limit)) + "\n"
    except (TypeError, RecursionError) as error:
        raise ValueError("the value cannot be written as JSON") from error
    data = text.encode("utf-8")
    if limit is not None and len(data) > limit:
        raise TooMuchJSON(f"more than {limit:,} bytes")
    return data


def _within(pieces: Iterable[str], limit: int) -> Iterator[str]:
    """``pieces``, as long as they hold at most ``limit`` characters together: a character is
    a byte or more."""
    held = 0
    for piece in pieces:
        held += len(piece)
        if held > limit:
            raise TooMuchJSON(f"more than {limit:,} bytes")
        yield piece


def json_text(value: object, *, ascii_only: bool = False, compact: bool = False) -> str:
    """``value`` as one line of JSON text: every character outside ASCII escaped when
    ``ascii_only``, and no spaces after the separators when ``compact``. ``ValueError`` for
    a NaN or an infinity, ``TypeError`` for a value JSON cannot hold."""
    separators = (",", ":") if compact else None
    return json.dumps(value, ensure_ascii=ascii_only, allow_nan=False, separators=separators)


#: The objects with a repeated key, by ``id``, each with those keys. The object is held so that
#: its id cannot be another's while the text is parsed (a value that a later repeat of its key
#: replaced would otherwise be freed).
_Repeated = dict[int, tuple[dict[str, Any], tuple[str, ...]]]


def _repeated_keys(pairs: list[tuple[str, Any]]) -> tuple[str, ...]:
    """The keys that ``pairs`` holds more than once, in the order they are repeated."""
    seen: set[str] = set()
    repeated: dict[str, None] = {}
    for key, _ in pairs:
        if key in seen:
            repeated[key] = None
        seen.add(key)
    return tuple(repeated)


def _places(document: object, repeated: _Repeated) -> Iterator[tuple[str | int, ...]]:
    """The path of each repeated key at most ``MAX_JSON_DEPTH`` levels deep. The stack holds
    one iterator a level, so its size is the depth, not the width."""
    path: list[str | int] = []
    stack: list[Iterator[tuple[str | int, object]]] = [iter([("", document)])]
    while stack:  # bound: each value of ``document`` is taken from its iterator once
        entry = next(stack[-1], None)
        if entry is None:
            stack.pop()
            if path:
                path.pop()
            continue
        key, value = entry
        if not isinstance(value, dict | list) or len(stack) > MAX_JSON_DEPTH:
            continue
        if len(stack) > 1:
            path.append(key)
        if isinstance(value, dict):
            _, keys = repeated.get(id(value), (None, ()))
            yield from ((*path, name) for name in keys)
            stack.append(iter(value.items()))
        else:
            stack.append(iter(enumerate(value)))


def parse_json(
    text: str,
    *,
    unique_keys: bool = False,
    parse_constant: Callable[[str], object] | None = None,
    parse_int: Callable[[str], int] | None = None,
) -> object:
    """``text`` parsed as the standard reader parses it, for a reader that names what is wrong
    itself: ``json.JSONDecodeError`` (a ``ValueError``) when it is not JSON, ``RecursionError``
    when it nests past the parser's limit, and no other check but, with ``unique_keys``,
    ``RepeatedKeys`` for a key written more than once in one object. Everything else reads
    through ``read_json``."""
    if not unique_keys:
        return json.loads(text, parse_constant=parse_constant, parse_int=parse_int)
    repeated: _Repeated = {}

    def make_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        made = dict(pairs)
        if len(made) != len(pairs):
            repeated[id(made)] = (made, _repeated_keys(pairs))
        return made

    document = json.loads(
        text, object_pairs_hook=make_object, parse_constant=parse_constant, parse_int=parse_int
    )
    # The object that holds a repeated key is in the document, or was replaced by a later repeat
    # of its own key, whose object is: so any repeat at all refuses the text.
    if repeated:
        places = _places(document, repeated)
        first = tuple(islice(places, MAX_PLACES))
        raise RepeatedKeys(first, len(first) + sum(1 for _ in places))
    return document


def read_json(raw: bytes, *, unique_keys: bool = False) -> object:
    """``raw`` (UTF-8, an optional byte order mark) as a JSON document that ``encode_json``
    can write back, nested at most ``MAX_JSON_DEPTH`` levels; ``UnreadableJSON`` otherwise. Of a
    key written twice in one object the last value is kept, or with ``unique_keys`` the document
    is refused. The ``RecursionError`` catch stays as a backstop for text nested past the
    parser's limit."""
    try:
        document = parse_json(raw.decode("utf-8-sig"), unique_keys=unique_keys)
        # Not ``encode_json``: indented, a small and deep document takes gigabytes (#825).
        if too_deep(document, MAX_JSON_DEPTH):
            raise ValueError
        json_text(document, compact=True).encode("utf-8")
    except (ValueError, RecursionError):
        raise UnreadableJSON("not a JSON document the product can write back") from None
    return document


#: The bytes of a file's limit for each value that it may hold (``read_json_file``; proposed):
#: what the product writes has more, with its keys.
BYTES_A_VALUE = 16


def read_json_file(path: Path, limit: int | None = None) -> object:
    """``read_json`` of the file at ``path``; ``OSError`` when it cannot be read. One of more
    than ``limit`` bytes is ``UnreadableJSON``, and is not read further, and so is one of more
    than ``limit / BYTES_A_VALUE`` values: a file of empty lists takes fifty times its size in
    memory (#825). For what is read from a project's folder, which may come from anyone."""
    with open_read(path) as file:
        raw = file.read() if limit is None else file.read(limit + 1)
    if limit is not None and (reason := over_limit(raw, limit)) is not None:
        raise UnreadableJSON(reason)
    return read_json(raw)


def over_limit(raw: bytes, limit: int) -> str | None:
    """Why ``read_json_file`` does not read ``raw`` with ``limit``; ``None`` when it does."""
    if len(raw) > limit:
        return f"more than {limit:,} bytes"
    if raw.count(b",") + raw.count(b"[") + raw.count(b"{") > limit // BYTES_A_VALUE:
        return f"more than {limit // BYTES_A_VALUE:,} values"
    return None


def is_whole(value: object) -> TypeGuard[int]:
    """Whether ``value`` is a JSON integer: an ``int`` that is not a ``bool`` (``True`` is an
    ``int`` in Python, but not a JSON number)."""
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: object) -> TypeGuard[int | float]:
    """Whether ``value`` is a JSON number: an ``int`` or a ``float``, not a ``bool``."""
    return isinstance(value, int | float) and not isinstance(value, bool)


def is_finite_real(value: object) -> TypeGuard[int | float]:
    """Whether ``value`` is a finite JSON number. An ``int`` is always finite and is never
    converted to a float, so a whole number above about 1.8e308 (``10**309``) is admitted
    rather than overflowing."""
    return is_whole(value) or (isinstance(value, float) and math.isfinite(value))


def floats_exactly(value: int | float) -> bool:
    """Whether a float holds the JSON number ``value`` exactly (#259): always for a float; for
    a whole number, when it converts without overflow to a float equal to it (every whole
    number up to 2**53 in size, and larger ones a float can write, such as 2**60)."""
    if isinstance(value, float):
        return True
    try:
        return int(float(value)) == value
    except OverflowError:
        return False


def as_float(value: int | float) -> float:
    """The JSON number ``value`` as a float; without end for a whole number too large for one,
    which ``float`` raises on (#1102)."""
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def whole_in(value: object, minimum: int, maximum: int) -> int | None:
    """``value`` when it is a whole number (a JSON integer, not a ``bool`` or a float) from
    ``minimum`` to ``maximum``; otherwise ``None``."""
    if not is_whole(value):
        return None
    return value if minimum <= value <= maximum else None


def real_in(
    value: object, minimum: float, maximum: float, *, above_minimum: bool = False
) -> float | None:
    """``value`` as a float when it is a finite number (a JSON integer or float, not a
    ``bool``) from ``minimum`` (excluded when ``above_minimum``) to ``maximum``; otherwise
    ``None``. The range is checked before any conversion, so a whole number too large for a
    float is refused rather than raising."""
    if not is_number(value):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    low_ok = value > minimum if above_minimum else value >= minimum
    if not (low_ok and value <= maximum):
        return None
    return float(value)


def read_json_object_file(path: Path, limit: int | None = None) -> dict[str, Any]:
    """``read_json_file`` of a file that must hold a JSON object; ``UnreadableJSON`` when
    it holds anything else, ``OSError`` when it cannot be read."""
    document = read_json_file(path, limit)
    if not isinstance(document, dict):
        raise UnreadableJSON("not a JSON object")
    return document
