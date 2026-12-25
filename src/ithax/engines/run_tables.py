"""Reading back a table that a run wrote (#960): the one place the adapters do it."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from ithax.files import open_read

if TYPE_CHECKING:
    import pyarrow as pa

__all__ = ["read_run_table"]


def read_run_table(path: Path, schema: pa.Schema) -> pa.Table:
    """The table in the Parquet file ``path``, with the columns of ``schema``;
    ``FileNotFoundError`` when there is none. Nothing has the file open once this returns.

    Given a path, Arrow opens the file itself and may close it on a thread of its own after
    ``read_table`` has returned; Windows removes and replaces no open file. So it is opened
    here."""
    import pyarrow.parquet as pq

    with open_read(path) as file:
        return pq.read_table(file, schema=schema)
