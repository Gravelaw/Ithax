"""Reading a model file's JSON (spec 1 "Validation", before the schema pass): constants,
overlong whole numbers, duplicate keys and nesting become E100 issues that name their place.
"""

from __future__ import annotations

import sys

from ithax.model.issues import Issue, pointer
from ithax.model.loading._common import (
    LoadResult,
)
from ithax.strict_json import MAX_DEPTH, MAX_PLACES, RepeatedKeys

#: The most repeated keys named, and the most characters their places and names may come to
#: together (proposed; review of PR #688). Each place holds every key above it, so without the
#: second a few hundred kilobytes under one long key gave an answer of hundreds of megabytes.
MAX_REPEATED_LISTED = MAX_PLACES
MAX_REPEATED_TEXT = 2**16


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


def _repeated_key_issues(problem: RepeatedKeys) -> tuple[Issue, ...]:
    """E100 for each key written twice in one object, in document order, while they are within
    ``MAX_REPEATED_LISTED`` and ``MAX_REPEATED_TEXT``; then one E100 that counts the rest."""
    issues: list[Issue] = []
    text = 0
    for place in problem.places:
        name = str(place[-1])
        # Judged before the text is made: a place can be as long as the file.
        text += sum(len(str(segment)) + 1 for segment in place) + 2 * len(name)
        if text > MAX_REPEATED_TEXT:
            break
        issues.append(
            Issue(
                "E100",
                None,
                pointer(*place),
                f"The key '{name}' is written more than once in the same object, so it is not "
                "clear which value is meant.",
                f"Keep one '{name}' and remove the others.",
            )
        )
    rest = problem.count - len(issues)
    return (*issues, _rest_issue(rest, listed=bool(issues))) if rest else tuple(issues)


def _rest_issue(count: int, *, listed: bool) -> Issue:
    """E100 at the whole file for the ``count`` repeated keys that are not ``listed`` one by one,
    or for every one when none is, since the first one's place is too long to show (the others'
    may be short)."""
    if listed:
        keys = "1 more key is" if count == 1 else f"{count} more keys are"
        message = f"{keys} written more than once in the same object, and not listed here."
        hint = "Correct the keys listed, then check the file again to see the others."
    else:
        keys = "A key is" if count == 1 else f"{count} keys are"
        place = "Its place" if count == 1 else "The place of the first"
        message = (
            f"{keys} written more than once in the same object. {place} is too long to show here."
        )
        hint = "Write each key once in its object, then check the file again."
    return Issue("E100", None, "", message, hint)
