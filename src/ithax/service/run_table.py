"""A run's table within limits, for ``GET .../tables/{name}`` (#563, #561; spec 3 "Service
rules", Outside files are decoded outside the service; spec 1 "Run folder and results").

``read_run_table`` has the table read in a child process (``ithax.service.run_table_child``,
through ``bounded_child.run_child``): a damaged file can make pyarrow abort the process that
reads it, and one of a few kilobytes can decode to gigabytes. This module, which the service
imports, holds the limits and the layout, and decodes nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, TypeAlias

from ithax.model.bounded_child import ChildFailed, ChildLimits, run_child
from ithax.strict_json import is_whole, json_text, read_json

__all__ = [
    "BUSY",
    "LAYOUT",
    "MAX_TABLE_BYTES",
    "MAX_TABLE_ROWS",
    "MAX_TEXT_BYTES",
    "NOT_STARTED",
    "NO_TABLE",
    "TABLE_LIMITS",
    "CellKind",
    "UnreadableTable",
    "read_run_table",
]

_log = logging.getLogger(__name__)

#: The most rows a table may have, and the most bytes its columns may hold, uncompressed by
#: the footer's count and again as they are decoded (spec 3 ``GET .../tables/{name}``).
MAX_TABLE_ROWS = 2_000_000
MAX_TABLE_BYTES = 256 * 2**20
#: The longest text a cell may hold, in UTF-8. A run writes scenario ids, metric names and units,
#: far shorter; as Python text one long value takes several times its size (review of PR #664).
MAX_TEXT_BYTES = 4096

CellKind: TypeAlias = Literal["text", "whole", "real"]
_REPLICATIONS: dict[str, CellKind] = {
    "scenario": "text",
    "replication": "whole",
    "metric": "text",
    "value": "real",
    "unit": "text",
}
#: Spec 1 "Tables for the ``process`` domain": each table's columns, in order.
LAYOUT: Mapping[str, Mapping[str, CellKind]] = {
    "replications": _REPLICATIONS,
    "timeseries": {
        "scenario": "text",
        "replication": "whole",
        "metric": "text",
        "time_s": "real",
        "value": "real",
        "unit": "text",
    },
}

#: The most a row's column names, numbers and punctuation take as JSON, beside its texts.
_ROW_BYTES = 160
#: The child's bounds, measured in `docs/decisions/2026-12-23-run-tables-in-a-child.md`.
TABLE_LIMITS = ChildLimits(
    memory_bytes=4 * 2**30,
    wall_seconds=300.0,
    answer_bytes=MAX_TABLE_BYTES + _ROW_BYTES * MAX_TABLE_ROWS,
)

#: The refusals whose cause is known (review of PR #678): nothing is wrong with a table that
#: was never written, or that no process began to read.
NO_TABLE = "The run has no file for this table; an optimization run writes none."
NOT_STARTED = (
    "Ithax could not start the process that reads the table. Close other programs and try "
    "again; if that does not help, restart Ithax."
)
BUSY = "Ithax is still reading other files. Try again when they are done."
#: A read that failed for a cause that is not known: a damaged file and too little memory can
#: look the same, so it says both (reviews of PR #676).
CANNOT_READ = (
    "The table's file cannot be read: it is damaged, or it needs more memory than Ithax allows. "
    "Run the model again, with fewer replications if that does not help."
)


class UnreadableTable(Exception):
    """A table that cannot be read or is over a limit; its text is for the user."""


def read_run_table(path: Path, name: str, form: str, limits: ChildLimits = TABLE_LIMITS) -> bytes:
    """The table ``name`` in the Parquet file ``path`` as UTF-8 text, a JSON array for the
    ``form`` ``json`` or ``csv`` (``run_table_child.table_text``), read in a child process
    within ``limits``. ``UnreadableTable`` for anything else, any end of the child included;
    only ``ChildrenEnded``, the service's own stop, is left to raise: it says nothing of the
    table (#638)."""
    # On standard input: a path is text the user supplies, never an argument (PR #676).
    asked = json_text({"path": str(path), "name": name, "form": form}, ascii_only=True)
    try:
        answer = run_child("ithax.service.run_table_child", [], asked.encode(), limits)
    except ChildFailed as failed:
        _log.info("The table reader gave no answer (%s): %s", failed.reason, failed.details)
        if failed.reason == "time":
            raise UnreadableTable(
                f"The table took more than {limits.wall_seconds:g} s to read."
            ) from None
        known = {"start": NOT_STARTED, "busy": BUSY}
        raise UnreadableTable(known.get(failed.reason, CANNOT_READ)) from None
    line, _, text = answer.partition(b"\n")
    try:
        head = read_json(line)
        assert isinstance(head, dict)
        refused = head.get("refused")
        assert isinstance(refused, str) or (is_whole(head["bytes"]) and head["bytes"] == len(text))
    except Exception:  # an answer that is not the child's protocol
        _log.warning("The table reader's answer could not be read.", exc_info=True)
        raise UnreadableTable(CANNOT_READ) from None
    if refused is not None:
        raise UnreadableTable(refused)
    return text
