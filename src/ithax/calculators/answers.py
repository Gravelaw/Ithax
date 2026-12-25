"""The answer of a calculator: named values and tables, as ``POST /v1/calculators/{kind}`` gives
them (spec 3 "Endpoints")."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

__all__ = ["NO_ANSWER", "Answer", "Cell", "Column", "Table", "Value", "figure"]

#: A calculator cannot answer inputs it accepts: past its time or memory limit, or the formula
#: has no finite answer for them.
NO_ANSWER = "E413"

Cell: TypeAlias = float | str | None


def figure(value: float) -> str:
    """``value`` in a sentence: to twelve figures, so that it is the one its table shows."""
    return f"{value:,.12g}"


@dataclass(frozen=True)
class Value:
    """One number or word of an answer. ``unit`` is an SI symbol, ``1`` for a number with none
    (as in a results table), or a unit the inputs chose, such as ``lb``; ``None`` for a word."""

    name: str
    title: str
    value: Cell
    unit: str | None = "1"


@dataclass(frozen=True)
class Column:
    name: str
    title: str
    unit: str | None = "1"


@dataclass(frozen=True)
class Table:
    name: str
    title: str
    columns: tuple[Column, ...]
    rows: tuple[tuple[Cell, ...], ...]
    #: How the interface draws it too: ``control``, for a table with the columns ``value``,
    #: ``lower``, ``centre``, ``upper`` and ``signal``, a point a row.
    chart: str | None = None


@dataclass(frozen=True)
class Answer:
    values: tuple[Value, ...]
    tables: tuple[Table, ...] = ()
    #: What the answer does not show, in plain sentences, some drawn from the data given.
    not_shown: tuple[str, ...] = ()

    def cells(self) -> list[Cell]:
        shown = [item.value for item in self.values]
        return shown + [cell for table in self.tables for row in table.rows for cell in row]
