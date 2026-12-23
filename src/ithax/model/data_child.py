"""The child process that reads a workbook or a Parquet file the user supplies (third review
of PR #539; openpyxl since #561).

``python -I -m ithax.model.data_child --format F --sheet J --decoded M --memory N --cpu S``
limits itself first (``bounded_child.limit_self``: its data segment to ``N`` bytes and its
processor time to ``S`` s where the platform has ``resource``, and on Linux its life to its
parent's; Windows has no such limits here, and its packaging is deferred, owner decision B4),
then reads the file's bytes on standard input with ``data_files.read_here``: as ``xlsx`` from
the worksheet ``J`` names (JSON; ``null`` for the first), or as ``parquet``, what it decodes to
capped at ``M`` bytes. It writes one JSON line, its preview bounded (``cut_preview``: at most
``PREVIEW_CELLS`` cells, text cut to ``PREVIEW_CHARACTERS`` characters or fewer), then each
number column's values as little-endian float64:

- ``{"records": n, "columns": [{"name", "type", "numbers": count}, ...], "preview": [...],
  "sheet": name or null, "sheets": [...]}`` for a table, the values of each column in order
  after the line;
- ``{"refused": {"message", "hint", "kind", "sheets"}}`` for a refusal, its ``kind``
  ``content``, ``sheet`` (a worksheet the workbook lacks) or ``stopped`` (a ``MemoryError``);
  a line that would pass ``ANSWER_LINE_BYTES`` (names too many or too long to send) is one.

It exits 0 with either. Anything else (pyarrow's C++ aborting on a damaged file, the memory
limit reached outside Python, a kill) leaves another exit, which the service reads as E189
(``data_files.read_bounded``); the service's own process never decodes the file. Warnings are
not written: openpyxl gives one for every odd cell, and the parent ends a child that writes
more than 64 KiB of standard error.
"""

from __future__ import annotations

import argparse
import sys
import warnings
from collections.abc import Callable, Sequence
from typing import BinaryIO

import numpy

from ithax.model.bounded_child import limit_self
from ithax.model.data_files import (
    ANSWER_LINE_BYTES,
    OUT_OF_MEMORY,
    PREVIEW_CELLS,
    PREVIEW_TEXT_BYTES,
    StoppedReader,
    Table,
    UnknownSheet,
    UnreadableData,
    cut_preview,
    read_here,
)
from ithax.strict_json import json_text, read_json

__all__ = ["main"]

#: The refusal of a file that needs more memory than the child is given.
NEEDS_MEMORY = StoppedReader(
    "The file needs more memory to read than the import allows.",
    "Import a smaller file, such as only the rows and columns the model needs.",
)
#: The refusal of a file whose column and worksheet names alone pass the answer's line, the
#: one way the line can be too long (``_answer_line``).
TOO_WIDE = UnreadableData(
    "The file has too many columns, or names too long, to import.",
    "Import only the columns the model needs.",
)


def _answer_line(table: Table) -> bytes | None:
    """The child's JSON line for ``table``, within ``ANSWER_LINE_BYTES`` (fifth to seventh
    reviews of PR #539), worked out here only: the column and worksheet names, which are
    never cut (and ``None`` when they alone pass the bound); then the first records of the preview
    whose cells number at most ``PREVIEW_CELLS``, their text cut to fit the smaller of
    ``PREVIEW_TEXT_BYTES`` and what the line leaves once the names and the preview's other
    values are written."""
    head = {
        "records": table.records,
        "columns": [
            {"name": column.name, "type": column.type, "numbers": len(column.values)}
            for column in table.columns
        ],
        "sheet": table.sheet,
        "sheets": list(table.sheets),
    }
    if len(_line({**head, "preview": []})) > ANSWER_LINE_BYTES:
        return None
    kept = table.preview[: PREVIEW_CELLS // max(len(table.columns), 1)]
    untexted = [["" if isinstance(cell, str) else cell for cell in row] for row in kept]
    room = ANSWER_LINE_BYTES - len(_line({**head, "preview": untexted}))
    return _line({**head, "preview": cut_preview(kept, min(PREVIEW_TEXT_BYTES, room))})


def _refusal(refused: UnreadableData) -> bytes:
    """The child's line for ``refused``, or ``TOO_WIDE`` when its worksheet names pass it."""
    unknown, stopped = isinstance(refused, UnknownSheet), isinstance(refused, StoppedReader)
    line = _line(
        {
            "refused": {
                "message": refused.message,
                "hint": refused.hint,
                "kind": "sheet" if unknown else "stopped" if stopped else "content",
                "sheets": list(refused.sheets),
            }
        }
    )
    return line if len(line) <= ANSWER_LINE_BYTES else _refusal(TOO_WIDE)


def main(
    argv: Sequence[str],
    source: BinaryIO,
    sink: BinaryIO,
    limit: Callable[[int, int], None] = limit_self,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m ithax.model.data_child")
    parser.add_argument("--format", choices=("xlsx", "parquet"), required=True)
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--decoded", type=int, required=True)
    parser.add_argument("--memory", type=int, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    options = parser.parse_args(argv)
    limit(options.memory, options.cpu)
    sheet = read_json(options.sheet.encode())
    assert sheet is None or isinstance(sheet, str)
    raw = source.read()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            table = read_here(raw, options.format, sheet, options.decoded)
        line = _answer_line(table)
    except UnreadableData as refused:
        sink.write(_refusal(refused))
        return 0
    except OUT_OF_MEMORY:
        sink.write(_refusal(NEEDS_MEMORY))
        return 0
    if line is None:
        sink.write(_refusal(TOO_WIDE))
        return 0
    sink.write(line)
    for column in table.columns:
        sink.write(numpy.asarray(column.values, dtype="<f8").tobytes())
    return 0


def _line(value: object) -> bytes:
    return json_text(value, compact=True).encode("utf-8") + b"\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
