"""Reading back a table that a run wrote (#960): the one place the adapters do it.

The over-time table of a large run is larger than the memory a run may use (#813), so an adapter
may give its tables as ``RunTables``, and what goes through one takes ``table_parts``."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from ithax.files import open_read

if TYPE_CHECKING:
    import pyarrow as pa

__all__ = ["RunTables", "read_run_table", "table_parts"]


def read_run_table(path: Path, schema: pa.Schema) -> pa.Table:
    """The table in the Parquet file ``path``, with the columns of ``schema``: one the file
    lacks is empty. ``FileNotFoundError`` when there is none. Nothing has the file open, and
    no thread of Arrow's holds it, once this returns.

    Given a path, Arrow opens the file itself and may close it on a thread of its own after
    the read has returned; Windows removes and replaces no open file. So it is opened here.
    ``pyarrow.parquet.read_table`` may let go of a Python file on such a thread too, and when
    the interpreter has ended by then, the process never does (#971). So this thread reads."""
    import pyarrow.parquet as pq

    with open_read(path) as file:
        read = pq.ParquetFile(file, pre_buffer=False).read(use_threads=False)
    return _as_schema(read, schema)


def _as_schema(read: pa.Table, schema: pa.Schema) -> pa.Table:
    import pyarrow as pa

    columns = [
        read[field.name].cast(field.type)
        if field.name in read.column_names
        else pa.nulls(read.num_rows, field.type)
        for field in schema
    ]
    return pa.table(columns, schema=schema)


class RunTables(Mapping[str, "pa.Table"]):
    """Tables that stay in the files ``run`` wrote, by name: each is read when it is asked
    for, and not kept. ``FileNotFoundError`` when one of the files is not there."""

    def __init__(self, **files: tuple[Path, pa.Schema]) -> None:
        for path, _ in files.values():
            path.stat()
        self._files = files

    def __getitem__(self, name: str) -> pa.Table:
        return read_run_table(*self._files[name])

    def __contains__(self, name: object) -> bool:
        return name in self._files  # ``Mapping`` would read the table to say so

    def __iter__(self) -> Iterator[str]:
        return iter(self._files)

    def __len__(self) -> int:
        return len(self._files)

    def path(self, name: str) -> Path:
        """The file that holds the table ``name``."""
        return self._files[name][0]

    def parts(self, name: str) -> Iterator[pa.Table]:
        """The table ``name`` a part of its file (a Parquet row group) at a time."""
        import pyarrow.parquet as pq

        path, schema = self._files[name]
        with open_read(path) as file:
            read = pq.ParquetFile(file, pre_buffer=False)
            for part in range(read.num_row_groups):
                yield _as_schema(read.read_row_group(part, use_threads=False), schema)


def table_parts(tables: Mapping[str, pa.Table], name: str) -> Iterator[pa.Table]:
    """The table ``name`` in one or more parts, in row order, each holding whole replications."""
    if isinstance(tables, RunTables):
        yield from tables.parts(name)
    else:
        yield tables[name]
