"""The child process that reads a run's table, for ``GET .../tables/{name}`` (#563, #561).

``python -I -m ithax.service.run_table_child --memory N --cpu S`` limits itself first
(``bounded_child.limit_self``), reads what is asked on standard input, the JSON object
``{"path", "name", "form"}``, then writes a JSON line and, for a table
that is read, its text: ``{"bytes": n}`` and the ``n`` bytes of ``table_text``, or
``{"refused": message}``. Any other end is ``run_table.read_run_table``'s refusal.

A run folder may come from someone else or from a remote host, and a Parquet file of a few
kilobytes can decode to gigabytes. ``table_text`` checks the file's footer before it decodes a
row: the columns against spec 1's layout, the rows against ``MAX_TABLE_ROWS`` and the stated
uncompressed size against ``MAX_TABLE_BYTES``. A footer can understate what is decoded (a text
held once in a dictionary is written in every row that names it), so each batch is counted
against the same size before a cell of it is made: by Arrow's own lengths first, a text over
``MAX_TEXT_BYTES`` refused, and only then by what each text takes written.
"""

from __future__ import annotations

import argparse
import csv
import io
import math
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import BinaryIO, TypeAlias

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ithax.model.bounded_child import limit_self
from ithax.service.run_table import (
    CANNOT_READ,
    LAYOUT,
    MAX_TABLE_BYTES,
    MAX_TABLE_ROWS,
    MAX_TEXT_BYTES,
    NO_TABLE,
    CellKind,
    UnreadableTable,
)
from ithax.strict_json import json_text, read_json

__all__ = ["main", "table_text"]

#: Rows decoded at a time, so their size is counted before much is held.
_BATCH_ROWS = 4096
#: Rows written as one JSON text: a text takes up to four times its bytes while it is a ``str``.
_JSON_ROWS = 64

_Cell: TypeAlias = str | int | float | None


def table_text(path: Path, name: str, form: str) -> bytes:
    """The table ``name`` in the Parquet file ``path`` as UTF-8 text: a JSON array of one
    object a row for the ``form`` ``json``, or ``csv`` with a header row. A float that is not
    finite is ``null``, or an empty field. ``UnreadableTable`` for anything else."""
    layout = LAYOUT[name]
    texts = [column for column, kind in layout.items() if kind == "text"]
    try:
        with _opened(path) as file:
            footer = pq.ParquetFile(file)
            _check_footer(footer, layout)
            # Text is read as a dictionary, so a repeated value is held once until it is
            # counted. Only now: pyarrow raises KeyError for a column the file lacks.
            parquet = pq.ParquetFile(file, metadata=footer.metadata, read_dictionary=texts)
            batches = _batches(parquet, _json_size if form == "json" else _csv_size)
            return _json(batches) if form == "json" else _csv(list(layout), batches)
    except UnreadableTable:
        raise
    except (MemoryError, pa.ArrowMemoryError):
        raise UnreadableTable("The table needs more memory to read than is allowed.") from None
    except Exception:  # pyarrow raises many kinds on untrusted bytes
        raise UnreadableTable(CANNOT_READ) from None


def _opened(path: Path) -> BinaryIO:
    """``path`` open to be read. Why the system would not open it is known, and is said: only
    here, since pyarrow raises ``OSError`` for a damaged file too."""
    try:
        return path.open("rb")
    except FileNotFoundError:
        raise UnreadableTable(NO_TABLE) from None
    except PermissionError:
        raise UnreadableTable(
            "Ithax is not allowed to open the table's file. Check who may read the run's folder."
        ) from None
    except OSError as error:
        raise UnreadableTable(
            f"The system could not open the table's file: {error.strerror}."
        ) from None


def _check_footer(parquet: pq.ParquetFile, layout: Mapping[str, CellKind]) -> None:
    schema = parquet.schema_arrow
    if schema.names != list(layout) or not all(
        _is_kind(column.type, layout[column.name]) for column in schema
    ):
        raise UnreadableTable("The table's columns are not the layout a run writes.")
    footer = parquet.metadata
    if footer.num_rows > MAX_TABLE_ROWS:
        raise UnreadableTable(
            f"The table has {footer.num_rows:,} rows; at most {MAX_TABLE_ROWS:,} are read."
        )
    stated = sum(
        max(footer.row_group(group).column(column).total_uncompressed_size, 0)
        for group in range(footer.num_row_groups)
        for column in range(footer.num_columns)
    )
    if stated > MAX_TABLE_BYTES:
        raise UnreadableTable(
            f"The table holds {stated:,} bytes uncompressed in {footer.num_rows:,} rows; at most "
            f"{MAX_TABLE_BYTES:,} bytes are read."
        )


def _is_kind(found: pa.DataType, kind: CellKind) -> bool:
    if kind == "whole":
        return bool(pa.types.is_integer(found))
    if kind == "real":
        return bool(pa.types.is_floating(found))
    held = found.value_type if pa.types.is_dictionary(found) else found
    return bool(pa.types.is_string(held) or pa.types.is_large_string(held))


def _batches(
    parquet: pq.ParquetFile, size: Callable[[str], int]
) -> Iterator[list[dict[str, _Cell]]]:
    """The table's rows, a batch at a time, each batch's bytes counted before its rows are
    made: a number's own, and a text's ``size`` once written, for every row that has it."""
    used = rows = 0
    for batch in parquet.iter_batches(batch_size=_BATCH_ROWS):
        rows += batch.num_rows
        columns: list[tuple[list[_Cell], list[int | None]] | list[_Cell]] = []
        for column in batch.columns:
            if pa.types.is_dictionary(column.type):
                held, places, taken = _texts(column, size, MAX_TABLE_BYTES - used)
                used += taken
                columns.append((held, places))
            else:
                used += column.nbytes
                columns.append(column.to_pylist())
        if rows > MAX_TABLE_ROWS or used > MAX_TABLE_BYTES:
            raise _decodes_to_more()
        cells = [_named(*column) if isinstance(column, tuple) else column for column in columns]
        yield [
            dict(zip(batch.schema.names, map(_cell, row), strict=True))
            for row in zip(*cells, strict=True)
        ]


def _decodes_to_more() -> UnreadableTable:
    return UnreadableTable(
        f"The table's rows decode to more than {MAX_TABLE_BYTES:,} bytes or {MAX_TABLE_ROWS:,} "
        "rows, the most that are read."
    )


def _texts(
    column: pa.DictionaryArray, size: Callable[[str], int], room: int
) -> tuple[list[_Cell], list[int | None], int]:
    """The values ``column`` names, each once, the place of each row's value among them, and
    the bytes the rows take written. Arrow gives the lengths before a value is made as Python
    text: one over ``MAX_TEXT_BYTES``, or rows whose values take more than ``room``, is
    refused. Only the values this batch names are looked at: the dictionary is the whole row
    group's, and walking it for every batch would not end soon."""
    named = column.indices.dictionary_encode()
    values = pc.take(column.dictionary, named.dictionary)
    lengths = pc.binary_length(values)
    if (pc.max(lengths).as_py() or 0) > MAX_TEXT_BYTES:
        raise UnreadableTable(
            f"The table holds a text of more than {MAX_TEXT_BYTES:,} bytes, the longest that is "
            "read."
        )
    if (pc.sum(pc.take(lengths, named.indices)).as_py() or 0) > room:
        raise _decodes_to_more()
    held = values.to_pylist()
    places = named.indices.to_pylist()
    sizes = [0 if text is None else size(text) for text in held]
    return held, places, sum(sizes[place] for place in places if place is not None)


def _named(held: list[_Cell], places: list[int | None]) -> list[_Cell]:
    return [None if place is None else held[place] for place in places]


def _cell(value: _Cell) -> _Cell:
    """A cell, a float that is not finite (a NaN mean) as ``None``."""
    return None if isinstance(value, float) and not math.isfinite(value) else value


def _json_size(text: str) -> int:
    return len(json_text(text).encode("utf-8"))


def _csv_size(text: str) -> int:
    """At most: in quotes, a quote within doubled."""
    return len(text.encode("utf-8")) + text.count('"') + 2


def _json(batches: Iterator[list[dict[str, _Cell]]]) -> bytes:
    out = io.BytesIO()
    out.write(b"[")
    for rows in batches:
        for start in range(0, len(rows), _JSON_ROWS):
            text = json_text(rows[start : start + _JSON_ROWS], compact=True)
            out.write((b"," if out.tell() > 1 else b"") + text[1:-1].encode("utf-8"))
    out.write(b"]")
    return out.getvalue()


def _csv(names: list[str], batches: Iterator[list[dict[str, _Cell]]]) -> bytes:
    out = io.BytesIO()
    text = io.TextIOWrapper(out, encoding="utf-8", newline="")
    writer = csv.writer(text)
    writer.writerow(names)
    for rows in batches:
        # The writer writes None as an empty field and a float as its repr, the shortest text
        # that reads back to it.
        writer.writerows(row.values() for row in rows)
    text.flush()
    return out.getvalue()


def main(
    argv: Sequence[str],
    source: BinaryIO,
    sink: BinaryIO,
    limit: Callable[[int, int], None] = limit_self,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m ithax.service.run_table_child")
    parser.add_argument("--memory", type=int, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    options = parser.parse_args(argv)
    limit(options.memory, options.cpu)
    asked = read_json(source.read())
    assert isinstance(asked, dict)
    text = b""
    head: dict[str, object]
    try:
        text = table_text(Path(asked["path"]), asked["name"], asked["form"])
        head = {"bytes": len(text)}
    except UnreadableTable as refused:
        head = {"refused": str(refused)}
    sink.write(json_text(head, compact=True).encode("utf-8") + b"\n")
    sink.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
