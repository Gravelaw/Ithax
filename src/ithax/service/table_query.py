"""The query parameters of ``GET /v1/runs/{rid}/tables/{name}`` (spec 3 "Endpoints"; #606):
which part of the table is asked for, and in which form."""

from __future__ import annotations

import re
from collections.abc import Mapping

from ithax.model.issues import Issue
from ithax.service.errors import MALFORMED, malformed
from ithax.service.run_table import CONVERGENCE, MAX_POINTS, MAX_TABLE_ROWS, Part
from ithax.strict_json import MAX_WHOLE

__all__ = ["TABLE_FORMATS", "asked_part"]

#: ``?format=json`` (the default) or ``csv``.
TABLE_FORMATS = ("json", "csv")
_WHOLE = re.compile(r"[0-9]{1,16}", re.ASCII)
#: The parameters that are whole numbers: the least and the most each may be.
_NUMBERS = {
    "replication": (0, MAX_WHOLE),
    "points": (1, MAX_POINTS),
    "offset": (0, MAX_WHOLE),
    "limit": (1, MAX_TABLE_ROWS),
}


def asked_part(name: str, query: Mapping[str, str]) -> tuple[str, Part]:
    """The form and the part of the table ``name`` that ``query`` asks for; 400 with E184
    listing every parameter that cannot be read."""
    form = query.get("format", "json")
    issues = []
    if form not in TABLE_FORMATS:
        issues.append(
            _issue(
                f"The query parameter 'format' is '{form}', which is not json or csv.",
                "Send ?format=json or ?format=csv, or leave it out for json.",
            )
        )
    numbers: dict[str, int] = {}
    for key, (least, most) in _NUMBERS.items():
        text = query.get(key)
        if text is None:
            continue
        if _WHOLE.fullmatch(text) is None or not least <= int(text) <= most:
            wanted = f"a whole number from {least:,} to {most:,}"
            issues.append(
                _issue(
                    f"The query parameter '{key}' is '{text}', which is not {wanted}.",
                    f"Send {wanted}, or leave it out.",
                )
            )
        else:
            numbers[key] = int(text)
    if name not in ("timeseries", CONVERGENCE) and "points" in query:
        issues.append(
            _issue(
                f"The query parameter 'points' does not go with the table '{name}'.",
                f"Leave it out: only timeseries and {CONVERGENCE} have several rows for each "
                "scenario and metric.",
            )
        )
    if name == CONVERGENCE and "replication" in query:
        issues.append(
            _issue(
                f"The query parameter 'replication' does not go with the table '{name}'.",
                "Leave it out: each of its rows is of several replications.",
            )
        )
    if issues:
        raise malformed(issues)
    return form, Part(
        scenario=query.get("scenario"),
        metric=query.get("metric"),
        replication=numbers.get("replication"),
        points=numbers.get("points"),
        offset=numbers.get("offset", 0),
        limit=numbers.get("limit"),
    )


def _issue(message: str, hint: str) -> Issue:
    return Issue(code=MALFORMED, component=None, path="", message=message, hint=hint)
