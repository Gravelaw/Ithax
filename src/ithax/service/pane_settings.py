"""The sizes of the interface's panes in ``settings.json`` (spec 3 "Service rules", Panes;
M23i, #714).

``panes`` is an object of the panes the user has changed, each ``{size?, collapsed?}``: the
size in ``rem`` of the text size (a width, or the problems list's height) within the pane's
limits, and whether the pane is collapsed, for a pane that collapses. A pane or a field left
out has its default, which the interface holds. The service stores it and does not use it.
The limits are those of ``docs/design/tokens.json`` (``tests/service/test_pane_settings.py``
holds them to it).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from ithax.strict_json import real_in

__all__ = [
    "MAX_HEIGHT_REM",
    "PANES",
    "PANE_LIMITS",
    "PaneLimits",
    "merged_panes",
    "pane_problems",
    "panes_view",
]

#: The key of the panes' sizes in ``settings.json``.
PANES = "panes"

#: The largest height stored. The interface draws at most half of the column it is in.
MAX_HEIGHT_REM = 100.0


@dataclass(frozen=True)
class PaneLimits:
    """A pane's smallest and largest size in ``rem``, and whether it collapses."""

    smallest: float
    largest: float
    collapses: bool = True


PANE_LIMITS: Mapping[str, PaneLimits] = {
    "palette": PaneLimits(11, 20),
    "side-panel": PaneLimits(17, 30),
    "problems": PaneLimits(6, MAX_HEIGHT_REM),
    "data-fit": PaneLimits(20, 36, collapses=False),
    "experiment-search": PaneLimits(18, 34),
}

_log = logging.getLogger(__name__)


def _field_problem(limits: PaneLimits, field: str, value: object) -> str | None:
    """What a field of a pane must be, when ``value`` is not that."""
    if field == "size":
        if real_in(value, limits.smallest, limits.largest) is None:
            return f"must be a number of rem from {limits.smallest:g} to {limits.largest:g}"
        return None
    if field == "collapsed" and limits.collapses:
        return None if isinstance(value, bool) else "must be true or false"
    known = "size and collapsed" if limits.collapses else "size, as this pane does not collapse"
    return f"is not a field of this pane; its fields are {known}"


def pane_problems(value: object) -> list[tuple[tuple[str, ...], str]]:
    """Each ``(keys, problem)`` of a ``panes`` value, ``keys`` leading to the part of it
    that cannot be used; none when it can be stored."""
    if not isinstance(value, dict):
        return [((), "must be an object of panes, or null")]
    problems: list[tuple[tuple[str, ...], str]] = []
    for name, pane in value.items():
        limits = PANE_LIMITS.get(name)
        if limits is None:
            problems.append(((name,), f"is not a pane; the panes are {', '.join(PANE_LIMITS)}"))
        elif not isinstance(pane, dict):
            problems.append(((name,), "must be an object of size and collapsed"))
        else:
            problems.extend(
                ((name, field), problem)
                for field, item in pane.items()
                if (problem := _field_problem(limits, field, item)) is not None
            )
    return problems


def panes_view(stored: object) -> dict[str, dict[str, object]]:
    """``panes`` as ``GET /v1/settings`` gives it: what is stored, without each part that
    cannot be used (logged), so its default applies."""
    if stored is None:
        return {}
    problems = {keys for keys, _ in pane_problems(stored)}
    if problems:
        _log.warning("'%s' in settings.json has values that are not valid; not used.", PANES)
    if not isinstance(stored, dict):
        return {}
    return {
        name: {field: item for field, item in pane.items() if (name, field) not in problems}
        for name, pane in stored.items()
        if (name,) not in problems
    }


def merged_panes(stored: object, given: Mapping[str, object]) -> dict[str, object]:
    """``panes`` once ``given``, already checked, is written: each pane it names replaces the
    stored one of that name, and the others stay. Two windows of the interface each send only
    the panes changed there, and the store's lock makes this one step, so neither undoes the
    other's (review of #714). What is stored and not an object is replaced."""
    return {**(stored if isinstance(stored, dict) else {}), **given}
