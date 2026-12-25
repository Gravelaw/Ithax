"""A calculator worked out in a child process, within limits of time and memory (spec 5 "Service
and MCP", Calculators; #780).

``calculate_in_child`` runs ``python -m ithax.calculators.child`` through
``bounded_child.run_child`` with inputs the calculator has accepted. Any end of the child but its
answer is an E413 issue that says what to do; a service that stops is ``ChildrenEnded``, as for
every child.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from ithax.calculators.answers import NO_ANSWER, Answer, Column, Table, Value
from ithax.calculators.fields import Problems
from ithax.model.bounded_child import ChildFailed, ChildLimits, run_child
from ithax.model.issues import Issue
from ithax.strict_json import json_text, read_json

__all__ = ["CALCULATOR_LIMITS", "calculate_in_child"]

_log = logging.getLogger(__name__)

#: Spec 5's bounds for a calculator that wraps an engine: 20 seconds and 1 GiB.
CALCULATOR_LIMITS = ChildLimits(memory_bytes=2**30, wall_seconds=20.0, answer_bytes=4 * 2**20)

_SMALLER = "Give fewer parts or fewer data, or work out a part of it on its own first."
_AGAIN = "Try again in a moment; if that does not help, close other programs."


def calculate_in_child(
    kind: str, inputs: object, limits: ChildLimits, problems: Problems
) -> Answer | None:
    """The answer of the calculator ``kind`` to ``inputs``; ``None`` with an issue added."""
    asked = json_text({"kind": kind, "inputs": inputs}, ascii_only=True, compact=True)
    try:
        text = run_child("ithax.calculators.child", [], asked.encode("ascii"), limits)
    except ChildFailed as failed:
        _log.info("The calculator %s gave no answer (%s): %s", kind, failed.reason, failed.details)
        message, hint = _refusal(failed, limits)
        problems.add(("inputs",), message, hint, NO_ANSWER)
        return None
    told = read_json(text)
    assert isinstance(told, dict)
    problems.issues.extend(Issue(**issue) for issue in told["issues"])
    return None if told["answer"] is None else _answer(told["answer"])


def _refusal(failed: ChildFailed, limits: ChildLimits) -> tuple[str, str]:
    if failed.reason == "busy":
        return "Nothing was worked out: Ithax is still busy with other work.", _AGAIN
    if failed.reason == "start":
        return "Nothing was worked out: Ithax could not start the process for it.", _AGAIN
    if failed.reason == "time":
        return f"This takes more than {limits.wall_seconds:g} s to work out.", _SMALLER
    return "This takes more memory than Ithax allows a calculator, or it failed.", _SMALLER


def _answer(told: Mapping[str, Any]) -> Answer:
    """The answer the child wrote (``ithax.calculators.child``: ``dataclasses.asdict``)."""
    tables = tuple(
        Table(
            table["name"],
            table["title"],
            tuple(Column(**column) for column in table["columns"]),
            tuple(tuple(row) for row in table["rows"]),
            table["chart"],
        )
        for table in told["tables"]
    )
    values = tuple(Value(**value) for value in told["values"])
    return Answer(values, tables, tuple(told["not_shown"]))
