"""Validation issue objects (spec 1 "Validation issues").

Every problem the model layer reports to a user is one ``Issue``: a spec 1 code, its
severity, the component concerned (or ``None``), a JSON Pointer ``path``, and a
plain-language ``message`` and ``hint`` written by Ithax, never copied from an exception
(guide "Conventions", Errors).

The units layer raises errors that already carry ``code``, ``message`` and ``hint``
(``ithax.model.units.QuantityError``). The pass that calls it knows where the value sits,
and turns such an error into an issue with ``Issue.from_problem``.

One model's issues are bounded here, where they are made (#702): inside ``issue_limit`` the
text of all of them together is at most ``MAX_ISSUE_TEXT`` characters. Each path, message and
``component`` repeats names the file sets, so many issues under one long name would otherwise
cost the square of the file, in memory before any answer is made.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Literal, Protocol

__all__ = [
    "MAX_ISSUE_TEXT",
    "MAX_NAME_SHOWN",
    "MORE_ERRORS",
    "MORE_WARNINGS",
    "SCHEMA_CODES",
    "CodedProblem",
    "Issue",
    "IssueLimit",
    "Severity",
    "issue_limit",
    "pointer",
    "quoted",
]

#: The most characters the issues of one model hold together, in every ``component``, ``path``,
#: ``message`` and ``hint`` (proposed; #702): some 3,000 issues of the usual length.
MAX_ISSUE_TEXT = 2**20

#: The most characters of one name from the file that a message shows (proposed; #702). An
#: identifier has at most 64, so only a name that is itself a problem is cut; a ``path`` and a
#: ``component`` always hold it in full.
MAX_NAME_SHOWN = 200

#: The codes of a file that does not match the schema, so is not saved (spec 3 ``PUT``).
SCHEMA_CODES = frozenset({"E100", "E101"})
#: The codes of the last issue, which counts those left out, when none of them is E100 or E101:
#: at least one is an error, or all are warnings.
MORE_ERRORS = "E199"
MORE_WARNINGS = "W205"

Severity = Literal["error", "warning"]

# Spec 1: E codes are errors and W codes warnings, three digits each (E100 to E399,
# W200 to W220 in this version).
_CODE = re.compile(r"[EW][0-9]{3}")


class CodedProblem(Protocol):
    """A problem that knows its spec 1 code and how to say it, such as a ``QuantityError``."""

    @property
    def code(self) -> str: ...

    @property
    def message(self) -> str: ...

    @property
    def hint(self) -> str: ...


@dataclass(frozen=True)
class Issue:
    """One validation issue, as spec 1 "Validation issues" shows it.

    ``severity`` follows from ``code``: ``error`` for an E code, ``warning`` for a W code.
    ``path`` is a JSON Pointer (RFC 6901) into the model file; ``""`` is the whole file.
    """

    code: str
    component: str | None
    path: str
    message: str
    hint: str
    severity: Severity = field(init=False)
    #: Made after ``issue_limit`` was reached: only ``code`` and ``severity`` are kept, for the
    #: count. The end of ``issue_limit`` takes such issues out, so no answer shows one.
    left_out: bool = field(init=False, repr=False, compare=False)
    #: How many errors this issue stands for: more than one only for the last, which counts.
    errors: int = field(init=False, repr=False, compare=False)
    #: The segments ``at`` was given, kept for an issue that is left out too: a check that skips
    #: what already has an issue compares these, never the ``path``, which is then gone.
    place: tuple[str | int, ...] = field(init=False, repr=False, compare=False, default=())

    def __post_init__(self) -> None:
        if _CODE.fullmatch(self.code) is None:
            raise ValueError(f"issue code {self.code!r} is not a spec 1 code such as E100")
        if self.path and not self.path.startswith("/"):
            raise ValueError(f"issue path {self.path!r} is not a JSON Pointer")
        if not self.message or not self.hint:
            raise ValueError("an issue needs a message and hint")
        severity: Severity = "error" if self.code.startswith("E") else "warning"
        object.__setattr__(self, "severity", severity)
        object.__setattr__(self, "errors", int(severity == "error"))
        limit = _LIMIT.get()
        object.__setattr__(self, "left_out", False)
        if limit is not None and not limit.takes(self):
            self._leave_out()

    def _leave_out(self) -> None:
        texts = (("component", None), ("path", ""), ("message", ""), ("hint", ""))
        for name, value in (*texts, ("left_out", True)):
            object.__setattr__(self, name, value)

    @classmethod
    def unlisted(cls, code: str) -> Issue:
        """An issue that is only counted (``left_out``), for a problem whose place is unknown."""
        issue = cls(code, None, "", "-", "-")
        issue._leave_out()
        return issue

    @classmethod
    def at(
        cls,
        code: str,
        segments: Sequence[str | int],
        message: str,
        hint: str,
        component: str | None = None,
    ) -> Issue:
        """An issue at the place ``segments`` lead to. Past the limit the path, which can be as
        long as the file, is not made."""
        limit = _LIMIT.get()
        path = "" if limit is not None and limit.reached else pointer(*segments)
        issue = cls(code, component, path, message, hint)
        object.__setattr__(issue, "place", tuple(segments))
        return issue

    def moved(self, path: str) -> Issue:
        """This issue at ``path``: the same issue, so it is not counted a second time."""
        if self.left_out:
            return self
        there = copy.copy(self)
        object.__setattr__(there, "path", path)
        object.__setattr__(there, "place", ())
        return there

    @classmethod
    def from_problem(
        cls, problem: CodedProblem, *, where: str, path: str, component: str | None
    ) -> Issue:
        """Turn a coded problem into an issue placed in the model file.

        ``where`` names the setting in plain language, such as
        ``"the 'mean' setting of 'till'"``; the message becomes
        ``"In <where>, <problem message>"`` and the hint is the problem's own.
        """
        return cls(
            code=problem.code,
            component=component,
            path=path,
            message=f"In {where}, {problem.message}",
            hint=problem.hint,
        )

    @classmethod
    def from_found(cls, found: object) -> Issue | None:
        """The issue ``found`` holds, an object read from outside this process as ``as_dict``
        wrote it (a remote host's line, a manifest on disk), or ``None`` when it is not a
        spec 1 issue object: never an exception (#568). ``severity`` follows from the code."""
        keys = ("code", "component", "path", "message", "hint")
        if not isinstance(found, dict) or any(key not in found for key in keys):
            return None
        code, component, path, message, hint = (found[key] for key in keys)
        if not all(isinstance(text, str) for text in (code, path, message, hint)):
            return None
        if component is not None and not isinstance(component, str):
            return None
        try:
            return cls(code=code, component=component, path=path, message=message, hint=hint)
        except ValueError:  # not a spec 1 code, a pointer, or an empty message or hint
            return None

    def as_dict(self) -> dict[str, str | None]:
        """The issue as the JSON object of spec 1, keys in spec order."""
        return {
            "code": self.code,
            "severity": self.severity,
            "component": self.component,
            "path": self.path,
            "message": self.message,
            "hint": self.hint,
        }


class IssueLimit:
    """How much more text the issues of one model may hold (``issue_limit``)."""

    def __init__(self) -> None:
        self.room = MAX_ISSUE_TEXT
        #: An issue did not fit. No later one is kept either, so that those listed are the
        #: first, with none missing between them.
        self.reached = False

    def takes(self, issue: Issue) -> bool:
        """Whether ``issue`` is kept; its text is then counted."""
        if not self.reached:
            texts = (issue.component or "", issue.path, issue.message, issue.hint)
            size = sum(map(len, texts))
            if size <= self.room:
                self.room -= size
                return True
            self.reached = True
        return False


_LIMIT: ContextVar[IssueLimit | None] = ContextVar("issue_limit", default=None)


@contextmanager
def issue_limit() -> Iterator[Callable[[Iterable[Issue]], tuple[Issue, ...]]]:
    """Bound the issues made inside the ``with`` block to ``MAX_ISSUE_TEXT`` together.

    Gives the function that ends a list of them: the issues kept, up to the first one left out,
    then one that counts the rest. A block inside another one shares its limit and gives the
    issues as they are, so only the outermost counts.
    """
    if _LIMIT.get() is not None:
        yield tuple
        return
    token = _LIMIT.set(IssueLimit())
    try:
        yield _ended
    finally:
        _LIMIT.reset(token)


def _ended(issues: Iterable[Issue]) -> tuple[Issue, ...]:
    found = tuple(issues)
    first = next((at for at, issue in enumerate(found) if issue.left_out), None)
    return found if first is None else (*found[:first], _rest(found[first:], listed=first > 0))


def _rest(left_out: Sequence[Issue], *, listed: bool) -> Issue:
    """The last issue, at the whole file, for those ``left_out``. Its code keeps what they say of
    the file: it does not match the schema, it has an error, or it has only warnings."""
    codes = {issue.code for issue in left_out}
    errors = sum(issue.severity == "error" for issue in left_out)
    code = "E100" if codes & SCHEMA_CODES else MORE_ERRORS if errors else MORE_WARNINGS
    count = len(left_out)
    kind = "warning" if not errors else "error" if errors == count else "problem"
    many = f"{count:,} more {kind}{'' if count == 1 else 's'}"
    if errors and errors < count:
        many += f" ({errors:,} of them {'an error' if errors == 1 else 'errors'})"
    if listed:
        message = f"The model file has {many}, not listed here: the list would be too long."
        hint = "Correct the problems listed, then check the model again to see the others."
    else:
        many = many.replace(" more ", " ", 1)
        which = "it" if count == 1 else "the first"
        message = f"The model file has {many}, not listed here: {which} is too long to show."
        hint = "Shorten the longest names in the file, then check the model again."
    token = _LIMIT.set(None)  # this one is always shown
    try:
        rest = Issue(code, None, "", message, hint)
        object.__setattr__(rest, "errors", errors)
        return rest
    finally:
        _LIMIT.reset(token)


def quoted(name: str) -> str:
    """``name``, text the file holds, in quotes as a message shows it: its first
    ``MAX_NAME_SHOWN`` characters when it is longer."""
    return f"'{name if len(name) <= MAX_NAME_SHOWN else name[:MAX_NAME_SHOWN] + '…'}'"


def pointer(*segments: str | int) -> str:
    """A JSON Pointer (RFC 6901) from object keys and array indexes.

    ``pointer("components", 1)`` is ``"/components/1"``; no segments give ``""``, the
    whole document. ``~`` and ``/`` in a key are escaped as ``~0`` and ``~1``.
    """
    return "".join("/" + str(segment).replace("~", "~0").replace("/", "~1") for segment in segments)
