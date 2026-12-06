"""SQLite databases at temporary names, each with a write transaction left open, so the
folder holds every file SQLite writes beside a database in the middle of a write (review of
PR #480). A reader that must leave a write in progress out is tested against these files as
SQLite makes them, not a list of suffixes: a sidecar a later SQLite adds is in the folder
too."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ithax.files import temporary_path

#: SQLite's journal modes that keep files on disk during a write.
JOURNAL_MODES = ("DELETE", "TRUNCATE", "PERSIST", "WAL")


@contextmanager
def writes_in_progress(folder: Path) -> Iterator[list[Path]]:
    """In ``folder``, one database per journal mode at a ``temporary_path`` name, each in
    an open write transaction that has written pages; the databases' paths. The
    transactions are rolled back and closed on leaving."""
    connections: list[sqlite3.Connection] = []
    paths: list[Path] = []
    try:
        for mode in JOURNAL_MODES:
            path = temporary_path(folder / f"{mode.lower()}.sqlite")
            connection = sqlite3.connect(path, isolation_level=None)
            connections.append(connection)
            connection.execute(f"PRAGMA journal_mode={mode}")
            connection.execute("CREATE TABLE t (x)")
            connection.execute("INSERT INTO t VALUES (randomblob(8000))")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("INSERT INTO t SELECT randomblob(8000) FROM t")
            connection.execute("UPDATE t SET x = randomblob(9000)")
            paths.append(path)
        yield paths
    finally:
        for connection in connections:
            connection.close()
