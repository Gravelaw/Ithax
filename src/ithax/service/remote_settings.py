"""The remote host setting in ``settings.json`` (spec 3 "Remote host"; M22, #434).

``remote`` is ``null`` (the default: no remote host, so a ``remote`` run is refused with
E172) or an object ``{destination, python?, folder?}``: the SSH destination (``user@host``,
or an alias of the user's ``~/.ssh/config``), the Python command that runs Ithax on the
host (default ``python3``) and the folder there that holds runs while they run (default
``ithax-runs``, in the remote user's home). It names no credential: keys stay in the user's
SSH configuration (``docs/decisions/2026-12-06-remote-target-readings.md``). The service
reads it when it starts, as it reads the run settings; a value that cannot be used is
logged and read as ``null``. ``PUT /v1/settings`` checks it field by field (E184).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from ithax.runs.remote import RemoteHost, host_problem

__all__ = ["REMOTE", "REMOTE_FIELDS", "read_remote", "remote_field_problems", "remote_view"]

#: The key of the remote host in ``settings.json``.
REMOTE = "remote"

_DEFAULTS = RemoteHost(destination="")


def _problem(field: str) -> Callable[[object], str | None]:
    """The problem ``host_problem`` finds with ``field`` alone, the others at their
    defaults."""

    def check(value: object) -> str | None:
        given: dict[str, object] = {
            "destination": "host",
            "python": _DEFAULTS.python,
            "folder": _DEFAULTS.folder,
        }
        given[field] = value
        return host_problem(given["destination"], given["python"], given["folder"])

    return check


#: Each field of ``remote``, and the check that says what is wrong with a value.
REMOTE_FIELDS: Mapping[str, Callable[[object], str | None]] = {
    field: _problem(field) for field in ("destination", "python", "folder")
}

_log = logging.getLogger(__name__)


def remote_field_problems(value: object) -> list[tuple[str, str]]:
    """Each ``(field, problem)`` of a ``remote`` object, with ``""`` as the field for the
    object as a whole: not an object, an unknown key, or no ``destination``."""
    if not isinstance(value, dict):
        return [("", "it is not an object with 'destination', or null")]
    problems: list[tuple[str, str]] = []
    for key, item in value.items():
        check = REMOTE_FIELDS.get(key)
        if check is None:
            problems.append(
                (key, "it is not a field of 'remote'; its fields are " + ", ".join(REMOTE_FIELDS))
            )
        elif (problem := check(item)) is not None:
            problems.append((key, problem))
    if "destination" not in value:
        problems.append(("", "it has no 'destination'"))
    return problems


def read_remote(stored: object) -> RemoteHost | None:
    """The remote host of a ``remote`` value read from ``settings.json``; ``None`` for
    ``null``, absent, or a value that cannot be used (logged)."""
    if stored is None:
        return None
    problems = remote_field_problems(stored)
    if problems or not isinstance(stored, dict):
        _log.warning("'%s' in settings.json is not valid; no remote host is used.", REMOTE)
        return None
    return RemoteHost(
        destination=stored["destination"],
        python=stored.get("python", _DEFAULTS.python),
        folder=stored.get("folder", _DEFAULTS.folder),
    )


def remote_view(host: RemoteHost | None) -> dict[str, str] | None:
    """``remote`` as ``GET /v1/settings`` gives it: every field, or ``null``."""
    if host is None:
        return None
    return {"destination": host.destination, "python": host.python, "folder": host.folder}
