"""The child process that reads a Parquet file the user supplies (third review of PR #539).

``python -I -m ithax.model.parquet_child --decoded M --memory N --cpu S`` limits itself first
(``bounded_child.limit_self``: its data segment to ``N`` bytes and its processor time to
``S`` s where the platform has ``resource``, and on Linux its life to its parent's; Windows
has no such limits here, and its packaging is deferred, owner decision B4), then reads the
file's bytes on standard input with ``data_files.read_parquet_here``, what they decode to
capped at ``M`` bytes. It writes one JSON line, its preview bounded (``_preview``: at most
``PREVIEW_CELLS`` cells, text cut to ``PREVIEW_CHARACTERS`` characters or fewer), then each
number column's values as little-endian float64:

- ``{"records": n, "columns": [{"name", "type", "numbers": count}, ...], "preview": [...]}``
  for a table, the values of each column in order after the line;
- ``{"refused": {"message", "hint"}}`` for E189: a ``MemoryError``, and a line that would
  pass ``ANSWER_LINE_BYTES`` (column names too many to send), included.

It exits 0 with either. Anything else (pyarrow's C++ aborting on a damaged file, the memory
limit reached outside Python, a kill) leaves another exit, which the service reads as E189
(``data_files.read_parquet_bounded``); the service's own process never decodes the file.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from typing import BinaryIO

import numpy

from ithax.model.bounded_child import limit_self
from ithax.model.data_files import (
    ANSWER_LINE_BYTES,
    OUT_OF_MEMORY,
    PREVIEW_CELLS,
    PREVIEW_CHARACTERS,
    PREVIEW_TEXT_BYTES,
    Cell,
    Table,
    UnreadableData,
    read_parquet_here,
)
from ithax.strict_json import json_text

__all__ = ["main"]

#: The refusal of a file that needs more memory than the child is given.
NEEDS_MEMORY = {
    "message": "The file needs more memory to read than the import allows.",
    "hint": "Import a smaller file, such as only the rows and columns the model needs.",
}


#: The refusal of a file whose column names alone pass the answer's line, the one way the line
#: can be too long (``_answer_line``).
TOO_WIDE = {
    "message": "The file has too many columns, or names too long, to import.",
    "hint": "Import only the columns the model needs.",
}
#: The most a character of a preview cell takes in the line: a control character's JSON
#: escape, ``\uXXXX`` (sixth review of PR #539; four bytes of UTF-8 otherwise).
_CHARACTER_BYTES = 6


def _cut(cell: Cell, characters: int) -> Cell:
    """A preview cell, its text cut to ``characters`` characters (the last one "…")."""
    if isinstance(cell, str) and len(cell) > characters:
        return cell[: characters - 1] + "…"
    return cell


def _preview(rows: Sequence[Sequence[Cell]], room: int) -> list[list[Cell]]:
    """``rows`` with their text cut so that it takes at most ``room`` bytes of JSON, or no
    records when there is no room for a character a cell."""
    texts = sum(isinstance(cell, str) for row in rows for cell in row)
    if room < 0 or not texts:
        return [list(row) for row in rows] if room >= 0 else []
    characters = min(PREVIEW_CHARACTERS, room // (_CHARACTER_BYTES * texts))
    if characters < 1:
        return []
    return [[_cut(cell, characters) for cell in row] for row in rows]


def _answer_line(table: Table) -> bytes | None:
    """The child's JSON line for ``table``, within ``ANSWER_LINE_BYTES`` (fifth to seventh
    reviews of PR #539), worked out here only: the column names, which are never cut (and
    ``None`` when they alone pass the bound); then the first records of the preview
    whose cells number at most ``PREVIEW_CELLS``, their text cut to fit the smaller of
    ``PREVIEW_TEXT_BYTES`` and what the line leaves once the names and the preview's other
    values are written."""
    head = {
        "records": table.records,
        "columns": [
            {"name": column.name, "type": column.type, "numbers": len(column.values)}
            for column in table.columns
        ],
    }
    if len(_line({**head, "preview": []})) > ANSWER_LINE_BYTES:
        return None
    kept = table.preview[: PREVIEW_CELLS // max(len(table.columns), 1)]
    untexted = [["" if isinstance(cell, str) else cell for cell in row] for row in kept]
    room = ANSWER_LINE_BYTES - len(_line({**head, "preview": untexted}))
    return _line({**head, "preview": _preview(kept, min(PREVIEW_TEXT_BYTES, room))})


def main(
    argv: Sequence[str],
    source: BinaryIO,
    sink: BinaryIO,
    limit: Callable[[int, int], None] = limit_self,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m ithax.model.parquet_child")
    parser.add_argument("--decoded", type=int, required=True)
    parser.add_argument("--memory", type=int, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    options = parser.parse_args(argv)
    limit(options.memory, options.cpu)
    raw = source.read()
    try:
        table = read_parquet_here(raw, options.decoded)
    except UnreadableData as refused:
        sink.write(_line({"refused": {"message": refused.message, "hint": refused.hint}}))
        return 0
    except OUT_OF_MEMORY:
        sink.write(_line({"refused": NEEDS_MEMORY}))
        return 0
    line = _answer_line(table)
    if line is None:
        sink.write(_line({"refused": TOO_WIDE}))
        return 0
    sink.write(line)
    for column in table.columns:
        sink.write(numpy.asarray(column.values, dtype="<f8").tobytes())
    return 0


def _line(value: object) -> bytes:
    return json_text(value, compact=True).encode("utf-8") + b"\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
