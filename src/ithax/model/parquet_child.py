"""The child process that reads a Parquet file the user supplies (third review of PR #539).

``python -I -m ithax.model.parquet_child --decoded M --memory N --cpu S`` limits itself first
(``bounded_child.limit_self``: its data segment to ``N`` bytes and its processor time to
``S`` s where the platform has ``resource``, and on Linux its life to its parent's; Windows
has no such limits here, and its packaging is deferred, owner decision B4), then reads the
file's bytes on standard input with ``data_files.read_parquet_here``, what they decode to
capped at ``M`` bytes. It writes one JSON line, its preview's text cut to
``PREVIEW_CHARACTERS`` characters, then each number column's values as little-endian float64:

- ``{"records": n, "columns": [{"name", "type", "numbers": count}, ...], "preview": [...]}``
  for a table, the values of each column in order after the line;
- ``{"refused": {"message", "hint"}}`` for E189, a ``MemoryError`` included.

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
    OUT_OF_MEMORY,
    PREVIEW_CHARACTERS,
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


def _cut(cell: object) -> object:
    """A preview cell, its text cut to ``PREVIEW_CHARACTERS`` characters."""
    if isinstance(cell, str) and len(cell) > PREVIEW_CHARACTERS:
        return cell[: PREVIEW_CHARACTERS - 1] + "…"
    return cell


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
    columns = [
        {"name": column.name, "type": column.type, "numbers": len(column.values)}
        for column in table.columns
    ]
    preview = [[_cut(cell) for cell in row] for row in table.preview]
    sink.write(_line({"records": table.records, "columns": columns, "preview": preview}))
    for column in table.columns:
        sink.write(numpy.asarray(column.values, dtype="<f8").tobytes())
    return 0


def _line(value: object) -> bytes:
    return json_text(value, compact=True).encode("utf-8") + b"\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
