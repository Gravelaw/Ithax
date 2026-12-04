"""Reading a model file's JSON (spec 1 "Validation", before the schema pass): constants,
overlong whole numbers, duplicate keys and nesting become E100 issues that name their place.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from typing import Any

from ithax.model.issues import Issue, pointer
from ithax.model.loading._common import (
    LoadResult,
    Segment,
)
from ithax.strict_json import MAX_DEPTH


class _Unreadable(Exception):
    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


def _reject_constant(name: str) -> object:
    raise _Unreadable(
        f"The file holds '{name}', which is not a JSON number.",
        "Write a finite number; JSON has no NaN or Infinity.",
    )


def _parse_int(text: str) -> int:
    digits = len(text) - text.startswith("-")
    limit = sys.get_int_max_str_digits()
    if limit and digits > limit:
        raise _Unreadable(
            f"The file holds a whole number with too many digits to read ({digits} digits).",
            "Write a shorter number.",
        )
    return int(text)


def _unreadable(message: str, hint: str) -> LoadResult:
    return LoadResult(None, (Issue("E100", None, "", message, hint),))


def _too_deep() -> LoadResult:
    """E100 for a file nested past ``MAX_DEPTH`` (spec 1 "Validation"; #290)."""
    return _unreadable(
        f"The file is nested too deeply to be read: more than {MAX_DEPTH} levels of objects "
        "and arrays.",
        f"A model file may nest objects and arrays at most {MAX_DEPTH} levels deep, counting "
        "the top-level object as level 1; model files need only a few.",
    )


def _duplicate_key_issues(
    document: object, duplicates: Mapping[int, tuple[dict[str, Any], list[str]]]
) -> list[Issue]:
    """E100 for each key written twice in one object that is in the document, in document
    order (an object that a later duplicate key replaced is not in the document).

    An explicit stack, so that a deeply nested file cannot exhaust the recursion limit.
    """
    issues: list[Issue] = []
    stack: list[tuple[object, tuple[Segment, ...]]] = [(document, ())]
    while stack:
        value, at = stack.pop()
        if isinstance(value, dict):
            held, repeated = duplicates.get(id(value), (None, []))
            for key in repeated if held is value else []:
                issues.append(
                    Issue(
                        "E100",
                        None,
                        pointer(*at, key),
                        f"The key '{key}' is written more than once in the same object, so "
                        "it is not clear which value is meant.",
                        f"Keep one '{key}' and remove the others.",
                    )
                )
            stack.extend((item, (*at, key)) for key, item in reversed(list(value.items())))
        elif isinstance(value, list):
            stack.extend((item, (*at, index)) for index, item in reversed(list(enumerate(value))))
    return issues
