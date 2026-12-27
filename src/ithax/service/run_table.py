"""A run's table within limits, for ``GET .../tables/{name}`` (#563, #561; spec 3 "Service
rules", Outside files are decoded outside the service; spec 1 "Run folder and results").

``read_run_table`` has the table read in a child process (``ithax.service.run_table_child``,
through ``bounded_child.run_child``): a damaged file can make pyarrow abort the process that
reads it, and one of a few kilobytes can decode to gigabytes. A table is asked for whole or in
part (``Part``), so that a long run's can be read by pages and drawn thinned; ``write_run_csv``
has the CSV written to a file, of any number of rows (#606). This module, which the service
imports, holds the limits and the layout, and decodes nothing.
"""

from __future__ import annotations

import errno
import logging
import tempfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import IO, Literal, TypeAlias

from ithax.model.bounded_child import ChildFailed, ChildLimits, run_child
from ithax.strict_json import json_text, read_json

__all__ = [
    "BUSY",
    "CONVERGENCE",
    "CONVERGENCE_COLUMNS",
    "LAYOUT",
    "MAX_CSV_BYTES",
    "MAX_POINTS",
    "MAX_TABLE_BYTES",
    "MAX_TABLE_ROWS",
    "MAX_TEXT_BYTES",
    "NOT_STARTED",
    "NO_ROOM",
    "NO_TABLE",
    "TABLE_LIMITS",
    "WHOLE",
    "CellKind",
    "Part",
    "UnreadableTable",
    "read_run_table",
    "write_run_csv",
]

_log = logging.getLogger(__name__)

#: The most rows answered as JSON, and the most bytes their columns may hold, uncompressed by
#: the footer's count and again as they are decoded (spec 3 ``GET .../tables/{name}``).
MAX_TABLE_ROWS = 2_000_000
MAX_TABLE_BYTES = 256 * 2**20
#: The most bytes the columns of a table written as CSV may hold: it goes to a file, not into
#: memory, so its rows are not limited (#606).
MAX_CSV_BYTES = 4 * 2**30
#: The most rows of each series that ``Part.points`` may ask for.
MAX_POINTS = 10_000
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
#: The columns of ``CONVERGENCE``, in order.
CONVERGENCE_COLUMNS = (
    *("scenario", "metric", "replications", "n"),
    *("mean", "half_width", "unit"),
)

#: The table that is made from ``replications`` when it is asked for, never stored (#269).
CONVERGENCE = "convergence"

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
NO_TABLE = "The run has no file for this table; a run of a model solved once writes none."
NOT_STARTED = (
    "Ithax could not start the process that reads the table. Close other programs and try "
    "again; if that does not help, restart Ithax."
)
BUSY = "Ithax is still reading other files. Try again when they are done."
NO_ROOM = (
    "There is not enough room on the disk for the table's CSV file. Free some room and try again."
)
#: Why there is no folder for a temporary file.
NO_FOLDER = "no folder for temporary files has room, or Ithax may not write to any of them"
#: What the child ends with when the disk has no room even to say so.
NO_ROOM_STATUS = 3
#: The longest first line of an answer: a refusal is one or two sentences.
_HEAD_BYTES = 1 << 16
#: A read that failed for a cause that is not known: a damaged file and too little memory can
#: look the same, so it says both (reviews of PR #676).
CANNOT_READ = (
    "The table's file cannot be read: it is damaged, or it needs more memory than Ithax allows. "
    "Run the model again, with fewer replications if that does not help."
)


@dataclass(frozen=True)
class Part:
    """Which rows of a table are asked for, in the order the table has them: those of one
    ``scenario``, ``replication`` or ``metric``; of these, at most ``points`` of each series,
    evenly spread with its first and last (one point is the last); and of what is left, ``limit``
    rows from ``offset`` on. ``None`` asks for no limit. ``confidence`` is that of the run, which
    ``CONVERGENCE`` is worked out at."""

    scenario: str | None = None
    replication: int | None = None
    metric: str | None = None
    points: int | None = None
    offset: int = 0
    limit: int | None = None
    confidence: float | None = None


#: The whole table.
WHOLE = Part()


def is_full(failed: BaseException) -> bool:
    """Whether ``failed`` says that the disk, or the user's part of it, is full."""
    return isinstance(failed, OSError) and failed.errno in (errno.ENOSPC, errno.EDQUOT)


class UnreadableTable(Exception):
    """A table that cannot be read or is over a limit; its text is for the user."""


def read_run_table(
    path: Path, name: str, part: Part = WHOLE, limits: ChildLimits = TABLE_LIMITS
) -> bytes:
    """The ``part`` of the table ``name`` in the Parquet file ``path`` as a JSON array in UTF-8
    (``run_table_child.table_text``), read in a child process within ``limits``.
    ``UnreadableTable`` for anything else, any end of the child included; only
    ``ChildrenEnded``, the service's own stop, is left to raise: it says nothing of the table
    (#638)."""
    line, _, text = _asked_of_child(path, name, "json", part, limits).partition(b"\n")
    if _head(line).get("bytes") != len(text):
        _log.warning("The table reader's answer is not as long as it says.")
        raise UnreadableTable(CANNOT_READ)
    return text


def write_run_csv(
    path: Path, name: str, part: Part = WHOLE, limits: ChildLimits = TABLE_LIMITS
) -> IO[bytes]:
    """The ``part`` of the table as CSV, in a temporary file positioned at its start, which the
    caller closes: the child writes it a batch of rows at a time, so neither process holds it.
    ``UnreadableTable`` and ``ChildrenEnded`` as ``read_run_table``."""
    try:
        written = tempfile.TemporaryFile()
    except OSError as failed:
        # Python tries every folder for temporary files itself, and does not say what each lacks.
        cause = failed.strerror if failed.errno != errno.ENOENT else NO_FOLDER
        why = f"Ithax could not make a temporary file for the table's CSV: {cause}."
        raise UnreadableTable(NO_ROOM if is_full(failed) else why) from failed
    try:
        _asked_of_child(path, name, "csv", part, limits, written)
        written.seek(0)
        _head(written.readline(_HEAD_BYTES))
    except BaseException:
        written.close()
        raise
    return written


def _asked_of_child(
    path: Path,
    name: str,
    form: str,
    part: Part,
    limits: ChildLimits,
    into: IO[bytes] | None = None,
) -> bytes:
    # On standard input: a path is text the user supplies, never an argument (PR #676).
    asked = {"path": str(path), "name": name, "form": form, "part": asdict(part)}
    data = json_text(asked, ascii_only=True).encode()
    try:
        return run_child("ithax.service.run_table_child", [], data, limits, into)
    except ChildFailed as failed:
        _log.info("The table reader gave no answer (%s): %s", failed.reason, failed.details)
        if failed.reason == "time":
            raise UnreadableTable(
                f"The table took more than {limits.wall_seconds:g} s to read."
            ) from None
        if failed.status == NO_ROOM_STATUS:
            raise UnreadableTable(NO_ROOM) from None
        known = {"start": NOT_STARTED, "busy": BUSY}
        raise UnreadableTable(known.get(failed.reason, CANNOT_READ)) from None


def _head(line: bytes) -> dict[str, object]:
    """The first line of the child's answer; ``UnreadableTable`` for a refusal, and for one that
    is not the child's protocol."""
    try:
        head = read_json(line)
        assert isinstance(head, dict)
        refused = head.get("refused")
        assert isinstance(refused, str) or "bytes" in head or head["form"] == "csv"
    except Exception:
        _log.warning("The table reader's answer could not be read.", exc_info=True)
        raise UnreadableTable(CANNOT_READ) from None
    if refused is not None:
        raise UnreadableTable(str(refused))
    return head
