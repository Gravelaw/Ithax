"""A calculator and its answer (spec 5 "Service and MCP", Calculators; build guide rule 7).

A calculator is a closed-form formula or a published empirical law. It names its formula's
source and a published worked example, whose inputs are its ``example`` and whose known answer a
test checks. It stores nothing.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, TypeAlias

from ithax.calculators.fields import Field, Group, Problems, read_inputs
from ithax.model.issues import Issue

__all__ = [
    "NO_ANSWER",
    "Answer",
    "Calculation",
    "Calculator",
    "Cell",
    "Citation",
    "Column",
    "Table",
    "Value",
]

#: A calculator cannot answer inputs it accepts: past its time or memory limit, or the formula
#: has no finite answer for them.
NO_ANSWER = "E413"

Cell: TypeAlias = float | str | None


@dataclass(frozen=True)
class Citation:
    """Where the ``formula`` is published, and the worked ``example`` it is tested against."""

    formula: str
    example: str
    url: str | None = None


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


@dataclass(frozen=True)
class Answer:
    values: tuple[Value, ...]
    tables: tuple[Table, ...] = ()

    def cells(self) -> list[Cell]:
        shown = [item.value for item in self.values]
        return shown + [cell for table in self.tables for row in table.rows for cell in row]


@dataclass(frozen=True)
class Calculation:
    """What a calculator gives for inputs: an ``answer``, or ``None`` with at least one error."""

    answer: Answer | None
    issues: tuple[Issue, ...] = ()


#: Computes the answer from the values read. ``None`` after adding an issue: for inputs that are
#: each in range but do not fit together.
Compute: TypeAlias = Callable[[Mapping[str, Any], Problems], Answer | None]


@dataclass(frozen=True)
class Calculator:
    kind: str
    title: str
    summary: str
    domain: str
    fields: tuple[Field, ...]
    citation: Citation
    example: Mapping[str, Any]
    compute: Compute

    def entry(self) -> dict[str, Any]:
        """The calculator as ``GET /v1/calculators`` lists it."""
        return {
            "kind": self.kind,
            "title": self.title,
            "summary": self.summary,
            "domain": self.domain,
            "inputs": Group(self.fields).schema(),
            "citation": vars(self.citation).copy(),
            "example": dict(self.example),
        }

    def calculate(self, inputs: object) -> Calculation:
        """The answer to ``inputs``, whatever they hold. Never raises."""
        problems = Problems()
        values = read_inputs(self.fields, inputs, self.title, problems)
        answer = None if values is None else self.compute(values, problems)
        if answer is not None and not _finite(answer.cells()):
            problems.add(
                ("inputs",),
                "These inputs have no finite answer.",
                "Check the largest and the smallest numbers given.",
                NO_ANSWER,
            )
            answer = None
        return Calculation(answer, tuple(problems.issues))


def _finite(cells: Sequence[Cell]) -> bool:
    return all(math.isfinite(cell) for cell in cells if isinstance(cell, float | int))
