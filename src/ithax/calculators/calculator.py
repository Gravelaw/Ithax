"""A calculator and its answer (spec 5 "Service and MCP", Calculators; build guide rule 7).

A calculator is a closed-form formula or a published empirical law. It names its formula's
source and a published worked example, whose inputs are its ``example`` and whose known answer a
test checks. It stores nothing. One that wraps an engine is worked out in a child process within
its ``limits`` (``ithax.calculators.bounded``), since no list length bounds what a fault tree or
a fit takes.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, TypeAlias

from ithax.calculators.answers import NO_ANSWER, Answer, Cell, Column, Table, Value
from ithax.calculators.bounded import calculate_in_child
from ithax.calculators.fields import Field, Group, Problems, read_inputs
from ithax.model.bounded_child import ChildLimits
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


@dataclass(frozen=True)
class Citation:
    """Where the ``formula`` is published, and the worked ``example`` it is tested against."""

    formula: str
    example: str
    url: str | None = None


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
    #: The bounds of the child process that works it out; ``None`` for a formula worked out here.
    limits: ChildLimits | None = None
    #: What a row of a file that fills its lists is: ``apart``, a row of each list by itself;
    #: ``together``, one row of all of them, left out of all when a cell of it is empty; or
    #: ``periods``, one period of each, of which none may be missing.
    rows: Literal["apart", "together", "periods"] = "apart"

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
            "rows": self.rows,
        }

    def calculate(self, inputs: object) -> Calculation:
        """The answer to ``inputs``, whatever they hold. Never raises."""
        problems = Problems()
        values = read_inputs(self.fields, inputs, self.title, problems)
        if values is not None and self.limits is not None:
            answer = calculate_in_child(self.kind, inputs, self.limits, problems)
            return Calculation(answer, tuple(problems.issues))
        return self._computed(values, problems)

    def calculate_here(self, inputs: object) -> Calculation:
        """``calculate`` without a child process: what the child itself runs."""
        problems = Problems()
        return self._computed(read_inputs(self.fields, inputs, self.title, problems), problems)

    def _computed(self, values: Mapping[str, Any] | None, problems: Problems) -> Calculation:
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
