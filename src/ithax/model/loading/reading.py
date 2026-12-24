"""Reading a model file's JSON (spec 1 "Validation", before the schema pass): constants,
overlong whole numbers, duplicate keys and nesting become E100 issues that name their place.
"""

from __future__ import annotations

import sys

from ithax.model.issues import Issue, issue_limit, quoted
from ithax.model.loading._common import (
    LoadResult,
)
from ithax.strict_json import MAX_DEPTH, RepeatedKeys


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
            f"The file holds a whole number with too many digits to read ({digits:,} digits).",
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


def _repeated_key_issues(problem: RepeatedKeys) -> tuple[Issue, ...]:
    """E100 for each key written twice in one object, in document order: the first ``MAX_PLACES``
    that fit in ``issue_limit``, then one E100 that counts the rest."""
    with issue_limit() as listed:
        issues = [
            Issue.at(
                "E100",
                place,
                f"The key {quoted(str(place[-1]))} is written more than once in the same object, "
                "so it is not clear which value is meant.",
                f"Keep one {quoted(str(place[-1]))} and remove the others.",
            )
            for place in problem.places
        ]
        return listed(issues + [Issue.unlisted("E100")] * (problem.count - len(issues)))
