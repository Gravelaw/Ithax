"""Writing ``summary.json`` and ``tables/*.parquet`` into a folder (spec 1 "Run folder and
results" and "Tables for the ``process`` domain"; AKS-102).

The folder is the run folder ``runs/<run_id>/``, which the run target (AKS-103) chooses;
nothing here knows about it. Each file is written with ``ithax.files``, so a reader never
sees half a file.

- ``tables/<name>.parquet``: only the names spec 1 lists (``replications``,
  ``timeseries``; ``GET .../tables/{name}`` accepts only these). Units are a column, not
  Parquet metadata: a table must have a ``unit`` column, and any schema metadata is
  dropped.
- ``summary.json``: UTF-8 JSON, indented, with a final newline. NaN and infinities are
  refused (``ValueError``), since JSON has neither; an undefined value is ``null``.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import Any

from ithax.engines.adapter import Table
from ithax.engines.run_tables import RunTables
from ithax.files import atomic_write, atomic_write_with
from ithax.strict_json import TooMuchJSON, encode_json, over_limit

__all__ = [
    "MAX_SUMMARY_BYTES",
    "SUMMARY_FILE",
    "TABLES_FOLDER",
    "TABLE_NAMES",
    "SummaryTooLarge",
    "write_summary",
    "write_tables",
]

#: Spec 1 "Run folder and results": the tables a run folder may hold.
TABLE_NAMES = ("replications", "timeseries")
#: The tables' folder inside the run folder.
TABLES_FOLDER = "tables"
#: The summary's file name inside the run folder.
SUMMARY_FILE = "summary.json"
#: The most a ``summary.json`` may hold to be read (proposed): the service reads the newest run's
#: when a project is opened, and a project may come from anyone (#825).
MAX_SUMMARY_BYTES = 64 * 2**20


class SummaryTooLarge(ValueError):
    """The results hold more than a ``summary.json`` may."""


def write_tables(tables: Mapping[str, Table], folder: Path) -> list[Path]:
    """Writes each table to ``folder/tables/<name>.parquet`` and returns the paths, in the
    order of ``tables``. A name spec 1 does not list, or a table with no ``unit`` column,
    raises ``ValueError`` before anything is written. One that is in a file already
    (``RunTables``) is copied, not read (#813)."""
    import pyarrow.parquet as pq

    for name in tables:
        if name not in TABLE_NAMES:
            raise ValueError(f"{name!r} is not a table spec 1 names ({', '.join(TABLE_NAMES)})")
    if isinstance(tables, RunTables):
        return [
            _written(folder, name, partial(shutil.copyfile, tables.path(name))) for name in tables
        ]
    for name, table in tables.items():
        if "unit" not in table.column_names:
            raise ValueError(f"table {name!r} has no 'unit' column")
    return [
        _written(folder, name, partial(pq.write_table, table.replace_schema_metadata(None)))
        for name, table in tables.items()
    ]


def _written(folder: Path, name: str, writer: Callable[[Path], object]) -> Path:
    path = folder / TABLES_FOLDER / f"{name}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_with(path, writer)
    return path


def write_summary(summary: Mapping[str, Any], folder: Path) -> Path:
    """Writes ``summary`` to ``folder/summary.json`` and returns the path. ``SummaryTooLarge``
    for one that could not be read back (#1104)."""
    try:
        data = encode_json(summary, MAX_SUMMARY_BYTES)
    except TooMuchJSON:
        raise SummaryTooLarge from None
    if over_limit(data, MAX_SUMMARY_BYTES) is not None:
        raise SummaryTooLarge
    path = folder / SUMMARY_FILE
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write(path, data)
    return path
