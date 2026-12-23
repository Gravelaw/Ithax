"""What a run's child process tells the service: one JSON object per message (#565).

The service gives a child its work by pickle, as ``multiprocessing`` does; nothing comes back
that way. A child runs an engine and reads what an engine wrote, so its answer is plain data
the service checks: ``encode`` writes a ``Report`` as JSON text of at most
``MAX_REPORT_BYTES``, and ``decode`` reads it with the strict reader and refuses any other
shape. ``ithax.runs.channel`` carries them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ithax.model.issues import Issue
from ithax.strict_json import json_text, read_json, real_in

__all__ = ["MAX_REPORT_BYTES", "Kind", "Report", "UnreadableReport", "decode", "encode"]

#: The most one message may hold; a longer traceback is cut to its end.
MAX_REPORT_BYTES = 2**20
#: How much of a traceback or a progress message is sent: escaped, a character is at most 12
#: bytes, so the message stays under the limit.
_MAX_TEXT = 64 * 2**10

#: ``progress``; ``run``: a driver asks for the adapter's ``run`` in the folder ``text`` of
#: ``engine/``; ``finished``: every step ended; ``error``: ``step`` raised; ``issue``: the
#: model stopped the run with its own issue (``RunIssue``, #74).
Kind = Literal["progress", "run", "finished", "error", "issue"]
_KINDS: tuple[Kind, ...] = ("progress", "run", "finished", "error", "issue")


class UnreadableReport(ValueError):
    """A message that is not a ``Report``."""


@dataclass(frozen=True)
class Report:
    """One message: ``text`` is the progress message, the folder or the traceback, ``step``
    the step that raised (``run``, ``collect``), and ``place`` the candidate it was for."""

    kind: Kind
    fraction: float = 0.0
    text: str = ""
    step: str = ""
    issue: Issue | None = None
    place: str = ""


def encode(report: Report) -> bytes:
    """``report`` as a message; ``ValueError`` for a fraction JSON cannot hold."""
    issue = None if report.issue is None else report.issue.as_dict()
    document = {
        "kind": report.kind,
        "fraction": report.fraction,
        "text": report.text[-_MAX_TEXT:].encode("utf-8", "backslashreplace").decode("utf-8"),
        "step": report.step,
        "issue": issue,
        "place": report.place,
    }
    return json_text(document, ascii_only=True).encode("ascii")


def decode(message: bytes) -> Report:
    """The report ``message`` holds; ``UnreadableReport`` when it holds none."""
    try:
        found = read_json(message)
    except ValueError as problem:
        raise UnreadableReport(f"a report cannot be read: {problem}") from None
    return _checked(found)


def _checked(found: object) -> Report:
    if not isinstance(found, dict):
        raise UnreadableReport("a report is not an object")
    kind = next((item for item in _KINDS if item == found.get("kind")), None)
    fraction = real_in(found.get("fraction"), 0.0, 1.0)
    text, step = found.get("text"), found.get("step")
    if kind is None or fraction is None:
        raise UnreadableReport("a report has no kind, or no fraction from 0 to 1")
    place = found.get("place")
    if not (isinstance(text, str) and isinstance(step, str) and isinstance(place, str)):
        raise UnreadableReport("a report's text, step or place is not text")
    issue = None if found.get("issue") is None else _issue(found["issue"])
    if (kind == "issue") != (issue is not None):
        raise UnreadableReport("a report's issue does not fit its kind")
    return Report(kind, fraction, text, step, issue, place)


def _issue(found: object) -> Issue:
    fields = ("code", "path", "message", "hint")
    if not isinstance(found, dict) or not all(isinstance(found.get(key), str) for key in fields):
        raise UnreadableReport("a report's issue is not an issue")
    component = found.get("component")
    if not (component is None or isinstance(component, str)):
        raise UnreadableReport("a report's issue names a component that is not text")
    return Issue(component=component, **{key: found[key] for key in fields})
