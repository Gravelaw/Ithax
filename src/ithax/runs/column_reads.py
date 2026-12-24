"""The data columns read for the start of one run, so that they are read outside every hold
(#655; `docs/decisions/2026-12-23-decode-children-at-once.md`).

Reading a data file can take minutes and can first wait as long for its turn
(``ithax.model.bounded_child``), and a run is checked and created while the project's writes
are held. So the checks made in the hold only look a column up in ``ColumnReads``. When one is
not there they stop with ``ColumnsUnread``, which carries the files' bytes; the caller lets go
of the hold, has them read (``ColumnReads.read``), and makes every check again in a new hold.

A column is kept under the file's SHA-256 and all it was read with, so what is found in the new
hold is what reading the file there would give, and a file imported again meanwhile is not
found and is read again.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ithax.model.data import ColumnProblem, DataFile, Values, columns_of

__all__ = ["CHANGING", "ColumnReads", "ColumnsUnread", "FileToRead"]

#: The refusal of the columns not read once a start has read files too often.
CHANGING = ColumnProblem(
    "stopped",
    "the model or its data files were changed each time the files were read.",
    "Start the run again when neither is being changed.",
)

_Key = tuple[str, str, str, str | None, str | None, str | None]


@dataclass(frozen=True)
class FileToRead:
    """A file whose columns a run needs: its entry, the bytes the entry's hash is of, and the
    columns."""

    entry: DataFile
    raw: bytes
    columns: tuple[str, ...]


class ColumnsUnread(Exception):
    """The checks of a run need columns of ``files`` that were not read; nothing was created."""

    def __init__(self, files: Sequence[FileToRead]) -> None:
        super().__init__("the run's data columns are not read yet")
        self.files = tuple(files)


class ColumnReads:
    """The columns read for one run's start; used by one thread at a time."""

    def __init__(self) -> None:
        self._found: dict[_Key, dict[str, Values | ColumnProblem]] = {}
        self._ended: ColumnProblem | None = None
        #: How often files were read for this start, whichever of its steps asked.
        self.times = 0

    def find(self, entry: DataFile, column: str) -> Values | ColumnProblem | None:
        """The numbers of ``column`` of the file ``entry`` lists, or why they cannot be read;
        ``None`` when that is not known yet."""
        found = self._found.get(_key(entry), {}).get(column)
        return self._ended if found is None else found

    def read(self, files: Sequence[FileToRead]) -> None:
        """Reads ``files``: it can wait and take minutes, so never in a hold. The first whose
        turn does not come ends the reading, and every column not read has its refusal: one
        start waits in vain once, however many files it names."""
        self.times += 1
        for file in files:
            if self._ended is not None:
                return
            found = columns_of(file.entry, file.raw, file.columns)
            for column in found.values():
                if isinstance(column, ColumnProblem) and column.kind == "busy":
                    self._ended = column
                    return
            self._found.setdefault(_key(file.entry), {}).update(found)

    def end(self, problem: ColumnProblem) -> None:
        """Nothing more is read: every column not read is ``problem``."""
        if self._ended is None:
            self._ended = problem


def _key(entry: DataFile) -> _Key:
    sheet = entry.sheet if entry.format == "xlsx" else None
    return (entry.name, entry.sha256, entry.format, *entry.read_with(), sheet)
