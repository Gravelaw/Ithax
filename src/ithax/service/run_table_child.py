"""The child process that reads a run's table, for ``GET .../tables/{name}`` (#563, #561).

``python -I -m ithax.service.run_table_child --memory N --cpu S`` limits itself first
(``bounded_child.limit_self``), reads what is asked on standard input, the JSON object
``{"path", "name", "form", "part"}``, then writes a JSON line and, for a table that is read, its
text: for ``json``, ``{"bytes": n}`` and the ``n`` bytes of ``table_text``; for ``csv``, whose
standard output is a file of the parent's (#606), ``{"form": "csv"}`` and the text up to the
file's end, written a batch at a time, whole when the exit status is 0; or
``{"refused": message}``. Any other end is the refusal of ``run_table``.

A run folder may come from someone else or from a remote host, and a Parquet file of a few
kilobytes can decode to gigabytes. ``table_text`` checks the file's footer before it decodes a
row: the columns against spec 1's layout and, for a whole table, the rows and the stated
uncompressed size against the form's limits (``_Room``). A footer can understate what is
decoded (a text held once in a dictionary is written in every row that names it), so each batch
is counted against the same size before a cell of it is made: by Arrow's own lengths first, a
text over ``MAX_TEXT_BYTES`` refused, and only then by what each text takes written.
"""

from __future__ import annotations

import argparse
import csv
import io
import math
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from io import RawIOBase
from itertools import chain, islice
from pathlib import Path
from typing import BinaryIO, TypeAlias

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ithax.model.bounded_child import limit_self
from ithax.service.run_table import (
    CANNOT_READ,
    CONVERGENCE,
    CONVERGENCE_COLUMNS,
    LAYOUT,
    MAX_CSV_BYTES,
    MAX_TABLE_BYTES,
    MAX_TABLE_ROWS,
    MAX_TEXT_BYTES,
    NO_ROOM,
    NO_ROOM_STATUS,
    NO_TABLE,
    WHOLE,
    CellKind,
    Part,
    UnreadableTable,
    is_full,
)
from ithax.service.run_table_part import chosen
from ithax.strict_json import json_text, read_json

__all__ = ["main", "table_text", "write_table"]

#: Rows written as one JSON text: a text takes up to four times its bytes while it is a ``str``.
_JSON_ROWS = 64

_Cell: TypeAlias = str | int | float | None


def table_text(path: Path, name: str, form: str, part: Part = WHOLE) -> bytes:
    """The ``part`` of the table ``name`` in the Parquet file ``path`` as UTF-8 text: a JSON
    array of one object a row for the ``form`` ``json``, or ``csv`` with a header row. A float
    that is not finite is ``null``, or an empty field. ``UnreadableTable`` for anything else."""
    text = bytearray()
    write_table(path, name, form, part, text.extend)
    return bytes(text)


def write_table(
    path: Path, name: str, form: str, part: Part, write: Callable[[bytes], object]
) -> None:
    """``table_text`` given to ``write`` a batch of rows at a time."""
    layout = LAYOUT["replications" if name == CONVERGENCE else name]
    texts = [column for column, kind in layout.items() if kind == "text"]
    room = _Room(MAX_TABLE_ROWS, MAX_TABLE_BYTES) if form == "json" else _Room(None, MAX_CSV_BYTES)
    try:
        with _opened(path) as file:
            footer = pq.ParquetFile(file)
            _check_layout(footer, layout)
            if part == WHOLE:
                room.check(footer)
            # Text is read as a dictionary, so a repeated value is held once until it is
            # counted. Only now: pyarrow raises KeyError for a column the file lacks.
            parquet = pq.ParquetFile(file, metadata=footer.metadata, read_dictionary=texts)
            size = _json_size if form == "json" else _csv_size
            if name == CONVERGENCE:
                named = Part(scenario=part.scenario, metric=part.metric)
                columns = list(CONVERGENCE_COLUMNS)
                batches = _converging(_rows(chosen(parquet, named), size, room), part)
            else:
                columns = list(layout)
                batches = _rows(chosen(parquet, part), size, room)
            if form == "json":
                _json(batches, write)
            else:
                _csv(columns, batches, write)
    except UnreadableTable:
        raise
    except (MemoryError, pa.ArrowMemoryError):
        raise UnreadableTable("The table needs more memory to read than is allowed.") from None
    except Exception as failed:  # pyarrow raises many kinds on untrusted bytes
        raise UnreadableTable(NO_ROOM if is_full(failed) else CANNOT_READ) from None


@dataclass
class _Room:
    """The most ``rows`` (``None``: any number) and ``size`` in bytes an answer may take."""

    rows: int | None
    size: int

    def check(self, parquet: pq.ParquetFile) -> None:
        """Refuses a table whose footer already states more."""
        footer = parquet.metadata
        if self.rows is not None and footer.num_rows > self.rows:
            raise UnreadableTable(
                f"The table has {footer.num_rows:,} rows; at most {self.rows:,} are read at once. "
                "Ask for a part of it, or for CSV."
            )
        stated = sum(
            max(footer.row_group(group).column(column).total_uncompressed_size, 0)
            for group in range(footer.num_row_groups)
            for column in range(footer.num_columns)
        )
        if stated > self.size:
            raise UnreadableTable(
                f"The table holds {stated:,} bytes uncompressed in {footer.num_rows:,} rows; at "
                f"most {self.size:,} bytes are read."
            )

    def take(self, rows: int, size: int) -> None:
        """Counts what a batch decoded to; refuses once that is more than there is room for."""
        self.size -= size
        if self.rows is not None:
            self.rows -= rows
        if self.size < 0 or (self.rows is not None and self.rows < 0):
            raise _decodes_to_more()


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


def _check_layout(parquet: pq.ParquetFile, layout: Mapping[str, CellKind]) -> None:
    schema = parquet.schema_arrow
    if schema.names != list(layout) or not all(
        _is_kind(column.type, layout[column.name]) for column in schema
    ):
        raise UnreadableTable("The table's columns are not the layout a run writes.")


def _is_kind(found: pa.DataType, kind: CellKind) -> bool:
    if kind == "whole":
        return bool(pa.types.is_integer(found))
    if kind == "real":
        return bool(pa.types.is_floating(found))
    held = found.value_type if pa.types.is_dictionary(found) else found
    return bool(pa.types.is_string(held) or pa.types.is_large_string(held))


def _rows(
    batches: Iterable[pa.RecordBatch], size: Callable[[str], int], room: _Room
) -> Iterator[list[dict[str, _Cell]]]:
    """The rows of ``batches``, each batch's bytes counted against ``room`` before its rows are
    made: a number's own, and a text's ``size`` once written, for every row that has it."""
    for batch in batches:
        used = 0
        columns: list[tuple[list[_Cell], list[int | None]] | list[_Cell]] = []
        for column in batch.columns:
            if pa.types.is_dictionary(column.type):
                held, places, taken = _texts(column, size, room.size - used)
                used += taken
                columns.append((held, places))
            else:
                used += column.nbytes
                columns.append(column.to_pylist())
        room.take(batch.num_rows, used)
        cells = [_named(*column) if isinstance(column, tuple) else column for column in columns]
        yield [
            dict(zip(batch.schema.names, map(_cell, row), strict=True))
            for row in zip(*cells, strict=True)
        ]


def _converging(
    batches: Iterable[list[dict[str, _Cell]]], part: Part
) -> Iterator[list[dict[str, _Cell]]]:
    """The page of ``CONVERGENCE`` that ``part`` asks for, from the rows of ``replications``."""
    # Here, so that a read of a stored table does not wait for SciPy.
    from ithax.service.run_table_convergence import convergence

    assert part.confidence is not None
    rows = chain.from_iterable(
        convergence(chain.from_iterable(batches), part.confidence, part.points)
    )
    end = None if part.limit is None else part.offset + part.limit
    page = islice(rows, part.offset, end)
    while some := list(islice(page, _JSON_ROWS)):
        yield [{name: _cell(value) for name, value in row.items()} for row in some]


def _decodes_to_more() -> UnreadableTable:
    return UnreadableTable(
        f"The rows asked for decode to more than is read at once: {MAX_TABLE_BYTES:,} bytes or "
        f"{MAX_TABLE_ROWS:,} rows, or {MAX_CSV_BYTES:,} bytes as CSV."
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


def _json(batches: Iterator[list[dict[str, _Cell]]], write: Callable[[bytes], object]) -> None:
    before = b"["
    for rows in batches:
        for start in range(0, len(rows), _JSON_ROWS):
            text = json_text(rows[start : start + _JSON_ROWS], compact=True)
            write(before + text[1:-1].encode("utf-8"))
            before = b","
    write(b"[]" if before == b"[" else b"]")


def _csv(
    names: list[str],
    batches: Iterator[list[dict[str, _Cell]]],
    write: Callable[[bytes], object],
) -> None:
    for rows in chain([[_heading(names)]], batches):
        text = io.StringIO(newline="")
        # The writer writes None as an empty field and a float as its repr, the shortest text
        # that reads back to it.
        csv.writer(text).writerows(row.values() for row in rows)
        write(text.getvalue().encode("utf-8"))


def _heading(names: list[str]) -> dict[str, _Cell]:
    return {name: name for name in names}


def _write_all(sink: RawIOBase | BinaryIO, data: bytes) -> None:
    """Every byte of ``data``: a raw file may take a part of them."""
    left = memoryview(data)
    while left:
        left = left[sink.write(left) or 0 :]


def _answer_csv(path: Path, name: str, part: Part, sink: BinaryIO) -> None:
    """The head and the CSV into ``sink``, the parent's file, or the refusal in their place.
    Written without a buffer, so that nothing of a CSV the disk had no room for is left."""
    raw = getattr(sink, "raw", sink)
    _write_all(raw, _line({"form": "csv"}))
    try:
        write_table(path, name, "csv", part, partial(_write_all, raw))
    except UnreadableTable as refused:
        raw.seek(0)
        raw.truncate()
        _write_all(raw, _line({"refused": str(refused)}))


def _line(head: dict[str, object]) -> bytes:
    return json_text(head, compact=True).encode("utf-8") + b"\n"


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
    path, name, part = Path(asked["path"]), asked["name"], Part(**asked["part"])
    if asked["form"] == "csv":
        try:
            _answer_csv(path, name, part, sink)
        except OSError as failed:
            if is_full(failed):  # not even for the head, or for a refusal
                return NO_ROOM_STATUS
            raise
        return 0
    try:
        text = table_text(path, name, "json", part)
    except UnreadableTable as refused:
        sink.write(_line({"refused": str(refused)}))
        return 0
    sink.write(_line({"bytes": len(text)}))
    sink.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
